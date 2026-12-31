import datetime as dt
import pickle
import re
from dataclasses import fields, replace
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from test_verdict import PROJECT, TODAY, Weather

from pvviability import project as project_module
from pvviability.analysis import Sources, analyse, simulate_production
from pvviability.conclusion import verdict_lines
from pvviability.figures import panel_groups, weakest_panel
from pvviability.project import (
    Battery, Building, Finance, ProjectError, Surface, check_project, with_value)
from pvviability.report import report_html
from pvviability.scene import house_mesh
from pvviability.spread import monthly_spread
from pvviability.weather import WeatherError
from pvviability.words import (
    LANGUAGES, Message, money, number, percent, text, texts, translate)

charts = pytest.importorskip("pvviability.charts")


@pytest.fixture(scope="module")
def result():
    project = replace(
        PROJECT, battery=Battery(), finance=Finance(installed_cost=120_000, battery_cost=50_000),
        horizon_deg=(5.0, 0.0, 10.0, 0.0), obstacles=(Building("Barn", 0, -12, 10, 5, 8),))
    return analyse(project, Sources(Weather()), (2021, 2022), today=TODAY)


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_has_the_same_texts(language):
    en, other = texts("en"), texts(language)
    assert en.keys() == other.keys()
    for key in en:
        assert set(re.findall(r"\{\w+\}", en[key])) == set(re.findall(r"\{\w+\}", other[key])), key


def test_every_setting_has_a_label():
    sections = {"location": "Location", "surfaces": "Surface", "panel": "Panel",
                "inverter": "Inverter", "losses": "Losses", "household": "Household",
                "battery": "Battery", "tariff": "Tariff", "peak_fee": "PeakFee",
                "finance": "Finance", "uncertainty": "Uncertainty", "obstacles": "Tree"}
    for section, name in sections.items():
        for f in fields(getattr(project_module, name)):
            if f.name != "name":
                assert text(f"field.{section}.{f.name}")
    for key in texts("en"):
        if key.startswith("term_"):
            assert text("about_" + key.removeprefix("term_"))


def test_numbers_follow_the_language():
    assert number(1234.5, "en", 1) == "1,234.5" and number(-1234.5, "sv", 1) == "−1\u00a0234,5"
    assert number(-0.3) == "0"
    assert percent(0.256, "sv") == "26\u00a0%"
    assert money(1234, "SEK", "sv") == "1\u00a0234\u00a0kr" and money(5, "EUR") == "5\u00a0EUR"


def test_messages_can_be_translated():
    [warning] = check_project(with_value(PROJECT, "surfaces[0].azimuth_deg", 0))
    assert "faces north" in warning and "vetter mot norr" in translate(warning, "sv")
    error = WeatherError(Message("error_pvgis"), " Extra.")
    assert str(error) == "PVGIS could not be reached. Try again later. Extra."
    assert "kunde inte nås" in translate(error, "sv")
    assert translate(ProjectError("plain"), "sv") == "plain"


def test_changing_one_value():
    changed = with_value(PROJECT, "surfaces[0].gap_m", 0.05)
    assert changed.surfaces[0].gap_m == 0.05 and PROJECT.surfaces[0].gap_m == 0.02
    assert changed.source_of("surfaces[0].gap_m") == "user"
    assert with_value(PROJECT, "price_year", 2024).price_year == 2024


@pytest.mark.parametrize("language", LANGUAGES)
def test_verdict_in_words(result, language):
    kind, headline, reasons = verdict_lines(result, language)
    assert kind == text(result.verdict.kind, language) and "%" in headline and len(reasons) == 7


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_chart_draws(result, language):
    done = result.simulated
    for figure, table in (
            charts.monthly_chart(result, language), charts.loss_chart(done, language),
            charts.period_chart(result, dt.date(2022, 6, 20), 7, language),
            charts.cash_chart(result, language), charts.outcome_chart(result, language),
            charts.production_chart(done, language), charts.energy_chart(done, language),
            charts.effect_chart(result, language),
            charts.heat_chart(done, language), charts.layout_chart(done, 0, language),
            charts.sun_chart(done.project, 6, language),
            charts.compare_chart([result, result], language)):
        assert figure.to_json() and len(table)


def test_monthly_chart_adds_up(result):
    _, table = charts.monthly_chart(result)
    used, sold, bought = table.sum()
    assert used == pytest.approx(result.value.self_used_kwh[0], rel=0.01)
    assert sold == pytest.approx(result.value.exported_kwh[0], rel=0.01)
    assert bought == pytest.approx(result.value.imported_kwh[0], rel=0.01)


def test_loss_chart_adds_up(result):
    _, table = charts.loss_chart(result.simulated)
    assert table["kWh"].iloc[:-1].sum() == pytest.approx(table["kWh"].iloc[-1], abs=1)


def test_a_week_has_the_right_hours(result):
    _, table = charts.period_chart(result, dt.date(2022, 3, 21), 7)  # the clock changes
    assert len(table) == 7 * 24 - 1


def test_house_lies_under_the_panels():
    on_ground = PROJECT.surfaces[0]
    assert house_mesh(PROJECT, on_ground) is None
    roof = replace(on_ground, z_m=3.0, roof_width_m=12, roof_length_m=6)
    house = house_mesh(PROJECT, roof)
    assert house.vertices[:, 2].min() == 0 and 2.5 < house.vertices[4:, 2].min() < 3
    assert (house.vertices[:, 0].max() - house.vertices[:, 0].min()) == pytest.approx(12)


def test_every_text_in_the_code_exists():
    known = texts("en")
    for file in Path(project_module.__file__).parent.rglob("*.py"):
        for key in re.findall(r'(?:Message|\btext|\bt|\bsay)\(\s*"(\w+)"', file.read_text("utf-8")):
            assert key in known, f"{file.name}: {key}"


def test_messages_can_be_copied_and_hold_others():
    error = Message("error_range", name="kwp", where=Message("for_surface", name="A"), value=0.5,
                    allowed=(Message("above", limit=1.0), Message("at_most", limit=1500.0)))
    assert error == 'kwp for surface "A" is 0.5, but must be above 1 and at most 1,500.'
    copied = pickle.loads(pickle.dumps(error))
    assert translate(copied, "sv") == (
        'kwp för ytan "A" är 0,5, men måste vara över 1 och högst 1\u00a0500.')


@pytest.mark.parametrize("chart", (charts.production_chart, charts.energy_chart))
def test_error_bars_show_the_chosen_spread(result, chart):
    done = result.simulated
    s = monthly_spread(done.production.ac_kwh, "sigma2")
    bars = chart(done, "en", "sigma2")[0].data[-1]
    np.testing.assert_allclose(bars.y, s.mean)
    np.testing.assert_allclose(bars.error_y.array, s.high - s.mean)
    np.testing.assert_allclose(bars.error_y.arrayminus, s.mean - s.low)
    assert chart(done, "en", "none")[0].data[-1].error_y.array is None


def test_outcome_chart_counts_every_outcome(result):
    _, table = charts.outcome_chart(result)
    assert table.iloc[:, 0].sum() == len(result.verdict.outcomes)


@pytest.fixture(scope="module")
def two_roofs():
    """A roof with a pole in front of one end, and a wall that faces east."""
    from test_fit_and_strings import POLE, make

    p = make((POLE,), panel_count=6, rows=1)
    wall = Surface("Wall", 90, 90, panel_count=2, x_m=20)
    done = simulate_production(replace(p, surfaces=(*p.surfaces, wall)), Sources(Weather()),
                               (2021, 2021))
    assert done.production.panel_shading[0].max() > 0.05
    return done


def colours(figure):
    return [t.fillcolor for t in figure.data if t.fill == "toself"]


def bar(figure):
    [found] = [t.marker for t in figure.data if t.marker.showscale]
    return found.cmin, found.cmax


def test_one_scale_for_the_shade_on_all_surfaces(two_roofs):
    figures = [charts.layout_chart(two_roofs, i)[0] for i in (0, 1)]
    assert bar(figures[0]) == bar(figures[1]) == (0, charts.shade_scale([two_roofs]))
    worst = 100 * max(s.max() for s in two_roofs.production.panel_shading)
    assert charts.shade_scale([two_roofs]) == min(x for x in (5, 10, 20, 30, 50, 100) if x >= worst)
    # The same shade has the same colour, whatever else is on the roof.
    assert len(set(colours(figures[1]))) == 1 and colours(figures[1])[0] == charts.SCALE[0]
    # A report that compares designs gives them all the scale of the worst one.
    assert bar(charts.layout_chart(two_roofs, 1, most=100)[0]) == (0, 100)


def test_shade_scale_with_no_shade_and_with_nothing_but_shade(two_roofs):
    def shaded(*shares):
        production = replace(two_roofs.production, panel_shading=(np.array(shares),))
        return replace(two_roofs, production=production)

    assert charts.shade_scale([shaded(0.0, 0.0)]) == 5
    assert charts.shade_scale([shaded(0.05)]) == 5 and charts.shade_scale([shaded(0.051)]) == 10
    assert charts.shade_scale([shaded(0.0), shaded(1.0)]) == 100


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_energy_of_each_panel(two_roofs, language):
    done, total = two_roofs, two_roofs.production.ac_kwh.sum()
    tables, scales = [], set()
    for i in (0, 1):
        figure, table = charts.panel_chart(done, i, language)
        assert figure.to_json() and len(colours(figure)) == len(table) == (6, 2)[i]
        tables.append(table)
        scales.add(bar(figure))
    assert len(scales) == 1 and scales.pop()[1] >= max(t.iloc[:, 0].max() for t in tables)
    kwh, share, average, _ = pd.concat(tables).to_numpy().T
    assert kwh.sum() == pytest.approx(total, abs=1) and share.sum() == pytest.approx(100, abs=0.3)
    assert average.mean() == pytest.approx(100, abs=0.5)

    header, rows = panel_groups(done, language)
    assert [r[0] for r in rows] == ["Roof", "Wall"] and len(header) == len(rows[0])
    weakest = weakest_panel(done, language)
    place = int(np.argmin(np.concatenate(done.production.panel_kwh)))
    name, number_ = ("Roof", place + 1) if place < 6 else ("Wall", place - 5)
    assert name in weakest and f" {number_} " in weakest


def test_panels_that_all_give_the_same(result):
    done = simulate_production(PROJECT, Sources(Weather()), (2021, 2021))
    assert weakest_panel(done) == text("panels_alike")
    assert panel_groups(result.simulated) is None  # with one surface there is nothing to compare


def test_the_panels_are_in_the_report(result, two_roofs):
    html = report_html([two_roofs])
    assert text("tab_panels") in html and html.count(escape(text("chart_panels", name="Wall"))) == 1
    assert text("tab_panels") in report_html([result])


def test_designs_in_one_report_share_the_scales(result, two_roofs):
    """The shade of a design next to a darker one has the colours of the darker one's scale."""
    def ends(html, title):
        return set(re.findall(r'"cmax":\s*([\d.]+),(?:(?!"cmax").)*?"text":\s*"' + title, html))

    clear = replace(two_roofs, production=replace(
        two_roofs.production, panel_kwh=tuple(k / 3 for k in two_roofs.production.panel_kwh),
        panel_shading=tuple(0 * s for s in two_roofs.production.panel_shading)))
    html = report_html([clear, two_roofs])
    assert html.count(escape(text("chart_layout", name="Wall"))) == 2
    assert ends(html, text("shade_loss")) == {str(charts.shade_scale([two_roofs]))}
    assert len(ends(html, text("kwh_a_year"))) == 1


def test_the_payback_label_stays_clear_of_the_line():
    """The line comes from below on the left and leaves above on the right."""
    for cost, place in ((60_000, "bottom right"), (110_000, "top left")):
        project = replace(PROJECT, finance=Finance(installed_cost=cost))
        done = analyse(project, Sources(Weather()), (2021, 2022), today=TODAY)
        figure, _ = charts.cash_chart(done)
        [label] = [t for t in figure.data if t.mode == "markers+text"]
        assert label.textposition == place, done.flow.payback_years()
