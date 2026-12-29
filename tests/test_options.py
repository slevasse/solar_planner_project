"""Loan, monthly snow, price-driven battery, growing trees and the search for a direction."""

import math
from dataclasses import replace

import numpy as np
import pytest
from test_balance import check
from test_verdict import CERTAIN, PROJECT, run

from pvviability.analysis import grown, tree_growth
from pvviability.balance import Plan, balance, plan_battery
from pvviability.economics import loan
from pvviability.layout import roof_from_corners
from pvviability.project import (
    Battery, Finance, Losses, ProjectError, Tariff, Tree, check_project)
from pvviability.suggest import best_direction

DAYS = 30
RNG = np.random.default_rng(3)
DAY = np.repeat(np.arange(DAYS), 24)
HOUR = np.tile(np.arange(24), DAYS)
PRICE = 1 + 0.6 * np.sin((HOUR - 11) / 24 * 4 * np.pi) + RNG.normal(0, 0.05, len(DAY))
USE = RNG.uniform(0.2, 1.5, len(DAY))
SUN = np.clip(2 * np.sin((HOUR - 6) / 12 * np.pi), 0, None) * RNG.uniform(0, 1, DAYS)[DAY]
BATTERY = Battery(usable_kwh=8, power_kw=3, min_charge_pct=10, strategy="prices")


def follow(plan, price=PRICE, sun=SUN, use=USE, **options):
    return balance(sun[:, None], use[:, None], 1, BATTERY, plan=plan, **options)


def plan(price=PRICE, sun=SUN, use=USE):
    return plan_battery(price, sun, use, DAY, 1, BATTERY)


def bill(flows, price=PRICE):
    return float(price @ flows.imported[:, 0]) - 0.3 * float(flows.exported.sum())


def test_price_driven_battery_balances_and_keeps_its_limits():
    flows = follow(plan())
    check(flows, SUN[:, None], USE[:, None])
    assert flows.from_grid.sum() > 0
    assert flows.level.min() >= 0.8 - 1e-9 and flows.level.max() <= 8 + 1e-9
    assert (flows.charged + flows.from_grid).max() <= 3 + 1e-9
    anything = Plan(RNG.uniform(-5, 9, len(DAY)), RNG.uniform(size=len(DAY)) < 0.5)
    check(follow(anything), SUN[:, None], USE[:, None])


def test_price_driven_battery_saves_when_prices_vary():
    assert bill(follow(plan())) < 0.97 * bill(follow(None))


def test_price_driven_battery_equals_the_simple_one_at_a_flat_price():
    flat = np.ones(len(DAY))
    np.testing.assert_allclose(follow(plan(flat)).level, follow(None).level)


@pytest.mark.parametrize("changed", ("price", "sun", "use"))
def test_price_driven_battery_never_looks_ahead(changed):
    """BA-5: another tomorrow must not change today."""
    known = {"price": PRICE, "sun": SUN, "use": USE}
    # Prices are known for the whole day, but the use and sun of the day itself are not.
    unknown = DAY >= 15 if changed == "price" else DAY >= 14
    other = known | {changed: np.where(unknown, known[changed][::-1] * 3, known[changed])}
    first, second = plan(**known), plan(**other)
    np.testing.assert_array_equal(first.fill_to[DAY < 15], second.fill_to[DAY < 15])
    np.testing.assert_array_equal(first.hold[DAY < 15], second.hold[DAY < 15])


def test_grid_charging_respects_the_main_fuse():
    flows = follow(plan(), grid_limit_kw=2.0)
    charging = flows.from_grid[:, 0] > 0
    assert charging.any() and flows.imported[charging].max() <= 2 + 1e-9


def test_price_driven_battery_in_the_whole_calculation():
    hourly = replace(PROJECT, battery=Battery(), uncertainty=CERTAIN,
                     tariff=replace(PROJECT.tariff, contract="hourly"))
    simple = run(hourly)
    clever = run(replace(hourly, battery=Battery(strategy="prices")))
    assert clever.value.used_kwh == pytest.approx(simple.value.used_kwh)
    assert clever.value.self_used_kwh <= simple.value.produced_kwh
    assert "charges from the grid" in " ".join(clever.period.notes)


def test_loan_payments():
    project = replace(PROJECT, finance=Finance(150_000, loan_amount=100_000, loan_rate_pct=4,
                                               loan_years=10))
    flow = loan(project)
    assert flow[0] == 100_000 and len(flow) == 26 and (flow[11:] == 0).all()
    assert -flow[1] == pytest.approx(12_329.09, abs=0.01)  # textbook annuity
    free = loan(replace(project, finance=replace(project.finance, loan_rate_pct=0)))
    assert free.sum() == pytest.approx(0) and free[1] == -10_000


def test_loan_at_the_discount_rate_changes_nothing_but_timing():
    plain = run()
    financed = run(replace(PROJECT, finance=replace(
        PROJECT.finance, loan_amount=80_000, loan_rate_pct=4.0, loan_years=15)))
    assert financed.flow.net_present_value == pytest.approx(plain.flow.net_present_value)
    assert financed.flow.cost_per_kwh == pytest.approx(plain.flow.cost_per_kwh)
    assert financed.flow.net[0, 0] == pytest.approx(plain.flow.net[0, 0] + 80_000)
    dear = run(replace(PROJECT, finance=replace(
        PROJECT.finance, loan_amount=80_000, loan_rate_pct=8.0, loan_years=15)))
    assert dear.flow.net_present_value < plain.flow.net_present_value


def test_loan_must_end_within_the_years_counted():
    with pytest.raises(ProjectError, match="loan_years is 30, but must be at least 1 and at most"):
        check_project(replace(PROJECT, finance=replace(
            PROJECT.finance, loan_amount=1, loan_years=30)))


def test_snow_by_month():
    plain = run().simulated.production.monthly()
    same = run(replace(PROJECT, losses=Losses(snow_pct=(2.0,) * 12))).simulated.production
    np.testing.assert_allclose(same.monthly(), plain)
    covered = (94.0, *(0.0,) * 11)
    winter = run(replace(PROJECT, losses=Losses(snow_pct=covered))).simulated.production.monthly()
    assert winter[1] == 0 and winter[6] == pytest.approx(plain[6] * 94 / 92, rel=1e-3)
    with pytest.raises(ProjectError, match="snow_pct"):
        check_project(replace(PROJECT, losses=Losses(snow_pct=(1.0, 2.0))))


def test_growing_trees_take_more_every_year():
    young = Tree("Birch", 0, -8, 5, 3, 2, growth_m_per_year=0.4)
    old = grown(young, 10)
    assert old.height_m == 9 and old.trunk_height_m == 2
    assert old.crown_diameter_m == pytest.approx(3 * 7 / 3)
    a = run(replace(PROJECT, obstacles=(young,), uncertainty=CERTAIN))
    share = tree_growth(a.project, a.simulated.frame)
    assert len(share) == 25 and (np.diff(share) < 0).all() and 0.3 < share[-1] < share[0] < 1
    still = run(replace(PROJECT, obstacles=(replace(young, growth_m_per_year=0.0),),
                        uncertainty=CERTAIN))
    np.testing.assert_allclose(a.flow.produced_kwh[0, 1:],
                               still.flow.produced_kwh[0, 1:] * share, rtol=1e-6)
    assert a.flow.net_present_value < still.flow.net_present_value


def test_best_direction_is_southwards_under_a_clear_sky():
    east = replace(PROJECT, surfaces=(replace(PROJECT.surfaces[0], azimuth_deg=80),))
    steps = []
    best = best_direction(run(east), progress=lambda share, step: steps.append(share))
    assert 150 <= best.azimuth_deg <= 210 and 25 <= best.tilt_deg <= 63
    assert best.saving == max(best.tried.values()) > best.saving_now
    assert steps == sorted(steps) and steps[-1] == 1


def test_best_direction_matches_a_full_calculation():
    a = run(replace(PROJECT, uncertainty=CERTAIN))
    best = best_direction(a)
    assert best.saving_now == pytest.approx(float(a.value.saving[0]), rel=0.005)


@pytest.mark.parametrize("azimuth", (0, 100, 180, 235))
@pytest.mark.parametrize("mirrored", (False, True))
def test_roof_from_a_map(azimuth, mirrored):
    a, metres = math.radians(azimuth), 6_371_000 * math.radians(1)
    out, side = (math.sin(a), math.cos(a)), (math.cos(a), -math.sin(a))
    spots = [(-6, 0), (6, 0), (6, -4), (-6, -4)]  # along the gutter, and out from the house
    if mirrored:
        spots = [(-x, y) for x, y in spots]
    corners = [(59.33 + (x * side[1] + y * out[1]) / metres,
                18.07 + (x * side[0] + y * out[0]) / metres / math.cos(math.radians(59.33)))
               for x, y in spots]
    found, width, depth = roof_from_corners(corners)
    assert math.cos(math.radians(found - azimuth)) == pytest.approx(1, abs=1e-6)
    assert width == pytest.approx(12, rel=1e-3) and depth == pytest.approx(4, rel=1e-3)


def test_unknown_strategy_is_refused():
    with pytest.raises(ProjectError, match="strategy"):
        check_project(replace(PROJECT, battery=Battery(strategy="magic"), tariff=Tariff()))
