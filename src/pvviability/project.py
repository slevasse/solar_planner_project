"""Project data: location, surfaces, equipment and losses, stored as one JSON file.

Azimuth is clockwise from north: 90 is east, 180 is south, 270 is west.
"""

import json
import math
from dataclasses import MISSING, asdict, dataclass, field, fields
from pathlib import Path

SOURCES = ("user", "default", "data service")
_OPTIONAL_SECTIONS = ("panel", "inverter", "losses")


class ProjectError(ValueError):
    """A project that cannot be used. The message names the field at fault."""


@dataclass(frozen=True)
class Location:
    latitude: float
    longitude: float


@dataclass(frozen=True)
class Surface:
    """One roof or ground surface. Set exactly one of panel_count and kwp."""

    name: str
    tilt_deg: float
    azimuth_deg: float
    panel_count: int | None = None
    kwp: float | None = None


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
        section, _, name = field.partition(".")
        if section in _OPTIONAL_SECTIONS:
            values = getattr(self, section)
            if getattr(values, name) == getattr(type(values)(), name):
                return "default"
        return "user"


def load_project(path: Path) -> Project:
    """Read a project file. Use check_project to check that its values make sense."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        raise ProjectError(f"Could not read {path}: {e.strerror}.") from e
    except ValueError as e:
        raise ProjectError(f"{path} is not a valid project file: {e}") from e

    _check_keys(Project, raw, "project")
    if not isinstance(raw["surfaces"], list):
        raise ProjectError("surfaces must be a list.")
    sources = _read_sources(raw.get("sources", {}))

    sections = {}
    for name, cls in zip(_OPTIONAL_SECTIONS, (Panel, Inverter, Losses)):
        values = raw.get(name, {})
        sections[name] = _build(cls, values, name)
        for f in fields(cls):
            key = f"{name}.{f.name}"
            sources.setdefault(key, "user" if f.name in values else "default")

    return Project(
        name=raw["name"],
        location=_build(Location, raw["location"], "location"),
        surfaces=tuple(_build(Surface, s, f"surfaces[{i}]")
                       for i, s in enumerate(raw["surfaces"])),
        sources=sources,
        **sections)


def save_project(project: Project, path: Path) -> None:
    """Write every value, and list the ones that the user did not enter."""
    raw = asdict(project)
    keys = [f"location.{f.name}" for f in fields(Location)]
    keys += [f"{section}.{name}" for section in _OPTIONAL_SECTIONS for name in raw[section]]
    raw["sources"] = {k: s for k in keys if (s := project.source_of(k)) != "user"}
    text = json.dumps(raw, indent=2, ensure_ascii=False)
    Path(path).write_text(text + "\n", encoding="utf-8")


def check_project(project: Project) -> list[str]:
    """Raise ProjectError for impossible values, and return warnings for unusual ones."""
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

    for f in fields(Losses):
        _check_number(f.name, getattr(project.losses, f.name), 0, 100)
    if project.losses.total_pct > 100:
        raise ProjectError(f"losses add up to {project.losses.total_pct:g}%, more than 100%.")

    if not project.surfaces:
        raise ProjectError("surfaces is empty. Add at least one surface.")
    warnings = []
    for s in project.surfaces:
        warnings += _check_surface(s)
    return warnings


def _check_surface(s: Surface) -> list[str]:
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

    if s.tilt_deg >= 10 and (s.azimuth_deg < 45 or s.azimuth_deg > 315):
        return [f'Surface "{s.name}" faces north (azimuth {s.azimuth_deg:g}°), which gives '
                "little sun in Europe. Azimuth is counted clockwise from north, "
                "so south is 180°."]
    return []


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
    return cls(**values)


def _read_sources(raw) -> dict[str, str]:
    if not isinstance(raw, dict):
        raise ProjectError("sources must be a group of named values.")
    known = {f"{section}.{f.name}"
             for section, cls in (("location", Location), ("panel", Panel),
                                  ("inverter", Inverter), ("losses", Losses))
             for f in fields(cls)}
    for key, source in raw.items():
        if key not in known:
            raise ProjectError(f"Unknown field in sources: {key}.")
        if source not in SOURCES:
            raise ProjectError(f"The source of {key} must be one of: {', '.join(SOURCES)}.")
    return dict(raw)
