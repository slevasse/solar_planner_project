import datetime as dt

import numpy as np
import pandas as pd
import pytest
from conftest import VALLEY, valley

from pvviability.elevation import Elevation, Ground, ground_near, horizon_from
from pvviability.localtime import timezone_of, to_local
from pvviability.project import (
    Building, Forest, Location, Project, RoofPart, Shape, Surface, Tree)
from pvviability.scene import (
    contour_step, footed, land_in_sun, landscape, obstacle_mesh, panel_cells, shadow, sun_path,
    triangulate)
from pvviability.shading import behind_terrain, sun_directions

STOCKHOLM = Location(59.33, 18.07)
BOX = Building("Box", 0, 0, length_m=2, width_m=4, height_m=3)


def area(points, triangles):
    a, b, c = (np.asarray(points, dtype=float)[np.asarray(triangles)[:, i]] for i in range(3))
    cross = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    return np.abs(cross).sum() / 2


def test_timezone_and_daylight_saving():
    assert timezone_of(STOCKHOLM) == "Europe/Stockholm"
    assert timezone_of(Location(37.39, -5.98)) == "Europe/Madrid"
    assert timezone_of(Location(57.0, 19.8)).startswith(("Europe/", "Etc/"))  # at sea
    # On 26 March 2023 the clock went from 02:00 to 03:00.
    index = pd.date_range("2023-03-26 00:10", periods=2, freq="h", tz="UTC")
    assert [t.hour for t in to_local(index, STOCKHOLM)] == [1, 3]


@pytest.mark.parametrize("outline, size", [
    (((0, 0), (4, 0), (4, 2), (0, 2)), 8),
    (((0, 0), (0, 2), (4, 2), (4, 0)), 8),                           # clockwise
    (((0, 0), (4, 0), (4, 2), (2, 2), (2, 6), (0, 6)), 16),          # L-shape
    (((0, 0), (6, 0), (6, 4), (4, 4), (4, 1), (2, 1), (2, 4), (0, 4)), 18)])  # U-shape
def test_outlines_are_filled_exactly(outline, size):
    triangles = triangulate(outline)
    assert len(triangles) == len(outline) - 2
    assert area(outline, triangles) == pytest.approx(size)


def test_box_mesh():
    m = obstacle_mesh(Building("Box", 10, 20, 2, 4, 3, z_m=1, rotation_deg=90))
    assert m.vertices.min(axis=0) == pytest.approx([9, 18, 1])
    assert m.vertices.max(axis=0) == pytest.approx([11, 22, 4])


def test_tree_mesh_has_the_right_size():
    m = obstacle_mesh(Tree("Oak", 0, 0, height_m=12, crown_diameter_m=6, trunk_height_m=4))
    assert m.vertices.min(axis=0) == pytest.approx([-3, -3, 0], abs=0.05)
    assert m.vertices.max(axis=0) == pytest.approx([3, 3, 12], abs=0.05)


def test_shadow_falls_away_from_the_sun():
    points = shadow(obstacle_mesh(BOX), azimuth_deg=180, elevation_deg=45)
    assert points[:, 1].max() == pytest.approx(1 + 3)   # north of the box
    assert points[:, 1].min() == pytest.approx(-1)
    assert np.ptp(points[:, 2]) == 0


def test_sun_path_covers_the_local_day():
    path = sun_path(STOCKHOLM, dt.date(2023, 6, 21), minutes=15)
    assert (path.elevation > 0).all()
    assert str(path.index.tz) == "Europe/Stockholm"
    assert path.index[0].hour == 3 and path.index[-1].hour == 21
    assert path.elevation.idxmax().hour in (12, 13)
    assert len(sun_path(Location(67.86, 20.23), dt.date(2023, 12, 21), 15)) == 0


def test_panel_cells_show_partial_shade():
    # A wall covers the west half of the panel when the sun is due south.
    wall = Building("Wall", -5, -3, length_m=1, width_m=10, height_m=20)
    p = Project("Test", STOCKHOLM, (Surface("Roof", 35, 180, panel_count=1),), obstacles=(wall,))
    sun = pd.DataFrame({"azimuth": [180.0, 0.0], "elevation": [40.0, 5.0]},
                       index=pd.DatetimeIndex(["2023-06-21 11:00", "2023-06-21 23:00"], tz="UTC"))
    cells = panel_cells(p, p.surfaces[0], sun)
    middle = cells.corners.mean(axis=1)
    assert (cells.lit[middle[:, 0] < 0, 0] == 0).all()
    assert (cells.lit[middle[:, 0] > 0, 0] == 1).all()
    assert (cells.lit[:, 1] == 0).all()  # the sun is behind the panel


def test_figure():
    pytest.importorskip("plotly")
    from pvviability.scene_figure import scene_figure
    shed = Shape("Shed", ((0, 0), (4, 0), (4, 2), (2, 2), (2, 6), (0, 6)), 3, x_m=8,
                 transparency_pct=50)
    p = Project("Test", STOCKHOLM, (Surface("Roof", 35, 180, panel_count=4, z_m=3),),
                obstacles=(BOX, Tree("Oak", -8, -8, 9, 5, 3), shed),
                horizon_deg=(0.0, 5.0, 10.0, 5.0))
    fig = scene_figure(p, dt.date(2023, 6, 21))
    names = {trace.name for trace in fig.data}
    assert {"Box", "Oak", "Shed", "Terrain", "Sun", "North"} <= names
    shed_trace = next(t for t in fig.data if t.name == "Shed")
    box_trace = next(t for t in fig.data if t.name == "Box")
    assert shed_trace.opacity < box_trace.opacity
    assert len(fig.frames) == len(fig.layout.sliders[0].steps) > 60


# On sloping ground (VI-19)


def test_shadows_lie_on_the_sloping_ground():
    ground, mesh = Ground(0.05, -0.1), obstacle_mesh(BOX)
    points = shadow(mesh, 200, 35, ground)
    assert points[:, 2] == pytest.approx(ground.at(points[:, 0], points[:, 1]))
    assert shadow(mesh, 200, 35, ground, 0.02)[:, 2] == pytest.approx(
        ground.at(*shadow(mesh, 200, 35, ground, 0.02)[:, :2].T) + 0.02)
    # Every point moved along the ray to the sun, or stayed because it is not above the ground.
    way = mesh.vertices - points
    above = mesh.vertices[:, 2] > ground.at(*mesh.vertices[:, :2].T) + 1e-9
    sun = sun_directions(200, 35)[0]
    assert np.cross(way[above], sun) == pytest.approx(0, abs=1e-9)
    # Uphill shadows are shorter: the ground rises 10% to the north.
    flat = shadow(mesh, 180, 30)[:, 1].max()
    assert shadow(mesh, 180, 30, Ground(0, 0.1))[:, 1].max() < flat < shadow(
        mesh, 180, 30, Ground(0, -0.1))[:, 1].max()


def test_a_slope_that_faces_away_from_the_sun_gives_no_endless_shadows():
    points = shadow(obstacle_mesh(BOX), 180, 5, Ground(0, -0.5))
    assert np.isfinite(points).all() and points[:, 1].max() < 100


def test_walls_reach_down_to_the_sloping_ground():
    ground = Ground(0, -0.2)
    low = footed(obstacle_mesh(BOX), ground)
    assert low.vertices[:, 2].min() == pytest.approx(ground.at(0, 1))
    assert low.vertices[:, 2].max() == 3
    assert (low.vertices[:, 2] <= obstacle_mesh(BOX).vertices[:, 2]).all()
    assert footed(obstacle_mesh(BOX), Ground(0, 0)).vertices.tolist() == obstacle_mesh(
        BOX).vertices.tolist()


# The land around the site (VI-19, VI-20, VI-21)


def plain(rise=lambda x, y: 0 * x):
    """Return made-up land at 1,000 m, with more where rise says so."""
    parts = []
    for reach, cell in ((5500, 30.0), (20_000, 240.0)):
        line = np.arange(-reach, reach + 1, cell)
        x, y = (v.ravel() for v in np.meshgrid(line, line))
        parts.append(Elevation(x, y, 1000.0 + rise(x, y), cell, "test", ""))
    return parts


@pytest.mark.parametrize("reach", (5000, 10_000, 20_000))
def test_landscape_heights_are_above_sea_level(reach):
    land = landscape(*plain(lambda x, y: 0.02 * x - 0.01 * y), reach)
    assert land.height_m.shape == (101, 101) and land.line_m[[0, -1]].tolist() == [-reach, reach]
    x, y = np.meshgrid(land.line_m, land.line_m)
    assert land.height_m[1:-1, 1:-1] == pytest.approx(
        (1000 + 0.02 * x - 0.01 * y)[1:-1, 1:-1], abs=6)


def test_a_mountain_throws_its_shadow_away_from_the_sun():
    tower = plain(lambda x, y: 500.0 * ((np.abs(x) <= 200) & (np.abs(y) <= 200)))
    land = landscape(*tower, 5000)
    end = 200 + 500 / np.tan(np.radians(20))  # 1,574 m
    x, y = np.meshgrid(land.line_m, land.line_m)
    for azimuth in (180, 90, 225):
        lit = land_in_sun(land, azimuth, 20)
        away = -np.sin(np.radians(azimuth)) * x - np.cos(np.radians(azimuth)) * y
        across = np.cos(np.radians(azimuth)) * x - np.sin(np.radians(azimuth)) * y
        shade = (np.abs(across) < 90) & (away > 350)
        assert not lit[shade & (away < end - 120)].any()
        assert lit[shade & (away > end + 220)].all()
        assert lit[(np.abs(across) > 450) | (away < -450)].all()


def test_mountains_outside_the_picture_throw_shade_into_it():
    ridge = plain(lambda x, y: 1500.0 * ((y > -9000) & (y < -8000)))
    land = landscape(*ridge, 5000)
    lit = land_in_sun(land, 180, 10)[:, 50]
    end = -8240 + 1500 / np.tan(np.radians(10))  # from the last high cell to 267 m north
    assert not lit[land.line_m < end - 250].any() and lit[land.line_m > end + 250].all()
    assert land_in_sun(landscape(*ridge, 5000, 6000), 180, 10).all()  # too far away to count


def test_the_landscape_agrees_with_the_horizon_at_the_house():
    heights = horizon_from(*valley())
    project = Project("Test", VALLEY, (), horizon_deg=heights)
    land, checked = landscape(*valley(), 5000), 0
    for day in (dt.date(2026, 3, 20), dt.date(2026, 6, 21), dt.date(2026, 12, 21)):
        sun = sun_path(VALLEY, day)
        edge = np.interp(sun.azimuth, np.arange(len(heights)) * 360 / len(heights), heights,
                         period=360)
        for hidden, azimuth, elevation, top in zip(
                behind_terrain(project, sun), sun.azimuth, sun.elevation, edge):
            if abs(elevation - top) > 1.5:
                assert land_in_sun(land, azimuth, elevation)[50, 50] != hidden
                checked += 1
    assert checked > 90


@pytest.mark.parametrize("low, high, steps", [
    (500, 2500, (100, 500)), (3, 43, (5, 20)), (10, 10, (5, 20)), (0, 8000, (500, 2000))])
def test_contour_lines(low, high, steps):
    assert contour_step(low, high) == steps


@pytest.mark.parametrize("far", [120, 250, 450])
def test_shadows_lie_on_the_drawn_ground_and_not_under_it(far):
    """The drawn ground is flat between its points, so it can stand higher than the real one."""
    import shapely

    from pvviability.scene_figure import preview_figure
    from pvviability.standing import set_heights

    ground, random = ground_near(valley()[0]), np.random.default_rng(2)
    turn, away = random.uniform(0, 2 * np.pi, 60), np.sqrt(random.uniform(25**2, far**2, 60))
    many = tuple(Building(f"B{i}", float(d * np.sin(t)), float(d * np.cos(t)), 12, 9, 7,
                          rotation_deg=float(20 * i % 180)) for i, (t, d) in enumerate(zip(turn, away)))
    forest = Forest("Wood", ((0, 0), (90, 10), (80, 90), (10, 70)), x_m=0.3 * far, y_m=0.3 * far)
    project = Project("Valley", VALLEY, (), house=(RoofPart("House", 0, 0, 12, 9, 5),),
                      obstacles=(*many, forest))
    figure = preview_figure(set_heights(project, ground)[0],
                            pd.Timestamp("2026-06-21 16:00", tz="Europe/Paris"), ground=ground)
    points = random.uniform(-far - 40, far + 40, (30_000, 2))

    def highest(traces):
        found = np.full(len(points), -np.inf)
        for trace in traces:
            corners = np.column_stack([trace.x, trace.y, trace.z]).astype(float)[
                np.column_stack([trace.i, trace.j, trace.k])]
            at, which = shapely.STRtree(shapely.polygons(corners[..., :2])).query(
                shapely.points(points), predicate="intersects")
            a, b, c = corners[which].transpose(1, 0, 2)
            twice = np.cross(b - a, c - a)
            fine = np.abs(twice[:, 2]) > 1e-6
            at, a, normal = at[fine], a[fine], twice[fine]
            away = points[at] - a[:, :2]
            z = a[:, 2] - (away * normal[:, :2]).sum(axis=1) / normal[:, 2]
            np.maximum.at(found, at, z)
        return found

    shaded = highest(t for t in figure.data if t.name == "Shadow")
    drawn = highest(t for t in figure.data if t.name == "Ground")
    seen = np.isfinite(shaded) & np.isfinite(drawn)  # a long shadow may leave the picture
    assert seen.sum() > 300
    assert (drawn > shaded)[seen].mean() < 0.01
    assert (shaded[seen] - drawn[seen]).max() < 0.02 * far  # and they do not float
