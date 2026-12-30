"""One table with production, use and price for the same hours.

Sunny hours tend to have low prices, so all three must come from the same period. That period
gives the value of the solar power. The long weather record gives how much there will be.
"""

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from .consumption import added_loads, covers_a_year, meter_series, typical_use
from .elevation import Ground
from .localtime import timezone_of
from .prices import PriceSource, typical_prices
from .production import simulate
from .project import Project, ProjectError
from .rules import Rules
from .weather import WeatherSource, fill_period
from .words import Message

VALUE_YEARS = 3  # weather years to use when there is no matched period
MAX_PRICE_GAP_HOURS = 3


@dataclass(frozen=True)
class Period:
    """frame has a UTC index at the start of each step, and the columns production_kwh, use_kwh,
    spot (per kWh, without VAT) and, when it is known, cloud_pct."""

    frame: pd.DataFrame
    step_hours: float
    timezone: str
    matched: bool  # production, use and market prices are from the same hours
    notes: tuple[str, ...]
    sources: tuple[str, ...]
    weather: pd.DataFrame | None = None  # behind production_kwh, one row per hour

    @property
    def years(self) -> float:
        return len(self.frame) * self.step_hours / 8766


def average_spot(project: Project, rules: Rules | None) -> float:
    """Return the yearly spot price, without VAT, behind the price on the bill."""
    t = project.tariff
    if t.energy_price_per_kwh is None:
        raise ProjectError(Message("error_energy_price"))
    vat = vat_share(project, rules)
    return max(0.0, (t.energy_price_per_kwh - t.supplier_fee_per_kwh) / (1 + vat))


def vat_share(project: Project, rules: Rules | None) -> float:
    if project.tariff.vat_pct is not None:
        return project.tariff.vat_pct / 100
    if rules is None:
        raise ProjectError(Message("error_vat"))
    return rules.value("vat_pct", project.finance.start_date) / 100


def build_period(project: Project, long_term: pd.DataFrame, rules: Rules | None,
                 recent: WeatherSource | None = None, market: PriceSource | None = None,
                 price_file: pd.Series | None = None, ground: Ground = Ground()) -> Period:
    """Match production, use and prices.

    long_term is the filled weather record. recent supplies the sun of the matched period.
    Market prices come from price_file or market. Without them, the price on the bill is spread
    over the hours in a typical pattern.
    """
    zone = timezone_of(project.location)
    if recent is None:
        if market is not None or price_file is not None:
            raise ProjectError(Message("error_same_period"))
        weather = _last_years(long_term, VALUE_YEARS)
        sources = ()
    else:
        start, end = _span(project, zone, price_file)
        data = recent.fetch(project.location, start.year, (end - pd.Timedelta(hours=1)).year)
        weather, _ = fill_period(data.frame, start, end)
        sources = (Message("source_recent", source=data.source, database=data.database,
                           date=data.downloaded_at[:10]),)

    production = simulate(project, weather, ground).ac_kwh
    hours = production.index.floor("h")
    production = production.set_axis(hours)
    temperature = weather["temp_air"].set_axis(hours)
    notes = []
    frame = pd.DataFrame({"production_kwh": production})
    if "cloud_pct" in weather:
        frame["cloud_pct"] = weather["cloud_pct"].to_numpy()

    meter = project.household.meter
    measured = meter_series(meter) if meter is not None and recent is not None else None
    if measured is not None and _covers(measured.index, hours):
        extra = added_loads(project.household, hours, zone, temperature)
    else:
        measured = None
        extra = (typical_use(project.household, hours, zone, temperature)
                 + added_loads(project.household, hours, zone, temperature))
        notes.append(Message("note_typical_use" if meter is None else "note_other_meter"))

    prices, price_source = _market_prices(project, market, price_file, hours)
    step = _finest_step(measured, prices)
    frame = _refine(frame, step)
    frame["use_kwh"] = _refine(extra.to_frame(), step).iloc[:, 0]
    if measured is not None:
        frame["use_kwh"] += _refine(measured.to_frame(), step).iloc[:, 0].reindex(frame.index)
    if prices is None:
        frame["spot"] = typical_prices(frame.index, zone, average_spot(project, rules))
        notes.append(Message("note_typical_prices"))
        sources += (Message("source_pattern"),)
    else:
        frame["spot"] = _align_prices(prices, frame.index)
        sources += (price_source,)
    if project.battery is not None:
        notes.append(Message("note_battery" if project.battery.strategy == "solar"
                             else "note_battery_prices"))
    if project.finance is not None and project.finance.loan_amount:
        notes.append(Message("note_loan"))
    if any(getattr(o, "growth_m_per_year", 0) for o in project.obstacles):
        notes.append(Message("note_trees_grow"))
    if project.tariff.contract == "unknown":
        notes.append(Message("note_contract"))
    matched = prices is not None and (meter is None or measured is not None)
    return Period(frame, step / 60, zone, matched, tuple(notes), sources, weather)


def _last_years(weather: pd.DataFrame, count: int) -> pd.DataFrame:
    years = weather.index.year.unique()[-count:]
    return weather[weather.index.year.isin(years)]


def _span(project: Project, zone: str, price_file: pd.Series | None):
    """Return the start and end of the matched period, in UTC."""
    meter = project.household.meter
    if meter is not None:
        if not covers_a_year(meter):
            raise ProjectError(Message("error_meter_year"))
        index = meter_series(meter).index
        end = (index[-1] + pd.Timedelta(minutes=meter.step_minutes)).floor("h")
        start = max(index[0].ceil("h"), end - pd.Timedelta(days=365))
        return start, end
    return tuple(pd.Timestamp(f"{year}-01-01", tz=zone).tz_convert("UTC")
                 for year in (project.price_year, project.price_year + 1))


def _covers(index: pd.DatetimeIndex, hours: pd.DatetimeIndex) -> bool:
    return index[0] <= hours[0] and index[-1] >= hours[-1]


def _market_prices(project, market, price_file, hours):
    if price_file is not None:
        return price_file, "Spot prices: your own file"
    if market is None:
        return None, None
    if project.tariff.zone is None:
        raise ProjectError(Message("error_zone"))
    prices = market.fetch(project.tariff.zone, hours[0], hours[-1] + pd.Timedelta(hours=1))
    return prices, Message(
        "source_prices", zone=project.tariff.zone, source=market.name)


def _finest_step(*series: pd.Series | None) -> int:
    """Return the shortest step in minutes, and at most an hour."""
    steps = [s.index.to_series().diff().mode().iloc[0].total_seconds() / 60
             for s in series if s is not None]
    return int(min([60, *steps]))


def _refine(table: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """Split steps into shorter ones with an equal share of the energy."""
    now = int((table.index[1] - table.index[0]).total_seconds() / 60)
    parts = now // minutes
    if parts <= 1:
        return table
    index = np.repeat(table.index, parts) + pd.to_timedelta(
        np.tile(np.arange(parts) * minutes, len(table)), unit="min")
    fine = pd.DataFrame(np.repeat(table.to_numpy(), parts, axis=0), index, table.columns)
    energy = [c for c in fine if c != "cloud_pct"]
    fine[energy] /= parts
    return fine


def _align_prices(prices: pd.Series, index: pd.DatetimeIndex) -> pd.Series:
    """Return the price in every step. An hourly price holds for the whole hour."""
    own_step = prices.index.to_series().diff().mode().iloc[0]
    aligned = prices.reindex(index, method="ffill", tolerance=own_step - pd.Timedelta(seconds=1))
    limit = int(pd.Timedelta(hours=MAX_PRICE_GAP_HOURS) / (index[1] - index[0]))
    missing = aligned.isna()
    run = missing.groupby((~missing).cumsum()).sum().max()
    if run > limit:
        first = aligned.index[missing][0]
        raise ProjectError(Message(
            "error_prices_short", missing=f"{first:%Y-%m-%d %H:%M}",
            start=f"{index[0]:%Y-%m-%d}", end=f"{index[-1]:%Y-%m-%d}"))
    return aligned.interpolate(limit_direction="both")


def with_battery(project: Project, on: bool) -> Project:
    """Return the project with or without its battery and the cost of it."""
    if on or project.battery is None:
        return project
    return replace(project, battery=None, finance=replace(project.finance, battery_cost=0.0))
