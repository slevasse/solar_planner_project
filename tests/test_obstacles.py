import dataclasses

import pytest

from pvviability.project import (
    Building, Location, Project, ProjectError, Shape, Surface, Tree,
    check_project, load_project, monthly_transparency, save_project)

HOUSE = Building("House", 0, -10, length_m=8, width_m=6, height_m=5, rotation_deg=30)
OAK = Tree("Oak", 5, -12, height_m=12, crown_diameter_m=6, trunk_height_m=3)
SHED = Shape("Shed", ((0, 0), (4, 0), (4, 2), (2, 2), (2, 5), (0, 5)), height_m=3,
             transparency_pct=(0,) * 6 + (50,) * 6)


def make(*obstacles, horizon_deg=None, **surface):
    values = {"name": "Roof", "tilt_deg": 35, "azimuth_deg": 180, "panel_count": 20} | surface
    return Project("Test", Location(59.33, 18.07), (Surface(**values),),
                   obstacles=obstacles, horizon_deg=horizon_deg)


def test_round_trip_with_every_kind(tmp_path):
    p = make(HOUSE, OAK, dataclasses.replace(SHED, x_m=30.0), horizon_deg=(0.0, 5.0, 10.0, 5.0), rows=2, x_m=1.5)
    assert check_project(p) == []
    save_project(p, tmp_path / "p.json")
    assert load_project(tmp_path / "p.json") == p


def test_sources_of_surface_and_obstacle_values(tmp_path):
    save_project(make(OAK, rows=2), tmp_path / "p.json")
    p = load_project(tmp_path / "p.json")
    assert p.source_of("surfaces[0].rows") == "user"
    assert p.source_of("surfaces[0].gap_m") == "default"
    assert p.source_of("obstacles[0].height_m") == "user"
    assert p.source_of("obstacles[0].transparency_pct") == "default"


def test_transparency_by_month():
    assert monthly_transparency(HOUSE) == (0,) * 12
    assert monthly_transparency(dataclasses.replace(HOUSE, transparency_pct=30)) == (0.3,) * 12
    assert monthly_transparency(SHED) == (0,) * 6 + (0.5,) * 6
    assert monthly_transparency(dataclasses.replace(OAK, evergreen=True)) == (0.1,) * 12
    bare, leaf = 0.6, 0.2
    assert monthly_transparency(OAK) == (bare,) * 4 + (leaf,) * 6 + (bare,) * 2


@pytest.mark.parametrize("obstacle, change, field", [
    (HOUSE, {"length_m": 0}, "length_m"), (HOUSE, {"x_m": "a"}, "x_m"),
    (HOUSE, {"transparency_pct": 101}, "transparency_pct"),
    (HOUSE, {"transparency_pct": (0,) * 11}, "transparency_pct"),
    (OAK, {"trunk_height_m": 12}, "trunk_height_m"), (OAK, {"crown_diameter_m": -1}, "crown"),
    (SHED, {"outline": ((0, 0), (1, 1))}, "outline"),
    (SHED, {"outline": ((0, 0), (1, 1), (2, 2))}, "outline"),
    (SHED, {"outline": ((0, 0), (1,), (2, 2))}, "outline")])
def test_impossible_obstacles_rejected(obstacle, change, field):
    with pytest.raises(ProjectError, match=field):
        check_project(make(dataclasses.replace(obstacle, **change)))


@pytest.mark.parametrize("change, field", [
    ({"rows": 0}, "rows"), ({"rows": 21}, "rows"), ({"gap_m": -1}, "gap_m"),
    ({"row_spacing_m": 1.0}, "row_spacing_m"), ({"z_m": float("inf")}, "z_m"),
    ({"landscape": "yes"}, "landscape"),
    ({"horizon_deg": ()}, "horizon_deg"), ({"horizon_deg": (0, 91)}, "horizon_deg")])
def test_impossible_placement_rejected(change, field):
    with pytest.raises(ProjectError, match=field):
        check_project(make(**change))


@pytest.mark.parametrize("obstacles, message", [
    ('[{"kind": "castle"}]', "castle"), ('[{"name": "x"}]', "kind"), ("3", "obstacles"),
    ('[{"kind": "tree", "name": "x"}]', "height_m"),
    ('[{"kind": "tree", "name": "x", "colour": 1}]', "colour")])
def test_wrong_obstacle_structure_is_named(tmp_path, obstacles, message):
    f = tmp_path / "p.json"
    f.write_text('{"name": "a", "location": {"latitude": 1, "longitude": 1}, "surfaces": [],'
                 f'"obstacles": {obstacles}}}')
    with pytest.raises(ProjectError, match=message):
        load_project(f)
