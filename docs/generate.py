"""Fills in the tables of the reference pages from the code: python docs/generate.py

A page holds its own text, and marks where a table belongs:

    <!-- table: fields Panel -->
    ...
    <!-- end -->

Everything between the marks is replaced. The tables that exist are listed in TABLES.
"""

import argparse
import ast
import re
from dataclasses import MISSING, fields
from functools import cache
from pathlib import Path

from pvviability import cli
from pvviability import project as p
from pvviability.house import FACES
from pvviability.inputs import unit_of
from pvviability.words import Message, text, texts

DOCS = Path(__file__).parent
PACKAGE = DOCS.parent / "src" / "pvviability"
MARKED = re.compile(r"(<!-- table: (.+?) -->\n).*?(<!-- end -->)", re.S)

# Where the names of the fields are found among the texts of the interface.
GROUPS = {
    p.Project: "", p.Location: "location.", p.Surface: "surfaces.", p.RoofPart: "house.",
    p.Building: "obstacles.", p.Tree: "obstacles.", p.Shape: "obstacles.", p.Forest: "obstacles.",
    p.Panel: "panel.", p.Inverter: "inverter.", p.Losses: "losses.", p.MeterData: "meter.",
    p.Household: "household.", p.Battery: "battery.", p.PeakFee: "peak_fee.",
    p.Tariff: "tariff.", p.Finance: "finance.", p.Uncertainty: "uncertainty."}

# What the short name in the interface does not say.
NOTES = {
    "Project.name": "Shown in the interface and the report",
    "Project.location": "See [Place](#place)",
    "Project.surfaces": "See [Surfaces with panels](#surfaces-with-panels). At least one",
    "Project.panel": "See [Panel](#panel)",
    "Project.inverter": "See [Inverter](#inverter)",
    "Project.losses": "See [Losses](#losses)",
    "Project.obstacles": "See [What gives shade](#what-gives-shade)",
    "Project.house": "See [House](#house)",
    "Project.horizon_deg": "Heights of the terrain in degrees, at equal steps clockwise from "
                           "north. When empty, they are calculated from satellite heights",
    "Project.horizon_km": "How far away the land can hide the sun",
    "Project.goal": "`verdict` for everything, or `energy` to leave out money",
    "Project.country": "`other` means that you enter the taxes yourself",
    "Project.price_year": "Without market prices, only this year is compared. "
                          "With a meter file, the last measured year counts instead",
    "Project.price_years": "Up to and including the last one",
    "Project.price_source": "Where prices come from. Empty when nothing was chosen",
    "Project.household": "See [Household](#household). Needed for a verdict",
    "Project.battery": "See [Battery](#battery). Empty means no battery, and `{}` one with the "
                       "normal values",
    "Project.tariff": "See [Contract and fees](#contract-and-fees)",
    "Project.finance": "See [Money](#money). Needed for a verdict",
    "Project.uncertainty": "See [Uncertainty](#uncertainty)",
    "Project.sources": "Where values came from, see [Sources](#sources)",
    "Location.latitude": "North is positive",
    "Location.longitude": "East is positive",
    "Surface.name": "Any text",
    "Surface.tilt_deg": "0 is flat, and 90 is a wall. `null` for a surface on a house part",
    "Surface.azimuth_deg": "90 is east, 180 is south, 270 is west. `null` for a surface on a "
                           "house part",
    "Surface.panel_count": "Give either this or `kwp`",
    "Surface.kwp": "Give either this or `panel_count`",
    "Surface.x_m": "Of the middle of the lowest edge of the panels",
    "Surface.y_m": "The same",
    "Surface.row_spacing_m": "From the front of one row to the front of the next. When empty, all "
                             "rows lie on one plane",
    "Surface.roof_width_m": "Together with the length, it lets the tool check that the panels "
                            "fit. When empty, nothing is checked",
    "Surface.roof_length_m": "Along the ground for free-standing rows. When empty, nothing is "
                             "checked",
    "Surface.part": "The `name` of a house part. The surface then gets its pitch, direction and "
                    "place from it. When empty, you give them yourself",
    "Surface.face": "Which side of the roof, as seen along its length. Needed with `part`",
    "Surface.across_m": "From the middle of the roof face",
    "Surface.up_m": "When empty, it is the free space along the edges, or the middle of a flat "
                    "roof",
    "RoofPart.name": "Must differ from those of the other parts",
    "RoofPart.x_m": "Of the centre",
    "RoofPart.y_m": "Of the centre",
    "RoofPart.length_m": "For a `hip` roof, at least the width",
    "RoofPart.pitch_deg": "Not used for a `flat` roof",
    "RoofPart.rotation_deg": "Clockwise from north. A `single` slope falls to the right of it",
    "Building.name": "Any text",
    "Building.transparency_pct": "0 blocks all light, and 100 none. One number, or twelve for "
                                 "January to December",
    "Tree.name": "Any text",
    "Tree.height_m": "The whole tree, crown included",
    "Tree.transparency_pct": "One number, or twelve for the months. When empty: 20 with leaves "
                             "from May to October, 60 without, and 10 if evergreen",
    "Tree.growth_m_per_year": "In height. The crown grows with it. Only the verdict counts it",
    "Shape.name": "Any text",
    "Shape.outline": "`[x, y]` for each corner, in metres from `x_m` and `y_m`",
    "Shape.transparency_pct": "As for a building",
    "Forest.name": "Any text",
    "Forest.outline": "`[x, y]` for each corner, in metres from `x_m` and `y_m`",
    "Forest.height_m": "Above the ground, which the top of the forest follows",
    "Forest.holes": "A list of outlines, from the same point",
    "Forest.light_after_10m_pct": "One number, or twelve for the months. When empty: 45 with "
                                  "leaves, 78 without, and 32 if evergreen",
    "Panel.efficiency_pct": "It changes no result, as the size and the power already say it",
    "Panel.temp_coeff_pct_per_c": "From the datasheet, for the power at its maximum (Pmax)",
    "Panel.noct_c": "NOCT in the datasheet",
    "Panel.yearly_loss_pct": "Percentage points of the first power",
    "Inverter.ac_rating_kw": "When empty, the total power of the panels divided by 1.2",
    "Inverter.per_panel": "Then shaded panels do not hold back the others",
    "Losses.snow_pct": "One number, or twelve for January to December",
    "MeterData.start_utc": "Date and time at which the first step starts, such as "
                           "`2025-01-01T00:00:00+00:00`",
    "MeterData.step_minutes": "Length of a step. `pvviability meter` reads files with 15, 30 or "
                              "60 minutes",
    "MeterData.kwh": "The use in every step, without gaps",
    "Household.yearly_kwh": "Give either this or `meter`",
    "Household.heating_kwh": "The part of `yearly_kwh` that goes to electric heating and hot water",
    "Household.meter": "Measured use, instead of `yearly_kwh`. See [Meter file](#meter-file)",
    "Household.ev_start_hour": "Local time",
    "Household.main_fuse_a": "Three phases, 400 V. When empty, it is not checked",
    "Battery.min_charge_pct": "Share of the usable size",
    "Battery.life_years": "After these years, it is replaced",
    "Battery.fade_per_cycle_pct": "On top of the loss per year",
    "Battery.strategy": "`solar` stores solar power only. `prices` also charges from the grid "
                        "when power is cheap",
    "PeakFee.peaks": "The highest hour of each of these days counts",
    "PeakFee.months": "Those in which the fee is charged, from 1 to 12",
    "PeakFee.first_hour": "Local time, from the start of this hour",
    "PeakFee.last_hour": "Up to the start of this hour",
    "Tariff.contract": "The price can be `fixed`, follow the average of the month (`monthly`) or "
                       "every hour (`hourly`). `unknown` counts as `monthly`",
    "Tariff.energy_price_per_kwh": "Including the supplier's fee, but not the grid fee and the "
                                   "energy tax. Needed without market prices, so it may be empty "
                                   "only with them",
    "Tariff.energy_tax_per_kwh": "When empty, from the tax rules of the country",
    "Tariff.vat_pct": "When empty, from the tax rules of the country",
    "Tariff.reduced_energy_tax": "For homes in the municipalities that the law lists",
    "Tariff.zone": "Such as `SE3`. Needed for market prices, and otherwise empty",
    "Tariff.export_extra_per_kwh": "Negative for a fee",
    "Tariff.export_limit_kw": "When empty, there is no limit",
    "Tariff.peak_fees": "A list. See [Peak-power fees](#peak-power-fees)",
    "Finance.installed_cost": "With VAT, before deductions",
    "Finance.battery_cost": "With VAT, before deductions",
    "Finance.other_costs": "Such as roof repairs. No deduction is made for them",
    "Finance.subsidy": "When empty, the tax deduction is calculated by the rules",
    "Finance.maintenance_pct": "Of the price of the installation, battery included",
    "Finance.inverter_replacement_cost": "When empty, 2,000 per kW of inverter power",
    "Finance.battery_replacement_cost": "When empty, the same as `battery_cost`",
    "Finance.removal_cost": "In the money of today",
    "Finance.currency": "Three letters. The Swedish tax rules are in SEK",
    "Finance.start_date": "Written as `2027-01-01`",
    "Uncertainty.outcomes": "More of them take longer",
    "Uncertainty.seed": "The same number always gives the same result",
}
# Limits that depend on another field.
RELATIVE = {
    "Surface.rows": "whole, from 1 to the number of panels",
    "Surface.row_spacing_m": "above 0, and at least the depth of a panel seen from above",
    "Tree.trunk_height_m": "at least 0, and below `height_m`",
    "Household.heating_kwh": "at least 0, and at most `yearly_kwh`",
    "PeakFee.last_hour": "whole, after `first_hour`, and at most 24",
    "Finance.loan_years": "whole, from 1 to `years`",
}
CHOICES = {
    "Project.goal": p.GOALS, "Project.country": p.COUNTRIES, "Project.price_source": p.PRICE_SOURCES,
    "RoofPart.roof": p.ROOFS, "Battery.strategy": p.STRATEGIES, "Tariff.contract": p.CONTRACTS,
    "Surface.face": tuple(dict.fromkeys(face for roof in FACES.values() for face in roof))}
WHERE = {
    p.Project: "", p.Location: "location.", p.Surface: "surfaces[0].", p.RoofPart: "house[0].",
    p.Building: "obstacles[0].", p.Tree: "obstacles[1].", p.Shape: "obstacles[2].",
    p.Forest: "obstacles[3].", p.PeakFee: "tariff.peak_fees[0].",
    **{cls: f"{name}." for name, cls in p._SECTIONS.items()}}
LISTS = ("outline", "holes", "months")
TOO_MANY = ("panel_count", "kwp")  # no upper limit, and a try would fill the memory
FAR = 1e9


def about(cls, name: str) -> tuple[str, str]:
    """Return the name of a field in the interface, and what there is to add."""
    label = texts("en").get(f"field.{GROUPS[cls]}{name}", "")
    return label, NOTES.get(f"{cls.__name__}.{name}", "")


@cache
def _examples() -> tuple[p.Project, p.Project]:
    """Return two projects with a value in every field, and with different values."""
    def make(size: int) -> p.Project:
        square = ((0, 0), (size, 0), (size, size), (0, size))
        return p.Project(
            "Example", p.Location(59.33, 18.07),
            (p.Surface("Rows", 20 + size, 180, panel_count=size, x_m=40, roof_width_m=30,
                       roof_length_m=30),),
            obstacles=(p.Building("B", 90, 0, 5, 5, size), p.Tree("T", 90, 20, size, 3, 1),
                       p.Shape("S", square, 5, x_m=90, y_m=40),
                       p.Forest("F", square, x_m=90, y_m=90, light_after_10m_pct=50)),
            house=(p.RoofPart("House", 0, 0, 12, 8, 3),),
            household=p.Household(yearly_kwh=1000 * size, main_fuse_a=20),
            battery=p.Battery(),
            tariff=p.Tariff(peak_fees=(p.PeakFee(50, first_hour=size),)),
            finance=p.Finance(100_000, loan_amount=1000, loan_years=5, years=20 + size))

    return make(6), make(8)


@cache
def limits(cls, name: str) -> str:
    """Return the limits of a number in words, found by trying values far too low and too high.

    The words are those that the user reads, so they cannot differ from the checks.
    """
    key = f"{cls.__name__}.{name}"
    if key in RELATIVE:
        return RELATIVE[key]
    found = []
    for project in _examples():
        said = []
        for value in (-FAR, FAR):
            if value > 0 and name in TOO_MANY:
                continue
            changed = p.with_value(project, WHERE[cls] + name, value)
            if name == "kwp":
                changed = p.with_value(changed, WHERE[cls] + "panel_count", None)
            try:
                p.check_project(changed)
            except p.ProjectError as error:
                message = error.args[0]
                assert isinstance(message, Message) and message.key == "error_range", (
                    f"{key}: {message}")
                assert message.values["name"].endswith(name), f"{key}: {message}"
                said += [str(limit) for limit in message.values["allowed"] if str(limit) not in said]
        found.append(" and ".join(said))
    assert found[0] == found[1], f"{key} depends on another field, so it belongs in RELATIVE"
    return found[0]


def _allowed(cls, field) -> str:
    key = f"{cls.__name__}.{field.name}"
    kind = field.type.__name__ if isinstance(field.type, type) else str(field.type)
    if key in CHOICES:
        return ", ".join(f"`{choice}`" for choice in CHOICES[key])
    if field.type is bool:
        return "`true` or `false`"
    if cls is p.MeterData or not re.search(r"\b(float|int)\b", kind):
        return ""
    if key in RELATIVE:
        return RELATIVE[key]
    if field.name == "horizon_deg":
        return "each at least 0 and below 90"
    if field.name in LISTS:
        return ""
    whole = field.type is int or field.name == "panel_count"
    words = ", ".join(filter(None, ("whole" if whole else "", limits(cls, field.name))))
    return re.sub(r"\b([12]),(\d{3}\b)", r"\1\2", words)


def _normal(field) -> str:
    if field.default is MISSING and field.default_factory is MISSING:
        return "**required**"
    if field.name in p._SECTIONS and field.default is not None or field.default is MISSING:
        return ""
    if field.default is None or field.default == "":
        return "empty"
    if field.name == "months":
        return "all"
    if isinstance(field.default, bool):
        return f"`{str(field.default).lower()}`"
    if isinstance(field.default, tuple):
        return "none"
    return f"`{field.default}`" if isinstance(field.default, str) else f"{field.default:g}"


def table(heads: list[str], rows: list[list[str]]) -> str:
    lines = [heads, ["---"] * len(heads), *([cell.replace("|", "\\|") for cell in row] for row in rows)]
    return "".join(f"| {' | '.join(line)} |\n" for line in lines)


def field_table(name: str) -> str:
    cls = getattr(p, name)
    rows = []
    for field in fields(cls):
        what = ". ".join(filter(None, about(cls, field.name)))
        if cls is p.Project and field.name not in ("country", "price_year", "price_years",
                                                   "horizon_km", "horizon_deg"):
            what = about(cls, field.name)[1]
        unit = "" if field.type is bool or field.name in ("name", "months") else unit_of(
            field.name, "currency")
        unit = {"m": "m per year"}.get(unit, unit) if field.name.endswith("per_year") else unit
        rows.append([f"`{field.name}`", what, unit, _normal(field), _allowed(cls, field)])
    return table(["Field", "What it is", "Unit", "Normal value", "Allowed"], rows)


def commands() -> dict[str, argparse.ArgumentParser]:
    parser = cli._parser()
    return next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction)).choices


def actions(parser: argparse.ArgumentParser) -> list[argparse.Action]:
    return [a for a in parser._actions if not isinstance(a, argparse._HelpAction)]


def option_table(command: str) -> str:
    rows = []
    for action in actions(commands()[command]):
        value = action.metavar or ("" if action.nargs == 0 or not action.option_strings
                                   else action.choices and "" or action.dest.upper())
        written = f"{', '.join(action.option_strings)} {value}".strip()
        what = action.help[0].upper() + action.help[1:]
        if action.choices:
            what += ". One of: " + ", ".join(f"`{choice}`" for choice in action.choices)
        rows.append([f"`{written}`", what])
    return table(["Option", "What it does"], rows)


def module_table(folder: str = "") -> str:
    rows = []
    for path in sorted((PACKAGE / folder).rglob("*.py") if folder else PACKAGE.glob("*.py")):
        name = str(path.relative_to(PACKAGE).as_posix())
        words = ast.get_docstring(ast.parse(path.read_text("utf-8")))
        first = " ".join(words.split("\n\n")[0].split()).rstrip(".")
        if name != "__init__.py":
            rows.append([f"[{name}](../../src/pvviability/{name})", first])
    return table(["Module", "What it does"], rows)


def glossary() -> str:
    terms = [key.removeprefix("term_") for key in texts("en") if key.startswith("term_")]
    return table(["Word", "Meaning"], [[f"**{text(f'term_{t}')}**", text(f"about_{t}")]
                                       for t in terms])


TABLES = {"fields": field_table, "options": option_table, "modules": module_table,
          "words": glossary}


def filled(page: str) -> str:
    """Return a page with all its tables made anew."""
    def made(found):
        kind, *arguments = found[2].split()
        return f"{found[1]}\n{TABLES[kind](*arguments)}\n{found[3]}"

    return MARKED.sub(made, page)


if __name__ == "__main__":
    for path in DOCS.rglob("*.md"):
        old = path.read_text("utf-8")
        if (new := filled(old)) != old:
            path.write_text(new, encoding="utf-8")
