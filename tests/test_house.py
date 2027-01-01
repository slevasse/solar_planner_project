"""House parts, their roof faces, the panels on them and their shade (IN-21, SH-13)."""

import json
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from conftest import clear_sky

from pvviability.house import (
    faces, fill_face, panels_that_fit, part_mesh, planes, rename_part, with_house, with_panels)
from pvviability.inputs import all_inputs
from pvviability.layout import check_fit, panel_corners, panel_points
from pvviability.production import simulate
from pvviability.project import (
    Building, Location, Project, ProjectError, RoofPart, Surface, Tree, check_project,
    load_project, save_project, with_value)
from pvviability.shading import blocked_sky, crosses_planes, direct_share, sky_share, sun_directions

STOCKHOLM = Location(59.33, 18.07)
EXAMPLES = Path(__file__).parents[1] / "examples"
GABLE = RoofPart("House", 0, 0, length_m=10, width_m=8, wall_height_m=3, pitch_deg=45,
                 rotation_deg=90)
SUN = pd.DataFrame({"azimuth": [180.0, 135, 90, 225, 270, 200], "elevation": [40.0, 20, 5, 30, 8, 60]},
                   index=pd.date_range("2023-06-15 06:00", periods=6, freq="h", tz="UTC"))


def project(*parts, face="right", obstacles=(), **surface):
    values = {"name": "Roof", "tilt_deg": None, "azimuth_deg": None, "panel_count": 1,
              "part": parts[0].name, "face": face} | surface
    return Project("Test", STOCKHOLM, (Surface(**values),), house=parts, obstacles=obstacles,
                   goal="energy")


def face(part, name):
    return next(f for f in faces(part) if f.name == name)


def size(f):
    c = f.corners
    return np.linalg.norm(c[1] - c[0]), c[:, 2].max() - c[:, 2].min()


# Geometry


def test_gable():
    right, left = face(GABLE, "right"), face(GABLE, "left")
    assert len(faces(GABLE)) == 2
    assert (right.tilt_deg, right.azimuth_deg) == (45, 180)
    assert (left.tilt_deg, left.azimuth_deg) == (45, 0)
    for f in (right, left):
        assert np.linalg.norm(f.corners[1] - f.corners[0]) == pytest.approx(10)
        assert np.linalg.norm(f.corners[2] - f.corners[1]) == pytest.approx(5.657, abs=0.001)
        assert f.corners[:, 2].max() == pytest.approx(7)
    # From the lower left, as seen from the south.
    assert right.corners[0] == pytest.approx([-5, -4, 3])
    assert right.corners[1] == pytest.approx([5, -4, 3])


def test_other_roofs():
    flat = replace(GABLE, roof="flat")
    [top] = faces(flat)
    assert top.name == "top" and top.tilt_deg == 0 and size(top) == pytest.approx((10, 0))
    [slope] = faces(replace(GABLE, roof="single", pitch_deg=45))
    assert slope.name == "slope" and slope.azimuth_deg == 180
    assert slope.corners[:, 2].min() == 3 and slope.corners[:, 2].max() == pytest.approx(11)
    hip = replace(GABLE, roof="hip")
    assert {f.name: f.azimuth_deg for f in faces(hip)} == {
        "left": 0, "right": 180, "front": 90, "back": 270}
    assert [len(face(hip, n).corners) for n in ("left", "right", "front", "back")] == [4, 4, 3, 3]
    assert max(f.corners[:, 2].max() for f in faces(hip)) == pytest.approx(7)


def test_a_square_hip_roof_is_a_pyramid():
    parts = faces(replace(GABLE, roof="hip", length_m=8))
    assert [len(f.corners) for f in parts] == [3, 3, 3, 3]
    for f in parts:
        assert f.corners[:, 2].max() == pytest.approx(7)


@pytest.mark.parametrize("roof", ("flat", "single", "gable", "hip"))
@pytest.mark.parametrize("rotation", (0, 90, 33))
def test_faces_look_outwards_and_lie_on_the_solid(roof, rotation):
    part = replace(GABLE, roof=roof, rotation_deg=rotation, x_m=3, y_m=-2, z_m=1, pitch_deg=30)
    solid = planes(part)
    middle = np.array([3, -2, 2])
    for f in faces(part):
        outward = np.cross(f.corners[1] - f.corners[0], f.corners[2] - f.corners[1])
        assert outward @ (f.corners.mean(axis=0) - middle) > 0 and outward[2] > 0
        assert (solid[:, :3] @ f.corners.T - solid[:, 3:] < 1e-9).all()
        assert f.corners[0, 2] == f.corners[1, 2] == f.corners[:, 2].min()
    mesh = part_mesh(part)
    a, b, c = (mesh.vertices[mesh.triangles[:, i]] for i in range(3))
    volume = (a * np.cross(b, c)).sum() / 6
    rise = np.tan(np.radians(30))
    assert volume == pytest.approx(10 * 8 * 3 + {
        "flat": 0, "single": 10 * 8 * 8 * rise / 2, "gable": 10 * 8 * 4 * rise / 2,
        "hip": 4 * rise * 8 * (10 / 2 - 8 / 6)}[roof])


@pytest.mark.parametrize("change", [
    {"roof": "hip", "length_m": 7}, {"roof": "round"}, {"length_m": 0}, {"pitch_deg": 0},
    {"pitch_deg": 85}, {"wall_height_m": -1}, {"x_m": float("nan")}])
def test_impossible_parts(change):
    with pytest.raises(ProjectError):
        check_project(project(replace(GABLE, **change)))


def test_names_must_match():
    for bad in (project(GABLE, GABLE), project(GABLE, part="Barn"), project(GABLE, face="slope"),
                project(GABLE, face=None)):
        with pytest.raises(ProjectError):
            check_project(bad)


# Panels on a face


def test_panels_follow_the_house():
    p = project(GABLE, panel_count=3)
    [s] = with_house(p).surfaces
    assert (s.tilt_deg, s.azimuth_deg, s.roof_width_m) == (45, 180, pytest.approx(10))
    assert s.roof_length_m == pytest.approx(5.657, abs=0.001)
    # 30 cm up the slope from the eaves, and 5 cm out from it.
    half = np.sqrt(0.5)
    assert (s.x_m, s.y_m, s.z_m) == pytest.approx(
        (0, -4 + 0.3 * half - 0.05 * half, 3 + 0.3 * half + 0.05 * half))
    [moved] = with_house(project(GABLE, panel_count=3, across_m=2, up_m=1)).surfaces
    assert moved.x_m == pytest.approx(2) and moved.z_m == pytest.approx(3 + 1.05 * half)
    turned = with_house(project(replace(GABLE, rotation_deg=0), panel_count=3)).surfaces[0]
    assert turned.azimuth_deg == 90 and turned.x_m == pytest.approx(4 - 0.25 * half)
    assert with_house(with_house(p)) == with_house(p)
    assert with_house(p).source_of("surfaces[0].tilt_deg") == "house"


def test_a_project_without_a_house_is_left_alone():
    p = Project("Test", STOCKHOLM, (Surface("Roof", 35, 180, panel_count=1),))
    assert with_house(p) is p


def test_rows_on_a_flat_roof_keep_their_own_direction():
    flat = replace(GABLE, roof="flat")
    [s] = with_house(project(flat, face="top", panel_count=8, rows=2, tilt_deg=15, azimuth_deg=200,
                             row_spacing_m=2.5)).surfaces
    assert (s.tilt_deg, s.azimuth_deg) == (15, 200) and s.z_m == pytest.approx(3.05)
    corners = panel_corners(project(flat), s).reshape(-1, 3)
    middle = (corners.min(axis=0) + corners.max(axis=0)) / 2
    assert middle[:2] == pytest.approx([0, 0], abs=0.05)
    [level] = with_house(project(flat, face="top", panel_count=4)).surfaces
    assert (level.tilt_deg, level.azimuth_deg) == (0, 180)


def test_panels_must_not_stick_out_over_a_hip():
    hip = RoofPart("House", 0, 0, 14, 8, 3, "hip", 45, 90)
    p = project(hip, face="front", panel_count=6)  # 6.9 m of panels at the foot of a triangle
    fits = panels_that_fit(p, p.surfaces[0])
    assert fits.tolist() == [False, False, True, True, False, False]
    assert "4 of the 6" in check_project(p)[0] and check_fit(with_house(p), with_house(p).surfaces[0]).fits is False
    assert panels_that_fit(project(hip, face="front", panel_count=4), p.surfaces[0]).shape == (6,)


def test_panels_must_not_end_up_inside_another_part():
    wing = RoofPart("Wing", 3, -5, 8, 5, 3, "gable", 45, 0)
    p = project(GABLE, wing, panel_count=8)
    fits = panels_that_fit(p, p.surfaces[0])
    assert fits[:3].all() and not fits[-3:].any()
    assert panels_that_fit(replace(p, house=(GABLE,)), p.surfaces[0]).all()


@pytest.mark.parametrize("house, face", [
    ((GABLE,), "right"), ((replace(GABLE, roof="flat"),), "top"),
    ((RoofPart("House", 0, 0, 14, 8, 3, "hip", 30, 90),), "front"),
    ((RoofPart("House", 0, 0, 14, 8, 3, "hip", 30, 90),), "right"),
    ((replace(GABLE, rotation_deg=20), RoofPart("Wing", 3, -5, 8, 5, 3, "gable", 45, 0)), "right"),
    ((replace(GABLE, roof="flat"), RoofPart("Tower", 1, 0, 3, 3, 6, "flat")), "top")])
@pytest.mark.parametrize("landscape", (False, True))
def test_filling_a_face_only_gives_panels_that_fit(house, face, landscape):
    p = project(*house, face=face, landscape=landscape)
    filled = fill_face(p, p.surfaces[0])
    assert filled.panel_count % filled.rows == 0 and filled.panel_count >= 2
    p = replace(p, surfaces=(filled,))
    assert panels_that_fit(p, filled).all()
    assert check_project(p) == []
    assert check_fit(p, filled).most_panels == filled.panel_count


def test_filling_a_plain_roof_finds_as_many_as_before():
    p = project(GABLE)
    plain = Surface("Roof", 45, 180, panel_count=1, roof_width_m=10, roof_length_m=4 * np.sqrt(2))
    assert fill_face(p, p.surfaces[0]).panel_count == check_fit(p, plain).most_panels


def test_filling_rows_on_a_flat_roof():
    flat = replace(GABLE, roof="flat")
    p = project(flat, face="top", tilt_deg=15, azimuth_deg=200, row_spacing_m=2.5)
    filled = fill_face(p, p.surfaces[0])
    assert filled.rows >= 2 and panels_that_fit(p, filled).all()
    assert filled.row_spacing_m == 2.5 and filled.azimuth_deg == 200


def test_a_face_that_is_too_small():
    p = project(replace(GABLE, width_m=1.5))
    with pytest.raises(ProjectError):
        fill_face(p, p.surfaces[0])
    assert check_fit(p, p.surfaces[0]).most_panels == 0


# Shade


def points_on(p):
    p = with_house(p)
    return p, panel_points(panel_corners(p, p.surfaces[0]))


def test_a_flat_part_shades_like_a_building():
    points = np.random.default_rng(1).uniform([-9, -12, 0], [9, -5, 2.5], (40, 3))
    part = RoofPart("Block", 1, 0, 7, 5, 4, "flat", rotation_deg=25)
    box = Building("Block", 1, 0, 7, 5, 4, rotation_deg=25)
    surface = Surface("Roof", 20, 0, panel_count=1)
    normal = np.array([0, np.sin(np.radians(20)), np.cos(np.radians(20))])
    sun = pd.DataFrame({"azimuth": np.linspace(0, 350, 60), "elevation": np.linspace(1, 60, 60)},
                       index=pd.date_range("2023-06-15", periods=60, freq="h", tz="UTC"))
    with_part = Project("a", STOCKHOLM, (surface,), house=(part,))
    with_box = Project("b", STOCKHOLM, (surface,), obstacles=(box,))
    assert (direct_share(with_part, points, sun) == direct_share(with_box, points, sun)).all()
    assert sky_share(with_part, points, normal) == pytest.approx(sky_share(with_box, points, normal))
    assert direct_share(with_part, points, sun).min() == 0


@pytest.mark.parametrize("roof, face", [("gable", "left"), ("gable", "right"), ("hip", "front"),
                                        ("single", "slope"), ("flat", "top")])
def test_a_part_never_shades_its_own_faces(roof, face):
    part = replace(GABLE, roof=roof, rotation_deg=70)
    p, points = points_on(project(part, face=face, panel_count=4))
    s = p.surfaces[0]
    tilt, azimuth = np.radians([s.tilt_deg, s.azimuth_deg])
    normal = np.array([np.sin(azimuth) * np.sin(tilt), np.cos(azimuth) * np.sin(tilt), np.cos(tilt)])
    azimuth, elevation = (g.ravel() for g in np.meshgrid(np.arange(0, 360, 5), np.arange(1, 90, 4)))
    sun = pd.DataFrame({"azimuth": azimuth, "elevation": elevation},
                       index=pd.date_range("2023-06-01", periods=len(azimuth), freq="min", tz="UTC"))
    in_front = sun_directions(azimuth, elevation) @ normal > 0
    share = direct_share(p, points.reshape(-1, 3), sun)
    assert (share[:, in_front] == 1).all()
    assert sky_share(p, points.reshape(-1, 3), normal) == pytest.approx(1)


def test_a_crossing_part_shades_the_nearest_panels_most():
    wing = RoofPart("Wing", 8, -4, 12, 6, 5, "gable", 40, 0)
    p = project(GABLE, wing, panel_count=6, across_m=-1.2)
    assert panels_that_fit(p, p.surfaces[0]).all()
    lost = simulate(p, clear_sky(STOCKHOLM)).panel_shading[0]
    assert (np.diff(lost) > 0).all() and lost[-1] > lost[0] + 0.02
    alone = simulate(replace(p, house=(GABLE,)), clear_sky(STOCKHOLM)).panel_shading[0]
    assert alone == pytest.approx(0, abs=1e-12)


@pytest.mark.parametrize("roof", ("flat", "single", "gable", "hip"))
def test_crossing_agrees_with_the_drawn_shape(roof):
    """10,000 rays against the triangles of the 3D view, as was done for D28."""
    random = np.random.default_rng(3)
    part = replace(GABLE, roof=roof, rotation_deg=37, x_m=1, y_m=2, pitch_deg=38)
    points = random.uniform([-14, -14, 0.01], [14, 14, 9], (100, 3))
    directions = sun_directions(random.uniform(0, 360, 100), random.uniform(1, 85, 100))
    got = crosses_planes(planes(part), points, directions)

    mesh = part_mesh(part)
    hit = np.zeros(got.shape, dtype=bool)
    for a, b, c in mesh.vertices[mesh.triangles]:
        ab, ac = b - a, c - a
        h = np.cross(directions, ac)
        scale = h @ ab
        with np.errstate(divide="ignore", invalid="ignore"):
            s = points - a
            u = s @ h.T / scale
            q = np.cross(s, ab)
            v = q @ directions.T / scale
            t = (q @ ac)[:, None] / scale
            hit |= (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)
    assert (got == hit).all() and 0.05 < hit.mean() < 0.95


def test_the_view_of_the_sky_is_taken_outside_the_house():
    p = with_house(replace(project(GABLE), surfaces=(
        project(GABLE).surfaces[0], replace(project(GABLE).surfaces[0], name="North", face="left"))))
    assert blocked_sky(p, np.array([90.0]), np.array([80.0]), 6)[0, 0] == 0


# The project


def test_house_is_saved_and_loaded(tmp_path):
    wing = RoofPart("Wing", 3, -5, 8, 5, 3, "hip", 45, 0)
    p = project(GABLE, wing, panel_count=8, across_m=-1.5, up_m=0.4)
    save_project(p, tmp_path / "p.json")
    again = load_project(tmp_path / "p.json")
    assert again == p and again.surfaces[0].tilt_deg is None
    raw = json.loads((tmp_path / "p.json").read_text(encoding="utf-8"))
    raw["house"][0]["colour"] = "red"
    (tmp_path / "p.json").write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ProjectError, match="house"):
        load_project(tmp_path / "p.json")


@pytest.mark.parametrize("language", ("en", "sv"))
def test_the_report_lists_the_house(language):
    rows = all_inputs(with_house(project(GABLE)), None, language)
    shown = {(r.section, r.value) for r in rows}
    assert any("House" in section and value.startswith("45") for section, value in shown)
    plain = all_inputs(Project("T", STOCKHOLM, (Surface("Roof", 35, 180, panel_count=1),)), None)
    assert not [r for r in plain if "part" in r.label.lower() or "face" in r.label.lower()]


def test_the_example_with_a_house():
    p = load_project(EXAMPLES / "stockholm_l_house.json")
    assert len(p.house) == 2 and check_project(replace(p, goal="energy")) == []
    lost = simulate(p, clear_sky(p.location)).panel_shading
    assert max(x.max() for x in lost) > 0.01


def test_speed_with_a_house():
    """QU-6: one year, 20 panels, 10 obstacles and 3 house parts in under 30 seconds."""
    parts = (GABLE, RoofPart("Wing", 3, -8, 10, 5, 3, "gable", 45, 0),
             RoofPart("Garage", -12, 0, 6, 6, 2.5, "hip"))
    p = project(*parts, panel_count=20, rows=2, across_m=-2,
                obstacles=tuple(Tree(f"Tree {i}", 3 * i - 15, -20, 8, 4, 2) for i in range(10)))
    started = time.perf_counter()
    simulate(p, clear_sky(STOCKHOLM))
    assert time.perf_counter() - started < 30


def test_layout_chart_draws_the_real_outline_of_the_face():
    pytest.importorskip("plotly")
    from test_verdict import Weather

    from pvviability.analysis import Sources, simulate_production
    from pvviability.charts import layout_chart

    hip = RoofPart("House", 0, 0, 14, 8, 3, "hip", 45, 90)
    p = project(hip, face="front", panel_count=2, across_m=0.5)
    done = simulate_production(p, Sources(Weather()), (2021, 2021))
    assert done.project.surfaces[0].tilt_deg == 45
    figure, _ = layout_chart(done, 0)
    outline = next(t for t in figure.data if t.name == "Roof")
    assert len(outline.x) == 4  # a triangle, closed
    assert min(outline.x) == pytest.approx(-4.5) and max(outline.x) == pytest.approx(3.5)
    assert min(outline.y) == pytest.approx(-0.3)


def test_only_panels_that_can_turn_get_a_direction_suggestion():
    from pvviability.house import can_turn

    flat = replace(GABLE, roof="flat")
    rows = project(flat, face="top", tilt_deg=15, azimuth_deg=200, row_spacing_m=2.5).surfaces[0]
    assert can_turn(rows) and can_turn(Surface("Roof", 35, 180, panel_count=1))
    assert not can_turn(project(GABLE).surfaces[0])


def test_command_line_lists_the_house(capsys):
    from test_cli import FakeSource

    from pvviability.cli import main

    assert main(["run", str(EXAMPLES / "stockholm_l_house.json"), "--years", "2023", "--no-horizon"],
                source=FakeSource()) == 0
    out = capsys.readouterr().out
    assert "House part \"Wing\"" in out and "tilt 35°, azimuth 270° (from the house)" in out
    assert "2 house parts" in out
    main(["run", str(EXAMPLES / "stockholm.json"), "--years", "2023"], source=FakeSource())
    assert "    across " not in capsys.readouterr().out


# Choosing panels per roof face (UX-9)

EMPTY = Surface("House", None, None, z_m=3.0)
HOME = RoofPart("Home", 0, 0, 10, 8, 3, rotation_deg=90)


def bare(*surfaces, house=(HOME,)):
    return Project("Test", STOCKHOLM, surfaces or (EMPTY,), house=house, goal="energy")


def test_filling_a_face_replaces_the_empty_surface():
    project = with_panels(bare(), "Home", "right", "South")
    [south] = project.surfaces
    assert (south.name, south.part, south.face) == ("South", "Home", "right")
    assert south.panel_count == fill_face(project, south).panel_count > 10
    assert project.source_of("surfaces[0].panel_count") == "user"
    assert check_project(project) == []
    both = with_panels(project, "Home", "left", "North")
    assert [s.azimuth_deg for s in with_house(both).surfaces] == [180, 0]


def test_a_smaller_number_keeps_full_rows_on_the_roof():
    full = with_panels(bare(), "Home", "right", "South").surfaces[0]
    per_row = full.panel_count // full.rows
    fewer = with_panels(bare(), "Home", "right", "South", per_row + 1)
    assert fewer.surfaces[0].rows == 2 and fewer.surfaces[0].panel_count == per_row + 1
    assert panels_that_fit(fewer, fewer.surfaces[0]).all()
    more = with_panels(fewer, "Home", "right", "South", full.panel_count + 5)
    assert more.surfaces[0].panel_count == full.panel_count + 5
    assert not panels_that_fit(more, more.surfaces[0]).all()


def test_panels_that_the_user_moved_stay_there():
    moved = with_value(with_panels(bare(), "Home", "right", "South", 4), "surfaces[0].across_m", 1.5)
    assert with_panels(moved, "Home", "right", "South", 3).surfaces[0].across_m == 1.5
    assert with_panels(moved, "Home", "right", "South").surfaces[0].across_m == pytest.approx(0, abs=0.01)


def test_no_panels_on_a_face():
    both = with_panels(with_panels(bare(), "Home", "right", "South"), "Home", "left", "North")
    assert [s.name for s in with_panels(both, "Home", "right", "South", 0).surfaces] == ["North"]
    [left] = with_panels(with_panels(bare(), "Home", "right", "South"), "Home", "right", "South", 0).surfaces
    assert left.part is None and left.panel_count is None  # a project always has a surface
    assert with_panels(bare(), "Home", "left", "North", 0) == bare()


def test_other_surfaces_are_left_alone():
    garden = Surface("Garden", 30, 180, panel_count=4)
    project = with_panels(bare(garden), "Home", "right", "South", 5)
    assert project.surfaces[0] == garden and project.surfaces[1].panel_count == 5


def test_renaming_a_part_takes_its_panels_along():
    project = with_panels(bare(house=(HOME, replace(HOME, name="Wing", x_m=30))), "Home", "right", "South")
    renamed = rename_part(project, 0, " Main ")
    assert renamed.house[0].name == "Main" and renamed.surfaces[0].part == "Main"
    assert check_project(renamed) == []
    for bad in ("", "  ", "Wing"):
        with pytest.raises(ProjectError):
            rename_part(project, 0, bad)


def test_loose_panels_inside_the_house_are_reported():
    loose = Surface("Old", 27, 180, panel_count=14, rows=2, z_m=3)
    p = replace(project(GABLE), surfaces=(loose,), goal="energy")
    [warning] = check_project(p)
    assert warning.key == "warn_in_house" and warning.values["name"] == "Old"
    assert 7 <= warning.values["count"] <= 14
    # Beside the house, or lying on its roof, they are fine.
    assert check_project(replace(p, surfaces=(replace(loose, x_m=40),))) == []
    on_roof = with_house(project(GABLE, panel_count=6, rows=2)).surfaces[0]
    assert check_project(replace(p, surfaces=(replace(on_roof, part=None, face=None),))) == []


def test_racks_need_a_pitch():
    flat = RoofPart("House", 0, 0, 12, 8, 3, "flat")
    racks = project(flat, face="top", panel_count=6, rows=2, row_spacing_m=2.5, tilt_deg=None)
    with pytest.raises(ProjectError, match="tilt_deg"):
        with_house(racks)
