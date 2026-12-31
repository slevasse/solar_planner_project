"""The key numbers of a result (VI-14) and its data sources, for the interface and the report."""

import numpy as np

from .analysis import Analysis, Simulated
from .spread import yearly_spread
from .verdict import first_year
from .weather import PVGIS_NAME
from .words import Message, money, number, percent, text, translate

GROUPS = {"tab_energy": ("production", "per_kwp", "shade", "self", "covered", "saving"),
          "tab_money": ("cost", "npv", "payback", "payback_interest", "irr", "lcoe", "battery")}
ALIKE = 0.02  # panels that differ by less, compared with the average panel, count as the same
ENERGY = ("received", "received_m2", "after_shade", "production", "per_kwp", "conversion")


def key_numbers(a: Analysis, language: str = "en") -> dict[str, str]:
    """Return every key number as text. The names follow "number_" in the text files."""
    value, flow, f = a.value, a.flow, a.project.finance
    produced, used = float(value.produced_kwh[0]), float(value.used_kwh[0])
    own = float(value.self_used_kwh[0])

    def amount(x, decimals=0):
        return money(x, f.currency, language, decimals)

    def years(x):
        if x is None:
            return text("no_payback", language, years=f.years)
        return text("years_value", language, years=number(x, language, 1))

    rate = flow.internal_rate_of_return()
    numbers = {
        "production": f"{number(produced, language)}\u00a0kWh",
        "per_kwp": f"{number(produced / a.project.total_kwp, language)}\u00a0kWh",
        "shade": percent(a.simulated.production.shade_loss, language, 1),
        "self": percent(own / produced, language),
        "covered": percent(own / used, language),
        "saving": amount(flow.purchase_saving[0, 1] + flow.export_income[0, 1]),
        "cost": amount(-flow.net[0, 0]),
        "npv": amount(flow.net_present_value[0]),
        "payback": years(flow.payback_years()),
        "payback_interest": years(flow.payback_years(discounted=True)),
        "irr": text("none", language) if rate is None else percent(rate, language, 1),
        "lcoe": amount(a.solar_flow.cost_per_kwh[0], 2)}
    if a.battery_flow is not None:
        numbers["battery"] = amount(a.battery_flow.net_present_value[0])
    return numbers


def price_years(a: Analysis, language: str = "en") -> tuple[list[str], list[list[str]]] | None:
    """Return a header and a row for each price year and their average (DS-9), as text.

    None if there is only one year, so that there is nothing to compare.
    """
    years, currency = a.price_effects, a.project.finance.currency
    if len(years) < 2:
        return None

    def row(name, spot, per_kwh, saving, value):
        return [name, money(spot, currency, language, 2), money(per_kwh, currency, language, 2),
                money(saving, currency, language), money(value, currency, language)]

    header = [text(key, language) for key in (
        "price_year_name", "price_year_spot", "price_year_worth", "number_saving", "npv")]
    rows = [row(y.name, y.spot, y.per_kwh, y.saving, y.net_present_value) for y in years]
    return header, [*rows, row(
        text("price_year_all", language), float(a.period.frame["spot"].mean()),
        *first_year(a.flow), float(a.flow.net_present_value[0]))]


def panel_groups(done: Simulated, language: str = "en") -> tuple[list[str], list[list[str]]] | None:
    """Return a header and a row for each surface: what its panels give (VI-22), as text.

    None if there is only one surface.
    """
    panels = done.production.panel_kwh
    if len(panels) < 2:
        return None
    total = sum(kwh.sum() for kwh in panels)
    header = [text(key, language) for key in (
        "surface", "tab_panels", "kwh_a_year", "share_of_total", "kwh_per_panel")]
    return header, [[
        surface.name, str(len(kwh)), number(kwh.sum(), language),
        number(100 * kwh.sum() / total if total else 0, language), number(kwh.mean(), language)]
        for surface, kwh in zip(done.project.surfaces, panels)]


def weakest_panel(done: Simulated, language: str = "en") -> str:
    """Name the panel that gives least, or say that all give about the same."""
    result = done.production
    every = np.concatenate(result.panel_kwh)
    if np.ptp(every) <= ALIKE * every.mean():
        return text("panels_alike", language)
    places = [(s.name, i) for s, kwh in zip(done.project.surfaces, result.panel_kwh)
              for i in range(1, len(kwh) + 1)]
    weakest = int(every.argmin())
    name, number_ = places[weakest]
    return text("panel_weakest", language, number=number_, name=name,
                kwh=number(every[weakest], language),
                share=percent(every[weakest] / every.mean(), language),
                lost=number(np.concatenate(result.panel_needed_kwh)[weakest], language))


def energy_numbers(done: Simulated, language: str = "en") -> dict[str, str]:
    """Return the numbers of an energy-only run for an average year, in the order of ENERGY."""
    result = done.production
    years = result.ac_kwh.index.year.nunique()
    received = result.received().sum() / years
    delivered = result.ac_kwh.sum() / years

    def kwh(x, unit="kWh"):
        return f"{number(float(x), language)}\u00a0{unit}"

    return {
        "received": kwh(received["open"]),
        "received_m2": kwh(received["open"] / sum(result.area_m2), "kWh/m²"),
        "after_shade": kwh(received["shaded"]),
        "production": kwh(delivered),
        "per_kwp": kwh(delivered / done.project.total_kwp),
        "conversion": percent(result.conversion, language, 1)}


def spread_note(done: Simulated, kind: str, language: str = "en") -> str:
    """Say what the error bars mean, and give the spread of the whole year (VI-17)."""
    years = done.production.ac_kwh.index.year.nunique()
    if years < 2:
        return text("spread_note_one", language)
    if kind == "none":
        return ""
    mean, low, high = (number(v, language) for v in yearly_spread(done.production.ac_kwh, kind))
    return " ".join([text(f"spread_note_{kind}", language, years=years),
                     text("spread_year", language, mean=mean, low=low, high=high)])


def data_sources(a: Analysis | Simulated, language: str = "en") -> list[str]:
    """Name every source behind the result (DS-1)."""
    done, (first, last) = a.simulated, a.simulated.years
    missing = sum(g.hours for g in done.gaps)
    lines = [
        Message("source_weather", source=done.weather.source, database=done.weather.database,
                first=first, last=last, date=done.weather.downloaded_at[:10]),
        Message("source_gaps", hours=float(missing)) if missing else Message("source_no_gaps")]
    if a.project.horizon_deg is None:
        lines.append(Message("no_terrain"))
    elif a.project.source_of("horizon_deg") == "data service":
        # Only PVGIS gave terrain before the source was kept.
        source = done.terrain.source if done.terrain else PVGIS_NAME
        lines.append(Message("source_terrain" if source == PVGIS_NAME else "source_copernicus"))
    if isinstance(a, Simulated):
        return [translate(line, language) for line in lines]
    if any(n.key == "note_typical_use" for n in a.period.notes if isinstance(n, Message)):
        lines.append(Message("source_household"))
    lines += a.period.sources
    if a.rules is not None:
        lines.append(Message("source_rule_file", country=a.rules.country,
                             date=a.rules.last_checked, start=a.project.finance.start_date))
    return [translate(line, language) for line in lines]
