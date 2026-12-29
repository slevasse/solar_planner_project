import time

import numpy as np
import pytest
from conftest import clear_sky

from pvviability.production import simulate
from pvviability.project import Building, Location, Project, Surface, Tree

STOCKHOLM = Location(59.33, 18.07)
WEATHER = clear_sky(STOCKHOLM)


def run(*obstacles, horizon_deg=None, **surface):
    values = {"name": "Roof", "tilt_deg": 35, "azimuth_deg": 180, "panel_count": 6} | surface
    project = Project("Test", STOCKHOLM, (Surface(**values),), obstacles=obstacles,
                      horizon_deg=horizon_deg)
    return simulate(project, WEATHER)


def wall(y, pct=0.0, height=6):
    return Building("Wall", 0, y, length_m=1, width_m=30, height_m=height, transparency_pct=pct)


def total(result):
    return result.ac_kwh.sum()


def test_transparent_obstacle_and_flat_horizon_change_nothing():
    open_site = run()
    for shaded in (run(wall(-8, 100)), run(horizon_deg=(0.0,))):
        assert shaded.ac_kwh.to_numpy() == pytest.approx(open_site.ac_kwh.to_numpy(), abs=1e-6)
        assert shaded.stages_kwh["shading"] == pytest.approx(shaded.stages_kwh["sunlight"])


def test_wall_to_the_south_costs_most_in_winter():
    kept = run(wall(-8)).monthly() / run().monthly()
    assert kept[12] < 0.3 and kept[6] > 0.85


def test_wall_to_the_north_costs_little():
    assert 0.97 < total(run(wall(8))) / total(run()) <= 1


def test_transparency_lies_between_nothing_and_opaque():
    opaque, half, none = (total(run(wall(-8, pct))) for pct in (0, 50, 100))
    assert opaque < half < none


def test_shading_stage_and_loss_per_panel():
    tree = Tree("Oak", -4, -5, height_m=8, crown_diameter_m=4, trunk_height_m=2)
    r = run(tree, wall(-20))
    s = r.stages_kwh
    assert list(s)[:3] == ["sunlight", "shading", "reflection"]
    assert s["sunlight"] == pytest.approx(run().stages_kwh["sunlight"])
    losses = r.panel_shading[0]
    assert losses.shape == (6,) and (losses > 0).all() and (losses < 1).all()
    assert losses[0] > losses[-1]  # the tree stands in the south-west, near the first panel
    assert losses.mean() == pytest.approx(1 - s["shading"] / s["sunlight"])


def test_panel_shading_without_obstacles_is_zero():
    assert (run().panel_shading[0] == np.zeros(6)).all()


def test_closer_rows_lose_more():
    def rows(spacing):
        return total(run(panel_count=12, rows=3, tilt_deg=30, row_spacing_m=spacing))
    one_plane = total(run(panel_count=12, rows=3, tilt_deg=30))
    assert rows(2.0) < rows(3.0) < rows(8.0) < one_plane


def test_size_in_kwp_keeps_its_power_when_shaded():
    r = run(wall(-8, 100), panel_count=None, kwp=5.0)
    assert total(r) == pytest.approx(total(run(panel_count=None, kwp=5.0)))


def test_qu6_one_year_with_20_panels_and_10_obstacles():
    obstacles = [Tree(f"T{i}", 4 * i - 18, -9, 9, 5, 3) for i in range(5)]
    obstacles += [Building(f"B{i}", 5 * i - 12, -15, 6, 4, 7, rotation_deg=9 * i) for i in range(5)]
    start = time.perf_counter()
    run(*obstacles, panel_count=20, rows=2)
    assert time.perf_counter() - start < 30
