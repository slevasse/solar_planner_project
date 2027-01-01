"""Every input of a project, with its label, unit and source, for people to read."""

from dataclasses import dataclass, fields

from .economics import inverter_replacement_cost, subsidy
from .matching import vat_share
from .project import (
    Building, Forest, Project, Shape, Tree, _SECTIONS, monthly_transparency, value_of)
from .rules import Rules
from .value import energy_tax
from .words import number, text

UNITS = {  # by the ending of the field name, longest first
    "_per_cycle_pct": "%", "_pct_per_c": "%/°C", "_per_kwh": "{currency}/kWh",
    "_per_kw": "{currency}/kW", "_growth_points": "%", "_m_per_year": "m", "_kwh": "kWh", "_kw": "kW", "_kwp": "kWp",
    "_deg": "°", "_pct": "%", "_m": "m", "_km": "km", "_a": "A", "_c": "°C", "_w": "W"}
MONEY = ("installed_cost", "battery_cost", "other_costs", "subsidy", "yearly_costs",
         "inverter_replacement_cost", "battery_replacement_cost", "removal_cost", "loan_amount")
ON_FACE = ("part", "face", "across_m", "up_m")  # only for panels on a house part
KINDS = {Building: "buildings", Tree: "trees", Shape: "shapes", Forest: "forests"}

MOST_CORNERS = 12  # written out. The project file holds them all


@dataclass(frozen=True)
class Input:
    """One line in the list of inputs, as texts for the reader."""

    section: str
    label: str
    value: str
    source: str


def unit_of(name: str, currency: str) -> str:
    """Return the unit of a field such as "power_kw", or nothing."""
    if name in MONEY:
        return currency
    unit = next((u for ending, u in UNITS.items() if f"_{name}".endswith(ending)), "")
    return unit.format(currency=currency)


def from_rules(project: Project, key: str, rules: Rules | None) -> float | None:
    """Return the value that is used when the user leaves this field empty."""
    f = project.finance
    if key == "inverter.ac_rating_kw":
        return round(project.ac_rating_kw, 2)
    if f is None:
        return None
    if key == "finance.inverter_replacement_cost":
        return round(inverter_replacement_cost(project))
    if key == "finance.battery_replacement_cost":
        return f.battery_cost
    if rules is None:
        return None
    if key == "tariff.energy_tax_per_kwh":
        return round(energy_tax(project, rules), 4)
    if key == "tariff.vat_pct":
        return round(100 * vat_share(project, rules), 2)
    if key == "finance.subsidy":
        return round(float(subsidy(project, rules, f.installed_cost, f.battery_cost)))
    return None


def all_inputs(project: Project, rules: Rules | None = None, language: str = "en") -> list[Input]:
    """List every value that the result depends on (IN-16, VI-15)."""
    def t(key, **values):
        return text(key, language, **values)

    rows = [_row(project, t("section_project"), "project", name, rules, language)
            for name in ("country", "price_year", "price_years", "horizon_deg", "horizon_km")
            if not (name in ("country", "price_year", "price_years") and project.goal == "energy")
            # The distance says nothing about heights that the user wrote.
            and not (name == "horizon_km" and project.horizon_deg is not None
                     and project.source_of("horizon_deg") == "user")]

    def add(title, group, path, owner):
        for f in fields(owner):
            unused = group == "surfaces" and (
                owner.part is None if f.name in ON_FACE else
                f.name in ("kwp", "panel_count") and getattr(owner, f.name) is None)
            if f.name != "name" and not unused:
                rows.append(_row(project, title, group, f.name, rules, language, path))

    add(t("step_place"), "location", "location", project.location)
    for i, s in enumerate(project.surfaces):
        add(f"{t('surfaces')}: {s.name}", "surfaces", f"surfaces[{i}]", s)
    for i, part in enumerate(project.house):
        add(f"{t('house_part')}: {part.name}", "house", f"house[{i}]", part)
    for i, o in enumerate(project.obstacles):
        add(f"{t(KINDS[type(o)])}: {o.name}", "obstacles", f"obstacles[{i}]", o)
    energy_only = ("panel", "inverter", "losses")
    for section in energy_only if project.goal == "energy" else _SECTIONS:
        if (owner := getattr(project, section)) is not None:
            add(t(f"section_{section}"), section, section, owner)
    return rows


def _row(project, title, group, name, rules, language, path="") -> Input:
    key = f"{path}.{name}" if path else name
    label = text(f"field.{name}" if group == "project" else f"field.{group}.{name}", language)
    value, source = value_of(project, key), project.source_of(key)
    if value is None and (used := from_rules(project, key, rules)) is not None:
        by_law = key in ("tariff.energy_tax_per_kwh", "tariff.vat_pct", "finance.subsidy")
        value, source = used, "rules" if by_law else source
    if name in ("transparency_pct", "light_after_10m_pct") and not isinstance(value, (int, float)):
        i = int(path.split("[")[1].rstrip("]"))
        value = tuple(round(100 * v, 1) for v in monthly_transparency(project.obstacles[i]))
    currency = project.finance.currency if project.finance else "SEK"
    shown = in_words(value, language, name)
    unit = unit_of(name, currency)
    if value is not None and unit:
        shown += unit if unit == "°" else f"\u00a0{unit}"
    return Input(title, label, shown, text(f"source_{source}", language))


def in_words(value, language: str, name: str = "") -> str:
    """Write a value of any kind the way people read it."""
    if value is None or value == ():
        return text("none" if name in ("peak_fees", "holes") else "not_set", language)
    if isinstance(value, bool):
        return text("yes" if value else "no", language)
    if name in ("contract", "country", "strategy", "roof", "face"):
        return text(f"{name}_{value}", language)
    if name == "meter":
        days = len(value.kwh) * value.step_minutes / 1440
        return text("meter_done", language, kwh=number(sum(value.kwh), language),
                    days=number(days, language)).rstrip(".")
    if name == "peak_fees":
        return "; ".join(", ".join(
            f"{text(f'field.peak_fee.{f.name}', language)}: "
            f"{in_words(getattr(fee, f.name), language)}" for f in fields(fee)) for fee in value)
    if name == "outline":
        if len(value) > MOST_CORNERS:
            return text("corners", language, count=len(value))
        return " ".join(f"{x:g},{y:g}" for x, y in value)
    if name == "holes":
        return "; ".join(in_words(hole, language, "outline") for hole in value)
    if isinstance(value, tuple):
        return " ".join(in_words(float(v), language) for v in value)
    if isinstance(value, float) or name in ("outcomes", *MONEY) or unit_of(name, ""):
        decimals = next((d for d in range(5) if round(value, d) == value), 5)
        return number(value, language, decimals)
    return str(value)
