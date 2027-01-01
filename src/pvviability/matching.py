"""One table with production, use and price for the same hours.

Sunny hours tend to have low prices, so all three must come from the same period. That period
gives the value of the solar power. The long weather record gives how much there will be.

One year of prices says little about the next, so the period can have several years. Each keeps
its own sun and prices, and the results are averaged (DS-9).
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
from .weather import (
    MAX_INTERPOLATED_HOURS, RecentError, WeatherError, WeatherGapError, WeatherSource, fill_period)
from .words import Message

VALUE_YEARS = 3  # weather years to use when there is no matched period
MAX_PRICE_GAP_HOURS = 3
MAX_RECENT_GAP_HOURS = 48  # in the sun of the matched period
LONGEST_PRICE = pd.Timedelta(hours=1)
WEEKS = pd.Timedelta(weeks=52)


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
    starts: tuple[pd.Timestamp, ...] = ()  # of each year with prices, if there are any

    @property
    def years(self) -> float:
        return len(self.frame) * self.step_hours / 8766

    def by_year(self) -> dict[str, "Period"]:
        """Return each year with prices on its own, by its name. Without any, it is one part."""
        index = self.frame.index
        cuts = [*index.searchsorted(list(self.starts[1:])), len(index)]
        parts = {}
        for first, last in zip([0, *cuts], cuts):
            days = index[[first, last - 1]].tz_convert(self.timezone)
            name = (str(days[0].year) if days[0].year == days[1].year and days[0].day_of_year == 1
                    else f"{days[0]:%Y-%m-%d} – {days[1]:%Y-%m-%d}")
            parts[name] = replace(self, frame=self.frame.iloc[first:last], starts=())
        return parts


def average_spot(project: Project, rules: Rules | None) -> float:
    """Return the yearly spot price, without VAT, behind the price on the bill."""
    t = project.tariff
    if t.energy_price_per_kwh is None:
        raise ProjectError(Message("error_energy_price"))
    vat = vat_share(project, rules)
    return max(0.0, (t.energy_price_per_kwh - t.supplier_fee_per_kwh) / (1 + vat))


def vat_share(project: Project, rules: Rules | None) -> float:
    """Return the VAT as a share: as entered, or else from the rules of the country."""
    if project.tariff.vat_pct is not None:
        return project.tariff.vat_pct / 100
    if rules is None:
        raise ProjectError(Message("error_vat"))
    return rules.value("vat_pct", project.finance.start_date) / 100


def build_period(project: Project, long_term: pd.DataFrame, rules: Rules | None,
                 recent: WeatherSource | None = None, market: PriceSource | None = None,
                 price_file: pd.Series | None = None, ground: Ground = Ground(),
                 accept_gaps: bool = False) -> Period:
    """Match production, use and prices.

    long_term is the filled weather record. recent supplies the sun of the matched period.
    Market prices come from price_file or market. Without them, the price on the bill is spread
    over the hours in a typical pattern. With them, the period has as many of the years that the
    project asks for as there are prices for.
    """
    zone = timezone_of(project.location)
    if recent is None:
        if market is not None or price_file is not None:
            raise ProjectError(Message("error_same_period"))
        weather = _last_years(long_term, VALUE_YEARS)
        sources, starts = (), ()
    else:
        first = (price_file.index[0] if price_file is not None else
                 market.first if market is not None else None)
        starts, end = _span(project, zone, first)
        start = starts[0]
        data, weather, gaps = _recent_weather(project, recent, start, end, zone, accept_gaps)
        sources = (Message("source_recent", source=data.source, database=data.database,
                           date=data.downloaded_at[:10]),)

    production = simulate(project, weather, ground).ac_kwh
    hours = production.index.floor("h")
    production = production.set_axis(hours)
    temperature = weather["temp_air"].set_axis(hours)
    notes = []
    if recent is not None and gaps:
        notes.append(Message("note_recent_gaps", hours=str(sum(g.hours for g in gaps))))
    frame = pd.DataFrame({"production_kwh": production})
    if "cloud_pct" in weather:
        frame["cloud_pct"] = weather["cloud_pct"].to_numpy()

    meter = project.household.meter
    measured = meter_series(meter) if meter is not None and recent is not None else None
    if measured is not None:
        extra = added_loads(project.household, hours, zone, temperature)
        if len(starts) > 1:
            measured, repeated = _repeat_weeks(measured, start, zone)
            if repeated:
                notes.append(Message("note_meter_repeated"))
    else:
        extra = (typical_use(project.household, hours, zone, temperature)
                 + added_loads(project.household, hours, zone, temperature))
        notes.append(Message("note_typical_use" if meter is None else "note_other_meter"))

    prices, price_source = _market_prices(project, market, price_file, starts, end if starts else None)
    if prices is not None and len(starts) < project.price_years:
        notes.append(Message("note_fewer_years", found=str(len(starts)),
                             wanted=str(project.price_years)))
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
    return Period(frame, step / 60, zone, matched, tuple(notes), sources, weather,
                  starts if prices is not None else ())


def _recent_weather(project, source, start, end, zone, accept_gaps):
    """Return the sun of the matched period, and the gaps that were filled.

    A few hours can be filled from the days around. A year that is not over, or a hole of days,
    must not be made up, since the prices would then belong to another sun.
    """
    try:
        data = source.fetch(project.location, start.year, (end - pd.Timedelta(hours=1)).year)
        weather, gaps = fill_period(data.frame, start, end, accept_long=True, from_days=True)
    except WeatherError as e:
        raise RecentError(Message("error_recent", reason=e)) from e
    if longest := [g for g in gaps if g.hours > MAX_RECENT_GAP_HOURS]:
        raise RecentError(Message(
            "error_recent_year", hours=str(sum(g.hours for g in longest)),
            start=f"{longest[0].start.tz_convert(zone):%Y-%m-%d}"))
    long = tuple(g for g in gaps if g.hours > MAX_INTERPOLATED_HOURS)
    if long and not accept_gaps:
        raise WeatherGapError(long)
    return data, weather, gaps


def _last_years(weather: pd.DataFrame, count: int) -> pd.DataFrame:
    years = weather.index.year.unique()[-count:]
    return weather[weather.index.year.isin(years)]


def _span(project: Project, zone: str, first_price: pd.Timestamp | None):
    """Return the start of each matched year, and the end of the last, in UTC.

    The last year is always there. The ones before it need prices from their first hour.
    """
    meter = project.household.meter
    if meter is not None:
        if not covers_a_year(meter):
            raise ProjectError(Message("error_meter_year"))
        index = meter_series(meter).index
        end = (index[-1] + pd.Timedelta(minutes=meter.step_minutes)).floor("h")
        last = max(index[0].ceil("h"), end - pd.Timedelta(days=365))
        starts = [last - pd.DateOffset(years=n) for n in range(project.price_years)]
    else:
        *starts, end = (pd.Timestamp(f"{year}-01-01", tz=zone).tz_convert("UTC") for year in
                        [*(project.price_year - n for n in range(project.price_years)),
                         project.price_year + 1])
    known = [s for s in starts[1:] if first_price is not None and s >= first_price]
    return (*reversed(known), starts[0]), end


def _repeat_weeks(measured: pd.Series, start: pd.Timestamp, zone: str) -> tuple[pd.Series, bool]:
    """Return the measured use from start, and whether any of it is repeated.

    Before the first measurement, it is the use of 52 weeks later, or as many times that as it
    takes. So the weekday and the time on the clock stay right.
    """
    step = measured.index[1] - measured.index[0]
    before = pd.date_range(start, measured.index[0], freq=step, inclusive="left")
    if not len(before):
        return measured, False
    by_clock = measured.set_axis(measured.index.tz_convert(zone).tz_localize(None))
    by_clock = by_clock[~by_clock.index.duplicated()]
    clock = before.tz_convert(zone).tz_localize(None)
    times = np.ceil((by_clock.index[0] - clock) / WEEKS).astype(int)
    use = by_clock.reindex(clock + times * WEEKS).ffill().bfill()  # one hour a year has no match
    return pd.concat([pd.Series(use.to_numpy(), before), measured]), True


def _market_prices(project, market, price_file, starts, end):
    if price_file is not None:
        return price_file, "Spot prices: your own file"
    if market is None:
        return None, None
    if project.tariff.zone is None:
        raise ProjectError(Message("error_zone"))
    prices = pd.concat([market.fetch(project.tariff.zone, first, last)
                        for first, last in zip(starts, [*starts[1:], end])])
    return prices, Message(
        "source_prices", zone=project.tariff.zone, source=market.name)


def _finest_step(*series: pd.Series | None) -> int:
    """Return the shortest step in minutes, and at most an hour.

    Prices went from hours to quarters in 2025, so one series can have both.
    """
    steps = [60]
    for s in series:
        if s is not None:
            share = s.index.to_series().diff().value_counts(normalize=True)
            steps += [step.total_seconds() / 60 for step in share.index[share > 0.01]]
    return int(min(steps))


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
    aligned = prices.reindex(index, method="ffill",
                             tolerance=LONGEST_PRICE - pd.Timedelta(seconds=1))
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
