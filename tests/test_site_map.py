"""The map editor without a browser: what it draws, and what it does to the project."""

import tomllib
from dataclasses import replace
from importlib.resources import files
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from conftest import VALLEY, valley

pytest.importorskip("streamlit")
from pvviability.app.site_map import (  # noqa: E402
    answer, apply_change, outline_shapes, revision_of, shadows, shapes)
from pvviability.elevation import Ground, ground_near  # noqa: E402
from pvviability.geo import to_map, to_site  # noqa: E402
from pvviability.shading import crosses, crosses_part, sun_directions  # noqa: E402
from pvviability.outlines import Outline  # noqa: E402
from pvviability.standing import base_of, set_heights  # noqa: E402
from pvviability.project import (  # noqa: E402
    Building, Forest, Household, Location, Project, RoofPart, Shape, Surface, Tree, check_project)

STOCKHOLM = Location(59.33, 18.07)
HOUSE = RoofPart("House", 0, 0, 10, 8, 3, rotation_deg=90)
WING = RoofPart("Wing", 3, -6, 8, 5, 3)
DRAWN = Project(
    "Test", STOCKHOLM,
    (Surface("South", None, None, panel_count=4, part="House", face="right"),
     Surface("West", None, None, panel_count=3, part="Wing", face="left"),
     Surface("Garden", 30, 200, panel_count=6, rows=2, x_m=-20, row_spacing_m=3)),
    house=(HOUSE, WING), household=Household(), goal="energy",
    obstacles=(Building("Shed", 10, 5, 4, 3, 2.5, rotation_deg=20), Tree("Oak", -8, -8, 9, 5, 2),
               Shape("Hedge", ((0, 0), (6, 0), (6, 1), (0, 1)), 2, x_m=5, y_m=-15, rotation_deg=10)))


def change(project, do, corners=(), **values):
    corners = [list(to_map(project.location, x, y)) for x, y in corners]
    return {"revision": revision_of(project), "do": do, "corners": corners} | values


def on_site(project, shape):
    return np.array([to_site(project.location, *c) for c in shape["corners"]])


def shape_of(project, id):
    return next(s for s in shapes(project) if s["id"] == id)


# What is drawn


def test_everything_is_drawn_at_its_place():
    drawn = shapes(DRAWN)
    ids = [s["id"] for s in drawn]
    assert sorted(ids) == sorted(["house[0]", "house[1]", "surfaces[0]", "surfaces[1]",
                                  "surfaces[2]", "obstacles[0]", "obstacles[1]", "obstacles[2]"])
    assert max(map(ids.index, ("house[0]", "house[1]"))) < min(
        ids.index(i) for i in ids if i.startswith("surfaces"))  # panels lie on top
    house = on_site(DRAWN, shape_of(DRAWN, "house[0]"))
    assert house.min(axis=0) == pytest.approx([-5, -4], abs=0.001)
    assert house.max(axis=0) == pytest.approx([5, 4], abs=0.001)
    assert {s["kind"] for s in drawn} == {"house", "surface", "building", "tree", "shape"}
    assert all(s["name"] for s in drawn)


def test_arrows_show_where_the_panels_face():
    for id, azimuth in (("surfaces[0]", 180), ("surfaces[1]", 270), ("surfaces[2]", 200)):
        start, end = (np.array(to_site(STOCKHOLM, *p)) for p in shape_of(DRAWN, id)["arrow"])
        assert np.degrees(np.arctan2(*(end - start))) % 360 == pytest.approx(azimuth, abs=0.01)
    south = on_site(DRAWN, shape_of(DRAWN, "surfaces[0]"))
    assert south[:, 1].min() > -4 and south[:, 1].max() < 0


def test_an_unfinished_project_can_be_drawn():
    empty = Project("New", STOCKHOLM, (Surface("House", None, None),), household=Household())
    assert shapes(empty) == []
    assert shapes(replace(empty, house=(HOUSE,)))[0]["id"] == "house[0]"
    broken = replace(empty, house=(replace(HOUSE, roof="hip", length_m=6),))
    assert [s["id"] for s in shapes(broken)] == ["house[0]"]  # still there to be put right


# Shadows


def test_shadow_length_at_noon():
    pole = replace(DRAWN, house=(), surfaces=DRAWN.surfaces[2:],
                   obstacles=(Building("Pole", 0, 0, 0.1, 0.1, 5),))
    moment = pd.Timestamp("2023-03-21 11:55", tz="Europe/Stockholm")
    drawn = shadows(pole, moment)
    [cast] = [s for s in drawn["shapes"] if s["id"] == "obstacles[0]"]
    reach = max(to_site(STOCKHOLM, *p)[1] for ring in cast["rings"] for p in ring)
    assert reach == pytest.approx(5 / np.tan(np.radians(drawn["elevation"])), rel=0.01)
    assert drawn["azimuth"] == pytest.approx(180, abs=1)


def test_no_shadows_at_night():
    drawn = shadows(DRAWN, pd.Timestamp("2023-03-21 23:00", tz="Europe/Stockholm"))
    assert drawn["shapes"] == [] and drawn["elevation"] < 0


def test_no_shadows_while_the_sun_is_behind_the_mountains():
    moment = pd.Timestamp("2023-06-21 08:00", tz="Europe/Stockholm")
    assert shadows(DRAWN, moment)["hidden"] is False
    drawn = shadows(replace(DRAWN, horizon_deg=(60.0,)), moment)
    assert drawn["hidden"] is True and drawn["shapes"] == [] and drawn["elevation"] > 0


def test_everything_that_stands_casts_a_shadow():
    drawn = shadows(DRAWN, pd.Timestamp("2023-06-21 15:00", tz="Europe/Stockholm"))
    assert {s["id"] for s in drawn["shapes"]} == {
        "house[0]", "house[1]", "obstacles[0]", "obstacles[1]", "obstacles[2]", "surfaces[2]"}
    by_id = {s["id"]: s for s in drawn["shapes"]}
    assert by_id["obstacles[1]"]["strength"] < by_id["obstacles[0]"]["strength"] == 1


# Changes


@pytest.mark.parametrize("kind, group", [
    ("house", "house"), ("building", "obstacles"), ("tree", "obstacles")])
def test_adding_with_one_click(kind, group):
    p = apply_change(DRAWN, change(DRAWN, "add", [(20, 30)], kind=kind), "New one")
    new, i = getattr(p, group)[-1], len(getattr(p, group)) - 1
    assert (new.x_m, new.y_m, new.name) == (20, 30, "New one")
    assert p.source_of(f"{group}[{i}].x_m") == "user"
    height = "wall_height_m" if kind == "house" else "height_m"
    assert getattr(new, height) == {"house": 3, "building": 5, "tree": 8}[kind]
    assert p.source_of(f"{group}[{i}].{height}") == "default"
    if kind == "house":
        assert new.rotation_deg == 90  # like the first part
    assert check_project(p) == check_project(DRAWN)


def test_adding_a_shape():
    corners = [(20, 0), (24, 0), (24, 3), (22, 3), (20, 1)]
    p = apply_change(DRAWN, change(DRAWN, "add", corners, kind="shape"), "Rock")
    assert on_site(p, shape_of(p, "obstacles[3]")) == pytest.approx(np.array(corners), abs=0.01)


def test_names_stay_different():
    p = apply_change(DRAWN, change(DRAWN, "add", [(20, 30)], kind="house"), "House")
    assert p.house[-1].name == "House 2"
    p = apply_change(p, change(p, "add", [(30, 30)], kind="house"), "House")
    assert p.house[-1].name == "House 3"


def test_moving_keeps_the_size():
    house = replace(HOUSE, length_m=10.123456, rotation_deg=33.333)
    p = replace(DRAWN, house=(house, WING))
    corners = on_site(p, shape_of(p, "house[0]")) + [12.5, -3.25]
    moved = apply_change(p, change(p, "move", corners, id="house[0]")).house[0]
    assert moved == replace(house, x_m=12.5, y_m=-3.25)


def test_turning_and_resizing():
    corners = [(-3, -6), (3, -6), (3, 6), (-3, 6)]
    p = apply_change(DRAWN, change(DRAWN, "move", corners, id="obstacles[0]"))
    shed = p.obstacles[0]
    assert (shed.x_m, shed.y_m, shed.length_m, shed.width_m, shed.rotation_deg) == (0, 0, 12, 6, 0)
    assert shed.height_m == 2.5 and p.obstacles[1:] == DRAWN.obstacles[1:]


def test_moving_a_tree_and_its_crown():
    p = apply_change(DRAWN, change(DRAWN, "move", [(1, 2), (4, 2)], id="obstacles[1]"))
    assert (p.obstacles[1].x_m, p.obstacles[1].y_m) == (1, 2)
    assert p.obstacles[1].crown_diameter_m == 6


def test_moving_a_shape_and_one_of_its_corners():
    before = on_site(DRAWN, shape_of(DRAWN, "obstacles[2]"))
    p = apply_change(DRAWN, change(DRAWN, "move", before + [2, 3], id="obstacles[2]"))
    assert p.obstacles[2] == replace(DRAWN.obstacles[2], x_m=7, y_m=-12)
    before[2] += [1, 1]
    p = apply_change(DRAWN, change(DRAWN, "move", before, id="obstacles[2]"))
    assert on_site(p, shape_of(p, "obstacles[2]")) == pytest.approx(before, abs=0.01)
    assert p.obstacles[2].x_m == 5


def test_moving_panels():
    before = on_site(DRAWN, shape_of(DRAWN, "surfaces[0]"))
    p = apply_change(DRAWN, change(DRAWN, "move", before + [1.5, 0.5], id="surfaces[0]"))
    assert on_site(p, shape_of(p, "surfaces[0]")) == pytest.approx(before + [1.5, 0.5], abs=0.01)
    assert p.surfaces[0].across_m == pytest.approx(1.5, abs=0.01)
    assert p.surfaces[0].tilt_deg is None and p.surfaces[1:] == DRAWN.surfaces[1:]
    garden = on_site(DRAWN, shape_of(DRAWN, "surfaces[2]"))
    p = apply_change(DRAWN, change(DRAWN, "move", garden + [3, 4], id="surfaces[2]"))
    assert (p.surfaces[2].x_m, p.surfaces[2].y_m) == (-17, 4)
    assert p.surfaces[2].azimuth_deg == 200


def test_removing_from_the_middle():
    p = replace(DRAWN, sources={"obstacles[0].z_m": "default", "obstacles[1].height_m": "default",
                                "obstacles[2].height_m": "data service"})
    p = apply_change(p, change(p, "remove", id="obstacles[1]"))
    assert [o.name for o in p.obstacles] == ["Shed", "Hedge"]
    assert p.source_of("obstacles[1].height_m") == "data service"
    assert p.source_of("obstacles[0].z_m") == "default" and "obstacles[2].height_m" not in p.sources


def test_removing_a_house_part_takes_its_panels():
    p = apply_change(DRAWN, change(DRAWN, "remove", id="house[0]"))
    assert [x.name for x in p.house] == ["Wing"]
    assert [x.name for x in p.surfaces] == ["West", "Garden"]
    only = replace(DRAWN, house=(HOUSE,), surfaces=DRAWN.surfaces[:1])
    p = apply_change(only, change(only, "remove", id="house[0]"))
    assert len(p.surfaces) == 1 and p.surfaces[0].part is None and p.surfaces[0].panel_count is None


def test_an_old_or_repeated_change_does_nothing():
    first = change(DRAWN, "remove", id="obstacles[0]")
    p = apply_change(DRAWN, first)
    assert len(p.obstacles) == 2
    assert apply_change(p, first) is p


@pytest.mark.parametrize("bad", [
    {"id": "obstacles[9]"}, {"id": "panel.power_w"}, {"id": "surfaces[0].name"}, {"do": "explode"},
    {"corners": [[59.33, 18.07]]}, {"corners": [["a", "b"]] * 4}, {"corners": None},
    {"corners": [[float("nan"), 18.07]] * 4}])
def test_nonsense_from_the_browser_changes_nothing(bad):
    good = change(DRAWN, "move", [(-3, -6), (3, -6), (3, 6), (-3, 6)], id="obstacles[0]")
    assert apply_change(DRAWN, good) != DRAWN
    assert apply_change(DRAWN, good | bad) is DRAWN


NAMES = {"house": "Part", "building": "Building", "tree": "Tree", "shape": "Shape"}


def test_what_was_added_is_selected_and_what_is_gone_is_not():
    added, selected = answer(DRAWN, None, {"change": change(DRAWN, "add", [(20, 20)], kind="tree")}, NAMES)
    assert selected == "obstacles[3]" and added.obstacles[3].name == "Tree"
    gone, selected = answer(added, selected, {"change": change(added, "remove", id=selected)}, NAMES)
    assert gone == DRAWN and selected is None


def test_a_change_carries_the_selection_so_a_quick_click_before_it_is_not_lost():
    moved = {"change": change(DRAWN, "remove", id="nothing[1]"), "selected": "house[1]"}
    assert answer(DRAWN, "house[0]", moved, NAMES) == (DRAWN, "house[1]")


@pytest.mark.parametrize("event", [{}, {"selected": "house[9]"}, {"selected": 3}, {"selected": "x"},
                                   {"change": 5}, {"change": {"do": "add"}}])
def test_events_that_make_no_sense_do_no_harm(event):
    assert answer(DRAWN, "house[0]", event, NAMES)[0] == DRAWN
    assert answer(DRAWN, "house[0]", event, NAMES)[1] in (None, "house[0]")


def test_a_shape_that_crosses_itself_is_refused():
    crossed = [(0, 0), (4, 4), (4, 0), (0, 4)]
    assert apply_change(DRAWN, change(DRAWN, "add", crossed, kind="shape")) == DRAWN
    assert apply_change(DRAWN, change(DRAWN, "move", crossed, id="obstacles[2]")) == DRAWN
    bent = [(0, 0), (4, 0), (4, 4), (2, 1), (0, 4)]
    assert apply_change(DRAWN, change(DRAWN, "add", bent, kind="shape")) != DRAWN


def test_the_scripts_are_shipped_with_their_licences():
    folder = files("pvviability.app.site_map")
    packed = tomllib.loads(Path("pyproject.toml").read_text())["tool"]["setuptools"]["package-data"]
    assert packed["pvviability.app.site_map"] == ["*.js", "*.css", "vendor/*"]
    for library in (f.name for f in (folder / "vendor").iterdir() if f.name.endswith(".js")):
        assert (folder / "vendor" / library.replace(".js", "-LICENSE.txt")).is_file()
    # Nothing but the map pictures comes from the web, and nothing is written as HTML by name.
    script = (folder / "editor.js").read_text()
    assert script.count("https://") == 2 and "tile.openstreetmap.org" in script


@pytest.mark.parametrize("time", ["2025-06-21 09:00", "2025-06-21 17:00", "2025-03-21 12:00"])
def test_the_drawn_shadows_are_those_of_the_calculation(time):
    """The map is there to check the shading, so it must show what the calculation uses."""
    moment = pd.Timestamp(time, tz="Europe/Stockholm")
    drawn = shadows(DRAWN, moment)
    random = np.random.default_rng(1)
    points = np.column_stack([random.uniform(-40, 40, (4000, 2)), np.full(4000, 1e-6)])
    direction = sun_directions([drawn["azimuth"]], [drawn["elevation"]])

    def in_ring(ring):
        x, y = np.array([to_site(STOCKHOLM, *c) for c in ring]).T
        x2, y2 = np.roll(x, -1), np.roll(y, -1)
        turns = ((x2 - x) * (points[:, 1:2] - y) - (y2 - y) * (points[:, :1] - x))
        return (turns >= 0).all(axis=1)  # the rings are convex and go counter-clockwise

    tested = 0
    for shape in drawn["shapes"]:
        group, number = shape["id"].rstrip("]").split("[")
        if group == "surfaces":
            continue
        item = getattr(DRAWN, group)[int(number)]
        rays = (crosses_part if group == "house" else crosses)(item, points, direction).ravel()
        on_map = np.any([in_ring(ring) for ring in shape["rings"]], axis=0)
        assert rays.sum() > 5, shape["id"]
        # A drawn crown has corners and the calculated one is round, so a few points differ.
        assert (rays != on_map).sum() <= (0.08 if isinstance(item, Tree) else 0.0) * rays.sum()
        tested += 1
    assert tested == 5


def test_shadows_on_the_map_follow_the_sloping_ground():
    noon = pd.Timestamp("2025-03-21 11:55", tz="Europe/Stockholm")

    def reach(ground):
        cast = next(s for s in shadows(DRAWN, noon, ground)["shapes"] if s["id"] == "obstacles[0]")
        return max(to_site(STOCKHOLM, *c)[1] for ring in cast["rings"] for c in ring)

    assert reach(Ground(0, 0.2)) < reach(Ground()) - 0.5 < reach(Ground(0, -0.2)) - 1


def test_outlines_lie_below_everything_and_can_only_be_chosen():
    outline = Outline(((59.33, 18.07), (59.33, 18.0702), (59.3301, 18.0702)), None, "")
    found = outline_shapes([outline, None], "Building")
    assert [s["id"] for s in found] == ["outline[0]"] and found[0]["edit"] == "none"
    assert found[0]["name"] == "Building"
    others = {"outline[0]"}
    assert answer(DRAWN, None, {"selected": "outline[0]"}, NAMES, others) == (DRAWN, "outline[0]")
    assert answer(DRAWN, None, {"selected": "outline[1]"}, NAMES, others) == (DRAWN, None)
    for do in ("move", "remove"):
        event = {"change": change(DRAWN, do, [(0, 0)] * 3, id="outline[0]"), "selected": "outline[0]"}
        assert answer(DRAWN, None, event, NAMES, others)[0] == DRAWN


EVERYTHING = Project(
    "All", STOCKHOLM, (
        Surface("Roof without a drawn house", 27, 200, panel_count=12, rows=2, x_m=-16, y_m=12, z_m=3),
        Surface("Racks on the ground", 30, 170, panel_count=12, rows=3, row_spacing_m=3, x_m=17, y_m=-14),
        Surface("Racks on the garage", 15, 180, panel_count=6, rows=2, row_spacing_m=2.5,
                part="Garage", face="top"),
        Surface("On the house", None, None, panel_count=6, part="House", face="right")),
    house=(RoofPart("House", 0, 0, 12, 8, 3, "gable", 40, 30),
           RoofPart("Garage", 13, 6, 7, 6, 2.6, "flat", rotation_deg=30)),
    obstacles=(Building("Neighbour", -14, -9, 8, 6, 9, rotation_deg=20),
               Tree("Oak", 6, -14, 9, 6, 2, transparency_pct=0),
               Shape("Wall", ((0, 0), (6, 1), (6, 3), (3, 1.5), (0, 2)), 2, x_m=-4, y_m=14)), goal="energy")


@pytest.mark.parametrize("time", ["2025-12-21 11:00", "2025-12-21 13:30", "2025-03-21 09:00",
                                  "2025-06-21 18:00"])
def test_map_3d_view_and_calculation_show_the_same_shade(time):
    """One set of points for all three, with everything on the site at once and a low sun."""
    compare_shade(EVERYTHING, pd.Timestamp(time, tz="Europe/Stockholm"), Ground(), 0.03)


@pytest.mark.parametrize("time", ["2025-06-21 10:30", "2025-06-21 16:30", "2025-03-21 11:00"])
def test_all_three_agree_on_real_ground(time):
    r = np.random.default_rng(5)
    many = tuple(Building(f"B{i}", *r.uniform(-140, 140, 2), 9, 7, 6, rotation_deg=31 * i)
                 for i in range(25))
    ground = ground_near(valley()[0])
    project = replace(EVERYTHING, location=VALLEY, surfaces=EVERYTHING.surfaces[3:],
                      obstacles=EVERYTHING.obstacles + many)
    project, _ = set_heights(project, ground)
    compare_shade(project, pd.Timestamp(time, tz="Europe/Paris"), ground, 0.04, 40000)


FOREST = Forest("Wood", ((-70, 25), (-10, 30), (60, 22), (75, 120), (-60, 110)), 14, holes=(
    ((0, 50), (30, 50), (35, 80), (-5, 85)),), x_m=3, y_m=4, evergreen=True)


@pytest.mark.parametrize("time", ["2025-12-21 12:00", "2025-06-21 08:30", "2025-06-21 13:00"])
@pytest.mark.parametrize("real", [False, True])
def test_the_shade_of_a_forest_is_the_same_everywhere(time, real):
    south = Forest("South", ((-90, -40), (60, -30), (50, -120), (-80, -100)), 16)
    ground = ground_near(valley()[0]) if real else Ground()
    project = replace(EVERYTHING, obstacles=(*EVERYTHING.obstacles, FOREST, south),
                      location=VALLEY if real else STOCKHOLM)
    if real:
        project, _ = set_heights(project, ground)
    moment = pd.Timestamp(time, tz="Europe/Paris")
    # On real ground, the drawn pieces are 30 m wide, and the ground bends within them.
    compare_shade(project, moment, ground, 0.04 if real else 0.03, 20000)


def compare_shade(EVERYTHING, moment, ground, limit, count=6000):
    pytest.importorskip("plotly")
    from pvviability.house import with_house
    from pvviability.scene_figure import preview_figure
    from pvviability.shading import direct_share

    drawn = shadows(EVERYTHING, moment, ground)
    figure = preview_figure(EVERYTHING, moment, ground=ground)
    (x1, x2), (y1, y2) = (figure.layout.scene[f"{axis}axis"].range for axis in "xy")
    random = np.random.default_rng(2)
    points = np.column_stack([random.uniform(x1, x2, count), random.uniform(y1, y2, count),
                              np.zeros(count)])
    points[:, 2] = ground.at(*points[:, :2].T) + 0.03
    sun = pd.DataFrame({k: [drawn[k]] for k in ("azimuth", "elevation")}, index=[moment])
    shaded = direct_share(with_house(EVERYTHING), points, sun, ground)[:, 0] < 0.999

    def inside(corners):
        """Return which points lie in a convex outline, whichever way around it goes."""
        x, y = np.asarray(corners, dtype=float).T
        turns = ((np.roll(x, -1) - x) * (points[:, 1:2] - y)
                 - (np.roll(y, -1) - y) * (points[:, :1] - x))
        return (turns >= 0).all(axis=1) | (turns <= 0).all(axis=1)

    def turns(ring):
        """Return how often a ring goes around each point. The map fills where the sum is not 0."""
        line = np.array([to_site(EVERYTHING.location, *c) for c in ring])
        counted = np.zeros(len(points), dtype=int)
        for (ax, ay), (bx, by) in zip(line, np.roll(line, -1, axis=0)):
            left = (bx - ax) * (points[:, 1] - ay) - (by - ay) * (points[:, 0] - ax)
            up, down = (ay <= points[:, 1]) & (by > points[:, 1]), (ay > points[:, 1]) & (by <= points[:, 1])
            counted += (up & (left > 0)).astype(int) - (down & (left < 0)).astype(int)
        return counted

    on_map = np.any([sum(turns(ring) for ring in shape["rings"]) != 0
                     for shape in drawn["shapes"]], axis=0)
    in_3d = np.zeros(len(points), dtype=bool)
    for cast in (t for t in figure.data if t.name == "Shadow"):
        flat = np.column_stack([cast.x, cast.y]).astype(float)
        for corners in flat[np.column_stack([cast.i, cast.j, cast.k])]:
            if abs(np.linalg.det(corners[1:] - corners[0])) > 1e-9:
                in_3d |= inside(corners)
    assert shaded.sum() > 300
    for name, seen in (("map", on_map), ("3D", in_3d)):
        # A drawn crown has corners, and a drawn shadow lies 2 cm above the ground.
        assert (seen != shaded).sum() <= limit * shaded.sum(), (
            name, (seen & ~shaded).sum(), (shaded & ~seen).sum(), shaded.sum())


def test_forests_are_drawn_moved_and_reshaped():
    wood = [(20, 20), (60, 25), (50, 70)]
    p = apply_change(DRAWN, change(DRAWN, "add", wood, kind="forest"), "Forest", Ground(0, -0.1))
    made = p.obstacles[-1]
    assert isinstance(made, Forest) and made.name == "Forest" and made.height_m == 20
    assert (made.x_m, made.y_m) == pytest.approx((20, 20), abs=0.02) and len(made.outline) == 3
    assert p.source_of("obstacles[3].outline") == "user"
    assert p.source_of("obstacles[3].height_m") == "default"
    p = replace(p, obstacles=(replace(made, holes=(((10, 10), (20, 12), (15, 20)),)), *p.obstacles[:3]))
    # A forest lies below everything else, also when it was drawn last, and shows its clearings.
    drawn = shapes(replace(p, obstacles=p.obstacles[::-1]))
    assert drawn[0]["kind"] == "forest" and len(drawn[0]["holes"]) == 1
    moved = apply_change(p, change(p, "move", on_site(p, shape_of(p, "obstacles[0]")) + [5, -3],
                                   id="obstacles[0]"))
    assert moved.obstacles[0].x_m == pytest.approx(25, abs=0.02)
    assert moved.obstacles[0].holes == p.obstacles[0].holes  # they hang on the same point
    corners = on_site(p, shape_of(p, "obstacles[0]"))
    corners[1] += [10, 0]
    wider = apply_change(p, change(p, "move", corners, id="obstacles[0]"))
    assert wider.obstacles[0].outline[1] == pytest.approx((50, 5), abs=0.03)
    crossed = apply_change(DRAWN, change(DRAWN, "add", [(0, 0), (9, 9), (9, 0), (0, 9)], kind="forest"), "F")
    assert crossed == DRAWN


def test_a_drawing_from_before_a_removal_cannot_point_at_another_object():
    """Numbers move up after a removal, so an old number may mean the next object."""
    seen = {"house": 1, "obstacles": len(DRAWN.obstacles) + 1, "surfaces": 0}
    moved = change(DRAWN, "move", [(1, 1), (5, 1), (5, 5), (1, 5)], id="obstacles[0]")
    late = {"change": moved, "selected": "obstacles[0]", "seen": seen}
    assert answer(DRAWN, None, late, NAMES) == (DRAWN, None)
    assert answer(DRAWN, "house[0]", {"selected": "obstacles[0]", "seen": seen}, NAMES) == (
        DRAWN, "house[0]")
    now = {"house": 1, "obstacles": len(DRAWN.obstacles), "surfaces": 0}
    after, selected = answer(DRAWN, None, late | {"seen": now}, NAMES)
    assert after != DRAWN and selected == "obstacles[0]"
    # What is new comes last, so it cannot hit the wrong object.
    new = change(DRAWN, "add", [(20, 20)], kind="tree")
    assert answer(DRAWN, None, {"change": new, "seen": seen}, NAMES)[0] != DRAWN


def test_new_and_moved_objects_stand_on_the_ground():
    slope = Ground(0, -0.1)
    p = apply_change(DRAWN, change(DRAWN, "add", [(20, 30)], kind="building"), "New", slope)
    assert p.obstacles[-1].z_m == pytest.approx(slope.lowest(base_of(p.obstacles[-1])), abs=0.1)
    assert p.source_of("obstacles[3].z_m") == "data service"
    corners = on_site(p, shape_of(p, "obstacles[3]")) + [0, 20]
    moved = apply_change(p, change(p, "move", corners, id="obstacles[3]"), ground=slope)
    assert moved.obstacles[-1].z_m == pytest.approx(p.obstacles[-1].z_m - 2, abs=0.11)
    old = apply_change(DRAWN, change(DRAWN, "move", on_site(DRAWN, shape_of(DRAWN, "obstacles[0]"))
                                     + [0, 20], id="obstacles[0]"), ground=slope)
    assert old.obstacles[0].z_m == 0  # the height was the user's
