import datetime as dt

import numpy as np
import pandas as pd
import pytest

from pvviability.elevation import Elevation, Ground
from pvviability.localtime import timezone_of, to_local
from pvviability.project import Building, Location, Project, Shape, Surface, Tree
from pvviability.scene import (
    footed, landscape_mesh, obstacle_mesh, panel_cells, shadow, sun_path, triangulate)
from pvviability.shading import sun_directions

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


def test_landscape():
    x, y = (v.ravel() for v in np.meshgrid(np.arange(-5490, 5500, 30.0), np.arange(-5490, 5500, 30.0)))
    cells = Elevation(x, y, 100 + 0.1 * y, 30, "test", "")
    mesh = landscape_mesh(cells)
    assert np.abs(mesh.vertices[:, :2]).max() == pytest.approx(5000)
    assert mesh.vertices[:, 2] == pytest.approx(0.1 * mesh.vertices[:, 1], abs=2)
    assert len(mesh.triangles) < 25_000  # still turns smoothly in the browser
    assert mesh.triangles.max() == len(mesh.vertices) - 1
