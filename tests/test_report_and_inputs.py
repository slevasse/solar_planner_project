from dataclasses import fields, replace
from html.parser import HTMLParser

import pytest
from test_verdict import PROJECT, TODAY, Weather

pytest.importorskip("plotly")
from pvviability.analysis import Sources, analyse, simulate_production  # noqa: E402
from pvviability.cli import default_cache_dir, default_data_dir  # noqa: E402
from pvviability.charts import energy_chart  # noqa: E402
from pvviability.figures import data_sources, energy_numbers, key_numbers  # noqa: E402
from pvviability.inputs import all_inputs, unit_of  # noqa: E402
from pvviability.layout import suggest_rows  # noqa: E402
from pvviability.places import likely_zone  # noqa: E402
from pvviability.project import (  # noqa: E402
    Battery, Building, Finance, PeakFee, ProjectError, Shape, Tree)
from pvviability.report import report_html  # noqa: E402
from pvviability.weather import HorizonData  # noqa: E402
from pvviability.words import texts, translate  # noqa: E402

FULL = replace(
    PROJECT, name="Home <b>&", battery=Battery(),
    finance=Finance(installed_cost=120_000, battery_cost=50_000),
    tariff=replace(PROJECT.tariff, peak_fees=(PeakFee(50.0, months=(1, 2)),)),
    obstacles=(Building("Barn", 0, -12, 10, 5, 8), Tree("Oak", 5, -9, 9, 5, 2),
               Shape("Wall", ((0, 0), (5, 0), (5, 1)), 2, y_m=-20)))


@pytest.fixture(scope="module")
def result():
    return analyse(FULL, Sources(Weather()), (2021, 2022), today=TODAY)


class Text(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.cells, self.scripts, self._script = [], 0, False
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self._script = tag == "script"
        self.scripts += self._script

    def handle_data(self, data):
        if not self._script:
            self.cells.append(data)


@pytest.mark.parametrize("language", ("en", "sv"))
def test_report_lists_every_input_and_source(result, language):
    html = report_html([result], language, TODAY)
    shown = set(Text(html).cells)
    for row in all_inputs(result.project, result.rules, language):
        assert {row.label, row.value, row.source} <= shown
    for line in data_sources(result, language):
        assert line in shown
    for rule in result.rules.applied(result.project.finance.start_date).values():
        assert rule["source"] in shown
    assert "<b>&" not in html and "Home <b>&" in shown  # the user's text is never run as code


@pytest.mark.parametrize("source, words", [
    ("PVGIS 5.3", "Joint Research Centre"), ("Copernicus GLO-30", "all rights reserved")])
def test_the_terrain_is_credited(source, words):
    class Terrain:
        def fetch_horizon(self, location, reach_km=60):
            return HorizonData((0.0, 5.0), source, "2026-12-30")

    done = simulate_production(FULL, Sources(Weather(), Terrain()), (2021, 2021))
    assert done.terrain.source == source
    assert any(words in line for line in data_sources(done))


def test_report_can_compare(result):
    html = report_html([result, result], "en", TODAY)
    assert "Compare" in Text(html).cells and html.count("<h1>") == 1


def test_all_inputs_leaves_nothing_out(result):
    project = result.project
    rows = all_inputs(project, result.rules)
    labels = [(r.section, r.label) for r in rows]
    assert len(set(labels)) == len(labels)
    for name in ("panel", "inverter", "losses", "household", "battery", "tariff", "finance"):
        section = texts("en")[f"section_{name}"]
        assert sum(r.section == section for r in rows) == len(fields(getattr(project, name)))
    by_label = {r.label: r for r in rows}
    assert by_label["VAT"].value == "25\u00a0%" and by_label["VAT"].source == "tax rules"
    assert by_label["Installation, without the battery"].value == "120,000\u00a0SEK"
    assert by_label["Corners"].value == "0,0 5,0 5,1"


def test_units():
    assert unit_of("grid_fee_per_kwh", "SEK") == "SEK/kWh"
    assert unit_of("yearly_kwh", "SEK") == "kWh" and unit_of("ac_rating_kw", "SEK") == "kW"
    assert unit_of("removal_cost", "EUR") == "EUR" and unit_of("years", "SEK") == ""
    assert unit_of("kwp", "SEK") == "kWp" and unit_of("gap_m", "SEK") == "m"


def test_key_numbers_have_labels(result):
    assert {f"number_{name}" for name in key_numbers(result)} <= texts("sv").keys()


def test_rows_follow_the_roof():
    surface = replace(PROJECT.surfaces[0], panel_count=20, kwp=None, edge_margin_m=0.3)
    assert suggest_rows(PROJECT, surface) == 2
    assert suggest_rows(PROJECT, replace(surface, roof_width_m=13)) == 2   # 10 across
    assert suggest_rows(PROJECT, replace(surface, roof_width_m=6)) == 5    # 4 across
    assert suggest_rows(PROJECT, replace(surface, roof_width_m=0.5)) == 20


def test_price_zone_guess():
    towns = {"Luleå": (65.58, "SE1"), "Sundsvall": (62.39, "SE2"), "Stockholm": (59.33, "SE3"),
             "Göteborg": (57.71, "SE3"), "Malmö": (55.60, "SE4")}
    assert all(likely_zone(latitude) == zone for latitude, zone in towns.values())


def test_folders_can_be_moved(tmp_path):
    env = {"PVVIABILITY_DATA": str(tmp_path / "a"), "PVVIABILITY_CACHE": str(tmp_path / "b")}
    for platform in ("linux", "darwin", "win32"):
        assert default_data_dir(platform, env) == tmp_path / "a"
        assert default_cache_dir(platform, env) == tmp_path / "b"
        assert default_data_dir(platform, {}).name == "projects"


def test_obstacle_table_goes_there_and_back():
    pytest.importorskip("streamlit")
    from pvviability.app.site import _read, _table

    twelve = replace(FULL.obstacles[1], transparency_pct=(60.0,) * 4 + (20.0,) * 8)
    for obstacle in (*FULL.obstacles, twelve):
        assert _read(type(obstacle), _table(type(obstacle), [obstacle])) == [obstacle]
    assert _read(Tree, _table(Tree, [])) == []


def test_an_unfinished_obstacle_row_is_reported_and_a_blank_one_skipped():
    """Otherwise the result lacks its shade, and nobody notices."""
    pytest.importorskip("streamlit")
    from pvviability.app.site import _read, _table

    table = _table(Tree, [FULL.obstacles[1]] * 3)
    table.loc[1, ["name", "x_m", "y_m", "height_m"]] = None
    assert len(_read(Tree, table)) == 2
    table.loc[2, ["y_m", "height_m"]] = None
    with pytest.raises(ProjectError) as e:
        _read(Tree, table)
    assert translate(e.value.args[0], "en") == (
        'Row 3 in the table "Trees" is not finished. Still needed: North and Height.')




@pytest.fixture(scope="module")
def energy():
    return simulate_production(replace(FULL, goal="energy"), Sources(Weather()), (2021, 2022))


@pytest.mark.parametrize("language", ("en", "sv"))
def test_report_on_energy_only(energy, language):
    known = texts(language)
    shown = Text(report_html([energy], language, TODAY)).cells
    for name, value in energy_numbers(energy, language).items():
        assert known[f"number_{name}"] in shown and value in shown
    for line in data_sources(energy, language):
        assert line in shown
    for word in ("verdict", "number_npv", "section_finance", "section_household", "report_rules"):
        assert known[word] not in shown
    assert known["section_panel"] in shown


def test_energy_reports_can_be_compared(energy):
    shown = Text(report_html([energy, energy], "en", TODAY)).cells
    assert "Compare" in shown and shown.count(energy_numbers(energy)["received"]) == 4


def test_energy_numbers(energy):
    received = energy.production.received().sum() / 2  # two years of weather
    numbers = energy_numbers(energy)
    assert list(numbers) == [
        "received", "received_m2", "after_shade", "production", "per_kwp", "conversion"]
    assert numbers["received"] == f"{received['open']:,.0f}\u00a0kWh"
    assert numbers["received_m2"] == f"{received['open'] / 39.776:,.0f}\u00a0kWh/m²"
    assert numbers["after_shade"] == f"{received['shaded']:,.0f}\u00a0kWh"


def test_energy_chart_shows_received_and_delivered(energy):
    figure, table = energy_chart(energy)
    assert len(table) == 12 and len(figure.data) == 2
    assert table.iloc[:, 2].sum() == pytest.approx(
        energy.production.monthly().sum(), rel=1e-3)
    assert (table.iloc[:, 0] >= table.iloc[:, 1]).all()
