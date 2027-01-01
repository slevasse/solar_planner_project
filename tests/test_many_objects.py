"""Many buildings must not make the tool slow, and must not change a number (UX-13)."""

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from pvviability.house import with_house
from pvviability.project import (
    Building, Location, Project, RoofPart, Shape, Surface, Tree, monthly_transparency)
from pvviability.shading import (
    SKY_STEP_AZIMUTH_DEG, SKY_STEP_ELEVATION_DEG, _crosses_rectangle, _horizon_height, crosses,
    crosses_part, direct_share, free_standing_rows, hidden_by_terrain, sky_share, sun_directions)

STOCKHOLM = Location(59.33, 18.07)
HOUSE = RoofPart("House", 0, 0, 10, 8, 5)
PANELS = Surface("Roof", None, None, panel_count=4, part="House", face="left")
GROUND_ROWS = Surface("Garden", 30, 180, panel_count=6, rows=2, row_spacing_m=3, x_m=12, y_m=-6)


def random_site(seed: int, horizon: bool) -> Project:
    """Return a site with five obstacles of every kind, near and far, high and low."""
    r = np.random.default_rng(seed)

    def place():
        turn, far = r.uniform(0, 2 * np.pi), r.uniform(12, 90)
        return {"x_m": far * np.sin(turn), "y_m": far * np.cos(turn), "z_m": r.uniform(-6, 6)}

    obstacles = []
    for i in range(5):
        obstacles += [
            Building(f"B{i}", length_m=r.uniform(3, 15), width_m=r.uniform(3, 12),
                     height_m=r.uniform(2, 14), rotation_deg=r.uniform(0, 360), **place()),
            Tree(f"T{i}", height_m=r.uniform(5, 20), crown_diameter_m=r.uniform(2, 8),
                 trunk_height_m=1.5, **place()),
            Shape(f"S{i}", ((0, 0), (8, 0), (8, 4), (4, 4), (4, 9), (0, 9)),
                  height_m=r.uniform(2, 14), transparency_pct=r.uniform(0, 60), **place())]
    heights = tuple(r.uniform(0, 35, 48)) if horizon else None
    return with_house(Project("Test", STOCKHOLM, (PANELS, GROUND_ROWS), house=(HOUSE,),
                              obstacles=tuple(obstacles), horizon_deg=heights))


def every_hit(project, points, directions):
    """The plain way: every object against every direction."""
    for o in project.obstacles:
        yield crosses(o, points, directions), monthly_transparency(o)
    for part in project.house:
        yield crosses_part(part, points, directions), (0.0,) * 12
    for corners in free_standing_rows(project):
        yield _crosses_rectangle(corners, points, directions), (0.0,) * 12


def plain_direct(project, points, sun):
    share = np.ones((len(points), len(sun)))
    up = sun.elevation.to_numpy() > 0
    azimuth, elevation = sun.azimuth.to_numpy()[up], sun.elevation.to_numpy()[up]
    seen = np.ones((len(points), up.sum()))
    for hit, transparency in every_hit(project, points, sun_directions(azimuth, elevation)):
        seen *= np.where(hit, np.asarray(transparency)[sun.index.month.to_numpy()[up] - 1], 1)
    if project.horizon_deg is not None:
        seen *= elevation >= _horizon_height(project, azimuth)
    share[:, up] = seen
    return share


def plain_sky(project, points, normal):
    azimuth, elevation = (g.ravel() for g in np.meshgrid(
        np.arange(SKY_STEP_AZIMUTH_DEG / 2, 360, SKY_STEP_AZIMUTH_DEG),
        np.arange(SKY_STEP_ELEVATION_DEG / 2, 90, SKY_STEP_ELEVATION_DEG)))
    directions = sun_directions(azimuth, elevation)
    weight = (directions @ normal).clip(0) * np.cos(np.radians(elevation))
    front = weight > 0
    azimuth, elevation, directions, weight = (
        v[front] for v in (azimuth, elevation, directions, weight))
    sky = np.ones(len(weight))
    if project.horizon_deg is not None:
        sky = ((elevation + 1 - _horizon_height(project, azimuth)) / 2).clip(0, 1)
    result = np.empty((len(points), 12))
    for month in range(12):
        seen = np.ones((len(points), len(weight)))
        for hit, transparency in every_hit(project, points, directions):
            seen[hit] *= transparency[month]
        result[:, month] = seen @ (weight * sky) / weight.sum()
    return result


@pytest.mark.parametrize("horizon", [False, True])
@pytest.mark.parametrize("seed", range(4))
def test_the_fast_way_gives_exactly_the_same_shade(seed, horizon):
    project = random_site(seed, horizon)
    r = np.random.default_rng(seed)
    points = np.column_stack([r.uniform(-4, 4, 20), r.uniform(-4, 4, 20), r.uniform(5, 7, 20)])
    index = pd.date_range("2023-01-01", periods=400, freq="22h", tz="UTC")
    sun = pd.DataFrame({"azimuth": r.uniform(0, 360, 400), "elevation": r.uniform(-5, 60, 400)},
                       index=index)
    plain = plain_direct(project, points, sun)
    np.testing.assert_array_equal(direct_share(project, points, sun), plain)
    assert (plain < 1).any()
    normal = np.array([0, -np.sin(0.5), np.cos(0.5)])
    np.testing.assert_allclose(sky_share(project, points, normal), plain_sky(project, points, normal),
                               rtol=1e-12)


def test_what_lies_behind_the_mountains_is_skipped():
    points = np.array([[0.0, 0.0, 5.0], [3.0, 0.0, 6.0]])
    south = tuple(20.0 if 150 <= 7.5 * i <= 210 else 0.0 for i in range(48))
    project = Project("Test", STOCKHOLM, (), horizon_deg=south)
    shed = Building("Shed", 0, -50, 8, 8, height_m=8)
    assert hidden_by_terrain(project, shed, points)
    assert not hidden_by_terrain(project, replace(shed, height_m=25), points)     # rises above it
    assert not hidden_by_terrain(project, replace(shed, y_m=50), points)          # no mountain there
    assert not hidden_by_terrain(project, replace(shed, x_m=-30, width_m=60), points)  # reaches past
    assert not hidden_by_terrain(project, replace(shed, y_m=-5), points)          # right beside
    assert not hidden_by_terrain(replace(project, horizon_deg=None), shed, points)
    assert hidden_by_terrain(replace(project, horizon_deg=None), replace(shed, height_m=4), points)


def test_many_objects_are_drawn_as_a_few():
    pytest.importorskip("plotly")
    from pvviability.scene_figure import preview_figure

    many = tuple(Building(f"House {i}", 12 * (i % 10) - 60, 12 * (i // 10) + 15, 8, 6, 5)
                 for i in range(60)) + (Tree("Oak", -10, -10, 9, 5, 2),)
    project = Project("Test", STOCKHOLM, (PANELS,), house=(HOUSE,), obstacles=many)
    figure = preview_figure(project, pd.Timestamp("2026-06-21 15:00", tz="Europe/Stockholm"))
    assert len(figure.data) < 15
    named = {str(name) for trace in figure.data if trace.text is not None for name in trace.text}
    assert {"House 0", "House 59"} <= named
