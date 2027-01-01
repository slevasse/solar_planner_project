"""Building outlines from OpenStreetMap (UX-11), without network."""

import json
import math
import time
from dataclasses import replace
from types import SimpleNamespace

import pytest
import requests
import shapely

from pvviability.geo import to_map, to_site
from pvviability.house import faces, with_house
from pvviability.elevation import Ground
from pvviability.outlines import (
    AGENT, MOST_BUILDINGS, Outline, Wood, as_house, as_neighbour, buildings_near, create_buildings,
    create_forests, forests_near, own_building, without_created)
from pvviability.places import PlaceError
from pvviability.project import (
    Building, Forest, Location, Project, Shape, Surface, Tree, check_project, with_value, without)
from pvviability.shading import forest_area
from pvviability.standing import base_of
from pvviability.words import translate

PLACE = Location(59.33, 18.07)
PROJECT = Project("Test", PLACE, (Surface("Roof", 30, 180, panel_count=4),), goal="energy")


def corners(*points, place=PLACE):
    return [to_map(place, x, y) for x, y in points]


def way(points, **tags):
    ring = [{"lat": lat, "lon": lon} for lat, lon in corners(*points)]
    return {"type": "way", "id": 1, "tags": {"building": "yes"} | tags, "geometry": [*ring, ring[0]]}


BOX = [(0, 0), (10, 0), (10, 6), (0, 6)]


def server(*elements, status=200, **more):
    asked = []

    def get(url, **options):
        asked.append((url, options))

        def check():
            if status >= 400:
                raise requests.HTTPError(str(status))

        return SimpleNamespace(status_code=status, raise_for_status=check,
                               json=lambda: {"elements": list(elements)} | more)
    get.asked = asked
    return get


def test_reads_outlines_and_heights(tmp_path):
    relation = {"type": "relation", "id": 2, "tags": {"building": "yes", "building:levels": "2"},
                "members": [{"type": "way", "role": "outer", "geometry": way(BOX)["geometry"]},
                            {"type": "way", "role": "inner", "geometry": way(BOX)["geometry"]}]}
    get = server(way(BOX, height="7.5", name="Villa"), relation)
    villa, other = buildings_near(PLACE, tmp_path, get=get)
    assert villa.name == "Villa" and villa.height_m == 7.5 and not villa.from_levels
    assert len(villa.corners) == 4 and villa.corners[0] == pytest.approx(corners((0, 0))[0])
    assert other.height_m == 6 and other.from_levels


@pytest.mark.parametrize("tags, height", [
    ({"height": "12 m"}, 12), ({"height": "12,5"}, 12.5), ({"height": "39'"}, None),
    ({"height": "high"}, None), ({"height": "-3"}, None), ({"height": "0"}, None),
    ({"height": "99999"}, None), ({"building:levels": "1.5"}, 4.5),
    ({"building:levels": "a few"}, None), ({"height": "?", "building:levels": "2"}, 6), ({}, None)])
def test_odd_heights(tags, height, tmp_path):
    assert buildings_near(PLACE, tmp_path, get=server(way(BOX, **tags)))[0].height_m == height


def test_leaves_out_what_is_no_outline(tmp_path):
    odd = [{"type": "node", "id": 3}, way(BOX[:2]), {"type": "way", "id": 4, "geometry": [None]},
           {"type": "way", "id": 5, "tags": {}, "geometry": way(BOX)["geometry"][:3]}]
    assert len(buildings_near(PLACE, tmp_path, get=server(*odd, way(BOX)))) == 1


def test_only_coordinates_and_a_general_name_are_sent_and_only_once(tmp_path):
    get = server(way(BOX))
    first = buildings_near(PLACE, tmp_path, get=get)
    assert buildings_near(PLACE, tmp_path, get=get) == first
    [(url, options)] = get.asked
    assert url.startswith("https://") and options["headers"] == {"User-Agent": AGENT}
    assert options["timeout"] and "59.33" in options["params"]["data"]
    assert "Test" not in json.dumps(options["params"])


@pytest.mark.parametrize("get, words", [
    (server(status=429), "busy"), (server(status=504), "busy"), (server(status=500), "could not"),
    (server(remark="runtime error: Query timed out"), "busy"),
    (lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError()), "could not")])
def test_failures_are_explained_and_not_kept(get, words, tmp_path):
    with pytest.raises(PlaceError) as error:
        buildings_near(PLACE, tmp_path, get=get)
    assert words in translate(error.value, "en")
    assert buildings_near(PLACE, tmp_path, get=server(way(BOX)))


def turned(points, degrees):
    a = math.radians(degrees)
    return [(x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)) for x, y in points]


def test_my_house_is_the_smallest_rectangle():
    outline = Outline(tuple(corners(*turned(BOX, 30))), None, "")
    project, share = as_house(PROJECT, outline, "House")
    [part] = project.house
    assert (part.length_m, part.width_m) == pytest.approx((10, 6), abs=0.02)
    assert part.rotation_deg % 180 == pytest.approx(120, abs=0.2) and share == pytest.approx(1, abs=0.01)
    middle = turned([(5, 3)], 30)[0]
    assert (part.x_m, part.y_m) == pytest.approx(middle, abs=0.02)
    assert project.source_of("house[0].length_m") == "data service"
    assert project.source_of("house[0].wall_height_m") == "default"
    [warning] = check_project(project)  # the loose panels are now inside the house
    assert warning.key == "warn_in_house"


def test_heights_of_my_house():
    def part(height, from_levels):
        return as_house(PROJECT, Outline(tuple(corners(*BOX)), height, "", from_levels), "House")[0].house[0]

    assert part(6, True).wall_height_m == 6  # floors end where the roof begins
    low = part(6, False)  # and a height goes up to the ridge
    assert max(f.corners[:, 2].max() for f in faces(low)) == pytest.approx(6, abs=0.1)
    assert part(1.0, False).wall_height_m == 2


def test_an_l_shape_says_how_much_it_covers():
    l_shape = [(0, 0), (12, 0), (12, 4), (4, 4), (4, 12), (0, 12)]
    _, share = as_house(PROJECT, Outline(tuple(corners(*l_shape)), None, ""), "House")
    assert share == pytest.approx(80 / 144, abs=0.05)


def test_a_neighbour_keeps_the_exact_outline():
    l_shape = [(20, 0), (32, 0), (32, 4), (24, 4), (24, 12), (20, 12)]
    project = as_neighbour(PROJECT, Outline(tuple(corners(*l_shape)), 9, "Number 4"), "Neighbour")
    [shape] = project.obstacles
    assert isinstance(shape, Shape) and shape.name == "Number 4" and shape.height_m == 9
    assert [(x + shape.x_m, y + shape.y_m) for x, y in shape.outline] == [
        pytest.approx(p, abs=0.02) for p in l_shape]
    again = as_neighbour(project, Outline(tuple(corners(*l_shape)), None, "Number 4"), "Neighbour")
    assert again.obstacles[1].name != "Number 4" and again.obstacles[1].height_m == 5
    assert again.source_of("obstacles[1].height_m") == "default" and check_project(again) == []


# Buildings in pieces, and outlines without an area (F4, F5, F9)


def pieces(*lines, tags=None, role="outer"):
    return {"type": "relation", "id": 9, "tags": {"building": "yes"} | (tags or {}), "members": [
        {"type": "way", "role": role, "geometry": [
            {"lat": lat, "lon": lon} for lat, lon in corners(*line)]} for line in lines]}


def test_the_pieces_of_a_building_are_joined(tmp_path):
    building = pieces([(0, 0), (30, 0), (30, 20)], [(0, 20), (0, 0)], [(30, 20), (0, 20)])
    building["members"] += pieces([(10, 5), (20, 5), (20, 15), (10, 15), (10, 5)],
                                  role="inner")["members"]
    get = server(building)
    [outline] = buildings_near(PLACE, tmp_path, get=get)
    seen = sorted(tuple(round(v) for v in to_site(PLACE, *c)) for c in outline.corners)
    assert seen == [(0, 0), (0, 20), (30, 0), (30, 20)]
    assert "out geom;" in get.asked[0][1]["params"]["data"]  # a shorter form lacks the pieces


def test_pieces_that_do_not_close_and_outlines_without_an_area_are_left_out(tmp_path):
    flat = [(0, 0), (10, 0), (20, 0), (10, 0)]
    get = server(pieces([(0, 0), (30, 0), (30, 20)]), way(flat), way(BOX))
    assert len(buildings_near(PLACE, tmp_path, get=get)) == 1


def test_an_outline_that_crosses_itself_becomes_its_largest_part(tmp_path):
    bow = [(0, 0), (20, 20), (20, 0), (0, 4)]
    [outline] = buildings_near(PLACE, tmp_path, get=server(way(bow)))
    project = as_neighbour(PROJECT, outline, "Neighbour")
    assert check_project(project) == []


# All buildings within a distance (UX-13)


def box(x, y, height=None, size=8, name="", from_levels=False):
    return Outline(tuple(corners((x, y), (x + size, y), (x + size, y + size), (x, y + size))),
                   height, name, from_levels)


def test_creates_all_buildings_and_never_twice():
    outlines = [box(60, 0, 9.0, name="Number 4"), box(20, 0), box(40, 0), None]
    made = create_buildings(PROJECT, outlines, Ground(), "Building")
    assert (made.added, made.skipped, made.left_out, made.unknown) == (3, 0, 0, 2)
    assert [o.name for o in made.project.obstacles] == ["Building", "Building 2", "Number 4"]
    assert [o.height_m for o in made.project.obstacles] == [5, 5, 9]
    assert made.project.source_of("obstacles[2].height_m") == "data service"
    assert made.project.source_of("obstacles[0].height_m") == "default"
    again = create_buildings(made.project, outlines, Ground(), "Building")
    assert (again.added, again.skipped) == (0, 3) and again.project == made.project


def test_what_is_drawn_already_is_skipped():
    drawn = as_house(PROJECT, box(0, 0), "House")[0]
    drawn = replace(drawn, obstacles=(Building("Shed", 24, 4, 8, 8, 3), Tree("Oak", 44, 4, 9, 2, 5)))
    made = create_buildings(drawn, [box(1, 0), box(23, 0), box(27, 0), box(40, 0)], Ground(),
                            "Building")
    # The third lies less than half on the shed, and a tree is no building.
    assert (made.added, made.skipped) == (2, 2)


def test_new_buildings_stand_on_the_ground():
    ground = Ground(0, 0.4)
    made = create_buildings(PROJECT, [box(20, 0), box(40, -30, 9.0)], ground, "Building")
    [near, far] = made.project.obstacles
    assert near.z_m == 0 and near.height_m == pytest.approx(0.4 * 8 + 3, abs=0.11)
    assert far.z_m == -12 and far.height_m == 9
    assert made.project.source_of("obstacles[0].z_m") == "data service"
    assert check_project(made.project) == []


def test_the_nearest_buildings_come_first_when_there_are_too_many():
    outlines = [box(10 * i, 10 * j) for i in range(5, 30) for j in range(20)]
    started = time.perf_counter()
    made = create_buildings(PROJECT, outlines[::-1], Ground(0.05, 0.1), "Building")
    assert time.perf_counter() - started < 3
    assert made.added == MOST_BUILDINGS and made.left_out == len(outlines) - MOST_BUILDINGS
    first, last = made.project.obstacles[0], made.project.obstacles[-1]
    assert math.hypot(first.x_m, first.y_m) == pytest.approx(50, abs=1)
    assert math.hypot(last.x_m, last.y_m) > 190


def test_the_building_at_the_centre_is_the_users_own():
    assert own_building(PROJECT, [box(20, 0), None, box(-4, -4)]) == 2
    assert own_building(PROJECT, [box(40, 0), box(15, 0)]) == 1  # the place is often the door
    assert own_building(PROJECT, [box(40, 0)]) is None and own_building(PROJECT, []) is None
    drawn = as_house(PROJECT, box(100, 0), "House")[0]
    assert own_building(drawn, [box(-4, -4)]) is None  # it is known already
    neighbour = as_neighbour(PROJECT, box(-4, -4), "Neighbour")
    assert own_building(neighbour, [box(-4, -4), box(10, 0)]) is None  # and so is this


def test_created_buildings_can_be_removed_again():
    before = replace(PROJECT, obstacles=(Tree("Oak", 44, 4, 9, 2, 5),),
                     sources={"obstacles[0].height_m": "user"})
    made = create_buildings(before, [box(20, 0), box(60, 0)], Ground(), "Building").project
    new = made.obstacles[1:]
    # Renamed, and something else drawn since then.
    changed = with_value(made, "obstacles[1].name", "Barn")
    changed = replace(changed, obstacles=(*changed.obstacles, Building("Shed", 0, 30, 4, 4, 3)))
    left = without_created(changed, new)
    assert [o.name for o in left.obstacles] == ["Oak", "Shed"]
    assert left.sources == before.sources and without_created(made, new) == before


# Forests within a distance (UX-14)


def wood(points, holes=(), **tags):
    if not holes:
        return way(points, natural="wood") | {"tags": {"natural": "wood"} | tags}
    relation = pieces([*points, points[0]], tags=tags)
    relation["members"] += pieces(*([*h, h[0]] for h in holes), role="inner")["members"]
    return relation | {"tags": {"landuse": "forest"} | tags}


def square(x1, y1, x2, y2):
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


def area_of(project):
    return shapely.union_all([forest_area(o) for o in project.obstacles if isinstance(o, Forest)])


def test_forests_are_cut_at_the_distance_and_keep_their_clearings(tmp_path):
    get = server(wood(square(20, -900, 900, 900), [square(40, -20, 80, 20)], leaf_type="needleleaved"),
                 wood(square(-60, 30, -30, 50), leaf_type="broadleaved", height="12"),
                 wood(square(-60, -50, -52, -42)))   # 64 m², too small
    found = forests_near(PLACE, tmp_path, 200, get=get)
    assert forests_near(PLACE, tmp_path, 200, get=get) == found and len(get.asked) == 1
    query = get.asked[0][1]["params"]["data"]
    assert "natural=wood" in query and "landuse=forest" in query and "out geom;" in query
    assert "is_in(59.33000,18.07000)" in query  # a forest whose edge is far away on every side
    made = create_forests(PROJECT, found, "Forest")
    assert (made.added, made.skipped, made.unknown) == (2, 0, 1)
    [small, large] = sorted(made.project.obstacles, key=lambda o: forest_area(o).area)
    assert small.height_m == 12 and not small.evergreen and large.height_m == 20 and large.evergreen
    assert made.project.source_of("obstacles[0].outline") == "data service"
    whole = area_of(made.project)
    assert whole.hausdorff_distance(shapely.Point(0, 0)) <= 200.5
    circle = shapely.Point(0, 0).buffer(200, 64).intersection(shapely.box(20, -900, 900, 900))
    assert forest_area(large).area == pytest.approx(circle.area - 1600, rel=0.02)
    assert not whole.contains(shapely.Point(60, 0)) and check_project(made.project) == []


def test_pieces_of_a_forest_are_joined_and_needless_corners_left_out(tmp_path):
    edge = [(x, 40 + (1.5 if x % 20 else 0)) for x in range(-100, 101, 10)]
    forest = pieces(edge, [(100, 40), (100, 120), (-100, 120)], [(-100, 120), (-100, 40)],
                    tags={"natural": "wood"})
    [found] = forests_near(PLACE, tmp_path, 300, get=server(forest))
    assert len(found.corners) <= 6
    assert area_of(create_forests(PROJECT, [found], "Forest").project).area == pytest.approx(
        16_000, rel=0.02)


def test_no_forest_stands_on_the_house():
    here = Wood(tuple(corners(*square(-50, -50, 50, 50))), (), None, None, "")
    free = area_of(create_forests(PROJECT, [here], "Forest").project)
    assert free.distance(shapely.Point(0, 0)) == pytest.approx(15, abs=0.4)
    drawn = as_house(PROJECT, box(10, 10), "House")[0]
    free = area_of(create_forests(drawn, [here], "Forest").project)
    assert free.distance(shapely.box(10, 10, 18, 18)) == pytest.approx(5, abs=0.1)
    assert free.contains(shapely.Point(0, 0))


def test_forests_are_never_created_twice(tmp_path):
    shapes = [wood(square(30, -100, 400, 100)), wood(square(60, 50, 120, 200), leaf_cycle="evergreen")]
    near = forests_near(PLACE, tmp_path, 150, get=server(*shapes))
    made = create_forests(PROJECT, near, "Forest")
    # Where two of them overlap, there is only one forest.
    parts = [forest_area(o) for o in made.project.obstacles]
    assert len(parts) == 2 and parts[0].intersection(parts[1]).area < 1
    assert [o.evergreen for o in made.project.obstacles] == [False, True]
    again = create_forests(made.project, near, "Forest")
    assert (again.added, again.skipped) == (0, 2) and again.project == made.project
    # A larger distance only adds what lies farther out.
    far = create_forests(made.project, forests_near(PLACE, tmp_path, 300, get=server(*shapes)), "Forest")
    new = shapely.union_all([forest_area(o) for o in far.project.obstacles[2:]])
    assert far.added >= 1 and new.intersection(shapely.union_all(parts)).area < 1
    assert shapely.union_all([new, *parts]).area == pytest.approx(
        shapely.Point(0, 0).buffer(300, 64).intersection(shapely.box(30, -100, 400, 100).union(
            shapely.box(60, 50, 120, 200))).area, rel=0.02)
    assert without_created(far.project, far.project.obstacles[2:]) == made.project


@pytest.mark.parametrize("tags, evergreen", [
    ({"leaf_cycle": "evergreen"}, True), ({"leaf_type": "needleleaved"}, True),
    ({"leaf_type": "needleleaved", "leaf_cycle": "deciduous"}, False),  # larch
    ({"leaf_type": "broadleaved"}, False), ({"leaf_type": "mixed"}, None), ({}, None)])
def test_what_trees_there_are(tags, evergreen, tmp_path):
    [found] = forests_near(PLACE, tmp_path, 100, get=server(wood(square(20, 20, 60, 60), **tags)))
    assert found.evergreen is evergreen
    made = create_forests(PROJECT, [found], "Forest")
    assert made.project.obstacles[0].evergreen is bool(evergreen)
    assert made.unsure == (evergreen is None)
    assert made.project.source_of("obstacles[0].evergreen") == (
        "default" if evergreen is None else "data service")


def test_failures_with_forests_are_explained(tmp_path):
    with pytest.raises(PlaceError) as error:
        forests_near(PLACE, tmp_path, 100, get=server(status=504))
    assert "OpenStreetMap" in translate(error.value, "en")
    assert forests_near(PLACE, tmp_path, 100, get=server()) == []


# What one step creates must never cover the user's own house, and never come twice


def test_a_forest_never_covers_the_house_whatever_comes_first():
    """The house is drawn after the forest, then enlarged and moved."""
    here = Wood(tuple(corners(*square(-80, -80, 80, 80))), (), None, None, "")
    project = create_forests(PROJECT, [here], "Forest").project
    drawn, _ = as_house(project, Outline(tuple(corners(*square(2, 2, 26, 12))), None, ""), "House")
    for changed in (drawn, with_value(drawn, "house[0].length_m", 40.0),
                    with_value(drawn, "house[0].x_m", -45.0)):
        roof = shapely.Polygon(base_of(changed.house[0]))
        assert area_of(changed).intersects(roof)  # what the user drew or fetched is kept
        open_ = area_of(with_house(changed))
        assert open_.distance(roof) == pytest.approx(5, abs=0.05)
        assert open_.area > 160 * 160 - 15**2 * math.pi - 50 * 20 - 100
        assert with_house(with_house(changed)) == with_house(changed)


def test_a_forest_that_is_smaller_than_the_clearing_gives_no_shade():
    drawn = as_house(PROJECT, box(0, 0), "House")[0]
    small = replace(drawn, surfaces=(replace(PROJECT.surfaces[0], x_m=60.0),), obstacles=(Forest("F", tuple(square(-2, -2, 6, 6))),))
    assert with_house(small).obstacles == () and check_project(small) == []


def test_a_row_of_houses_is_not_created_over_the_users_own():
    """OpenStreetMap often has one outline for a whole row."""
    drawn = as_house(PROJECT, box(0, 0), "House")[0]
    row = Outline(tuple(corners(*square(-10, 0, 20, 8))), None, "")
    beside = Outline(tuple(corners(*square(7.6, 0, 16, 8))), None, "")  # drawn 0.4 m too near
    made = create_buildings(drawn, [row], Ground(), "Building")
    assert (made.added, made.skipped, made.on_house) == (0, 0, 1)
    made = create_buildings(drawn, [beside], Ground(), "Building")
    assert (made.added, made.on_house) == (1, 0)


def test_what_was_moved_or_removed_by_hand_does_not_come_back():
    outlines = [box(20, 0), box(40, 0), box(60, 0)]
    made = create_buildings(PROJECT, outlines, Ground(), "Building").project
    first = made.obstacles
    moved = with_value(made, "obstacles[0].x_m", first[0].x_m + 6)
    changed = without(moved, "obstacles", 2)
    again = create_buildings(changed, outlines, Ground(), "Building", before=first)
    assert again.project == changed and (again.added, again.skipped) == (0, 3)
    # After the project was opened again, nothing is known but the project itself.
    later = create_buildings(moved, outlines, Ground(), "Building")
    assert later.project == moved
    # And one step removes them, the moved one too, but not what the user drew under an old name.
    own = replace(changed, obstacles=(*changed.obstacles, Building(first[2].name, 0, 30, 4, 4, 3)))
    assert [o.y_m for o in without_created(own, first).obstacles] == [30]


def test_a_moved_forest_leaves_no_slivers_behind():
    here = [Wood(tuple(corners(*square(30, -50, 90, 50))), (), None, None, "")]
    made = create_forests(PROJECT, here, "Forest").project
    moved = with_value(made, "obstacles[0].x_m", made.obstacles[0].x_m + 10)
    again = create_forests(moved, here, "Forest", before=made.obstacles)
    assert again.project == moved and (again.added, again.skipped) == (0, 1)


@pytest.mark.parametrize("obstacle", [
    Shape("Row", tuple(square(-10, -10, 20, 10)), 9), Building("Box", 0, 0, 30, 30, 9),
    Forest("Wood", tuple(square(-10, -10, 20, 10)))])
def test_panels_inside_an_obstacle_are_reported(obstacle):
    inside = replace(PROJECT, surfaces=(replace(PROJECT.surfaces[0], z_m=3.0),), obstacles=(obstacle,))
    [warning] = check_project(inside)
    assert obstacle.name in translate(warning, "en") and "4" in translate(warning, "en")
    above = replace(inside, surfaces=(replace(inside.surfaces[0], z_m=30.0),))
    assert check_project(above) == []
    beside = replace(inside, obstacles=(replace(obstacle, x_m=60.0),))
    assert check_project(beside) == []
