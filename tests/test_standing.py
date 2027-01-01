"""Buildings, trees and the house stand on the ground, on every side (SH-16)."""

from dataclasses import replace

import numpy as np
import pytest
import shapely
from conftest import VALLEY, valley

from pvviability.elevation import Ground, Heights, ground_near
from pvviability.project import (
    Building, Location, Project, RoofPart, Shape, Surface, Tree, with_value, without)
from pvviability.scene import footed, obstacle_mesh
from pvviability.standing import base_of, follow, restore_heights, set_heights

STOCKHOLM = Location(59.33, 18.07)
L_SHAPE = ((0, 0), (14, 0), (14, 6), (6, 6), (6, 12), (0, 12))
SLOPES = [Ground(0.4 * np.sin(a) * k, 0.4 * np.cos(a) * k)
          for k in (0.1, 1.0) for a in np.radians(range(0, 360, 45))]


def hollow() -> Ground:
    """Return a bowl 6 m deep around x = 200 m, so that the middle is lower than the edges."""
    line = np.arange(-300.0, 301, 10)
    x, y = np.meshgrid(line, line)
    return Ground(0, 0, Heights(line, -6 * np.exp(-((x - 200) ** 2 + y**2) / 200)))


THINGS = {
    "box": Building("Box", 200, 0, 20, 12, 6, rotation_deg=30),
    "shape": Shape("Shape", L_SHAPE, 6, x_m=193, y_m=-5, rotation_deg=20),
    "tree": Tree("Tree", 200, 3, 9, 5, 2),
    "house": RoofPart("House", 200, 0, 14, 9, 4, rotation_deg=70)}


def site(thing, **values):
    group = "house" if isinstance(thing, RoofPart) else "obstacles"
    return Project("Test", STOCKHOLM, (Surface("Roof", 30, 180, panel_count=4),),
                   **{group: (thing,)} | values)


@pytest.mark.parametrize("ground", [*SLOPES, hollow()], ids=str)
@pytest.mark.parametrize("kind", THINGS)
def test_nothing_floats(kind, ground):
    project, _ = set_heights(site(THINGS[kind]), ground)
    [thing] = project.house + project.obstacles
    r = np.random.default_rng(0)
    corners = base_of(thing)
    share = r.dirichlet(np.ones(3), 3000)
    under = np.concatenate([corners, np.einsum(
        "ij,ijk->ik", share, corners[r.integers(0, len(corners), (3000, 3))])])
    if kind == "shape":  # corners of an L can span the notch, where nothing stands
        under = under[shapely.contains_xy(shapely.Polygon(corners), *under.T)]
    lowest = ground.at(*under.T).min()
    assert lowest - 0.3 < thing.z_m <= lowest + 0.05


def test_the_drawing_reaches_the_ground_also_where_the_user_left_a_gap():
    ground = hollow()
    for thing in (THINGS["box"], THINGS["shape"]):
        mesh = footed(obstacle_mesh(replace(thing, z_m=2.0)), ground)
        assert mesh.vertices[:, 2].min() <= ground.lowest(base_of(thing))
        assert mesh.vertices[:, 2].max() == pytest.approx(8)


def test_heights_can_be_put_back():
    project = Project("Test", STOCKHOLM, (Surface("Roof", 30, 180, panel_count=4),),
                      house=(RoofPart("House", 0, -10, 10, 8, 3),),
                      obstacles=(Building("Shed", 0, 20, 3, 3, 3), Tree("Oak", 10, 0, 9, 5, 2, z_m=1)))
    project = with_value(project, "obstacles[1].z_m", 1.0)
    slope = Ground(0, -0.1)
    moved, old = set_heights(project, slope)
    assert moved.house[0].z_m == 0.5 and moved.obstacles[0].z_m == -2.2  # at the lowest side
    assert moved.obstacles[1].z_m == 0 and moved.source_of("house[0].z_m") == "data service"
    assert moved.surfaces == project.surfaces
    assert restore_heights(moved, old) == project
    twins = replace(project, obstacles=(project.obstacles[0], replace(project.obstacles[0], z_m=2)))
    assert restore_heights(*set_heights(twins, slope)).obstacles == twins.obstacles
    # What the user has changed or removed since then is left alone.
    later = without(with_value(moved, "obstacles[1].z_m", 5.0), "obstacles", 0)
    back = restore_heights(later, old)
    assert back.house[0].z_m == 0 and back.obstacles[0].z_m == 5.0


def test_undo_also_knows_what_was_added_between_two_presses():
    slope = Ground(0, -0.1)
    first, old = set_heights(site(Building("Shed", 0, 20, 3, 3, 3)), slope)
    more = replace(first, obstacles=(*first.obstacles, Building("Barn", 0, 40, 9, 9, 6, z_m=1)))
    second, old = set_heights(more, slope, old)
    assert [o.z_m for o in second.obstacles] == [-2.2, -4.5]
    assert [o.z_m for o in restore_heights(second, old).obstacles] == [0, 1]


def test_a_height_that_is_only_a_default_never_buries_the_building():
    steep, shed = Ground(0, -0.5), Building("Shed", 0, 0, 12, 8, 5)
    unknown = replace(site(shed), sources={"obstacles[0].height_m": "default"})
    known = site(shed)
    for project, height in ((unknown, 9.0), (known, 5.0)):  # 6 m of drop, and 3 m above that
        moved, old = set_heights(project, steep)
        assert moved.obstacles[0].z_m == -3 and moved.obstacles[0].height_m == height
        assert set_heights(moved, steep)[0].obstacles == moved.obstacles  # a second time changes nothing
        assert restore_heights(moved, old) == project
    house = replace(site(RoofPart("House", 0, 0, 12, 8, 3)),
                    sources={"house[0].wall_height_m": "default"})
    assert set_heights(house, steep)[0].house[0].wall_height_m == 8


def test_what_stands_on_the_roof_stays_there():
    chimney = Building("Chimney", 1, 1, 0.6, 0.6, 1.5, z_m=6)
    project = site(chimney, house=(RoofPart("House", 0, 0, 12, 8, 4),))
    moved = set_heights(project, Ground(0, -0.3))[0]
    assert moved.obstacles[0].z_m - moved.house[0].z_m == pytest.approx(6)


def test_parts_of_one_house_stay_level_with_each_other():
    parts = (RoofPart("Main", 0, 0, 12, 8, 4), RoofPart("Wing", 6.5, 0, 8, 6, 3),
             RoofPart("Garage", 40, 0, 6, 6, 2.5))
    moved, _ = set_heights(site(parts[0], house=parts), Ground(0.2, 0))
    main, wing, garage = (p.z_m for p in moved.house)
    assert main == wing == -0.8 and garage == pytest.approx(7.4)


def test_a_height_from_the_terrain_follows_when_the_object_is_moved():
    slope = Ground(0, -0.1)
    project, _ = set_heights(site(Building("Shed", 0, 20, 3, 3, 3)), slope)
    moved = follow(with_value(project, "obstacles[0].y_m", 40.0), "obstacles[0]", slope)
    assert moved.obstacles[0].z_m == -4.2
    typed = with_value(with_value(project, "obstacles[0].z_m", 1.0), "obstacles[0].y_m", 40.0)
    assert follow(typed, "obstacles[0]", slope).obstacles[0].z_m == 1.0


def test_the_valley_has_no_floating_buildings():
    ground, r = ground_near(valley()[0]), np.random.default_rng(3)
    places = r.uniform(-500, 500, (150, 2))
    many = tuple(Shape(f"S{i}", L_SHAPE, 6, x_m=x, y_m=y, rotation_deg=17 * i)
                 for i, (x, y) in enumerate(places))
    moved, _ = set_heights(Project("Test", VALLEY, (), obstacles=many), ground)
    for o in moved.obstacles:
        corners = base_of(o)
        assert o.z_m <= ground.at(*corners.T).min() + 1e-6


def test_a_chimney_moves_with_its_house():
    chimney = Building("Chimney", 1, 1, 0.6, 0.6, 1.5, z_m=6)
    project = site(chimney, house=(RoofPart("House", 0, 0, 12, 8, 4),))
    moved, old = set_heights(project, Ground(0, -0.3))
    assert moved.house[0].z_m == -1.8 and moved.obstacles[0].z_m == pytest.approx(4.2)
    assert set_heights(moved, Ground(0, -0.3), old)[0] == moved  # a second time changes nothing
    assert restore_heights(moved, old) == project
    # It also follows when the house alone changes its height.
    away = with_value(moved, "house[0].y_m", 0.5)
    after = follow(away, "house[0]", Ground(0, -0.3))
    assert after.obstacles[0].z_m - after.house[0].z_m == pytest.approx(6)


def test_a_chimney_on_a_roof_without_a_drawn_house_stays():
    chimney = Building("Chimney", 0, 1, 0.6, 0.6, 1.5, z_m=5)
    shed = Building("Shed", 30, 0, 4, 4, 3, z_m=5)
    project = replace(site(chimney), obstacles=(chimney, shed), surfaces=(
        Surface("Roof", 30, 180, panel_count=10, rows=2, z_m=3.0),))
    moved, _ = set_heights(project, Ground(0.1, 0))
    assert moved.obstacles[0] == chimney and moved.obstacles[1].z_m == pytest.approx(2.8)
