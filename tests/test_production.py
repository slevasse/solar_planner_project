import dataclasses

import numpy as np
import pandas as pd
import pytest
from conftest import clear_sky

from pvviability.production import (
    ageing_factor, cell_temperature, relative_efficiency, simulate)
from pvviability.project import Inverter, Location, Losses, Panel, Project, Surface

STOCKHOLM = Location(59.33, 18.07)
SOUTH_20_PANELS = Surface("South", 35, 180, panel_count=20)
EAST_10_PANELS = Surface("East", 35, 90, panel_count=10)
WEST_10_PANELS = Surface("West", 35, 270, panel_count=10)
STAGES = ["sunlight", "shading", "reflection", "low_light", "temperature", "strings", "system",
          "inverter", "output"]


def run(location=STOCKHOLM, surfaces=(SOUTH_20_PANELS,), ac_rating_kw=None, weather=None,
        **changes):
    project = Project("Test", location, surfaces, inverter=Inverter(ac_rating_kw=ac_rating_kw))
    project = dataclasses.replace(project, **changes)
    return simulate(project, clear_sky(location) if weather is None else weather)


def test_cell_temperature_matches_noct():
    assert cell_temperature(800, 20, 1, 45) == pytest.approx(45)


def test_relative_efficiency():
    got = relative_efficiency(np.array([0, 100, 200, 1000, 1000.]),
                              np.array([25, 25, 25, 25, 50.]), -0.30)
    assert got == pytest.approx([0, 0.9284, 0.9683, 1.0, 0.925], abs=1e-3)


def test_relative_efficiency_is_never_negative():
    assert (relative_efficiency(np.array([1e-9, 0.01, 1000.]),
                                np.array([25, 25, 500.]), -0.30) >= 0).all()


def test_yearly_total():
    assert run().ac_kwh.sum() == pytest.approx(15836, rel=0.005)


def test_stages_only_fall_and_end_at_output():
    r = run()
    s = r.stages_kwh
    assert list(s) == STAGES
    assert s["low_light"] < s["reflection"] < s["sunlight"]
    assert s["strings"] == pytest.approx(s["temperature"])
    assert s["system"] == pytest.approx(s["strings"] * 0.92)
    assert s["output"] <= s["inverter"] <= s["system"]
    assert s["output"] == pytest.approx(r.ac_kwh.sum())


def test_heat_lowers_production():
    w = clear_sky(STOCKHOLM)
    assert run(weather=w.assign(temp_air=30.0)).ac_kwh.sum() < run(weather=w).ac_kwh.sum()


def test_inverter_limits_power():
    assert run(ac_rating_kw=4.0).ac_kwh.max() == pytest.approx(4.0)


def test_two_surfaces_share_one_inverter():
    r = run(surfaces=(EAST_10_PANELS, WEST_10_PANELS), ac_rating_kw=3.0)
    assert r.ac_kwh.max() <= 3.0


def test_surfaces_add_up_without_a_limit():
    both, east, west = (run(surfaces=s, ac_rating_kw=100).ac_kwh for s in (
        (EAST_10_PANELS, WEST_10_PANELS), (EAST_10_PANELS,), (WEST_10_PANELS,)))
    assert both.to_numpy() == pytest.approx((east + west).to_numpy())


def test_losses_can_be_switched_off():
    s = run(losses=Losses(0, 0, 0, 0), ac_rating_kw=100).stages_kwh
    assert s["system"] == pytest.approx(s["temperature"])


def test_polar_night():
    ac = run(location=Location(67.86, 20.23)).ac_kwh
    assert not ac.isna().any() and (ac >= 0).all()
    assert ac["2023-12-15":"2023-12-25"].sum() == 0


def test_ageing():
    assert ageing_factor(1, Panel()) == pytest.approx(0.99)
    assert ageing_factor(25, Panel()) == pytest.approx(0.894)
    assert ageing_factor(300, Panel()) == 0


def test_yearly_and_monthly_figures_are_averages_over_years():
    dark = clear_sky(STOCKHOLM, 2022) * [0.5, 0.5, 1, 1]
    r = run(weather=pd.concat([dark, clear_sky(STOCKHOLM, 2023)]))
    yearly = r.yearly()
    assert list(yearly.index) == [2022, 2023] and yearly[2022] < yearly[2023]
    assert list(r.monthly().index) == list(range(1, 13))
    assert r.monthly().sum() == pytest.approx(yearly.mean())
    assert r.stages_kwh["output"] == pytest.approx(yearly.mean())


def test_lifetime_applies_ageing():
    r = run()
    lifetime = r.lifetime(Panel())
    assert list(lifetime.index) == list(range(1, 26))
    assert lifetime[25] == pytest.approx(r.yearly().mean() * 0.894)
