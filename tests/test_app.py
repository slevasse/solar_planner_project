"""The interface, run without a browser."""

import datetime as dt
import threading
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from test_verdict import Weather

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

import pvviability.app  # noqa: E402
from pvviability.analysis import Sources  # noqa: E402
from pvviability.app import folders, state  # noqa: E402
from pvviability.elevation import Ground  # noqa: E402
from pvviability.prices import PriceError  # noqa: E402
from pvviability.project import Building, Forest, Project, load_project, with_value  # noqa: E402
from pvviability.words import Message, text  # noqa: E402

MAIN = Path(pvviability.app.__file__).parent / "main.py"


class Flat:
    def fetch(self, location, reach_m, cell_m):
        from pvviability.elevation import Elevation

        line = np.arange(-5490, 5500, 90.0)
        x, y = (v.ravel() for v in np.meshgrid(line, line))
        return Elevation(x, y, 0 * x, 90, "test", "")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("PVVIABILITY_DATA", str(tmp_path / "projects"))
    monkeypatch.setenv("PVVIABILITY_CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(state, "make_sources", lambda project, settings: Sources(Weather()))
    monkeypatch.setattr(state, "elevation_source", Flat)  # nothing is downloaded
    monkeypatch.setattr(folders, "own_computer", lambda: True)
    at = AppTest.from_file(str(MAIN), default_timeout=60).run()
    at.session_state.settings.first_year, at.session_state.settings.last_year = 2021, 2022
    at.session_state.settings.prices = "bill"  # most tests need no market prices
    return at


class Market:
    """Made-up prices for every hour that is asked for."""

    name, first = "elprisetjustnu.se", pd.Timestamp("2022-11-01", tz="Europe/Stockholm")

    def __init__(self, broken=False):
        self.broken = broken

    def fetch(self, zone, start, end):
        if self.broken:
            raise PriceError(Message("error_price_source", name=self.name))
        index = pd.date_range(start, end, freq="h", inclusive="left")
        return pd.Series(0.5 + 0.3 * np.cos(index.hour / 12 * np.pi), index)


def test_a_new_swedish_project_starts_with_market_prices(app, monkeypatch):
    asked = []

    def sources(project, settings, broken=False):
        asked.append(settings.prices)
        market = Market(broken) if settings.prices == "elprisetjustnu" else None
        return Sources(Weather(), recent=Weather(), market=market)

    monkeypatch.setattr(state, "make_sources", sources)
    app.session_state.settings.prices = "bill"
    fill_in(app)
    app.session_state.settings.prices = ""
    app.session_state.project = with_value(
        app.session_state.project, "tariff.energy_price_per_kwh", None)
    app.session_state.step = 3
    app.run()
    assert text("prices_now_elprisetjustnu") in shown(app)
    assert field(app, text("field.tariff.zone")).value == "SE3"
    assert not [x for x in app.number_input if x.label == text("bill_price")]
    # With a fixed price, the price in the contract is still needed.
    field(app, text("contract")).set_value("fixed").run()
    assert field(app, text("bill_price")).value is None and text("missing_price") in shown(app)
    field(app, text("contract")).set_value("hourly").run()
    press(app, text("calculate"))
    finish(app)
    assert not app.exception and asked[-1] == "elprisetjustnu"
    assert app.session_state.analysis.period.matched and not state_outdated(app)
    # Three years of prices, each with a row of its own, and their average.
    [years] = [x.value for x in app.table if text("price_year_spot") in x.value]
    assert list(years.index) == [str(Project.price_year - n) for n in (2, 1, 0)] + [text("price_year_all")]

    # The site is down, and the user has never typed the price on the bill.
    monkeypatch.setattr(state, "make_sources", lambda p, c: sources(p, c, True))
    press(app, text("recalculate")) if [b for b in app.button if b.label == text("recalculate")] else None
    visit(app, "setup")
    press(app, text("calculate"))
    finish(app)
    assert "elprisetjustnu.se" in shown(app) and text("bill_price_needed") in shown(app)
    press(app, text("use_bill_price"))
    assert app.session_state.page == "setup"
    field(app, text("bill_price")).set_value(0.8).run()
    press(app, text("calculate"))
    finish(app)
    assert app.session_state.analysis is not None and asked[-1] == "bill"


def state_outdated(at):
    return text("outdated") in shown(at)


def test_which_prices_a_project_starts_with(app):
    app.session_state.settings.prices = ""
    app.session_state.step = 3
    app.run()
    assert text("prices_now_elprisetjustnu") in shown(app)
    # A saved project with a price from the bill keeps it.
    project = load_project(MAIN.parents[3] / "examples" / "stockholm_verdict.json")
    app.session_state.start_prices = "bill"
    app.session_state.project = project
    app.run()
    assert field(app, text("bill_price")).value == project.tariff.energy_price_per_kwh
    press(app, text("use_market_prices"))
    assert app.session_state.settings.prices == "elprisetjustnu"
    # Outside Sweden there are none from this site.
    app.session_state.settings.prices, app.session_state.start_prices = "", ""
    app.session_state.project = replace(project, location=state.Location(45.51, 6.92))
    app.run()
    assert text("prices_now_elprisetjustnu") not in shown(app)
    press(app, text("use_market_prices"))
    assert app.session_state.page == "advanced"


def press(at, label):
    [button] = [b for b in at.button if b.label == label]
    return button.click().run()


def field(at, label):
    [found] = [x for kind in (at.number_input, at.text_input, at.checkbox, at.radio, at.selectbox)
               for x in kind if x.label == label]
    return found


def visit(at, page):
    return at.sidebar.radio[0].set_value(page).run()


def fill_in(at, language="en"):
    def t(key):
        return text(key, language)

    field(at, t("latitude")).set_value(59.33).run()
    field(at, t("longitude")).set_value(18.07).run()
    press(at, t("next"))
    press(at, t("south"))
    press(at, f"{t('pitch_medium')}  \n27°")
    press(at, t("next"))
    field(at, t("size_panels")).set_value(20).run()
    press(at, t("next"))
    field(at, t("use_kwh")).set_value(15000.0).run()
    field(at, t("heated_with_power")).check().run()
    field(at, t("bill_price")).set_value(0.8).run()
    press(at, t("next"))
    field(at, f"{t('cost_solar')} (SEK)").set_value(120000.0).run()
    return at


def fill_in_energy(at):
    field(at, text("goal")).set_value("energy").run()
    field(at, "Latitude").set_value(59.33).run()
    field(at, "Longitude").set_value(18.07).run()
    press(at, "Next")
    press(at, text("south"))
    press(at, f"{text('pitch_medium')}  \n27°")
    press(at, "Next")
    field(at, text("size_panels")).set_value(20).run()
    return at


def finish(at):
    if at.session_state.job is not None:
        at.session_state.job.wait(60)
    return at.run()


def shown(at):
    return " ".join(str(x.value) for kind in (
        at.markdown, at.success, at.warning, at.error, at.info, at.caption) for x in kind)


@pytest.mark.parametrize("language", ("en", "sv"))
def test_from_empty_to_verdict(app, language):
    app.session_state.language = language
    app.run()
    assert [b for b in app.button if b.label == text("calculate", language)][0].disabled
    fill_in(app, language)
    assert not app.exception
    project = app.session_state.project
    assert project.surfaces[0].rows == 2 and project.household.heating_kwh == 10000
    assert project.country == "SE" and project.tariff.zone == "SE3"
    press(app, text("calculate", language))
    finish(app)
    assert not app.exception and app.session_state.failure is None
    assert text(app.session_state.analysis.verdict.kind, language) in shown(app)
    assert text("disclaimer", language) in shown(app)
    assert text("fuse_unknown", language) in shown(app)
    assert text("panels_alike", language) in shown(app)  # nothing gives shade
    for page in state.PAGES:
        visit(app, page)
        assert not app.exception, page
        assert text(f"page_{page}", language) in [h.value for h in app.header]


def test_changing_a_value_marks_the_result_as_old(app):
    fill_in(app)
    press(app, "Calculate")
    finish(app)
    assert text("outdated") not in shown(app)
    visit(app, "advanced")
    field(app, "Years to count").set_value(20).run()
    assert app.session_state.project.finance.years == 20
    assert app.session_state.project.source_of("finance.years") == "user"
    visit(app, "result")
    assert text("outdated") in shown(app)


def test_save_open_and_compare(app, tmp_path):
    fill_in(app)
    press(app, "Save")
    press(app, "Duplicate")
    assert app.session_state.project.name == "My home (copy)"
    field(app, "Include a battery").check().run()
    press(app, "Save")
    assert len(list((tmp_path / "projects").glob("*.json"))) == 2
    field(app, "Open a saved project").set_value("My home").run()
    press(app, "Open")
    assert app.session_state.project.battery is None

    visit(app, "compare")
    app.multiselect[0].set_value(["My home", "My home (copy)"]).run()
    press(app, "Calculate")
    app.session_state.compare_job.wait(60)
    app.run()
    assert not app.exception and set(app.session_state.compared) == {"My home", "My home (copy)"}
    assert len(app.table) == 1


def test_unfinished_projects_can_be_saved(app, tmp_path):
    press(app, "Save")
    [file] = (tmp_path / "projects").glob("*.json")
    assert load_project(file).location.latitude is None


def test_failures_offer_a_way_around(app, monkeypatch):
    from pvviability.weather import WeatherError
    from pvviability.words import Message

    class Offline:
        def fetch(self, *args):
            raise WeatherError(Message("error_pvgis"))

    monkeypatch.setattr(state, "make_sources", lambda project, settings: Sources(
        Offline() if settings.weather == "pvgis" else Weather()))
    fill_in(app)
    press(app, "Calculate")
    finish(app)
    assert "PVGIS could not be reached" in shown(app)
    press(app, text("use_open_meteo"))
    finish(app)
    assert app.session_state.analysis is not None and not app.exception


def test_impossible_values_are_explained_with_their_label(app):
    fill_in(app)
    visit(app, "advanced")
    [efficiency] = [x for x in app.number_input if x.label == "Inverter efficiency (%)"]
    efficiency.set_value(150.0).run()
    assert "Inverter efficiency is 150, but must be" in shown(app)


def test_outside_sweden_asks_for_taxes(app):
    fill_in(app)
    visit(app, "setup")
    app.session_state.step = 0
    app.run()
    field(app, "Latitude").set_value(52.52).run()
    field(app, "Longitude").set_value(13.40).run()
    assert app.session_state.project.country == "other"
    assert text("missing_vat") in shown(app)


def test_searching_for_a_better_direction(app):
    fill_in(app)
    press(app, "Calculate")
    finish(app)
    press(app, text("suggest_start"))
    app.session_state.suggest_job.wait(60)
    app.run()
    assert not app.exception and 'Best for "House"' in shown(app)


def test_roof_map_needs_a_place(app):
    app.session_state.step = 1
    app.run()
    app.toggle[0].set_value(True).run()
    assert text("roof_map_needs") in shown(app) and not app.exception


def test_downloads_do_not_read_the_session():
    """The file is made after the click, outside the session, so a lambda that reads it fails."""
    for file in MAIN.parent.glob("*.py"):
        for call in file.read_text("utf-8").split("download_button(")[1:]:
            assert "lambda" not in call[:200], file.name


def test_every_page_opens_with_a_finished_project(app):
    fill_in(app)
    for page in app.sidebar.radio[0].options:
        app.sidebar.radio[0].set_value(page)
        assert not app.run().exception, page


def test_energy_only_run(app):
    fill_in_energy(app)
    assert not app.exception
    steps = [r for r in app.radio if r.label == text("page_setup")][0].options
    assert len(steps) == 3 and text("main_fuse") not in [x.label for x in app.number_input]
    press(app, "Calculate")
    finish(app)
    assert not app.exception and app.session_state.failure is None
    labels = [m.label for m in app.metric]
    assert labels[:3] == [text(f"number_{n}") for n in ("received", "received_m2", "after_shade")]
    assert text("number_npv") not in labels and "Net present value" not in shown(app)
    for page in state.PAGES:
        visit(app, page)
        assert not app.exception, page
    visit(app, "advanced")
    assert text("section_finance") not in [e.label for e in app.expander]


def test_switching_goal_keeps_values(app):
    fill_in(app)
    assert app.session_state.project.finance.installed_cost == 120000
    field(app, text("goal")).set_value("energy").run()
    assert app.session_state.step == 2 and not app.exception  # the step "Cost" is gone
    field(app, text("goal")).set_value("verdict").run()
    assert app.session_state.project.finance.installed_cost == 120000
    assert app.session_state.project.household.yearly_kwh == 15000


def test_switching_goal_marks_the_result_as_old(app):
    fill_in(app)
    press(app, "Calculate")
    finish(app)
    visit(app, "setup")
    field(app, text("goal")).set_value("energy").run()
    visit(app, "result")
    assert text("outdated") in shown(app) and not app.exception


def test_comparing_with_an_energy_only_project(app):
    fill_in(app)
    press(app, "Save")
    press(app, "Duplicate")
    field(app, text("goal")).set_value("energy").run()
    press(app, "Save")
    visit(app, "compare")
    app.multiselect[0].set_value(["My home", "My home (copy)"]).run()
    press(app, "Calculate")
    app.session_state.compare_job.wait(60)
    app.run()
    assert not app.exception and len(app.table) == 1
    assert text("compare_energy") in shown(app)


def test_choosing_the_spread_does_not_make_the_result_old(app):
    fill_in_energy(app)
    press(app, "Calculate")
    finish(app)
    assert text("spread_note_range", years=2) in shown(app)
    field(app, text("spread")).set_value("sigma3").run()
    assert not app.exception and text("outdated") not in shown(app)
    assert text("spread_note_sigma3", years=2) in shown(app)


def test_save_as_and_open_from_another_folder(app, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    fill_in(app)
    field(app, text("save_folder")).set_value(str(other)).run()
    field(app, text("file_name")).set_value("house").run()
    press(app, text("save_here"))
    assert not app.exception and load_project(other / "house.json").name == "My home"

    field(app, "Include a battery").check().run()
    press(app, "Save")  # goes to the same file
    assert load_project(other / "house.json").battery is not None
    assert not (tmp_path / "projects").exists()

    field(app, text("open_folder")).set_value(str(tmp_path / "nowhere")).run()
    assert text("error_no_folder", folder=str(tmp_path / "nowhere")) in shown(app)
    [b for b in app.button if b.label == text("standard_folder")][-1].click().run()
    press(app, "New project")
    field(app, text("open_folder")).set_value(str(other)).run()
    field(app, "Open a saved project").set_value("My home").run()
    press(app, "Open")
    assert app.session_state.project.battery is not None


def test_saving_asks_before_it_replaces(app, tmp_path):
    fill_in(app)
    press(app, "Save")
    press(app, "New project")
    press(app, "Save")  # a new project with the name of the old one
    [file] = (tmp_path / "projects").glob("*.json")
    assert load_project(file).location.latitude == 59.33
    assert text("error_file_exists", name=file.name) in shown(app)
    press(app, text("replace_file", name=file.name))
    assert load_project(file).location.latitude is None
    assert text("error_file_exists", name=file.name) not in shown(app)


def test_renaming_and_saving_keeps_the_old_project(app, tmp_path):
    press(app, "Save")
    field(app, text("project_name")).set_value("Variant").run()
    press(app, "Save")
    assert len(list((tmp_path / "projects").glob("*.json"))) == 2


def test_no_folders_for_visitors(app, monkeypatch, tmp_path):
    monkeypatch.setattr(folders, "own_computer", lambda: False)
    folders.remember(tmp_path)  # chosen when the tool ran for its owner only
    app.run()
    labels = [x.label for x in (*app.text_input, *app.button)]
    for key in ("save_folder", "open_folder", "file_name", "choose_folder", "standard_folder"):
        assert text(key) not in labels
    assert str(tmp_path) not in shown(app)


def links(at):
    """AppTest has no support for link buttons, so read them from the page itself."""
    return [x.proto.url for x in at.get("link_button")]


def test_help_with_market_prices(app, monkeypatch):
    from pvviability.prices import EntsoePrices, PriceError
    from pvviability.words import Message

    monkeypatch.delenv("ENTSOE_TOKEN", raising=False)
    fill_in(app)
    app.session_state.step = 3
    app.run()
    visit(app, "advanced")
    assert not links(app)
    field(app, text("prices_from")).set_value("entsoe").run()
    assert any(url.startswith("https://transparency.entsoe.eu") for url in links(app))
    for n in range(1, 5):
        assert text(f"entsoe_step_{n}") in shown(app)

    def refuse(self):
        raise PriceError(Message("error_token"))

    field(app, text("entsoe_token")).set_value("wrong").run()
    monkeypatch.setattr(EntsoePrices, "check_token", refuse)
    press(app, text("check_token"))
    assert text("error_token") in shown(app)
    monkeypatch.setattr(EntsoePrices, "check_token", lambda self: None)
    press(app, text("check_token"))
    assert text("token_works") in shown(app) and text("error_token") not in shown(app)


def test_token_from_the_computer(app, monkeypatch):
    monkeypatch.setenv("ENTSOE_TOKEN", "FROM-ENV")
    app.session_state.settings.prices = "entsoe"
    visit(app, "advanced")
    assert text("token_from_computer", name="ENTSOE_TOKEN") in shown(app)
    assert "FROM-ENV" not in shown(app)
    assert state.token_of(app.session_state.settings) == "FROM-ENV"
    app.session_state.settings.token = "TYPED"
    assert state.token_of(app.session_state.settings) == "TYPED"


def test_where_the_terrain_comes_from(tmp_path, monkeypatch):
    from pvviability.elevation import CopernicusSource
    from pvviability.weather import PvgisSource

    monkeypatch.setenv("PVVIABILITY_CACHE", str(tmp_path))
    project = state.Project("Home", state.Location(59.33, 18.07), ())

    def horizon(**settings):
        return state.make_sources(project, state.Settings(**settings)).horizon

    assert isinstance(horizon(), CopernicusSource)
    assert isinstance(horizon(weather="open-meteo"), CopernicusSource)
    assert isinstance(horizon(terrain="pvgis"), PvgisSource)
    assert horizon(terrain="none") is None


@pytest.mark.parametrize("terrain, other", [("copernicus", "pvgis"), ("pvgis", "copernicus")])
def test_ways_around_missing_terrain(app, terrain, other):
    from pvviability.weather import HorizonError
    from pvviability.words import Message

    fill_in(app)
    app.session_state.settings.terrain = terrain
    app.session_state.failure = HorizonError(Message("error_horizon", reason="No network."))
    visit(app, "result")
    assert "No network." in shown(app)
    press(app, text(f"use_terrain_{other}"))
    assert app.session_state.settings.terrain == other

    app.session_state.job, app.session_state.failure = None, HorizonError("x")
    visit(app, "result")
    press(app, text("skip_terrain"))
    assert app.session_state.settings.terrain == "none"


def test_leaving_pvgis_keeps_the_terrain(app):
    from pvviability.weather import WeatherError
    from pvviability.words import Message

    fill_in(app)
    app.session_state.settings.terrain = "pvgis"
    app.session_state.failure = WeatherError(Message("error_pvgis"))
    visit(app, "result")
    press(app, text("use_open_meteo"))
    settings = app.session_state.settings
    assert (settings.weather, settings.terrain) == ("open-meteo", "copernicus")


# The map with the live 3D view (UX-9). The map itself is tested in a browser.


def draw(at, kind="house", x=0, y=0):
    """Do what a click on the map does."""
    from pvviability.app.site_map import answer, revision_of
    from pvviability.geo import to_map

    s = at.session_state
    s.project, s.selected = answer(s.project, s.selected, {"change": {
        "do": "add", "kind": kind, "revision": revision_of(s.project),
        "corners": [to_map(s.project.location, x, y)]}}, {"house": "House", "tree": "Tree"},
        ground=s.land.terrain.ground if s.land and s.land.terrain else Ground())
    return at.run()


def with_house_drawn(at):
    field(at, text("goal")).set_value("energy").run()
    field(at, "Latitude").set_value(59.33).run()
    field(at, "Longitude").set_value(18.07).run()
    press(at, "Next")
    return draw(at)


def preview(at):
    """Return the figure that is sent to the live 3D view."""
    import json

    [view] = [c.proto for c in at.get("bidi_component")
              if c.proto.component_name.endswith("live_scene")]
    return json.loads(json.loads(view.json)["figure"])


def test_a_change_in_a_field_changes_the_picture_in_the_same_run(app):
    with_house_drawn(app)
    assert not app.exception and app.session_state.selected == "house[0]"
    before = preview(app)
    field(app, "Pitch (°)").set_value(45.0).run()
    assert app.session_state.project.house[0].pitch_deg == 45
    after = preview(app)
    assert "House" in [trace["name"] for trace in after["data"]] and after != before
    assert text("roof_quick") not in [e.label for e in app.expander]  # the house is drawn
    assert text("missing_size") in shown(app) and text("missing_azimuth") not in shown(app)


def test_panels_on_two_sides_make_two_surfaces(app):
    with_house_drawn(app)
    press(app, "Next")
    fill = [b for b in app.button if b.label == text("fill")]
    assert len(fill) == 2
    fill[0].click().run()
    [b for b in app.button if b.label == text("fill")][1].click().run()
    assert not app.exception
    project = app.session_state.project
    assert [s.part for s in project.surfaces] == ["House", "House"]
    assert all(s.panel_count > 5 for s in project.surfaces)
    assert "still missing" not in shown(app).lower()
    west = field(app, text("panels_side", part="House", direction="west"))
    west.set_value(4).run()
    assert sorted(s.panel_count for s in app.session_state.project.surfaces)[0] == 4
    press(app, "Calculate")
    finish(app)
    assert not app.exception and app.session_state.failure is None
    assert app.session_state.analysis is not None


def test_racks_on_a_flat_roof(app):
    with_house_drawn(app)
    field(app, "Roof").set_value("flat").run()
    press(app, "Next")
    press(app, text("fill"))
    lying = app.session_state.project.surfaces[0].panel_count
    field(app, text("on_racks")).check().run()
    [surface] = app.session_state.project.surfaces
    assert (surface.tilt_deg, surface.azimuth_deg) == (15, 180) and surface.panel_count == lying
    press(app, text("fill"))
    assert not app.exception
    assert app.session_state.project.surfaces[0].panel_count < lying
    field(app, text("on_racks")).uncheck().run()
    assert app.session_state.project.surfaces[0].row_spacing_m is None and not app.exception


def test_impossible_values_keep_the_old_ones(app):
    with_house_drawn(app)
    field(app, "Pitch (°)").set_value(95.0).run()
    assert app.session_state.project.house[0].pitch_deg == 27 and len(app.error) == 1
    field(app, text("name")).set_value("").run()
    assert app.session_state.project.house[0].name == "House"
    field(app, text("name")).set_value("Villa").run()
    assert app.session_state.project.house[0].name == "Villa" and not app.error


def test_every_drawn_object_can_be_chosen_changed_and_removed_without_the_map(app):
    with_house_drawn(app)
    draw(app, "tree", 12, 3)
    app.session_state.selected = None
    app.run()
    field(app, text("selected")).set_value("obstacles[0]").run()
    field(app, "Height (m)").set_value(12.0).run()
    assert app.session_state.project.obstacles[0].height_m == 12
    [x for x in app.number_input if x.label == text("shadow_length")][0].set_value(10.0).run()
    press(app, text("use_height"))
    assert app.session_state.project.obstacles[0].height_m != 12
    press(app, text("remove_selected"))
    assert app.session_state.project.obstacles == () and app.session_state.selected is None
    assert not app.exception


def test_examples_open_on_every_page_and_step(app, tmp_path):
    (tmp_path / "projects").mkdir()
    for file in sorted((Path(__file__).parents[1] / "examples").glob("*.json")):
        (tmp_path / "projects" / file.name).write_bytes(file.read_bytes())
        app.run()
        field(app, "Open a saved project").set_value(load_project(file).name).run()
        press(app, "Open")
        project = app.session_state.project
        for step in range(3):
            app.session_state.step = step
            app.session_state.selected = "house[0]" if project.house else "surfaces[0]"
            visit(app, "setup")
            assert not app.exception, (file.name, step)
        visit(app, "advanced")
        assert not app.exception, file.name
        visit(app, "site")  # needs no electricity use and no cost
        assert not app.exception and not app.error, file.name
        assert preview(app)["frames"] and len(app.get("plotly_chart")) == 1, file.name


def test_the_day_view_works_for_a_drawn_house(app):
    with_house_drawn(app)
    press(app, "Next")
    press_first = [b for b in app.button if b.label == text("fill")][0]
    press_first.click().run()
    visit(app, "site")
    assert not app.exception and preview(app)["frames"]
    press(app, text("change_on_map"))
    assert app.session_state.page == "setup" and app.session_state.step == 1


# Terrain in the drawings (VI-19)


class Slope:
    """Land that falls 10% to the south."""

    def __init__(self, error=None):
        self.error = error

    def fetch(self, location, reach_m, cell_m):
        if self.error:
            raise self.error
        flat = Flat().fetch(location, reach_m, cell_m)
        return replace(flat, height_m=50 + 0.1 * flat.y_m)


def land_loaded(at):
    at.session_state.land.job.wait(30)
    return at.run()


def test_the_ground_follows_the_terrain_and_heights_only_when_asked(app, monkeypatch):
    drawn = threading.Event()

    class Slow(Slope):
        def fetch(self, *asked):
            drawn.wait(30)
            return super().fetch(*asked)

    monkeypatch.setattr(state, "elevation_source", Slow)
    with_house_drawn(app)
    drawn.set()
    land_loaded(app)
    assert "10% towards the south" in shown(app)
    assert app.session_state.project.house[0].z_m == 0  # it was drawn before the terrain came
    draw(app, "tree", 0, -30)
    assert app.session_state.project.obstacles[0].z_m == -3.0  # a new object stands on the ground
    field(app, text("field.obstacles.y_m") + " (m)").set_value(-20.0).run()
    assert app.session_state.project.obstacles[0].z_m == -2.0  # and follows it
    field(app, text("field.obstacles.z_m") + " (m)").set_value(0.0).run()
    press(app, text("set_heights"))
    assert app.session_state.project.obstacles[0].z_m == -2.0 and not app.exception
    press(app, text("undo_heights"))
    assert app.session_state.project.obstacles[0].z_m == 0
    assert text("undo_heights") not in [b.label for b in app.button]
    press(app, "Next")
    [b for b in app.button if b.label == text("fill")][0].click().run()
    visit(app, "site")
    assert text("scene_note") in shown(app)
    [view] = app.segmented_control
    view.set_value("landscape").run()
    assert not app.exception and text("landscape_note") in shown(app)
    assert preview(app)["data"][0]["type"] == "surface"
    app.segmented_control(key="landscape_km").set_value(20).run()
    assert not app.exception and preview(app)["frames"]


def test_forests_have_fields_and_a_table_like_other_obstacles(app):
    with_house_drawn(app)
    app.session_state.project = replace(app.session_state.project, obstacles=(
        Forest("Wood", ((0.0, 0.0), (50.0, 0.0), (50.0, 40.0), (0.0, 40.0)), x_m=20.0, y_m=-60.0),))
    app.session_state.selected = "obstacles[0]"
    app.run()
    assert not app.exception and f"{text('map_forest')}: Wood" in str(
        field(app, text("selected")).options)
    label = text("field.obstacles.holes")
    field(app, label).set_value("10,10 20,10 20,20; 30,30 40,30 40,35").run()
    [wood] = app.session_state.project.obstacles
    assert len(wood.holes) == 2 and wood.holes[1][2] == (40.0, 35.0)
    field(app, label).set_value("1,1 2,2").run()  # no clearing
    assert app.session_state.project.obstacles == (wood,) and app.error
    field(app, label).set_value("").run()
    assert app.session_state.project.obstacles[0].holes == ()
    field(app, text("field.obstacles.height_m") + " (m)").set_value(25.0).run()
    visit(app, "site")
    assert not app.exception
    [b for b in app.button if b.label == text("apply")][0].click().run()
    [wood] = app.session_state.project.obstacles
    assert isinstance(wood, Forest) and wood.height_m == 25 and not app.exception


class ValleySource:
    def fetch(self, location, reach_m, cell_m):
        from conftest import valley

        return valley()[cell_m > 30]


def test_the_mountains_are_known_before_the_calculation(app, monkeypatch):
    monkeypatch.setattr(state, "elevation_source", ValleySource)
    with_house_drawn(app)
    land_loaded(app)
    press(app, "Next")
    [b for b in app.button if b.label == text("fill")][0].click().run()
    visit(app, "site")
    assert app.session_state.project.horizon_deg is None  # nothing is stored
    assert text("horizon_highest", height="36", direction="northeast") in shown(app)
    assert "beyond 30 km adds at most 0.0°" in shown(app)
    field(app, text("horizon_km")).set_value(2.0).run()
    land_loaded(app)
    assert app.session_state.project.horizon_km == 2 and not app.exception
    assert "beyond 1 km adds at most" in shown(app)
    visit(app, "setup")
    app.session_state.step = 1
    app.session_state.shade_time = dt.time(6, 30)
    app.run()
    assert text("sun_hidden") in shown(app) and "On this day, the sun reaches the house from" in shown(app)
    visit(app, "site")
    # The user's own heights replace it, and then there is no distance to choose.
    field(app, text("field.horizon_deg")).set_value("5 10 5 0").run()
    assert text("horizon_km") not in [x.label for x in app.number_input]


def test_without_an_answer_from_pvgis_the_mountains_are_said_to_be_missing(app, monkeypatch):
    from pvviability.weather import WeatherError

    class Silent:
        def fetch_horizon(self, location, reach_km=60):
            raise WeatherError("offline")

    monkeypatch.setattr(state, "elevation_source", Slope)
    monkeypatch.setattr(state, "horizon_source", lambda kind: Silent() if kind == "pvgis" else None)
    with_house_drawn(app)
    app.session_state.settings.terrain = "pvgis"
    app.run()
    land_loaded(app)
    assert text("horizon_missing") in shown(app) and "10% towards the south" in shown(app)


def test_the_drawing_works_without_terrain(app, monkeypatch):
    from pvviability.weather import HorizonError
    from pvviability.words import Message

    monkeypatch.setattr(state, "elevation_source",
                        lambda: Slope(HorizonError(Message("error_elevation"))))
    with_house_drawn(app)
    land_loaded(app)
    assert not app.exception and text("terrain_not_loaded") in shown(app)
    assert "Ground" in [x["name"] for x in preview(app)["data"]]
    app.session_state.settings.terrain = "none"
    app.run()
    assert text("terrain_not_loaded") not in shown(app)


def test_buildings_from_openstreetmap(app, monkeypatch):
    from pvviability.app import roof
    from pvviability.geo import to_map
    from pvviability.outlines import Outline
    from pvviability.places import PlaceError
    from pvviability.words import Message

    def box(place, x, y, height):
        return Outline(tuple(to_map(place, x + a, y + b) for a, b in (
            (0, 0), (11, 0), (11, 7), (0, 7))), height, "")

    def busy(*args, **kwargs):
        raise PlaceError(Message("error_outlines_busy"))

    with_house_drawn(app)
    press(app, text("remove_selected"))
    monkeypatch.setattr(roof, "buildings_near", busy)
    press(app, text("show_outlines"))
    assert text("error_outlines_busy") in shown(app)
    monkeypatch.setattr(roof, "buildings_near", lambda place, cache, distance: [
        box(place, 0, 0, None), box(place, 30, 0, 9.0)])
    press(app, text("show_outlines"))
    assert not app.exception and app.session_state.project.house == ()
    field(app, text("selected")).set_value("outline[0]").run()
    press(app, text("outline_house"))
    [part] = app.session_state.project.house
    assert part.length_m == pytest.approx(11, abs=0.05) and app.session_state.selected == "house[0]"
    field(app, text("selected")).set_value("outline[1]").run()
    press(app, text("outline_neighbour"))
    [shape] = app.session_state.project.obstacles
    assert shape.height_m == 9 and app.session_state.selected == "obstacles[0]"
    assert not app.exception
    press(app, text("hide_outlines"))
    assert text("show_outlines") in [b.label for b in app.button]
    # Outlines belong to a place, so they go when it changes.
    press(app, text("show_outlines"))
    app.session_state.project = with_value(app.session_state.project, "location.latitude", 59.34)
    app.run()
    assert text("show_outlines") in [b.label for b in app.button] and not app.exception


def test_all_buildings_are_created_in_one_step_and_removed_again(app, monkeypatch):
    from pvviability.app import roof
    from pvviability.geo import to_map
    from pvviability.outlines import Outline

    asked = []

    def near(place, cache, distance):
        asked.append(distance)
        return [Outline(tuple(to_map(place, x + a, a * (b - 3) / 5 + b) for a, b in (
            (0, 0), (9, 0), (9, 8), (0, 8))), height, "") for x, height in (
            (30, None), (-4, None), (60, 7.0))]

    monkeypatch.setattr(state, "elevation_source", Slope)
    monkeypatch.setattr(roof, "buildings_near", near)
    with_house_drawn(app)
    press(app, text("remove_selected"))
    before = app.session_state.project
    app.slider(key=f"{app.session_state.opened}.around_m").set_value(300).run()
    press(app, text("create_buildings"))
    assert not app.exception and asked == [300]
    s = app.session_state
    assert [o.height_m for o in s.project.obstacles][1] == 7 and s.project.house == ()
    assert all(o.z_m < 0 or o.y_m > 0 for o in s.project.obstacles)
    # The building at the centre may be the user's own house.
    assert s.selected == "outline[0]" and text("outline_house") in [b.label for b in app.button]
    assert text("created_own") in shown(app) and "Buildings created: 2." in shown(app)
    assert "1 have no known height" in shown(app)
    press(app, text("outline_house"))
    press(app, text("create_buildings"))
    assert len(app.session_state.project.obstacles) == 2 and "Drawn already: 3." in shown(app)
    press(app, text("remove_created_buildings", count=2))
    assert app.session_state.project.obstacles == before.obstacles
    assert len(app.session_state.project.house) == 1 and not app.exception
    assert not [b for b in app.button if b.label.startswith("Remove the created")]


def test_forests_are_created_in_one_step_and_removed_again(app, monkeypatch):
    from pvviability.app import roof
    from pvviability.geo import to_map
    from pvviability.outlines import Wood

    def near(place, cache, distance):
        return [Wood(tuple(to_map(place, x, y) for x, y in (
            (-80, 20), (80, 20), (80, 90), (-80, 90))), (), None, None, "")]

    with_house_drawn(app)
    before = app.session_state.project
    monkeypatch.setattr(roof, "forests_near", near)
    press(app, text("create_forests"))
    assert not app.exception and "Forests created: 1." in shown(app)
    assert text("created_height") in shown(app)
    [wood] = app.session_state.project.obstacles
    assert isinstance(wood, Forest) and wood.height_m == 20
    monkeypatch.setattr(roof, "forests_near", lambda *asked: [])
    press(app, text("create_forests"))
    assert "nothing of this kind" in shown(app)
    press(app, text("remove_created_forests", count=1))
    assert app.session_state.project == before and not app.exception


def test_a_forest_made_before_the_house_leaves_the_roof_free(app, monkeypatch):
    """The order that the page itself leads to: buildings, forests, and then "My house"."""
    from pvviability.app import roof
    from pvviability.geo import to_map
    from pvviability.outlines import Outline, Wood

    def corners(place, x1, y1, x2, y2):
        return tuple(to_map(place, x, y) for x, y in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)))

    monkeypatch.setattr(roof, "buildings_near", lambda place, *_: [
        Outline(corners(place, 2, 2, 26, 12), None, ""), Outline(corners(place, 60, 0, 70, 9), 6.0, "")])
    monkeypatch.setattr(roof, "forests_near", lambda place, *_: [
        Wood(corners(place, -90, -90, 90, 90), (), None, None, "")])
    with_house_drawn(app)
    press(app, text("remove_selected"))
    press(app, text("create_buildings"))
    press(app, text("create_forests"))
    # The own building is still selected, or can be chosen again.
    field(app, text("selected")).set_value("outline[0]").run()
    press(app, text("outline_house"))
    from pvviability.house import with_house
    from pvviability.shading import forest_area
    from pvviability.standing import base_of
    import shapely

    project = with_house(app.session_state.project)
    [wood] = [o for o in project.obstacles if isinstance(o, Forest)]
    assert forest_area(wood).distance(shapely.Polygon(base_of(project.house[0]))) > 4.9
    # Moved by hand, removed by hand, and created again.
    building = next(i for i, o in enumerate(project.obstacles) if not isinstance(o, Forest))
    field(app, text("selected")).set_value(f"obstacles[{building}]").run()
    field(app, text("field.obstacles.x_m") + " (m)").set_value(75.0).run()
    before = app.session_state.project
    press(app, text("create_buildings"))
    assert app.session_state.project == before and not app.exception
    field(app, text("selected")).set_value(f"obstacles[{building}]").run()
    press(app, text("remove_selected"))
    before = app.session_state.project
    press(app, text("create_buildings"))
    assert app.session_state.project == before and not app.exception


def test_the_page_says_when_panels_are_inside_an_obstacle(app):
    with_house_drawn(app)
    press(app, "Next")
    [b for b in app.button if b.label == text("fill")][0].click().run()
    assert "Big barn" not in shown(app)
    s = app.session_state
    s.project = replace(s.project, obstacles=(Building("Big barn", 0, 0, 40, 40, 15),))
    app.run()
    assert "Big barn" in shown(app) and not app.exception


def test_left_out_mountains_are_mentioned_beside_the_views(app):
    with_house_drawn(app)
    app.session_state.settings.terrain = "none"
    app.run()
    assert text("terrain_left_out") in shown(app)
    press(app, "Next")
    [b for b in app.button if b.label == text("fill")][0].click().run()
    visit(app, "site")
    assert text("terrain_left_out") in shown(app) and not app.exception


def test_clearings_that_leave_no_forest_are_refused(app):
    with_house_drawn(app)
    s = app.session_state
    s.project = replace(s.project, obstacles=(
        Forest("Wood", ((30.0, 0.0), (80.0, 0.0), (80.0, 40.0), (30.0, 40.0))),))
    s.selected = "obstacles[0]"
    app.run()
    before = app.session_state.project
    label = text("field.obstacles.holes")
    [x for x in app.text_input if x.label.startswith(label)][0].set_value(
        "29,-1 90,-1 90,60 29,60").run()
    assert app.session_state.project == before and app.error and not app.exception


def test_help_credits_everyone_whose_work_is_used(app):
    visit(app, "help")
    for name in ("PVGIS", "Open-Meteo", "Copernicus WorldDEM-30", "Nominatim", "Overpass", "Leaflet"):
        assert name in shown(app)


def test_no_chart_offers_to_upload_itself(app):
    """QU-7: Plotly has a button that uploads the drawing to its own cloud."""
    import json

    with_house_drawn(app)
    press(app, "Next")
    [b for b in app.button if b.label == text("fill")][0].click().run()
    visit(app, "site")
    configs = [json.loads(chart.proto.config) for chart in app.get("plotly_chart")]
    configs += [json.loads(c.proto.json)["config"] for c in app.get("bidi_component")
                if c.proto.component_name.endswith("live_scene")]
    assert len(configs) == 2 and all(c.get("showSendToCloud") is False or c.get("displayModeBar") is False
                           for c in configs)


def test_impossible_values_for_racks_are_refused(app):
    with_house_drawn(app)
    field(app, text("field.house.roof")).set_value("flat").run()
    press(app, "Next")
    [b for b in app.button if b.label == text("fill")][0].click().run()
    field(app, text("on_racks")).check().run()
    app.session_state.selected = "surfaces[0]"
    app.run()
    for label, value in ((text("field.surfaces.tilt_deg") + " (°)", None),
                         (text("field.surfaces.row_spacing_m") + " (m)", 0.0)):
        before = app.session_state.project
        field(app, label).set_value(value).run()
        assert not app.exception and app.error
        assert app.session_state.project == before


def test_loose_panels_in_the_house_can_be_removed(app):
    field(app, text("goal")).set_value("energy").run()
    field(app, "Latitude").set_value(59.33).run()
    field(app, "Longitude").set_value(18.07).run()
    press(app, "Next")
    press(app, "South")
    [b for b in app.button if b.label.startswith("Medium")][0].click().run()
    press(app, "Next")
    field(app, text("size_panels")).set_value(20).run()
    press(app, "Back")
    draw(app)
    press(app, "Next")
    assert "inside the house" in shown(app)
    [b for b in app.button if b.label == text("fill")][0].click().run()
    press(app, text("remove_loose"))
    assert not app.exception and "inside the house" not in shown(app)
    assert [s.part for s in app.session_state.project.surfaces] == ["House"]


def test_an_empty_folder_name_is_refused(app, tmp_path):
    before = app.session_state.folder
    field(app, text("save_folder")).set_value("").run()
    assert app.session_state.folder == before and app.error
    assert not (tmp_path / "settings.json").exists()


def test_a_folder_that_is_gone_is_reported_when_saving(app, tmp_path):
    stick = tmp_path / "stick"
    stick.mkdir()
    field(app, text("save_folder")).set_value(str(stick)).run()
    stick.rmdir()
    press(app, "Save")
    assert not app.exception and not stick.exists()
    assert text("error_no_folder", folder=str(stick)) in shown(app)


def test_names_cannot_load_pictures_from_the_web(app):
    """QU-7: a name in a file from someone else must not make the browser ask another site."""
    from pvviability.project import Surface

    evil = "![x](https://evil.example/a.png)"
    with_house_drawn(app)
    p = app.session_state.project
    app.session_state.project = replace(
        p, name=evil, house=(replace(p.house[0], name=evil),),
        surfaces=(Surface(evil, 27, 180, panel_count=4, z_m=3), Surface(evil, 27, 180, panel_count=4, x_m=30)))
    app.session_state.step = 2
    app.run()
    for page in ("setup", "advanced", "site"):
        visit(app, page)
        labels = [w.label for kind in (app.number_input, app.checkbox, app.button, app.expander) for w in kind]
        assert not app.exception and "![" not in shown(app) + " ".join(labels), page


def with_market(monkeypatch, recent=None):
    """Use made-up market prices, and return the list of price sources that are asked for."""
    asked = []

    def sources(project, settings):
        asked.append(settings.prices)
        market = Market() if settings.prices == "elprisetjustnu" else None
        sun = (recent or Weather()) if settings.recent else None
        return Sources(Weather(), recent=sun, market=market)

    from pvviability.app import compare

    for page in (state, compare):  # which has its own name for it
        monkeypatch.setattr(page, "make_sources", sources)
    return asked


def test_a_saved_project_keeps_its_source_of_prices(app, monkeypatch):
    asked = with_market(monkeypatch)
    fill_in(app)  # with a price from the bill, which a fixed contract needs anyway
    app.session_state.step = 3
    app.run()
    field(app, text("contract")).set_value("fixed").run()
    press(app, text("use_market_prices"))
    press(app, text("save"))
    press(app, text("duplicate"))
    press(app, text("use_bill_price"))
    press(app, text("save"))

    for name, expected in (("My home", "elprisetjustnu"), ("My home (copy)", "bill")):
        field(app, text("open_saved")).set_value(name).run()
        press(app, text("open"))
        visit(app, "setup")
        press(app, text("calculate"))
        finish(app)
        assert not app.exception and asked[-1] == expected
    # The two are compared with one source, and the page says which.
    visit(app, "compare")
    app.multiselect[0].set_value(["My home", "My home (copy)"]).run()
    press(app, text("calculate"))
    app.session_state.compare_job.wait(60)
    app.run()
    assert set(asked[-2:]) == {"elprisetjustnu"}
    assert text("compare_prices", source=text("prices_elprisetjustnu")) in shown(app)


@pytest.mark.parametrize("message", [
    "Open-Meteo refused the request: Daily API request limit exceeded.",
    Message("error_open_meteo")])
def test_without_recent_sunlight_the_price_on_the_bill_is_offered(app, monkeypatch, message):
    from pvviability.weather import WeatherError

    class Refuses:
        def fetch(self, *args):
            raise WeatherError(message)

    asked = with_market(monkeypatch, Refuses())
    fill_in(app)
    app.session_state.settings.prices = "elprisetjustnu"
    press(app, text("calculate"))
    finish(app)
    assert str(message) in shown(app)
    press(app, text("skip_recent"))
    finish(app)
    assert app.session_state.analysis is not None and asked[-1] == "bill"

    # Back to market prices: they need that sunlight, so it is asked for again.
    visit(app, "setup")
    app.session_state.step = 3
    app.run()
    press(app, text("use_market_prices"))
    assert app.session_state.settings.recent
    # Someone who turns it off is told, and can go on either way.
    app.session_state.settings.recent = False
    press(app, text("calculate"))
    finish(app)
    assert text("error_same_period") in shown(app)
    press(app, text("use_bill_price"))
    finish(app)
    assert app.session_state.analysis is not None and asked[-1] == "bill"


def test_a_year_without_all_its_sunlight_offers_the_year_before(app, monkeypatch):
    year = dt.date.today().year  # it is not over yet

    class UntilNow(Weather):
        def fetch(self, location, first, last):
            data = super().fetch(location, first, last)
            return replace(data, frame=data.frame[data.frame.index < f"{year}-12-20"])

    with_market(monkeypatch, UntilNow())
    fill_in(app)
    app.session_state.settings.prices = "elprisetjustnu"
    app.session_state.project = replace(app.session_state.project, price_year=year)
    press(app, text("calculate"))
    finish(app)
    assert f"{year}-12-20" in shown(app)
    assert text("fill_gaps") not in [b.label for b in app.button]
    press(app, text("use_year_before", year=year - 1))
    finish(app)
    assert app.session_state.project.price_year == year - 1
    assert app.session_state.analysis.price_effects[-1].name == str(year - 1)


def test_a_price_file_that_is_not_there_is_asked_for(app):
    fill_in(app)
    app.session_state.settings.prices = "file"
    app.session_state.step = 3
    app.run()
    assert text("prices_now_file") not in shown(app)
    assert text("missing_price_file") in shown(app)
    assert [b for b in app.button if b.label == text("calculate")][0].disabled
    app.session_state.settings.price_file = b"time,price\n"
    app.run()
    assert text("prices_now_file") in shown(app) and text("missing_price_file") not in shown(app)


def test_terrain_that_arrives_while_the_picture_is_drawn_is_used(app, monkeypatch):
    """Otherwise the picture stays flat, and the landscape cannot be chosen, until the next click."""
    from pvviability.app import site

    drawn = threading.Event()

    class Slow(Slope):
        def fetch(self, *asked):
            drawn.wait(30)
            return super().fetch(*asked)

    def drawing(*given, **more):
        figure = scene_figure(*given, **more)
        drawn.set()
        app.session_state.land.job.wait(30)
        return figure

    scene_figure = site.scene_figure
    monkeypatch.setattr(state, "elevation_source", Slow)
    monkeypatch.setattr(site, "scene_figure", drawing)
    with_house_drawn(app)
    press(app, "Next")
    [b for b in app.button if b.label == text("fill")][0].click().run()
    visit(app, "site")
    [view] = app.segmented_control
    assert not view.disabled and "10% towards the south" in shown(app)


def test_help_leads_to_the_documentation(app):
    visit(app, "help")
    [link] = [x for x in app.get("link_button") if x.proto.label == text("docs_open")]
    owner, _, path = link.proto.url.partition("/blob/main/")
    assert owner == "https://github.com/slevasse/solar_planner_project"
    assert (Path(__file__).parents[1] / path).is_file()  # the page has not moved
