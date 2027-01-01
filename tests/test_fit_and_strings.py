from dataclasses import replace

import numpy as np
import pytest
from conftest import clear_sky

from pvviability.layout import check_fit
from pvviability.production import simulate, string_parts, string_power
from pvviability.project import (
    Building, Inverter, Location, Panel, Project, ProjectError, Surface, check_project)

STOCKHOLM = Location(59.33, 18.07)
WEATHER = clear_sky(STOCKHOLM)


def make(obstacles=(), per_panel=False, horizon_deg=None, **surface):
    values = {"name": "Roof", "tilt_deg": 30, "azimuth_deg": 180, "panel_count": 8, "rows": 2,
              "gap_m": 0.0} | surface
    return Project("Test", STOCKHOLM, (Surface(**values),), Panel(length_m=2.0, width_m=1.0),
                   Inverter(per_panel=per_panel), obstacles=obstacles, horizon_deg=horizon_deg)


def fit(**surface):
    p = make(**surface)
    return check_fit(p, p.surfaces[0])


def test_fit_with_edge_margins():
    # 2 rows of 4 need 4 m across and 4 m up the slope, plus 0.5 m on every side.
    exact = fit(roof_width_m=5.0, roof_length_m=5.0, edge_margin_m=0.5)
    assert exact.fits is True
    assert (exact.needed_width_m, exact.needed_length_m) == pytest.approx((5.0, 5.0))
    assert exact.most_panels == 8
    assert fit(roof_width_m=4.9, roof_length_m=5.0, edge_margin_m=0.5).fits is False
    assert fit(roof_width_m=5.0, roof_length_m=4.9, edge_margin_m=0.5).fits is False


def test_most_panels_counts_gaps_and_direction():
    big = {"roof_width_m": 7.2, "roof_length_m": 5.0, "edge_margin_m": 0.5}
    assert fit(**big).most_panels == 12
    assert fit(**big, gap_m=0.1).most_panels == 5   # 5 across, and only 1 row
    assert fit(**big, landscape=True).most_panels == 12  # 3 across, 4 rows


def test_free_standing_rows_are_measured_along_the_ground():
    f = fit(roof_width_m=4, roof_length_m=10, edge_margin_m=0, row_spacing_m=4)
    assert f.needed_length_m == pytest.approx(4 + 2 * np.cos(np.radians(30)))
    assert f.most_panels == 4 * 3  # rows start at 0, 4 and 8 m


def test_a_roof_too_small_for_any_panel():
    assert fit(roof_width_m=0.8, roof_length_m=1.0).most_panels == 0


@pytest.mark.parametrize("known", [{}, {"roof_width_m": 5.0}, {"roof_length_m": 5.0}])
def test_fit_is_not_checked_without_both_sizes(known):
    assert fit(**known).fits is None


def test_a_roof_that_is_too_small_gives_a_warning():
    assert any("8 panels" in w and "at most" in w
               for w in check_project(make(roof_width_m=3.0, roof_length_m=5.0)))
    assert check_project(make()) == []


@pytest.mark.parametrize("change, field", [
    ({"roof_width_m": 0}, "roof_width_m"), ({"edge_margin_m": -1}, "edge_margin_m")])
def test_impossible_roof_rejected(change, field):
    with pytest.raises(ProjectError, match=field):
        check_project(make(**change))


def test_string_power_bypasses_weak_panels_when_that_pays():
    panels = np.array([[4, 4, 4, 1], [4, 3, 3, 3], [2, 2, 2, 2], [1, 0, 0, 0], [0, 0, 0, 0]]).T
    assert string_power(panels).tolist() == [12, 12, 8, 1, 0]


def test_shade_on_part_of_a_string_costs_extra():
    pole = Building("Pole", 0, -4, length_m=1, width_m=1, height_m=8)
    string, single = (simulate(make((pole,), per_panel), WEATHER) for per_panel in (False, True))
    assert string.ac_kwh.sum() < single.ac_kwh.sum()
    assert string.stages_kwh["strings"] < string.stages_kwh["temperature"]
    assert single.stages_kwh["strings"] == pytest.approx(single.stages_kwh["temperature"])


def test_even_shade_costs_nothing_extra():
    s = simulate(make(horizon_deg=(10.0,)), WEATHER).stages_kwh
    assert s["shading"] < s["sunlight"]
    assert s["strings"] == pytest.approx(s["temperature"])


def test_what_each_panel_of_a_string_gives():
    panels = np.array([[4, 4, 4, 1], [4, 3, 3, 3], [2, 2, 2, 2], [1, 0, 0, 0], [0, 0, 0, 0]]).T
    given, _ = string_parts(panels)
    # The first hour: three panels work at 4 and the weak one is bypassed.
    assert given.T.tolist() == [[4, 4, 4, 0], [3, 3, 3, 3], [2, 2, 2, 2], [1, 0, 0, 0], [0] * 4]


def test_a_string_without_each_of_its_panels():
    panels = np.random.default_rng(3).choice([0, 0.5, 1, 2, 2.1, 5], (7, 400))
    given, without = string_parts(panels)
    np.testing.assert_allclose(given.sum(axis=0), string_power(panels))
    for i in range(len(panels)):
        np.testing.assert_allclose(without[i], string_power(np.delete(panels, i, axis=0)))
    assert string_parts(panels[:1])[1].tolist() == [[0] * 400]


POLE = Building("Pole", 0, -4, length_m=1, width_m=1, height_m=8)


@pytest.mark.parametrize("per_panel", [False, True])
@pytest.mark.parametrize("obstacles", [(), (POLE,)])
def test_the_panels_together_give_the_whole_production(per_panel, obstacles):
    p = make(obstacles, per_panel)
    small = Surface("Wall", 90, 90, panel_count=1, x_m=20)
    p = replace(p, surfaces=(*p.surfaces, small), inverter=replace(p.inverter, ac_rating_kw=2.0))
    done = simulate(p, WEATHER)
    assert [len(k) for k in done.panel_kwh] == [8, 1] == [len(k) for k in done.panel_needed_kwh]
    total = sum(k.sum() for k in done.panel_kwh)
    assert total == pytest.approx(done.ac_kwh.sum())
    # What the wall adds is what is missing without it. The inverter limits both.
    alone = simulate(replace(p, surfaces=p.surfaces[:1]), WEATHER).ac_kwh.sum()
    assert done.panel_needed_kwh[1][0] == pytest.approx(done.ac_kwh.sum() - alone)
    assert done.panel_needed_kwh[1][0] < done.panel_kwh[1][0]  # some would have been cut off
    if not obstacles:
        assert np.ptp(done.panel_kwh[0]) == pytest.approx(0)
    else:
        assert np.ptp(done.panel_kwh[0]) > 10


def test_panel_energy_is_for_an_average_year():
    two = np.concatenate([WEATHER.to_numpy(), WEATHER.to_numpy() * [0.5, 0.5, 1, 1]])
    import pandas as pd
    index = WEATHER.index.append(WEATHER.index + pd.Timedelta(days=365))
    done = simulate(make(), pd.DataFrame(two, index, WEATHER.columns))
    assert done.panel_kwh[0].sum() == pytest.approx(done.ac_kwh.sum() / 2)
