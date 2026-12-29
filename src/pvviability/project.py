"""Project data: location, surfaces, equipment, losses and obstacles, stored as one JSON file.

Azimuth is clockwise from north: 90 is east, 180 is south, 270 is west.
Positions are in metres from an origin that the user chooses: x east, y north, z up.
"""

import json
import math
import re
from dataclasses import MISSING, asdict, dataclass, field, fields
from pathlib import Path

SOURCES = ("user", "default", "data service")
LEAF_MONTHS = range(5, 11)  # May to October


class ProjectError(ValueError):
    """A project that cannot be used. The message names the field at fault."""


@dataclass(frozen=True)
class Location:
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


Obstacle = Building | Tree | Shape
_KINDS = {"building": Building, "tree": Tree, "shape": Shape}


@dataclass(frozen=True)
class Panel:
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
    ac_rating_kw: float | None = None  # None means total kWp / 1.2
    efficiency_pct: float = 97.0
    per_panel: bool = False  # optimisers or microinverters, so shaded panels work alone


@dataclass(frozen=True)
class Losses:
    cables_pct: float = 2.0
    dirt_pct: float = 2.0
    snow_pct: float = 2.0
    mismatch_pct: float = 2.0

    @property
    def total_pct(self) -> float:
        return sum(asdict(self).values())


@dataclass(frozen=True)
class Project:
    name: str
    location: Location
    surfaces: tuple[Surface, ...]
    panel: Panel = Panel()
    inverter: Inverter = Inverter()
    losses: Losses = Losses()
    obstacles: tuple[Obstacle, ...] = ()
    # Height of the terrain in degrees, at equal steps clockwise from north.
    horizon_deg: tuple[float, ...] | None = None
    # Where values came from, such as {"panel.power_w": "default"}.
    # Code that changes a value must update its entry here.
    sources: dict[str, str] = field(default_factory=dict, compare=False)

    def surface_kwp(self, s: Surface) -> float:
        if s.kwp is not None:
            return s.kwp
        return s.panel_count * self.panel.power_w / 1000

    @property
    def total_kwp(self) -> float:
        return sum(self.surface_kwp(s) for s in self.surfaces)

    @property
    def ac_rating_kw(self) -> float:
        if self.inverter.ac_rating_kw is not None:
            return self.inverter.ac_rating_kw
        return self.total_kwp / 1.2

    def source_of(self, field: str) -> str:
        """Return "user", "default" or "data service" for a field such as "panel.power_w"."""
        if field in self.sources:
            return self.sources[field]
        *path, name = _split(field)
        owner = self
        for step in path:
            owner = owner[step] if isinstance(step, int) else getattr(owner, step)
        default = next(f.default for f in fields(owner) if f.name == name)
        return "default" if default is not MISSING and getattr(owner, name) == default else "user"


def monthly_transparency(obstacle: Obstacle) -> tuple[float, ...]:
    """Return the share of light let through in each month, from 0 to 1."""
    pct = obstacle.transparency_pct
    if pct is None:
        if obstacle.evergreen:
            pct = 10
        else:
            pct = tuple(20 if month in LEAF_MONTHS else 60 for month in range(1, 13))
    if not isinstance(pct, tuple):
        pct = (pct,) * 12
    return tuple(p / 100 for p in pct)


def load_project(path: Path) -> Project:
    """Read a project file. Use check_project to check that its values make sense."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        raise ProjectError(f"Could not read {path}: {e.strerror}.") from e
    except ValueError as e:
        raise ProjectError(f"{path} is not a valid project file: {e}") from e

    _check_keys(Project, raw, "project")
    for name in ("surfaces", "obstacles"):
        if not isinstance(raw.get(name, []), list):
            raise ProjectError(f"{name} must be a list.")
    horizon = raw.get("horizon_deg")
    project = Project(
        name=raw["name"],
        location=_build(Location, raw["location"], "location"),
        surfaces=tuple(_build(Surface, s, f"surfaces[{i}]")
                       for i, s in enumerate(raw["surfaces"])),
        panel=_build(Panel, raw.get("panel", {}), "panel"),
        inverter=_build(Inverter, raw.get("inverter", {}), "inverter"),
        losses=_build(Losses, raw.get("losses", {}), "losses"),
        obstacles=tuple(_build_obstacle(o, f"obstacles[{i}]")
                        for i, o in enumerate(raw.get("obstacles", []))),
        horizon_deg=_tuples(horizon))
    project.sources.update(_read_sources(raw, _source_fields(project)))
    return project


def save_project(project: Project, path: Path) -> None:
    """Write every value, and list the ones that the user did not enter."""
    raw = asdict(project)
    kinds = {cls: kind for kind, cls in _KINDS.items()}
    raw["obstacles"] = [{"kind": kinds[type(o)]} | values
                        for o, values in zip(project.obstacles, raw["obstacles"])]
    raw["sources"] = {key: source for key in _source_fields(project)
                      if (source := project.source_of(key)) != "user"}
    text = json.dumps(raw, indent=2, ensure_ascii=False)
    Path(path).write_text(text + "\n", encoding="utf-8")


def check_project(project: Project) -> list[str]:
    """Raise ProjectError for impossible values, and return warnings for unusual ones."""
    from .layout import check_fit  # layout itself needs the classes above

    _check_number("latitude", project.location.latitude, -90, 90)
    _check_number("longitude", project.location.longitude, -180, 180)

    p = project.panel
    _check_number("power_w", p.power_w, above=0)
    _check_number("length_m", p.length_m, above=0)
    _check_number("width_m", p.width_m, above=0)
    _check_number("efficiency_pct", p.efficiency_pct, high=100, above=0)
    _check_number("temp_coeff_pct_per_c", p.temp_coeff_pct_per_c, -2, 0)
    _check_number("noct_c", p.noct_c, high=100, above=20)  # measured in air at 20 C
    _check_number("first_year_loss_pct", p.first_year_loss_pct, 0, 100)
    _check_number("yearly_loss_pct", p.yearly_loss_pct, 0, 100)

    if project.inverter.ac_rating_kw is not None:
        _check_number("ac_rating_kw", project.inverter.ac_rating_kw, above=0)
    _check_number("efficiency_pct", project.inverter.efficiency_pct, high=100, above=0)
    if not isinstance(project.inverter.per_panel, bool):
        raise ProjectError("per_panel must be true or false.")

    for f in fields(Losses):
        _check_number(f.name, getattr(project.losses, f.name), 0, 100)
    if project.losses.total_pct > 100:
        raise ProjectError(f"losses add up to {project.losses.total_pct:g}%, more than 100%.")

    if not project.surfaces:
        raise ProjectError("surfaces is empty. Add at least one surface.")
    warnings = []
    for s in project.surfaces:
        warnings += _check_surface(s, p)
        fit = check_fit(project, s)
        if fit.fits is False:
            warnings.append(
                f'The {fit.panels} panels on surface "{s.name}" do not fit. They need '
                f"{fit.needed_width_m:.1f} m across and {fit.needed_length_m:.1f} m up, with "
                f"margins, but the roof is {s.roof_width_m:g} by {s.roof_length_m:g} m. "
                f"It has room for at most {fit.most_panels} panels placed this way.")
    for obstacle in project.obstacles:
        _check_obstacle(obstacle)
    if project.horizon_deg is not None:
        if not isinstance(project.horizon_deg, tuple) or not project.horizon_deg:
            raise ProjectError("horizon_deg must be a list of heights in degrees.")
        for height in project.horizon_deg:
            _check_number("horizon_deg", height, 0, below=90)
    return warnings


def _check_surface(s: Surface, panel: Panel) -> list[str]:
    where = f' for surface "{s.name}"'
    _check_number("tilt_deg", s.tilt_deg, 0, 90, where=where)
    _check_number("azimuth_deg", s.azimuth_deg, 0, below=360, where=where)
    if (s.panel_count is None) == (s.kwp is None):
        raise ProjectError(f"Give either panel_count or kwp{where}, not both or neither.")
    if s.kwp is not None:
        _check_number("kwp", s.kwp, above=0, where=where)
    else:
        _check_number("panel_count", s.panel_count, 1, where=where)
        if s.panel_count != int(s.panel_count):
            raise ProjectError(f"panel_count{where} must be a whole number.")

    for name in ("x_m", "y_m", "z_m"):
        _check_number(name, getattr(s, name), where=where)
    _check_number("gap_m", s.gap_m, 0, where=where)
    _check_number("edge_margin_m", s.edge_margin_m, 0, where=where)
    for name in ("roof_width_m", "roof_length_m"):
        if getattr(s, name) is not None:
            _check_number(name, getattr(s, name), above=0, where=where)
    _check_number("rows", s.rows, 1, s.panel_count, where=where)
    if s.rows != int(s.rows):
        raise ProjectError(f"rows{where} must be a whole number.")
    if not isinstance(s.landscape, bool):
        raise ProjectError(f"landscape{where} must be true or false.")
    if s.row_spacing_m is not None:
        depth = panel.width_m if s.landscape else panel.length_m
        # Closer than this, one row would stand on top of the next.
        _check_number("row_spacing_m", s.row_spacing_m,
                      round(depth * math.cos(math.radians(s.tilt_deg)), 2), above=0, where=where)

    if s.tilt_deg >= 10 and (s.azimuth_deg < 45 or s.azimuth_deg > 315):
        return [f'Surface "{s.name}" faces north (azimuth {s.azimuth_deg:g}°), which gives '
                "little sun in Europe. Azimuth is counted clockwise from north, "
                "so south is 180°."]
    return []


def _check_obstacle(o: Obstacle) -> None:
    where = f' for obstacle "{o.name}"'
    for f in fields(o):
        value = getattr(o, f.name)
        if f.name in ("x_m", "y_m", "z_m", "rotation_deg"):
            _check_number(f.name, value, where=where)
        elif f.name in ("length_m", "width_m", "height_m", "crown_diameter_m",
                        "trunk_diameter_m"):
            _check_number(f.name, value, above=0, where=where)
    if isinstance(o, Tree):
        _check_number("trunk_height_m", o.trunk_height_m, 0, below=o.height_m, where=where)
        if not isinstance(o.evergreen, bool):
            raise ProjectError(f"evergreen{where} must be true or false.")
    if isinstance(o, Shape):
        _check_outline(o.outline, where)
    pct = o.transparency_pct
    if isinstance(pct, tuple):
        if len(pct) != 12:
            raise ProjectError(f"transparency_pct{where} must be one number or twelve.")
        for value in pct:
            _check_number("transparency_pct", value, 0, 100, where=where)
    elif pct is not None or not isinstance(o, Tree):
        _check_number("transparency_pct", pct, 0, 100, where=where)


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
        raise ProjectError(f"outline{where} needs at least three corners around an area.")


def _check_number(name, value, low=None, high=None, *, above=None, below=None, where=""):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ProjectError(f"{name}{where} must be a number, not {value!r}.")
    limits = [
        (low, "at least", lambda v: value >= v),
        (above, "above", lambda v: value > v),
        (high, "at most", lambda v: value <= v),
        (below, "below", lambda v: value < v)]
    given = [(limit, text, ok) for limit, text, ok in limits if limit is not None]
    if not all(ok(limit) for limit, _, ok in given):
        allowed = " and ".join(f"{text} {limit:g}" for limit, text, _ in given)
        raise ProjectError(f"{name}{where} is {value:g}, but must be {allowed}.")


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
    return cls(**{name: _tuples(value) for name, value in values.items()})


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
    owners = {name: getattr(project, name) for name in ("location", "panel", "inverter", "losses")}
    for name in ("surfaces", "obstacles"):
        owners |= {f"{name}[{i}]": item for i, item in enumerate(getattr(project, name))}
    skipped = ("name", "panel_count", "kwp")  # always entered by the user, or left out on purpose
    return ["horizon_deg"] + [f"{key}.{f.name}" for key, owner in owners.items()
                              for f in fields(owner) if f.name not in skipped]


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
            owner = owner[step] if isinstance(step, int) else owner.get(step, {})
        sources[key] = recorded.get(key, "user" if name in owner else "default")
    return sources
