"""Fills in the tables of the reference pages from the code: python docs/generate.py

A page holds its own text, and marks where a table belongs:

    <!-- table: fields Panel -->
    ...
    <!-- end -->

Everything between the marks is replaced. The tables that exist are listed in TABLES.
"""

import argparse
import ast
import calendar
import importlib
import inspect
import re
from dataclasses import MISSING, fields, is_dataclass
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


# For each group: the assumption, where its value stands, how to write it, where it comes from,
# and what it does to the result. "module:Class.field" is the normal value of a field.
ASSUMPTIONS = {
    "light": (
        ("Light that the ground reflects", "irradiance:surface_irradiance.albedo", "{:.0%}",
         "Usual for grass and streets", "Small. More on steep panels, and more with snow"),
        ("Light that a tree lets through: evergreen, with leaves, bare", "project:TREE_LIGHT",
         "{}, {} and {}%", "Judgement", "Large for a tree close to the panels"),
        ("Light left after 10 m of forest: evergreen, with leaves, bare", "project:FOREST_LIGHT",
         "{}, {} and {}%", "Chosen so that 40 m equal two crowns (D246)",
         "Large beside a forest, where the light has not been measured"),
        ("Months with leaves", "project:LEAF_MONTHS", "{0} to {5}",
         "Usual in Sweden, May to October (D21)", "Small"),
        ("Height of a forest, if it is not known", "project:Forest.height_m", "{:.0f} m",
         "Usual for a grown forest (D227)", "Large beside a forest"),
        ("Height of a building around, if it is not known", "outlines:NEIGHBOUR_M", "{:.0f} m",
         "Usual for a small house (D161)", "Large for a building to the south"),
        ("Height of the walls of your own house, if the map does not know it", "outlines:WALL_M",
         "{:.0f} m", "Usual for one floor (D161)",
         "Decides how high the panels are, and so how much shade they get"),
        ("Pitch of a new roof", "project:RoofPart.pitch_deg", "{:.0f}°", "Only a start: enter your own",
         "Medium"),
        ("Height of a level", "outlines:FLOOR_M", "{:.0f} m", "Used by OpenStreetMap (D161)", "Small"),
        ("Share of the curve of the earth that counts", "elevation:BENDING", "{:.0%}",
         "Light bends along the earth. The usual value in surveying",
         "None nearby, small for far mountains"),
        ("Land that is too close to be a hill", "elevation:CLOSEST_M", "up to {:.0f} m",
         "The heights include the house itself", "Only matters for steep land right behind the house"),
    ),
    "electricity": (
        ("Power and efficiency of a panel", "project:Panel.power_w project:Panel.efficiency_pct",
         "{:.0f} W, {:.0f}%", "A usual panel in 2026", "None for the kWh of each kWp"),
        ("Size of a panel", "project:Panel.length_m project:Panel.width_m", "{} × {} m",
         "A usual panel in 2026", "Decides how many fit on the roof"),
        ("Less power for each degree", "project:Panel.temp_coeff_pct_per_c", "{}%",
         "Usual on data sheets", "Small in Sweden, larger where it is hot"),
        ("NOCT, the warmth of a panel in the standard test", "project:Panel.noct_c", "{:.0f} °C",
         "Usual on data sheets", "Small"),
        ("Cooling by wind", "production:WIND_COOLING", "{}", "The Faiman model", "Small"),
        ("Weak light", "production:LOW_LIGHT_K1 production:LOW_LIGHT_K2", "{} and {}",
         "The values \"pvgis6\" of pvlib", "About 1%"),
        ("Loss in cables, by dirt, by snow, by mismatch",
         "project:Losses.cables_pct project:Losses.dirt_pct project:Losses.snow_pct "
         "project:Losses.mismatch_pct", "{:.0f}, {:.0f}, {:.0f} and {:.0f}%",
         "Judgement (D88 for snow)", "**Direct:** one point more is about 1% less electricity"),
        ("Efficiency of the inverter", "project:Inverter.efficiency_pct", "{:.0f}%",
         "Usual on data sheets", "Direct, in the same way"),
        ("Power of the inverter, if it is not entered", "project:PANELS_PER_INVERTER_KW",
         "1 kW for each {} kWp of panels", "Judgement", "Small. A little is lost on the best days"),
        ("Ageing in the first year, and in each later one",
         "project:Panel.first_year_loss_pct project:Panel.yearly_loss_pct", "{}% and {}%",
         "Usual in guarantees", "10.6% in year 25, and 5.8% on average over 25 years"),
        ("Free edge around the panels", "project:Surface.edge_margin_m", "{} m",
         "**A placeholder** to be checked against rules for mounting (D35)",
         "Decides how many fit on the roof"),
    ),
    "household": (
        ("No heating above", "consumption:HEATING_LIMIT_C", "{:.0f} °C",
         "The Swedish degree days (D47)", "Small"),
        ("Share of the heating for hot water", "consumption:HOT_WATER_SHARE", "{:.0%}",
         "Judgement (D47)", "Small"),
        ("Usable size and power of a battery", "project:Battery.usable_kwh project:Battery.power_kw",
         "{:.0f} kWh, {:.0f} kW", "A usual battery for a house", "Only a start: enter your own"),
        ("What a battery gives back", "project:Battery.round_trip_efficiency_pct", "{:.0f}%",
         "Usual on data sheets", "Medium for the value of a battery"),
        ("Life of a battery", "project:Battery.life_years", "{} years", "Judgement",
         "**Large** for the value of a battery"),
        ("Charge that a battery keeps in reserve", "project:Battery.min_charge_pct", "{:.0f}%",
         "The usable size is already without a reserve", "Small"),
        ("Wear of a battery in a year, and in a full cycle",
         "project:Battery.yearly_fade_pct project:Battery.fade_per_cycle_pct", "{}% and {}%",
         "Usual figures, to be checked against data sheets (D61)", "Small"),
    ),
    "money": (
        ("Fee of the supplier", "project:Tariff.supplier_fee_per_kwh", "{} kr/kWh",
         "**A placeholder** (D60)", "Medium. It is on the bill"),
        ("Fee of the grid", "project:Tariff.grid_fee_per_kwh", "{} kr/kWh",
         "Ellevio, price list of June 2026 (D60)", "Medium. It is on the bill"),
        ("Interest for comparing", "project:Finance.discount_rate_pct", "{:.0f}%",
         "Chosen by the owner, with inflation (D37)", "**Large**"),
        ("Growth of the price of bought electricity", "project:Finance.purchase_growth_pct",
         "{:.0f}% a year", "Judgement: as fast as other prices (D37)", "**The largest of all**"),
        ("Growth of the price of sold power", "project:Finance.export_growth_pct", "{:.0f}% a year",
         "Judgement",
         "**Large** if most of the power is sold"),
        ("What the buyer pays above the spot price", "project:Tariff.export_extra_per_kwh",
         "{:.0f} kr/kWh", "Only you know it", "Small"),
        ("Growth of costs", "project:Finance.cost_growth_pct", "{:.0f}% a year",
         "The aim for inflation (D37)", "Small"),
        ("Years that count", "project:Finance.years", "{}", "The usual guarantee for power",
         "Large"),
        ("Maintenance", "project:Finance.maintenance_pct", "{:.0f}% of the price a year", "Judgement",
         "Medium"),
        ("Costs outside the quote, extra costs each year, and taking it down",
         "project:Finance.other_costs project:Finance.yearly_costs project:Finance.removal_cost",
         "{:.0f}, {:.0f} and {:.0f} kr", "Only you know them", "**Large** if the roof must be repaired"),
        ("New inverter", "project:Finance.inverter_replacement_year project:INVERTER_COST_PER_KW",
         "after {} years, {:,} kr for each kW", "**A placeholder** on the careful side (D62)",
         "Medium"),
        ("Loan, if there is one", "project:Finance.loan_rate_pct project:Finance.loan_years",
         "{:.0f}% for {} years", "Only a start: enter your own", "Small"),
        ("People who use the tax deduction", "project:Finance.deduction_persons", "{}",
         "The careful choice", "Only above 50,000 kr"),
    ),
    "uncertainty": (
        ("Range of the price of the installation", "project:Uncertainty.cost_pct", "±{:.0f}%",
         "Judgement (D36)", "Moves the verdict towards the middle, or away from it"),
        ("Range of the electricity use", "project:Uncertainty.consumption_pct", "±{:.0f}%",
         "Judgement (D36)", "The same"),
        ("Range of the production", "project:Uncertainty.production_pct", "±{:.0f}%",
         "Judgement (D36)", "The same"),
        ("Range of the growth of prices", "project:Uncertainty.price_growth_points",
         "±{:.0f} percentage points", "Judgement (D36)", "**The largest of the four**"),
        ("Number of futures", "project:Uncertainty.outcomes", "{:,}",
         "Enough for the share to be right within about 3 percentage points", "None"),
        ("Limits of the verdict", "verdict:WORTH_IT_SHARE verdict:MARGINAL_SHARE", "{:.0%} and {:.0%}",
         "Chosen by the owner", "Decides the word, not the numbers"),
    ),
}


def value_at(place: str):
    """Return a value in the code, from a place such as "project:Panel.noct_c"."""
    module, _, name = place.partition(":")
    owner, _, field = name.partition(".")
    found = getattr(importlib.import_module(f"pvviability.{module}"), owner)
    if not field:
        return found
    if is_dataclass(found):
        return next(f.default for f in fields(found) if f.name == field)
    return inspect.signature(found).parameters[field].default


def assumption_table(group: str) -> str:
    rows = []
    for words, places, form, origin, effect in ASSUMPTIONS[group]:
        values = [value_at(place) for place in places.split()]
        if len(values) == 1 and isinstance(values[0], (tuple, range)):
            values = [calendar.month_name[n] for n in values[0]] if isinstance(
                values[0], range) else values[0]
        code = ", ".join(f"`{place.partition(':')[2]}`" for place in places.split())
        module = places.partition(":")[0]
        rows.append([words, form.format(*values), origin, effect,
                     f"{code} in [{module}.py](../../src/pvviability/{module}.py)"])
    return table(["Assumption", "Value", "Where it comes from", "How much it matters", "In the code"],
                 rows)


# From the bottom to the top. A part only uses the parts below it, and its own.
PARTS = (
    ("Basis", "the project, the texts, files on disk, time and places",
     ("project", "words", "storage", "library", "rules", "tables", "localtime", "geo", "jobs", "spread")),
    ("Data from outside", "weather, terrain, prices and addresses, each kept on disk",
     ("weather", "open_meteo", "elevation", "prices", "places")),
    ("House and site", "where everything is, and how much sun reaches it",
     ("layout", "house", "standing", "outlines", "irradiance", "shading", "scene")),
    ("Electricity", "what the panels produce, what the household uses, and the battery",
     ("production", "consumption", "balance")),
    ("Value", "what the electricity is worth, the money over the years, and the verdict",
     ("matching", "value", "economics", "verdict")),
    ("All together", "the whole calculation, in one function", ("analysis",)),
    ("Output", "numbers, words, plots and the report",
     ("conclusion", "figures", "charts", "scene_figure", "inputs", "report", "suggest")),
    ("Use", "the command and the interface", ("cli", "app")),
)


def part_table() -> str:
    def link(module):
        path = f"{module}/" if (PACKAGE / module).is_dir() else f"{module}.py"
        return f"[{path}](../../src/pvviability/{path})"

    return table(["Part", "What it holds", "Files"],
                 [[f"**{name}**", what, ", ".join(link(m) for m in modules)]
                  for name, what, modules in reversed(PARTS)])


TABLES = {"assumptions": assumption_table, "fields": field_table, "options": option_table,
          "modules": module_table, "parts": part_table, "words": glossary}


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
