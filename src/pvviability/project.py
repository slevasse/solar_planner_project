"""Project data: site, equipment, household, prices and finance, stored as one JSON file.

Azimuth is clockwise from north: 90 is east, 180 is south, 270 is west.
Positions are in metres from an origin that the user chooses: x east, y north, z up.
Amounts are in the currency of the project. Prices that a household pays include VAT.
"""

import datetime as dt
import json
import math
import re
from dataclasses import MISSING, asdict, dataclass, field, fields, replace
from pathlib import Path

from .words import Message

# house: follows from the house parts. converted: the user's own, from a file with an older meaning
SOURCES = ("user", "default", "data service", "house", "converted")
PRICE_SOURCES = ("elprisetjustnu", "entsoe", "file", "bill")
LEAF_MONTHS = range(5, 11)  # May to October


class ProjectError(ValueError):
    """A project that cannot be used. The message names the field at fault."""


@dataclass(frozen=True)
class Location:
    """The site origin, in degrees. All distances are measured from here."""

    latitude: float
    longitude: float


@dataclass(frozen=True)
class Surface:
    """One roof or ground surface. Set exactly one of panel_count and kwp.

    x_m, y_m and z_m give the middle of the lowest edge of the panel field. Without
    row_spacing_m, all rows lie on one plane. With it, every row is free-standing, and it is
    the horizontal distance from the front of one row to the front of the next.
    """

    name: str
    tilt_deg: float
    azimuth_deg: float
    panel_count: int | None = None
    kwp: float | None = None
    x_m: float = 0.0
    y_m: float = 0.0
    z_m: float = 0.0
    rows: int = 1
    landscape: bool = False
    gap_m: float = 0.02
    row_spacing_m: float | None = None
    # Size of the roof itself: across, and up the slope (or along the ground for
    # free-standing rows). Both are needed to check that the panels fit.
    roof_width_m: float | None = None
    roof_length_m: float | None = None
    edge_margin_m: float = 0.3
    # A surface on a face of a house part gets its pitch, direction, place and roof size from
    # there. across_m counts from the middle of the face to the middle of the panel field, and
    # up_m from the lowest edge of the face. None: the margin, or centred on a flat roof.
    part: str | None = None
    face: str | None = None
    across_m: float = 0.0
    up_m: float | None = None


ROOFS = ("flat", "single", "gable", "hip")


@dataclass(frozen=True)
class RoofPart:
    """A part of the house with one roof. x_m and y_m are its centre.

    The ridge runs along the length, and rotation_deg is the compass direction of the length.
    A single slope falls to the right of that direction.
    """

    name: str
    x_m: float
    y_m: float
    length_m: float
    width_m: float
    wall_height_m: float  # up to the lowest edge of the roof
    roof: str = "gable"
    pitch_deg: float = 27.0
    rotation_deg: float = 0.0
    z_m: float = 0.0


# Obstacles stand on height z_m, with their centre (or outline origin) at x_m and y_m.
# transparency_pct is one number, or twelve for January to December.


@dataclass(frozen=True)
class Building:
    """A box. rotation_deg is the compass direction of its length, clockwise from north."""

    name: str
    x_m: float
    y_m: float
    length_m: float
    width_m: float
    height_m: float
    z_m: float = 0.0
    rotation_deg: float = 0.0
    transparency_pct: float | tuple[float, ...] = 0.0


@dataclass(frozen=True)
class Tree:
    """A trunk with a rounded crown. height_m is the total height."""

    name: str
    x_m: float
    y_m: float
    height_m: float
    crown_diameter_m: float
    trunk_height_m: float
    trunk_diameter_m: float = 0.3
    z_m: float = 0.0
    evergreen: bool = False
    transparency_pct: float | tuple[float, ...] | None = None  # None: depends on the leaves
    growth_m_per_year: float = 0.0  # in height. The crown grows in proportion


@dataclass(frozen=True)
class Shape:
    """An upright shape of any outline. outline holds its corners (x, y) seen from above."""

    name: str
    outline: tuple[tuple[float, float], ...]
    height_m: float
    x_m: float = 0.0
    y_m: float = 0.0
    z_m: float = 0.0
    rotation_deg: float = 0.0
    transparency_pct: float | tuple[float, ...] = 0.0


@dataclass(frozen=True)
class Forest:
    """Many trees as one object. Its top follows the ground, height_m above it.

    outline holds the corners (x, y) seen from above, and holes those of the clearings, all from
    the point x_m and y_m.
    """

    name: str
    outline: tuple[tuple[float, float], ...]
    height_m: float = 20.0
    holes: tuple[tuple[tuple[float, float], ...], ...] = ()
    x_m: float = 0.0
    y_m: float = 0.0
    evergreen: bool = False
    # How much of the light is left after 10 m of forest. None: depends on the leaves.
    light_after_10m_pct: float | tuple[float, ...] | None = None


# Light let through in per cent: evergreen, with leaves, and without. By a crown, and by 10 m of
# forest. After 40 m, a forest lets through as much as two crowns in a row.
TREE_LIGHT, FOREST_LIGHT = (10, 20, 60), (32, 45, 78)
OLD_FOREST_M = 40  # files from before give the light through a forest as after this distance

_KW_PER_A = math.sqrt(3) * 0.4  # three phases, 400 V

Obstacle = Building | Tree | Shape | Forest
_KINDS = {"building": Building, "tree": Tree, "shape": Shape, "forest": Forest}


@dataclass(frozen=True)
class Panel:
    """The data sheet of one panel."""

    power_w: float = 440.0
    length_m: float = 1.76
    width_m: float = 1.13
    efficiency_pct: float = 22.0
    temp_coeff_pct_per_c: float = -0.30
    noct_c: float = 45.0
    first_year_loss_pct: float = 1.0
    yearly_loss_pct: float = 0.4


@dataclass(frozen=True)
class Inverter:
    """What turns direct current into alternating current."""

    ac_rating_kw: float | None = None  # None means total kWp / 1.2
    efficiency_pct: float = 97.0
    per_panel: bool = False  # optimisers or microinverters, so shaded panels work alone


@dataclass(frozen=True)
class Losses:
    """What cables, dirt, snow and unequal panels take away, in percent."""

    cables_pct: float = 2.0
    dirt_pct: float = 2.0
    snow_pct: float | tuple[float, ...] = 2.0  # one number, or twelve for January to December
    mismatch_pct: float = 2.0

    @property
    def monthly_pct(self) -> tuple[float, ...]:
        """Return the sum of the losses in each month."""
        snow = self.snow_pct if isinstance(self.snow_pct, tuple) else (self.snow_pct,) * 12
        return tuple(self.cables_pct + self.dirt_pct + self.mismatch_pct + s for s in snow)


@dataclass(frozen=True)
class MeterData:
    """Measured electricity use. kwh holds one value per step, without gaps."""

    start_utc: str  # ISO date-time at the start of the first step
    step_minutes: int
    kwh: tuple[float, ...]


@dataclass(frozen=True)
class Household:
    """Electricity use today, and loads that will be added. Give yearly_kwh or meter."""

    yearly_kwh: float | None = None
    heating_kwh: float = 0.0  # the part of yearly_kwh that goes to electric heating
    meter: MeterData | None = None
    ev_kwh: float = 0.0  # added: charging an electric car
    ev_start_hour: int = 22  # local time
    ev_power_kw: float = 11.0
    heat_pump_kwh: float = 0.0  # added: a future heat pump
    main_fuse_a: float | None = None  # three phases, 400 V


@dataclass(frozen=True)
class Battery:
    """A battery in the house."""

    usable_kwh: float = 10.0
    power_kw: float = 5.0
    round_trip_efficiency_pct: float = 90.0
    min_charge_pct: float = 0.0  # share of usable_kwh that is kept in reserve
    life_years: int = 15
    yearly_fade_pct: float = 1.0
    fade_per_cycle_pct: float = 0.004
    strategy: str = "solar"  # or "prices": also charge from the grid when power is cheap


@dataclass(frozen=True)
class PeakFee:
    """A monthly fee on the highest hourly use, as the average of the highest days."""

    price_per_kw: float  # per month, including VAT
    peaks: int = 3
    months: tuple[int, ...] = tuple(range(1, 13))
    first_hour: int = 0  # local time, counted from the start of this hour
    last_hour: int = 24  # up to the start of this hour
    weekdays_only: bool = False


STRATEGIES = ("solar", "prices")
CONTRACTS = ("fixed", "monthly", "hourly", "unknown")


@dataclass(frozen=True)
class Tariff:
    """Electricity contract and grid fees. Amounts per kWh include VAT, except where noted."""

    contract: str = "unknown"  # "unknown" is treated as monthly
    energy_price_per_kwh: float | None = None  # from the supplier's bill, with supplier_fee
    supplier_fee_per_kwh: float = 0.08
    grid_fee_per_kwh: float = 0.26  # Ellevio, price list of June 2026
    energy_tax_per_kwh: float | None = None  # without VAT. None: from the country's rules
    vat_pct: float | None = None  # None: from the country's rules
    reduced_energy_tax: bool = False  # northern municipalities in Sweden
    zone: str | None = None  # price zone, such as "SE3"
    export_extra_per_kwh: float = 0.0  # paid on top of the spot price. Negative for a fee
    export_limit_kw: float | None = None
    stop_export_at_negative_price: bool = False
    peak_fees: tuple[PeakFee, ...] = ()


@dataclass(frozen=True)
class Finance:
    """Costs and settings. Costs include VAT, and rates include inflation."""

    installed_cost: float  # without the battery
    battery_cost: float = 0.0
    other_costs: float = 0.0  # outside the quote, such as roof repairs. No deduction
    subsidy: float | None = None  # None: from the country's rules
    deduction_persons: int = 1  # people in the household who can use the tax deduction
    years: int = 25
    discount_rate_pct: float = 4.0
    purchase_growth_pct: float = 2.0
    export_growth_pct: float = 0.0
    cost_growth_pct: float = 2.0  # maintenance and replacements
    maintenance_pct: float = 1.0  # of the installed cost, battery included, per year
    yearly_costs: float = 0.0  # such as a higher insurance premium
    inverter_replacement_year: int = 15
    inverter_replacement_cost: float | None = None  # None: 2,000 per kW
    battery_replacement_cost: float | None = None  # None: the same as battery_cost
    removal_cost: float = 0.0  # at the end, in today's money
    loan_amount: float = 0.0
    loan_rate_pct: float = 5.0
    loan_years: int = 10
    currency: str = "SEK"
    start_date: str = "2027-01-01"  # decides which rules apply


INVERTER_COST_PER_KW = 2000
PANELS_PER_INVERTER_KW = 1.2  # kWp of panels for each kW, when the inverter is not known


@dataclass(frozen=True)
class Uncertainty:
    """Half-widths of the ranges for the low and high cases and the simulated outcomes."""

    cost_pct: float = 10.0
    consumption_pct: float = 15.0
    production_pct: float = 5.0
    price_growth_points: float = 2.0  # percentage points per year
    weather_years: bool = True
    outcomes: int = 1000
    seed: int = 1


COUNTRIES = ("SE", "other")


@dataclass(frozen=True)
class Project:
    """Everything about one installation. It cannot be changed. with_value() gives a new one."""

    name: str
    location: Location
    surfaces: tuple[Surface, ...]
    panel: Panel = Panel()
    inverter: Inverter = Inverter()
    losses: Losses = Losses()
    obstacles: tuple[Obstacle, ...] = ()
    house: tuple[RoofPart, ...] = ()
    # Height of the terrain in degrees, at equal steps clockwise from north.
    horizon_deg: tuple[float, ...] | None = None
    horizon_km: float = 60.0  # how far from the site the terrain counts, when it is calculated
    goal: str = "verdict"  # or "energy": only sunlight and electricity, and nothing about money
    country: str = "SE"  # whose tax rules apply. "other" means the user enters them
    price_year: int = 2025  # the last year whose sun, use and prices are compared hour by hour
    price_years: int = 3    # how many years that is, up to and including price_year
    price_source: str = ""  # one of PRICE_SOURCES, or empty when nothing was chosen
    household: Household | None = None
    battery: Battery | None = None
    tariff: Tariff = Tariff()
    finance: Finance | None = None
    uncertainty: Uncertainty = Uncertainty()
    # Where values came from, such as {"panel.power_w": "default"}.
    # Code that changes a value must update its entry here.
    sources: dict[str, str] = field(default_factory=dict, compare=False)

    def surface_kwp(self, s: Surface) -> float:
        """Return the power of the panels on a surface, entered or counted."""
        if s.kwp is not None:
            return s.kwp
        return s.panel_count * self.panel.power_w / 1000

    def surface_area_m2(self, s: Surface) -> float:
        """Return the area of the panels themselves, without gaps."""
        return (self.surface_kwp(s) * 1000 / self.panel.power_w
                * self.panel.length_m * self.panel.width_m)

    @property
    def total_kwp(self) -> float:
        return sum(self.surface_kwp(s) for s in self.surfaces)

    @property
    def ac_rating_kw(self) -> float:
        """Return the power of the inverter: as entered, or else a usual one for the panels."""
        if self.inverter.ac_rating_kw is not None:
            return self.inverter.ac_rating_kw
        return self.total_kwp / PANELS_PER_INVERTER_KW

    @property
    def main_fuse_kw(self) -> float | None:
        """Return the power that the main fuse allows on three phases."""
        if self.household is None or self.household.main_fuse_a is None:
            return None
        return self.household.main_fuse_a * _KW_PER_A

    def source_of(self, field: str) -> str:
        """Return "user", "default" or "data service" for a field such as "panel.power_w"."""
        if field in self.sources:
            return self.sources[field]
        *path, name = _split(field)
        owner = _follow(self, path)
        default = next(f.default for f in fields(owner) if f.name == name)
        return "default" if default is not MISSING and getattr(owner, name) == default else "user"


GOALS = ("verdict", "energy")

# The parts of a project file that are one group of values.
_SECTIONS = {
    "panel": Panel, "inverter": Inverter, "losses": Losses, "household": Household,
    "battery": Battery, "tariff": Tariff, "finance": Finance, "uncertainty": Uncertainty}


def _follow(owner, path: list[str | int]):
    for step in path:
        owner = owner[step] if isinstance(step, int) else getattr(owner, step)
    return owner


def value_of(project: Project, key: str):
    """Return one value, for a key such as "surfaces[0].gap_m"."""
    return _follow(project, _split(key))


def with_value(project: Project, key: str, value, source: str = "user") -> Project:
    """Return the project with one value changed, for a key such as "surfaces[0].gap_m"."""
    def change(owner, path):
        if not path:
            return value
        step, rest = path[0], path[1:]
        if isinstance(step, int):
            return (*owner[:step], change(owner[step], rest), *owner[step + 1:])
        return replace(owner, **{step: change(getattr(owner, step), rest)})

    changed = change(project, _split(key))
    return replace(changed, sources=project.sources | {key: source})


def without(project: Project, group: str, *numbers: int) -> Project:
    """Return the project without some surfaces, obstacles or house parts.

    The sources are stored by number, so those of later ones move down.
    """
    new, kept = {}, []
    for i, item in enumerate(getattr(project, group)):
        if i not in numbers:
            new[i] = len(kept)
            kept.append(item)
    sources = {}
    for key, source in project.sources.items():
        if key.startswith(f"{group}["):
            i, _, rest = key[len(group) + 1:].partition("]")
            if int(i) not in new:
                continue
            key = f"{group}[{new[int(i)]}]{rest}"
        sources[key] = source
    return replace(project, sources=sources, **{group: tuple(kept)})


def free_name(names: list[str], name: str) -> str:
    """Return the name, with a number after it if it is taken."""
    first, _, last = name.rpartition(" ")
    first, number = first if first and last.isdigit() else name, 2
    while name in names:
        name = f"{first} {number}"
        number += 1
    return name


def light_field(obstacle: Obstacle) -> str:
    """Return the name of the field that says how much light an obstacle lets through."""
    return "light_after_10m_pct" if isinstance(obstacle, Forest) else "transparency_pct"


def monthly_transparency(obstacle: Obstacle) -> tuple[float, ...]:
    """Return the share of light let through in each month, from 0 to 1. For a forest, by 10 m."""
    pct = getattr(obstacle, light_field(obstacle))
    if pct is None:
        evergreen, leaves, bare = FOREST_LIGHT if isinstance(obstacle, Forest) else TREE_LIGHT
        pct = evergreen if obstacle.evergreen else tuple(
            leaves if month in LEAF_MONTHS else bare for month in range(1, 13))
    if not isinstance(pct, tuple):
        pct = (pct,) * 12
    return tuple(p / 100 for p in pct)


def load_project(path: Path) -> Project:
    """Read a project file, also one from an older version.

    A field that is unknown or missing raises ProjectError, which names it. Use check_project to
    check that the values make sense.
    """
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        raise ProjectError(f"Could not read {path}: {e.strerror}.") from e
    except ValueError as e:
        raise ProjectError(f"{path} is not a valid project file: {e}") from e

    _renew_forests(raw)
    _check_keys(Project, raw, "project")
    for name in ("surfaces", "obstacles", "house"):
        if not isinstance(raw.get(name, []), list):
            raise ProjectError(f"{name} must be a list.")
    sections = {name: _build(cls, raw[name], name) for name, cls in _SECTIONS.items()
                if raw.get(name) is not None}
    project = Project(
        name=raw["name"],
        location=_build(Location, raw["location"], "location"),
        surfaces=tuple(_build(Surface, s, f"surfaces[{i}]")
                       for i, s in enumerate(raw["surfaces"])),
        obstacles=tuple(_build_obstacle(o, f"obstacles[{i}]")
                        for i, o in enumerate(raw.get("obstacles", []))),
        house=tuple(_build(RoofPart, part, f"house[{i}]")
                    for i, part in enumerate(raw.get("house", []))),
        horizon_deg=_tuples(raw.get("horizon_deg")),
        **{name: raw[name] for name in ("goal", "country", "price_year", "price_years",
                                        "price_source", "horizon_km") if name in raw},
        **sections)
    project.sources.update(_read_sources(raw, _source_fields(project)))
    return project


def _renew_forests(raw) -> None:
    """Read the light through a forest from a file of before, which gave one share for any way."""
    found = raw.get("obstacles") if isinstance(raw, dict) else None
    sources = raw.get("sources") if found else None
    for i, forest in enumerate(found if isinstance(found, list) else ()):
        if not isinstance(forest, dict) or forest.get("kind") != "forest":
            continue
        if "transparency_pct" in forest:
            old = forest.pop("transparency_pct")
            forest.setdefault("light_after_10m_pct", _by_10_m(old))
            key = f"obstacles[{i}]."
            if old is not None and not (isinstance(sources, dict)
                                        and key + "transparency_pct" in sources):
                sources = raw.setdefault("sources", {})
                if isinstance(sources, dict):
                    sources[key + "light_after_10m_pct"] = "converted"
        if isinstance(sources, dict) and (
                source := sources.pop(f"obstacles[{i}].transparency_pct", None)):
            sources.setdefault(f"obstacles[{i}].light_after_10m_pct", source)


def _span_of(values: list[int]) -> str:
    """Write one value, or the lowest and the highest."""
    low, high = min(values), max(values)
    return f"{low}%" if low == high else f"{low}–{high}%"


def _by_10_m(pct):
    if isinstance(pct, list):
        return [_by_10_m(p) for p in pct]
    if isinstance(pct, (int, float)) and 0 <= pct <= 100:
        return round(100 * (pct / 100) ** (10 / OLD_FOREST_M), 1)
    return pct  # nothing, or wrong, which the checks say


def save_project(project: Project, path: Path) -> None:
    """Write a project as a file that load_project can read.

    It holds every value, and lists the ones that the user did not enter under "sources". An
    existing file is replaced.
    """
    raw = asdict(project)
    kinds = {cls: kind for kind, cls in _KINDS.items()}
    raw["obstacles"] = [{"kind": kinds[type(o)]} | values
                        for o, values in zip(project.obstacles, raw["obstacles"])]
    raw["sources"] = {key: source for key in _source_fields(project)
                      if (source := project.source_of(key)) != "user"}
    text = json.dumps(raw, indent=2, ensure_ascii=False)
    Path(path).write_text(text + "\n", encoding="utf-8")


def check_project(project: Project) -> list[str]:
    """Raise ProjectError for impossible values, and return warnings for unusual ones.

    The calculations call this themselves. For a project with the goal "energy", nothing about
    money is checked.
    """
    from .house import panels_inside, with_house  # these need the classes above
    from .layout import check_fit
    from .shading import panels_in_obstacles

    _check_number("latitude", project.location.latitude, -90, 90)
    _check_number("longitude", project.location.longitude, -180, 180)

    p = project.panel
    _check_number("power_w", p.power_w, above=0)
    _check_number("panel.length_m", p.length_m, above=0)
    _check_number("panel.width_m", p.width_m, above=0)
    _check_number("panel.efficiency_pct", p.efficiency_pct, high=100, above=0)
    _check_number("temp_coeff_pct_per_c", p.temp_coeff_pct_per_c, -2, 0)
    _check_number("noct_c", p.noct_c, high=100, above=20)  # measured in air at 20 C
    _check_number("first_year_loss_pct", p.first_year_loss_pct, 0, 100)
    _check_number("yearly_loss_pct", p.yearly_loss_pct, 0, 100)

    if project.inverter.ac_rating_kw is not None:
        _check_number("ac_rating_kw", project.inverter.ac_rating_kw, above=0)
    _check_number("inverter.efficiency_pct", project.inverter.efficiency_pct, high=100, above=0)
    if not isinstance(project.inverter.per_panel, bool):
        raise ProjectError("per_panel must be true or false.")

    for f in fields(Losses):
        value = getattr(project.losses, f.name)
        monthly = f.name == "snow_pct" and isinstance(value, tuple) and len(value) == 12
        for number in value if monthly else (value,):
            _check_number(f.name, number, 0, 100)
    if (most := max(project.losses.monthly_pct)) > 100:
        raise ProjectError(Message("error_losses", total=float(most)))

    if not project.surfaces:
        raise ProjectError(Message("error_no_surface"))
    project = with_house(project)
    warnings = []
    for s in project.surfaces:
        warnings += _check_surface(s, p)
        if s.part is None and (count := panels_inside(project, s)):
            warnings.append(Message("warn_in_house", count=count, name=s.name))
        fit = check_fit(project, s)
        if fit.fits is False and s.part is not None:
            warnings.append(Message("warn_fit_face", count=fit.panels, name=s.name,
                                    outside=fit.outside, most=fit.most_panels))
        elif fit.fits is False:
            warnings.append(Message(
                "warn_fit", count=fit.panels, name=s.name,
                needed_width=round(fit.needed_width_m, 1),
                needed_length=round(fit.needed_length_m, 1), width=float(s.roof_width_m),
                length=float(s.roof_length_m), most=fit.most_panels))
    for i, obstacle in enumerate(project.obstacles):
        _check_obstacle(obstacle)
        key = f"obstacles[{i}].light_after_10m_pct"
        if isinstance(obstacle, Forest) and project.source_of(key) == "converted":
            now = obstacle.light_after_10m_pct
            now = now if isinstance(now, tuple) else (now,)
            old = [round(100 * (p / 100) ** (OLD_FOREST_M / 10)) for p in now]
            warnings.append(Message(
                "warn_forest_light", name=obstacle.name, old=_span_of(old),
                new=_span_of([round(p) for p in now])))
    warnings += panels_in_obstacles(project)
    if project.horizon_deg is not None:
        if not isinstance(project.horizon_deg, tuple) or not project.horizon_deg:
            raise ProjectError("horizon_deg must be a list of heights in degrees.")
        for height in project.horizon_deg:
            _check_number("horizon_deg", height, 0, below=90)
    _check_number("horizon_km", project.horizon_km, 1, 100)
    if project.goal not in GOALS:
        raise ProjectError(f"goal must be one of: {', '.join(GOALS)}.")
    return warnings if project.goal == "energy" else warnings + _check_money(project)


def _check_money(project: Project) -> list[str]:
    if project.country not in COUNTRIES:
        raise ProjectError(f"country must be one of: {', '.join(COUNTRIES)}.")
    _check_whole("price_year", project.price_year, 1983, 2100)
    _check_whole("price_years", project.price_years, 1, 10)
    if project.price_source not in ("", *PRICE_SOURCES):
        raise ProjectError(f"price_source must be one of: {', '.join(PRICE_SOURCES)}.")
    warnings = []
    if project.household is not None:
        warnings += _check_household(project)
    b = project.battery
    if b is not None:
        for name in ("usable_kwh", "power_kw"):
            _check_number(name, getattr(b, name), above=0)
        _check_number("round_trip_efficiency_pct", b.round_trip_efficiency_pct, high=100, above=0)
        _check_number("min_charge_pct", b.min_charge_pct, 0, below=100)
        _check_whole("life_years", b.life_years, 1)
        _check_number("yearly_fade_pct", b.yearly_fade_pct, 0, 100)
        _check_number("fade_per_cycle_pct", b.fade_per_cycle_pct, 0, 100)
        if b.strategy not in STRATEGIES:
            raise ProjectError(f"strategy must be one of: {', '.join(STRATEGIES)}.")
    _check_tariff(project.tariff)
    if project.finance is not None:
        _check_finance(project.finance)
        if project.country == "SE":
            from .localtime import timezone_of

            if timezone_of(project.location) != "Europe/Stockholm":
                warnings.append(Message("warn_sweden"))
    u = project.uncertainty
    for name in ("cost_pct", "consumption_pct", "production_pct"):
        _check_number(name, getattr(u, name), 0, below=100)
    _check_number("price_growth_points", u.price_growth_points, 0, 50)
    _check_flag("weather_years", u.weather_years)
    _check_whole("outcomes", u.outcomes, 1000, 100_000)
    _check_whole("seed", u.seed, 0)
    return warnings


def _check_household(project: Project) -> list[str]:
    h = project.household
    if (h.yearly_kwh is None) == (h.meter is None):
        raise ProjectError(Message("error_use"))
    for name in ("heating_kwh", "ev_kwh", "heat_pump_kwh"):
        _check_number(name, getattr(h, name), 0)
    _check_whole("ev_start_hour", h.ev_start_hour, 0, 23)
    _check_number("ev_power_kw", h.ev_power_kw, above=0)
    warnings = []
    if h.meter is None:
        _check_number("yearly_kwh", h.yearly_kwh, above=0)
        _check_number("heating_kwh", h.heating_kwh, 0, h.yearly_kwh)
        if h.yearly_kwh > 10_000 and h.heating_kwh == 0:
            warnings.append(Message("warn_heating", use=float(round(h.yearly_kwh))))
    if h.main_fuse_a is not None:
        _check_number("main_fuse_a", h.main_fuse_a, above=0)
        if project.ac_rating_kw > project.main_fuse_kw:
            warnings.append(Message(
                "warn_fuse", power=round(project.ac_rating_kw, 1),
                current=round(project.ac_rating_kw / _KW_PER_A, 1), fuse=float(h.main_fuse_a)))
    return warnings


def _check_tariff(t: Tariff) -> None:
    if t.contract not in CONTRACTS:
        raise ProjectError(f"contract must be one of: {', '.join(CONTRACTS)}.")
    for name in ("supplier_fee_per_kwh", "grid_fee_per_kwh"):
        _check_number(name, getattr(t, name), 0)
    for name in ("energy_price_per_kwh", "energy_tax_per_kwh", "vat_pct", "export_limit_kw"):
        if getattr(t, name) is not None:
            _check_number(name, getattr(t, name), 0)
    _check_number("export_extra_per_kwh", t.export_extra_per_kwh)
    _check_flag("reduced_energy_tax", t.reduced_energy_tax)
    _check_flag("stop_export_at_negative_price", t.stop_export_at_negative_price)
    for fee in t.peak_fees:
        _check_number("price_per_kw", fee.price_per_kw, 0)
        _check_whole("peaks", fee.peaks, 1, 28)
        if not isinstance(fee.months, tuple) or not fee.months:
            raise ProjectError("months must be a list of month numbers.")
        for month in fee.months:
            _check_whole("months", month, 1, 12)
        _check_whole("first_hour", fee.first_hour, 0, 23)
        _check_whole("last_hour", fee.last_hour, fee.first_hour + 1, 24)
        _check_flag("weekdays_only", fee.weekdays_only)


def _check_finance(f: Finance) -> None:
    _check_number("installed_cost", f.installed_cost, above=0)
    for name in ("battery_cost", "other_costs", "maintenance_pct", "yearly_costs", "removal_cost"):
        _check_number(name, getattr(f, name), 0)
    for name in ("subsidy", "inverter_replacement_cost", "battery_replacement_cost"):
        if getattr(f, name) is not None:
            _check_number(name, getattr(f, name), 0)
    for name in ("discount_rate_pct", "purchase_growth_pct", "export_growth_pct",
                 "cost_growth_pct"):
        _check_number(name, getattr(f, name), -50, 50)
    _check_whole("deduction_persons", f.deduction_persons, 0, 10)
    _check_whole("years", f.years, 1, 60)
    _check_whole("inverter_replacement_year", f.inverter_replacement_year, 1)
    _check_number("loan_amount", f.loan_amount, 0)
    _check_number("loan_rate_pct", f.loan_rate_pct, 0, 50)
    if f.loan_amount:
        _check_whole("loan_years", f.loan_years, 1, f.years)
    try:
        dt.date.fromisoformat(f.start_date)
    except (TypeError, ValueError) as e:
        raise ProjectError(Message("error_date", value=repr(f.start_date))) from e


def _check_surface(s: Surface, panel: Panel) -> list[str]:
    where = Message("for_surface", name=s.name)
    _check_number("tilt_deg", s.tilt_deg, 0, 90, where=where)
    _check_number("azimuth_deg", s.azimuth_deg, 0, below=360, where=where)
    if (s.panel_count is None) == (s.kwp is None):
        raise ProjectError(Message("error_panel_count", where=where))
    if s.kwp is not None:
        _check_number("kwp", s.kwp, above=0, where=where)
    else:
        _check_number("panel_count", s.panel_count, 1, where=where)
        if s.panel_count != int(s.panel_count):
            raise ProjectError(Message("error_whole", name="panel_count", where=where))

    for name in ("x_m", "y_m", "z_m"):
        _check_number(name, getattr(s, name), where=where)
    _check_number("gap_m", s.gap_m, 0, where=where)
    _check_number("edge_margin_m", s.edge_margin_m, 0, where=where)
    for name in ("roof_width_m", "roof_length_m"):
        if getattr(s, name) is not None:
            _check_number(name, getattr(s, name), above=0, where=where)
    _check_number("rows", s.rows, 1, s.panel_count, where=where)
    if s.rows != int(s.rows):
        raise ProjectError(Message("error_whole", name="rows", where=where))
    if not isinstance(s.landscape, bool):
        raise ProjectError(f"landscape{where} must be true or false.")
    if s.row_spacing_m is not None:
        depth = panel.width_m if s.landscape else panel.length_m
        # Closer than this, one row would stand on top of the next.
        _check_number("row_spacing_m", s.row_spacing_m,
                      round(depth * math.cos(math.radians(s.tilt_deg)), 2), above=0, where=where)

    if s.tilt_deg >= 10 and (s.azimuth_deg < 45 or s.azimuth_deg > 315):
        return [Message("warn_north", name=s.name, azimuth=float(s.azimuth_deg))]
    return []


def _check_obstacle(o: Obstacle) -> None:
    where = Message("for_obstacle", name=o.name)
    for f in fields(o):
        value = getattr(o, f.name)
        if f.name in ("x_m", "y_m", "z_m", "rotation_deg"):
            _check_number(f.name, value, where=where)
        elif f.name in ("length_m", "width_m", "height_m", "crown_diameter_m",
                        "trunk_diameter_m"):
            _check_number(f.name, value, above=0, where=where)
    if isinstance(o, Tree):
        _check_number("trunk_height_m", o.trunk_height_m, 0, below=o.height_m, where=where)
        _check_number("growth_m_per_year", o.growth_m_per_year, 0, 5, where=where)
    if isinstance(o, (Tree, Forest)) and not isinstance(o.evergreen, bool):
        raise ProjectError(f"evergreen{where} must be true or false.")
    if isinstance(o, (Shape, Forest)):
        _check_outline(o.outline, where)
    if isinstance(o, Forest):
        if not isinstance(o.holes, tuple):
            raise ProjectError(f"holes{where} must be a list of outlines.")
        for hole in o.holes:
            _check_outline(hole, where)
        from .shading import forest_area  # it needs the classes above

        if forest_area(o).area < 0.01:
            raise ProjectError(Message("error_no_trees", where=where))
    name = light_field(o)
    pct = getattr(o, name)
    if isinstance(pct, tuple):
        if len(pct) != 12:
            raise ProjectError(f"{name}{where} must be one number or twelve.")
        for value in pct:
            _check_number(name, value, 0, 100, where=where)
    elif pct is not None or not isinstance(o, (Tree, Forest)):
        _check_number(name, pct, 0, 100, where=where)


def _check_outline(outline, where: str) -> None:
    if not isinstance(outline, tuple) or not all(
            isinstance(point, tuple) and len(point) == 2 for point in outline):
        raise ProjectError(f"outline{where} must be a list of corners, each with x and y.")
    for point in outline:
        for value in point:
            _check_number("outline", value, where=where)
    twice_area = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2)
                     in zip(outline, outline[1:] + outline[:1]))
    if len(outline) < 3 or abs(twice_area) < 1e-6:
        raise ProjectError(Message("error_outline", where=where))


def _check_number(name, value, low=None, high=None, *, above=None, below=None, where=""):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ProjectError(Message("error_number", name=name, where=where, value=repr(value)))
    limits = [
        (low, "at_least", lambda v: value >= v),
        (above, "above", lambda v: value > v),
        (high, "at_most", lambda v: value <= v),
        (below, "below", lambda v: value < v)]
    given = [(limit, key, ok) for limit, key, ok in limits if limit is not None]
    if not all(ok(limit) for limit, _, ok in given):
        allowed = tuple(Message(key, limit=float(limit)) for limit, key, _ in given)
        raise ProjectError(Message("error_range", name=name, where=where, value=float(value),
                                   allowed=allowed))


def _check_whole(name, value, low=None, high=None, **limits) -> None:
    _check_number(name, value, low, high, **limits)
    if value != int(value):
        raise ProjectError(Message("error_whole", name=name, where=""))


def _check_flag(name, value) -> None:
    if not isinstance(value, bool):
        raise ProjectError(f"{name} must be true or false.")


def _check_keys(cls, values, where: str) -> None:
    if not isinstance(values, dict):
        raise ProjectError(f"{where} must be a group of named values.")
    known = {f.name for f in fields(cls)}
    if unknown := sorted(values.keys() - known):
        raise ProjectError(f"Unknown field in {where}: {', '.join(unknown)}.")
    required = [f.name for f in fields(cls)
                if f.default is MISSING and f.default_factory is MISSING]
    if missing := [name for name in required if name not in values]:
        raise ProjectError(f"Missing field in {where}: {', '.join(missing)}.")


def _build(cls, values, where: str):
    _check_keys(cls, values, where)
    values = {name: _tuples(value) for name, value in values.items()}
    if cls is Household and values.get("meter") is not None:
        values["meter"] = _build(MeterData, values["meter"], f"{where}.meter")
    if cls is Tariff:
        values["peak_fees"] = tuple(_build(PeakFee, fee, f"{where}.peak_fees[{i}]")
                                    for i, fee in enumerate(values.get("peak_fees", ())))
    return cls(**values)


def _build_obstacle(values, where: str) -> Obstacle:
    kind = values.get("kind") if isinstance(values, dict) else None
    if kind not in _KINDS:
        raise ProjectError(f"{where} needs a kind that is one of: {', '.join(_KINDS)}. "
                           f"It is {kind!r}.")
    values = {name: value for name, value in values.items() if name != "kind"}
    return _build(_KINDS[kind], values, where)


def _tuples(value):
    """Turn lists from a JSON file into tuples, so projects stay unchangeable."""
    return tuple(_tuples(v) for v in value) if isinstance(value, list) else value


def _split(key: str) -> list[str | int]:
    """Split a key such as "surfaces[0].gap_m" into ["surfaces", 0, "gap_m"]."""
    return [int(part) if part.isdigit() else part for part in re.findall(r"\w+", key)]


def _source_fields(project: Project) -> list[str]:
    """Return the key of every value whose source is recorded."""
    owners = {name: owner for name in ("location", *_SECTIONS)
              if (owner := getattr(project, name)) is not None}
    for name in ("surfaces", "obstacles", "house"):
        owners |= {f"{name}[{i}]": item for i, item in enumerate(getattr(project, name))}
    skipped = ("name", "panel_count", "kwp")  # always entered by the user, or left out on purpose
    keys = [f"{key}.{f.name}" for key, owner in owners.items()
            for f in fields(owner) if f.name not in skipped]
    return ["horizon_deg", "horizon_km", "country", "price_year", "price_years", *keys]


def _read_sources(raw: dict, known: list[str]) -> dict[str, str]:
    """Return the recorded sources, and "default" for every value left out of the file."""
    recorded = raw.get("sources", {})
    if not isinstance(recorded, dict):
        raise ProjectError("sources must be a group of named values.")
    for key, source in recorded.items():
        if key not in known:
            raise ProjectError(f"Unknown field in sources: {key}.")
        if source not in SOURCES:
            raise ProjectError(f"The source of {key} must be one of: {', '.join(SOURCES)}.")

    sources = {}
    for key in known:
        *path, name = _split(key)
        owner = raw
        for step in path:
            owner = owner[step] if isinstance(step, int) else owner.get(step) or {}
        sources[key] = recorded.get(key, "user" if name in owner else "default")
    return sources
