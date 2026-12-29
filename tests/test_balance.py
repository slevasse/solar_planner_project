import numpy as np
import pytest

from pvviability.balance import balance
from pvviability.project import Battery

RNG = np.random.default_rng(1)
SUN = np.clip(RNG.normal(1, 2, (3000, 4)), 0, None)
USE = RNG.uniform(0, 2, (3000, 4))


def check(flows, sun, use):
    """VA-6: energy in equals energy out in every step."""
    stored = np.diff(flows.level, axis=0, prepend=flows.level_start[None])
    into = sun + flows.imported
    out = use + flows.exported + flows.curtailed + flows.battery_loss + stored
    np.testing.assert_allclose(into, out, atol=1e-9)


@pytest.mark.parametrize("hours", [1, 0.25])
@pytest.mark.parametrize("limit", [None, 0.5])
def test_every_step_balances(hours, limit):
    battery = Battery(usable_kwh=5, power_kw=2, min_charge_pct=10)
    flows = balance(SUN, USE, hours, battery, export_limit_kw=limit)
    check(flows, SUN, USE)
    assert flows.level.min() >= 0.5 - 1e-9 and flows.level.max() <= 5 + 1e-9
    assert flows.charged.max() <= 2 * hours + 1e-9
    assert flows.discharged.max() <= 2 * hours + 1e-9
    if limit:
        assert flows.exported.max() <= limit * hours + 1e-9 and flows.curtailed.sum() > 0


def test_order_household_battery_export():
    battery = Battery(usable_kwh=2, power_kw=10, round_trip_efficiency_pct=100)
    sun = np.array([[1.0], [4.0], [0.0], [0.0]])
    use = np.array([[2.0], [1.0], [1.5], [1.0]])
    flows = balance(sun, use, 1, battery)
    assert flows.self_used[:, 0].tolist() == [1, 1, 0, 0]
    assert flows.charged[:, 0].tolist() == [0, 2, 0, 0]
    assert flows.exported[:, 0].tolist() == [0, 1, 0, 0]
    assert flows.discharged[:, 0].tolist() == [0, 0, 1.5, 0.5]
    assert flows.imported[:, 0].tolist() == [1, 0, 0, 0.5]


def test_round_trip_losses():
    battery = Battery(usable_kwh=10, power_kw=10, round_trip_efficiency_pct=81)
    flows = balance(np.array([[5.0], [0.0]]), np.array([[0.0], [9.0]]), 1, battery)
    assert flows.discharged[1, 0] == pytest.approx(0.81 * 5)


def test_no_battery_and_no_export_hours():
    allowed = np.arange(len(SUN)) % 2 == 0
    flows = balance(SUN, USE, 1, None, export_allowed=allowed)
    check(flows, SUN, USE)
    assert flows.exported[~allowed].sum() == 0 and flows.curtailed[~allowed].sum() > 0
    assert flows.discharged.sum() == 0
    np.testing.assert_allclose(flows.self_used, np.minimum(SUN, USE))


def test_scenarios_run_side_by_side_as_they_run_alone():
    battery, health = Battery(usable_kwh=5), np.array([1.0, 0.9, 0.8, 0.7])
    together = balance(SUN, USE, 1, battery, health=health)
    for i, h in enumerate(health):
        alone = balance(SUN[:, [i]], USE[:, [i]], 1, battery, health=np.array([h]))
        np.testing.assert_allclose(alone.imported[:, 0], together.imported[:, i])
