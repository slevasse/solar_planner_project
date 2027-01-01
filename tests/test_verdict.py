from itertools import cycle
from dataclasses import replace
import datetime as dt

import numpy as np
import pandas as pd
import pytest
from conftest import clear_sky

from pvviability.analysis import Sources, analyse
from pvviability.project import (
    Battery, Finance, Household, Location, Project, ProjectError, Surface, Tariff, Uncertainty)
from pvviability.weather import WeatherData

PROJECT = Project(
    "Test", Location(59.33, 18.07), (Surface("South", 35, 180, panel_count=20),),
    household=Household(yearly_kwh=8000),
    tariff=Tariff(contract="monthly", energy_price_per_kwh=1.0),
    finance=Finance(installed_cost=150_000))
CERTAIN = Uncertainty(0, 0, 0, 0, weather_years=False)
TODAY = dt.date(2027, 1, 1)
OUTCOMES = (-45985.26847825733, -27223.342751908625, -34041.280997648806)


class Weather:
    """Cloudless years, of which some are darker."""

    calls = 0

    def fetch(self, location, first, last):
        Weather.calls += 1
        frames = [clear_sky(location, y) * [f, f, 1, 1]
                  for y, f in zip(range(first, last + 1), cycle((0.5, 0.45, 0.55)))]
        return WeatherData(pd.concat(frames), "Fake", "db", "2026-12-29T00:00:00+00:00")


def run(project=PROJECT, **kw):
    return analyse(project, Sources(Weather()), (2021, 2023), today=TODAY, **kw)


@pytest.fixture(scope="module")
def result():
    return run()


def test_without_variation_every_outcome_is_the_base_case():
    a = run(replace(PROJECT, uncertainty=CERTAIN))
    np.testing.assert_allclose(a.verdict.outcomes, a.flow.net_present_value[0])
    assert a.verdict.cases["low"] == pytest.approx(a.verdict.cases["high"])


def test_same_seed_gives_the_same_outcomes(result):
    again = run()
    np.testing.assert_array_equal(result.verdict.outcomes, again.verdict.outcomes)
    other = run(replace(PROJECT, uncertainty=Uncertainty(seed=2)))
    assert not np.array_equal(result.verdict.outcomes, other.verdict.outcomes)


def test_cash_band_surrounds_the_middle_outcomes(result):
    v, last = result.verdict, PROJECT.finance.years
    assert v.cash_low.shape == v.cash_high.shape == (last + 1,)
    assert (v.cash_low < v.cash_high).all()
    assert v.cash_high[-1] - v.cash_low[-1] > v.cash_high[0] - v.cash_low[0]
    base = np.cumsum(result.flow.net[0])
    assert v.cash_low[-1] < base[-1] < v.cash_high[-1]


def test_cash_band_without_variation_is_the_base_case():
    a = run(replace(PROJECT, uncertainty=CERTAIN))
    for band in (a.verdict.cash_low, a.verdict.cash_high):
        np.testing.assert_allclose(band, np.cumsum(a.flow.net[0]))


def test_outcomes_have_not_changed(result):
    """The same seed gave these before the band was added."""
    np.testing.assert_allclose(result.verdict.outcomes[:3], OUTCOMES, rtol=1e-9)


def test_outcomes_lie_around_the_base_case(result):
    v = result.verdict
    assert len(v.outcomes) == 1000
    assert v.cases["low"] < v.outcomes.min() < v.cases["base"] < v.outcomes.max() < v.cases["high"]
    assert np.median(v.outcomes) == pytest.approx(v.cases["base"], abs=0.3 * v.outcomes.std())
    assert v.cases["base"] == pytest.approx(result.flow.net_present_value[0])


@pytest.mark.parametrize("cost, kind", [
    (30_000, "worth_it"), (500_000, "not_worth_it")])
def test_kinds(cost, kind):
    assert run(replace(PROJECT, finance=Finance(installed_cost=cost))).verdict.kind == kind


def test_break_even_cost(result):
    limit = result.verdict.break_even_cost
    at_limit = run(replace(PROJECT, finance=Finance(installed_cost=limit)))
    assert at_limit.flow.net_present_value[0] == pytest.approx(0, abs=2)
    assert at_limit.verdict.kind in ("marginal", "not_worth_it")  # about half of the outcomes
    assert 0.35 < at_limit.verdict.share_positive < 0.65


def test_effects_are_ranked_and_point_the_right_way(result):
    effects = {e.name: e for e in result.verdict.effects}
    sizes = [e.size for e in result.verdict.effects]
    assert sizes == sorted(sizes, reverse=True) and len(effects) == 4
    assert effects["cost"].low > effects["cost"].high
    assert effects["production"].low < effects["production"].high
    assert effects["price_growth"].low < effects["price_growth"].high


def test_battery_adds_its_own_return():
    a = run(replace(PROJECT, battery=Battery(), finance=Finance(
        installed_cost=150_000, battery_cost=50_000)))
    alone = run()
    np.testing.assert_allclose(a.solar_flow.net, alone.flow.net, rtol=1e-9)
    np.testing.assert_allclose(a.battery_flow.net + a.solar_flow.net, a.flow.net)
    assert a.value.self_used_kwh[0] > alone.value.self_used_kwh[0]
    # Half of 97% of the battery cost is deducted. Both deductions fit under the limit.
    assert a.battery_flow.net[0, 0] == pytest.approx(-(50_000 - 24_250))


def test_missing_sections_and_progress():
    with pytest.raises(ProjectError, match="finance"):
        run(replace(PROJECT, finance=None))
    steps = []
    run(progress=lambda share, step: steps.append((share, step)))
    assert steps[-1] == (1.0, "done") and steps == sorted(steps)


def test_old_rules_are_mentioned():
    a = analyse(PROJECT, Sources(Weather()), (2021, 2023), today=dt.date(2029, 1, 1))
    assert any("12 months" in w for w in a.warnings)


def test_other_countries_use_only_what_the_user_enters():
    project = replace(PROJECT, country="other", location=Location(48.14, 11.58), tariff=replace(
        PROJECT.tariff, vat_pct=19, energy_tax_per_kwh=0.0))
    a = run(project)
    assert a.rules is None and a.flow.net[0, 0] == -150_000
    with pytest.raises(ProjectError, match="vat_pct"):
        run(replace(project, tariff=PROJECT.tariff))
