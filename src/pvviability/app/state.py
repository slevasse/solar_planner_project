"""What one browser session remembers, and the widgets that change it.

The project in the session is the only copy of its values. Every widget shows the value from
there and writes changes back, so all pages always agree.
"""

import datetime as dt
import os
import sys
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path

import streamlit as st

from ..analysis import Sources, analyse, simulate_production
from ..cli import default_cache_dir
from ..elevation import CopernicusSource, Ground, Terrain, load_terrain
from ..house import drawable_surfaces
from ..jobs import Job
from ..localtime import timezone_of
from ..open_meteo import OpenMeteoSource
from ..places import likely_zone
from ..prices import TOKEN_VARIABLE, ElprisetPrices, EntsoePrices, read_prices
from ..project import (
    PRICE_SOURCES, Finance, Household, Location, Project, Surface, value_of, with_value)
from ..rules import RuleError, load_rules
from ..storage import LocalStore
from ..weather import PVGIS_YEARS, PvgisFile, PvgisSource, WeatherError
from ..words import Message, text, texts, translate
from . import folders

PAGES = ("setup", "result", "site", "compare", "advanced", "help")


@dataclass
class Settings:
    """Choices about data sources. They belong to the session, not to the project."""

    weather: str = "pvgis"  # or "open-meteo" or "file"
    weather_file: bytes | None = None
    first_year: int = PVGIS_YEARS[0]
    last_year: int = PVGIS_YEARS[1]
    accept_gaps: bool = False
    terrain: str = "copernicus"  # or "pvgis" or "none"
    recent: bool = True
    prices: str = ""  # "elprisetjustnu", "entsoe", "file" or "bill". Empty: see price_choice()
    price_file: bytes | None = None
    price_unit: str = "SEK/kWh"
    token: str = ""


def start_session() -> None:
    """Give every name in the session its first value. Later runs change nothing."""
    s = st.session_state
    if "project" in s:
        return
    s.language = "sv" if (st.context.locale or "").startswith("sv") else "en"
    s.page, s.step, s.opened = "setup", 0, 0
    s.settings = Settings()
    s.job = s.job_for = s.analysis = s.analysed_for = s.failure = None
    s.compared = {}
    s.folder, s.file = folders.last_folder(), None  # the file that the project came from
    s.spread = "range"  # how plots show it. It belongs to no project, and changes no result
    s.selected = s.map_note = s.name_note = None  # on the map
    s.land = s.old_heights = s.outlines = None
    s.around_m, s.created, s.created_note = 100, {}, None  # from OpenStreetMap. For each kind, places and objects
    s.shade_day, s.shade_time = dt.date(dt.date.today().year, 6, 21), dt.time(12)
    s.start_prices = ""
    s.project = new_project(t("my_home"))


def t(key: str, **values) -> str:
    """Return a text of the interface in the user's language. The keys are in data/texts_*.json."""
    return harmless(text(key, st.session_state.language, **values))


def harmless(written: str) -> str:
    """Keep names from loading pictures: Streamlit reads its texts as Markdown (QU-7).

    An invisible sign between the two characters that begin a picture is enough.
    """
    return written.replace("![", "!\u200b[")


def label_of(key_of=str):
    """Return a function that names options in the language of this moment."""
    language = st.session_state.language
    return lambda option: text(key_of(option), language)


def new_project(name: str) -> Project:
    """Return a project where everything that the user must enter is still empty."""
    project = Project(
        name, Location(None, None), (Surface(t("house"), None, None),),
        household=Household(), finance=Finance(None))
    # Panels on a house are seldom on the ground, and the height matters for shade.
    return with_value(project, "surfaces[0].z_m", 3.0, "default")


def open_project(project: Project, file: Path | None = None) -> None:
    """Replace the project. file is where it came from, and None if it was not saved."""
    s = st.session_state
    s.file = file
    # A file for the command line may leave these out, but the forms need something to fill in.
    project = replace(project, household=project.household or Household(),
                      finance=project.finance or Finance(None))
    s.project, s.step, s.selected, s.old_heights = project, 0, None, None
    s.created, s.created_note = {}, None
    # The project knows where its prices came from, so that it gives the same result again.
    s.settings.prices, s.start_prices = "", _start_prices([project])
    s.opened += 1  # gives every widget a new key, so no old value survives
    s.analysis = s.analysed_for = s.failure = None


def store() -> LocalStore:
    """Return where projects are kept. Users from other computers get the standard folder only."""
    standard = folders.standard_folder()
    folder = st.session_state.folder if folders.own_computer() else standard
    return LocalStore(folder, create=folder == standard)


def use_folder(folder: str | Path) -> None:
    """Save to and open from this folder from now on. The project then gets a new file there."""
    s = st.session_state
    s.folder_error = None
    if not str(folder).strip():
        s.folder_error = t("error_empty_folder")
        return
    folder = Path(folder).expanduser().absolute()
    if folder != folders.standard_folder() and not folder.is_dir():
        s.folder_error = t("error_no_folder", folder=str(folder))
        return
    if folder != s.folder:
        s.folder, s.file = folder, None
        folders.remember(folder)


def cache_dir() -> Path:
    return default_cache_dir(sys.platform, os.environ)


def bound(widget, key: str, label: str, current, change, **options):
    """Show a widget for a value that is kept elsewhere. change(new) is called on a change."""
    s = st.session_state
    name = f"{s.opened}.{key}"
    s[name] = current
    if widget == st.number_input:
        options["value"] = None  # lets the user empty the field
    return widget(label, key=name, on_change=lambda: change(s[name]), **options)


def edit(key: str, value, source: str = "user") -> None:
    """Change one value of the project, for a key such as "surfaces[0].tilt_deg"."""
    st.session_state.project = with_value(st.session_state.project, key, value, source)


def project_input(widget, key: str, label: str, **options):
    """Show a widget for one value of the project."""
    value = value_of(st.session_state.project, key)
    if options.pop("decimal", False) and value is not None:
        value = float(value)
    return bound(widget, key, label, value, lambda new: edit(key, new), **options)


def read_numbers(written: str):
    """Read "60 20,5" as numbers, one as itself. The checks catch what is wrong."""
    try:
        values = tuple(float(v.replace(",", ".")) for v in written.split())
    except ValueError:
        return written
    return values[0] if len(values) == 1 else values


def setting(widget, name: str, label: str, **options):
    """Show a widget for one of the settings, by its name in Settings."""
    settings = st.session_state.settings
    return bound(widget, f"setting.{name}", label, getattr(settings, name),
                 lambda new: setattr(settings, name, new), **options)


def go_to(page: str) -> None:
    st.session_state.page = page


def choose_place(latitude: float, longitude: float) -> None:
    edit("location.latitude", round(latitude, 5))
    edit("location.longitude", round(longitude, 5))
    place_changed()


def place_changed() -> None:
    """Follow the place with what depends on it: tax rules, price zone and terrain."""
    project = st.session_state.project
    place = project.location
    if place.latitude is None or place.longitude is None:
        return
    in_sweden = timezone_of(place) == "Europe/Stockholm"
    if project.source_of("country") != "user":
        edit("country", "SE" if in_sweden else "other", "default")
    if project.source_of("tariff.zone") != "user":
        edit("tariff.zone", likely_zone(place.latitude) if in_sweden else None, "default")
    if project.source_of("horizon_deg") != "user":
        edit("horizon_deg", None, "default")


def energy_only() -> bool:
    """Return whether the user wants to know nothing about money."""
    return st.session_state.project.goal == "energy"


def surfaces() -> tuple[Surface, ...]:
    """Return the surfaces, with direction and pitch from the house for those that lie on it."""
    project = st.session_state.project
    drawable = drawable_surfaces(project)
    return tuple(drawable.get(i, s) for i, s in enumerate(project.surfaces))


def missing() -> list[str]:
    """Name what the user still has to enter."""
    project = st.session_state.project
    place, use, money = project.location, project.household, project.finance
    # On a drawn house, a surface without panels has no direction of its own to fill in.
    needed = [x for x in surfaces() if not project.house or x.panel_count is not None
              or x.kwp is not None]
    empty = {
        "place": None in (place.latitude, place.longitude),
        "azimuth": any(s.azimuth_deg is None for s in needed),
        "tilt": any(s.tilt_deg is None for s in needed),
        "size": any(s.panel_count is None and s.kwp is None for s in project.surfaces),
        "use": use.yearly_kwh is None and use.meter is None,
        "price_file": price_choice() == "file" and st.session_state.settings.price_file is None,
        "price": project.tariff.energy_price_per_kwh is None and needs_bill_price(),
        "vat": project.country == "other" and project.tariff.vat_pct is None,
        "cost": money.installed_cost is None}
    if energy_only():
        empty = {name: empty[name] for name in ("place", "azimuth", "tilt", "size")}
    return [t(f"missing_{name}") for name, is_empty in empty.items() if is_empty]


def needs_bill_price() -> bool:
    """Return whether the price on the bill decides what electricity costs."""
    return price_choice() == "bill" or st.session_state.project.tariff.contract == "fixed"


def rules_for(project: Project):
    """Return the tax rules of a project, or None if there are none that can be used."""
    try:
        return load_rules(project.country) if project.country != "other" else None
    except RuleError:
        return None


@dataclass
class Land:
    """The terrain around a place, loaded in the background."""

    place: Location
    asked: tuple  # the source of the horizon, and how far it reaches
    job: Job      # gives the terrain
    before: Terrain | None = None  # for the same place. Shown until the job is done

    @property
    def terrain(self) -> Terrain | None:
        return self.job.result or self.before


def elevation_source():
    """Return the source for the ground in the drawings. Tests replace this function."""
    return CopernicusSource(cache_dir())


def land() -> Land | None:
    """Return the terrain of the place, and start to load it the first time."""
    s = st.session_state
    place, kind, reach_km = s.project.location, s.settings.terrain, s.project.horizon_km
    if None in (place.latitude, place.longitude) or kind == "none":
        return None
    asked = (kind, reach_km if kind == "copernicus" else None)
    if s.land is None or (s.land.place, s.land.asked) != (place, asked):
        source, other = elevation_source(), horizon_source(kind)

        def work(progress):
            terrain = load_terrain(source, place, reach_km)
            if other is not None:
                try:
                    heights = other.fetch_horizon(place).heights_deg
                except WeatherError:
                    heights = None  # the ground can still be drawn
                terrain = replace(terrain, horizon_deg=heights)
            return terrain

        before = s.land.terrain if s.land is not None and s.land.place == place else None
        s.land = Land(place, asked, Job(work), before)
    return s.land


def horizon_source(kind: str):
    """Return the source of a horizon that does not follow from the heights."""
    return PvgisSource(cache_dir()) if kind == "pvgis" else None


def ground() -> Ground:
    """Return the slope near the house, or flat ground as long as nothing better is known."""
    found = land()
    return found.terrain.ground if found is not None and found.terrain else Ground()


def with_horizon(project: Project) -> Project:
    """Return the project with the mountains that the calculation will use, if they are known.

    Every view is drawn from this, so none shows sunlight that the calculation leaves out.
    """
    if project.horizon_deg is not None:
        return project
    found = land()
    if found is None or found.terrain is None:
        return project
    return replace(project, horizon_deg=found.terrain.horizon_deg)


def _start_prices(projects) -> str:
    """Return the source that saved projects came with, or an empty text if they had none.

    Files from before that was saved keep using a price from the bill. Projects with different
    sources are compared with market prices if any of them uses those.
    """
    own = [p.price_source for p in projects if p.price_source]
    if own:
        return min(own, key=PRICE_SOURCES.index)
    return "bill" if all(p.tariff.energy_price_per_kwh is not None for p in projects) else ""


def in_sweden(project: Project) -> bool:
    """Return whether the place is in Sweden, or not chosen yet."""
    place = project.location
    return None in (place.latitude, place.longitude) or timezone_of(place) == "Europe/Stockholm"


def price_choice(projects: list[Project] = ()) -> str:
    """Return where the prices come from: what the user chose, or else what suits the project.

    projects are saved ones that are compared, instead of the open one.
    """
    s = st.session_state
    if s.settings.prices:
        return s.settings.prices
    start = _start_prices(projects) if projects else s.start_prices
    if start:
        return start
    return "elprisetjustnu" if all(map(in_sweden, projects or [s.project])) else "bill"


def choose_prices(source: str) -> None:
    """Take prices from here. Market prices need the sunlight of the same hours."""
    s = st.session_state
    s.settings.prices = source
    if source != "bill":
        s.settings.recent = True


def to_save() -> Project:
    """Return the project as it is saved: with the source of its prices."""
    project = st.session_state.project
    return project if energy_only() else replace(project, price_source=price_choice())


def settings_now(projects: list[Project] = ()) -> Settings:
    """Return the settings with every open choice made, for a calculation."""
    return replace(st.session_state.settings, prices=price_choice(projects))


def token_of(settings: Settings) -> str | None:
    """Return the typed ENTSO-E token, or else the one stored on this computer, if any."""
    return settings.token.strip() or os.environ.get(TOKEN_VARIABLE) or None


def make_sources(project: Project, settings: Settings) -> Sources:
    """Return the data sources that the settings ask for. Tests replace this function."""
    cache = cache_dir()
    pvgis = PvgisSource(cache)
    recent = OpenMeteoSource(cache)
    weather = {"pvgis": pvgis, "open-meteo": recent}.get(settings.weather, pvgis)
    if settings.weather == "file" and settings.weather_file:
        weather = with_file(settings.weather_file, "pvgis.csv", _keep_file)
    market = prices = None
    if settings.prices == "elprisetjustnu":
        market = ElprisetPrices(cache, project.finance.currency)
    elif settings.prices == "entsoe":
        market = EntsoePrices(token_of(settings), cache, project.finance.currency)
    elif settings.prices == "file" and settings.price_file:
        prices = with_file(settings.price_file, "prices.csv", lambda path: read_prices(
            path, timezone_of(project.location), settings.price_unit))
    terrain = {"copernicus": CopernicusSource(cache), "pvgis": pvgis}.get(settings.terrain)
    return Sources(weather, terrain, recent if settings.recent else None, market, prices,
                   ground=None if terrain is None else elevation_source())


class _keep_file:
    """A PVGIS file that is read again from memory each time."""

    def __init__(self, path: Path):
        self._content = path.read_bytes()

    def fetch(self, location, start_year, end_year):
        return with_file(self._content, "pvgis.csv", lambda path: PvgisFile(path).fetch(
            location, start_year, end_year))


def with_file(content: bytes, name: str, use):
    """Call use(path) with the content in a temporary file, which is deleted afterwards."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / (Path(name).name or "file")
        path.write_bytes(content)
        return use(path)


def calculate() -> None:
    """Start the calculation in the background and show the result page."""
    s = st.session_state
    project, settings = s.project, settings_now()

    # Without money, neither prices nor the comparison with a recent year is needed.
    run = simulate_production if project.goal == "energy" else analyse

    def work(progress):
        return run(project, make_sources(project, settings),
                   (settings.first_year, settings.last_year), settings.accept_gaps,
                   progress=progress)

    s.failure = None
    s.job, s.job_for = Job(work), (project, settings)
    s.page = "result"


def collect_job() -> None:
    """Take over the result of a finished calculation."""
    s = st.session_state
    if s.job is None or s.job.running:
        return
    if s.job.error is None:
        s.analysis, s.analysed_for = s.job.result, s.job_for
    else:
        s.failure = s.job.error
    s.job = None


def outdated() -> bool:
    """Return whether the result shown is for other values than the present ones."""
    s = st.session_state
    return s.analysis is not None and s.analysed_for != (s.project, settings_now())


def explain(error: Exception) -> str:
    """Return an error in the user's language, with the labels of the fields it names."""
    language = st.session_state.language
    message = error.args[0] if error.args else None
    if isinstance(message, Message) and "name" in message.values:
        name = message.values["name"]
        known = texts(language)
        label = known.get(f"field.{name}") or next(
            (known[k] for k in known if k.startswith("field.") and k.endswith(f".{name}")), name)
        return harmless(translate(Message(message.key, **message.values | {"name": label}), language))
    return harmless(translate(error, language))


