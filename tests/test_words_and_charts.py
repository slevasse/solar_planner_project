import datetime as dt
import pickle
import re
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pytest
from test_verdict import PROJECT, TODAY, Weather

from pvviability import project as project_module
from pvviability.analysis import Sources, analyse
from pvviability.conclusion import verdict_lines
from pvviability.project import (
    Battery, Building, Finance, ProjectError, check_project, with_value)
from pvviability.scene import house_mesh
from pvviability.spread import monthly_spread
from pvviability.weather import WeatherError
from pvviability.words import Message, money, number, percent, text, texts, translate

charts = pytest.importorskip("pvviability.charts")
LANGUAGES = ("en", "sv")


@pytest.fixture(scope="module")
def result():
    project = replace(
        PROJECT, battery=Battery(), finance=Finance(installed_cost=120_000, battery_cost=50_000),
        horizon_deg=(5.0, 0.0, 10.0, 0.0), obstacles=(Building("Barn", 0, -12, 10, 5, 8),))
    return analyse(project, Sources(Weather()), (2021, 2022), today=TODAY)


def test_both_languages_have_the_same_texts():
    en, sv = (texts(x) for x in LANGUAGES)
    assert en.keys() == sv.keys()
    for key in en:
        assert set(re.findall(r"\{\w+\}", en[key])) == set(re.findall(r"\{\w+\}", sv[key])), key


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
