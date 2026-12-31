"""Forests: one object with an outline, clearings and a top that follows the ground (SH-15)."""

import json
import time
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
import shapely
from conftest import VALLEY, clear_sky, valley
from test_verdict import PROJECT, Weather

from pvviability.analysis import Sources, analyse, simulate_production
from pvviability.cli import main
from pvviability.elevation import Elevation, Ground, Heights, ground_near
from pvviability.inputs import all_inputs
from pvviability.production import simulate
from pvviability.project import (
    Building, Forest, Location, Project, ProjectError, Surface, check_project, load_project,
    monthly_transparency, save_project, with_value)
from pvviability.scene import forest_mesh, forest_shadow, forest_shadows, obstacle_mesh, sun_position
from pvviability.scene_figure import preview_figure
from pvviability.shading import (
    blocked_sky, direct_share, forest_area, forest_depth, sky_share)
from pvviability.weather import HorizonData, HorizonError

PLACE = Location(59.33, 18.07)
SQUARE = ((-20.0, -60.0), (20.0, -60.0), (20.0, -30.0), (-20.0, -30.0))
WOOD = Forest("Wood", SQUARE, height_m=15)
FLAT = np.array([0.0, 0.0, 1.0])
ROOF = Surface("Roof", 30, 180, panel_count=4, z_m=4)


def site(*obstacles, **values):
    return Project("Test", PLACE, (ROOF,), obstacles=obstacles, goal="energy", **values)


def suns(azimuth, elevation, month=7):
    azimuth, elevation = np.broadcast_arrays(np.atleast_1d(azimuth), np.atleast_1d(elevation))
    index = pd.DatetimeIndex([f"2023-{month:02d}-15 12:00"] * len(azimuth), tz="UTC")
    return pd.DataFrame({"azimuth": azimuth.astype(float), "elevation": elevation.astype(float)},
                        index=index)


def seen(project, point, azimuth, elevation, ground=Ground(), month=7):
    return direct_share(project, np.array([point], dtype=float), suns(azimuth, elevation, month),
                        ground)[0]


def test_a_forest_shades_where_a_building_of_its_size_does():
    box = Building("Box", 0, -45, length_m=30, width_m=40, height_m=15)
    r = np.random.default_rng(1)
    points = np.column_stack([r.uniform(-50, 50, 12), r.uniform(-20, 40, 12), r.uniform(0, 8, 12)])
    for count in (300, 3000):  # exact directions, and then whole degrees
        sun = suns(r.uniform(0, 360, count), r.uniform(0.5, 60, count))
        a, b = (direct_share(site(o), points, sun) for o in (WOOD, box))
        # Where the way through the trees is very short, nearly all light is left.
        differs = (a < 0.97) != (b == 0)
        assert differs.mean() < 0.004 and 0.02 < (b < 1).mean() < 0.9
        assert (a[b == 0] > 0).all()


def marched(forest, ground, point, azimuth, elevation, step=0.1):
    """Return the metres of trees on a ray, by looking at every step."""
    area = shapely.transform(shapely.Polygon(forest.outline, forest.holes),
                             lambda c: c + [forest.x_m, forest.y_m])
    a, e = np.radians(azimuth), np.radians(elevation)
    t = np.arange(step / 2, 900, step)
    x, y = point[0] + t * np.sin(a) * np.cos(e), point[1] + t * np.cos(a) * np.cos(e)
    z = point[2] + t * np.sin(e)
    return step * (shapely.contains_xy(area, x, y) & (z < ground.at(x, y) + forest.height_m)).sum()


@pytest.mark.parametrize("ground", [Ground(), Ground(0.1, -0.2), ground_near(valley()[0])],
                         ids=("flat", "slope", "real"))
@pytest.mark.parametrize("many", [False, True])
def test_metres_of_trees_against_plain_ray_marching(ground, many):
    ring = Forest("Ring", ((-70, 20), (80, 25), (90, 160), (-20, 130), (-90, 150)), 18,
                  holes=(((-10, 60), (40, 60), (40, 100), (-10, 100)),), x_m=5, y_m=-3)
    r = np.random.default_rng(5)
    azimuth, elevation = r.uniform(-80, 80, 60) % 360, r.uniform(1, 45, 60)
    if many:  # in whole degrees, as for a weather record
        azimuth = azimuth.round()
        filler = np.repeat(np.arange(0.5, 360), 2)
        asked = np.r_[azimuth, filler], np.r_[elevation, np.full(len(filler), 5.0)]
    else:
        asked = azimuth, elevation
    points = np.array([[0, 0, ground.at(0, 0) + 4.0], [15, 72, ground.at(15, 72) + 2.0],
                       [-20, 10, ground.at(-20, 10) + 25]])  # beside, in the clearing, and above
    got = forest_depth(ring, ground, points, *asked)[:, :60]
    wanted = np.array([[marched(ring, ground, p, a, e) for a, e in zip(azimuth, elevation)]
                       for p in points])
    assert (wanted > 1).mean() > 0.25
    light = [0.45 ** (metres / 10) for metres in (got, wanted)]
    assert np.abs(light[0] - light[1]).max() < 0.02


def test_light_fades_with_the_distance_through_a_forest():
    def strip(depth, **values):
        return Forest("Strip", ((-900, -20 - depth), (900, -20 - depth), (900, -20), (-900, -20)),
                      30, **values)

    along = np.cos(np.radians(1))
    for values, month, left in (({}, 7, 0.45), ({}, 1, 0.78), ({"evergreen": True}, 7, 0.32),
                                ({"light_after_10m_pct": 60.0}, 7, 0.6)):
        for depth in (5, 10, 20, 40):
            assert seen(site(strip(depth, **values)), (0, 0, 2), 180, 1, month=month)[
                0] == pytest.approx(left ** (depth / 10 / along), abs=0.005)
    near = strip(10)
    behind = replace(near, name="Behind", y_m=-10.0)
    assert seen(site(near, behind), (0, 0, 2), 180, 1) == pytest.approx(
        seen(site(strip(20)), (0, 0, 2), 180, 1), abs=0.005)
    assert seen(site(strip(10, light_after_10m_pct=0.0)), (0, 0, 2), 180, 1)[0] == 0
    assert seen(site(strip(10, light_after_10m_pct=100.0)), (0, 0, 2), 180, 1)[0] == 1


def test_the_light_does_not_jump_at_the_top_of_a_forest():
    top = np.degrees(np.arctan(15 / 30))
    light = seen(site(WOOD), (0, 0, 0), 180, np.arange(top - 8, top + 1, 0.05))
    assert np.abs(np.diff(light)).max() < 0.02 and light[0] < 0.4
    assert light[-1] == 1


def test_a_sky_behind_trees_agrees_with_the_direct_light():
    points = np.array([[0, 0, 3.0], [10, 5, 6.0]])
    sky = sky_share(site(WOOD), points, FLAT)
    azimuth, elevation = (g.ravel() for g in np.meshgrid(np.arange(1.5, 360, 3), np.arange(1, 90, 2)))
    weight = np.sin(np.radians(elevation)) * np.cos(np.radians(elevation))
    for month in (1, 7):
        rays = direct_share(site(WOOD), points, suns(azimuth, elevation, month))
        assert sky[:, month - 1] == pytest.approx(rays @ weight / weight.sum(), abs=1e-6)


def test_a_clearing_is_open_to_the_sky():
    ring = Forest("Ring", ((-50, -50), (50, -50), (50, 50), (-50, 50)), 20,
                  holes=(((-10, -10), (10, -10), (10, 10), (-10, 10)),))
    edge = np.degrees(np.arctan(20 / 10))
    assert seen(site(ring), (0, 0, 0), [90, 90, 0], [edge + 0.1, edge - 5, 80]) == pytest.approx(
        [1, 0.45 ** ((20 / np.sin(np.radians(edge - 5)) - 10 / np.cos(np.radians(edge - 5))) / 10), 1], abs=0.01)
    assert seen(site(replace(ring, holes=())), (0, 0, 0), 90, 80) == pytest.approx(
        0.45 ** (2 / np.sin(np.radians(80))), abs=0.01)  # under the trees
    # Above the trees, only what lies lower than the trees is hidden.
    assert seen(site(replace(ring, holes=())), (0, 0, 25), 90, 1) == 1
    # A clearing that reaches past the edge of the forest makes no forest there.
    past = replace(ring, holes=(((40, -10), (80, -10), (80, 10), (40, 10)),))
    assert seen(site(past), (45, 0, 0), 90, 5) == 1


def top_of(forest, ground, point, azimuth):
    """Return how high the forest is seen, in degrees."""
    heights = np.arange(0.5, 89, 0.02)
    way = forest_depth(forest, ground, np.array([point], dtype=float),
                       np.full(len(heights), azimuth), heights)[0]
    return heights[way > 0].max(initial=0)


def test_the_top_follows_the_ground():
    hill = Ground(0, -0.2)  # the ground rises to the south
    above, below = WOOD, Forest("Wood", tuple((x, -y) for x, y in SQUARE), 15)
    top = [top_of(f, hill, (0, 0, 0), a)
           for f, a in ((above, 180.0), (below, 0.0))]
    assert top[0] == pytest.approx(np.degrees(np.arctan((15 + 6) / 30)), abs=0.03)
    assert top[1] == pytest.approx(np.degrees(np.arctan((15 - 6) / 30)), abs=0.03)
    # The same slope as a net of heights gives the same answer.
    line = np.arange(-300, 301, 30.0)
    x, y = np.meshgrid(line, line)
    real = Ground(0, -0.2, Heights(line, hill.at(x, y)))
    assert top_of(above, real, (0, 0, 0), 180.0) == pytest.approx(top[0], abs=0.03)


def test_a_hill_inside_the_forest_counts():
    line = np.arange(-600, 601, 30.0)
    x, y = np.meshgrid(line, line)
    ground = Ground(heights=Heights(line, 60.0 * (1 - np.abs(y + 300) / 90).clip(0)))
    wood = Forest("Wood", ((-50, -500), (50, -500), (50, -100), (-50, -100)), 20)
    top = top_of(wood, ground, (0, 0, 0), 180.0)
    assert top == pytest.approx(np.degrees(np.arctan(80 / 300)), abs=0.3)  # 14.9°, not 11.3°


def test_the_top_of_a_forest_against_plain_ray_marching():
    ground = ground_near(valley()[0])
    r = np.random.default_rng(3)
    turn = np.sort(r.uniform(0, 2 * np.pi, 40))
    far = r.uniform(120, 300, 40)
    wood = Forest("Wood", tuple(zip(far * np.sin(turn), far * np.cos(turn))), 18, holes=(
        ((-80, -90), (90, -80), (70, 90), (-60, 70)),), x_m=20, y_m=-10)
    points = np.array([[0, 0, 3.0], [30, -40, 5.0], [400, 100, ground.at(400, 100) + 2]])
    area = shapely.transform(shapely.Polygon(wood.outline, wood.holes), lambda c: c + [20, -10])
    t = np.arange(0.25, 900, 0.5)
    for point in points:
        for azimuth in np.arange(0.5, 360, 7):
            a = np.radians(azimuth)
            x, y = point[0] + t * np.sin(a), point[1] + t * np.cos(a)
            inside = shapely.contains_xy(area, x, y)
            slope = (ground.at(x, y) + 18 - point[2]) / t
            wanted = np.degrees(np.arctan(slope[inside].max())) if inside.any() else 0
            if wanted > 1:
                assert top_of(wood, ground, point, azimuth) == pytest.approx(wanted, abs=0.35)


def test_a_large_forest_is_quick():
    turn = np.linspace(0, 2 * np.pi, 400, endpoint=False)
    far = 300 + 60 * np.sin(9 * turn)
    wood = Forest("Wood", tuple(zip(far * np.sin(turn), far * np.cos(turn))), holes=(
        ((-60, -60), (60, -60), (60, 60), (-60, 60)),))
    project, ground = site(wood), ground_near(valley()[0])
    weather = clear_sky(PLACE)
    started = time.perf_counter()
    simulate(project, weather, ground)
    assert time.perf_counter() - started < 3


# In the project


def test_forests_are_saved_and_checked(tmp_path):
    ring = Forest("Ring", SQUARE, holes=(((-10.0, -50.0), (10.0, -50.0), (0.0, -40.0)),), x_m=3.0,
                  evergreen=True)
    save_project(site(ring), tmp_path / "p.json")
    assert '"kind": "forest"' in (tmp_path / "p.json").read_text()
    assert load_project(tmp_path / "p.json").obstacles == (ring,)
    assert check_project(site(ring)) == []
    for wrong in ({"outline": ((0, 0), (1, 1))}, {"holes": (((0, 0), (1, 1)),)}, {"height_m": 0},
                  {"evergreen": 1}, {"light_after_10m_pct": 101}, {"holes": 5}):
        with pytest.raises(ProjectError):
            check_project(site(replace(ring, **wrong)))


@pytest.mark.parametrize("language, title", [("en", "Forests: Ring"), ("sv", "Skogar: Ring")])
def test_forests_are_listed_among_the_inputs(language, title):
    ring = Forest("Ring", SQUARE, holes=(SQUARE,))
    rows = {i.label: i.value for i in all_inputs(site(ring), language=language) if i.section == title}
    assert len(rows) == 7 and any("78" in value for value in rows.values())


class Terrain:
    """Land that rises 20% to the south, and a flat horizon."""

    def __init__(self, broken=False):
        self.asked, self.broken = 0, broken

    def fetch(self, location, reach_m, cell_m):
        self.asked += 1
        if self.broken:
            raise HorizonError("no answer")
        line = np.arange(-1800, 1801, 30.0)
        x, y = (v.ravel() for v in np.meshgrid(line, line))
        return Elevation(x, y, 400 - 0.2 * y, 30, "test", "")

    def fetch_horizon(self, location, reach_km=60):
        return HorizonData((0.0,) * 48, "test", "")


def test_the_ground_is_only_loaded_for_forests():
    def run(project, horizon=True, broken=False):
        ground = Terrain(broken)
        done = simulate_production(project, Sources(
            Weather(), Terrain() if horizon else None, ground=ground if horizon else None), (2021, 2021))
        return done, ground.asked

    without, asked = run(site())
    assert asked == 0 and without.ground.flat
    sloping, asked = run(site(WOOD))
    assert asked == 1 and sloping.ground.at(0, -100) == pytest.approx(20, abs=0.5)
    flat, _ = run(site(WOOD), horizon=False)
    assert flat.ground.flat
    kwh = [d.production.ac_kwh.sum() for d in (without, flat, sloping)]
    assert kwh[0] > kwh[1] > kwh[2]
    with pytest.raises(HorizonError):
        run(site(WOOD), broken=True)


def test_every_step_uses_the_same_ground():
    project = replace(PROJECT, obstacles=(Forest("Wood", ((-60, -60), (60, -60), (60, -15), (-60, -15)), 15),))
    a = analyse(project, Sources(Weather(), Terrain(), ground=Terrain()), (2021, 2021))
    produced = a.period.frame.production_kwh.sum() / a.period.years
    assert produced == pytest.approx(a.simulated.production.ac_kwh.sum(), rel=0.02)
    dark = blocked_sky(a.project, np.array([180.0]), np.array([20.0, 40.0, 60.0]), 7,
                       a.simulated.ground)
    assert 0.8 < dark[0, 0] < 1 and dark[2, 0] == 0


def test_the_command_line_knows_forests(tmp_path, capsys):
    class Source(Weather, Terrain):
        def __init__(self):
            Terrain.__init__(self)
            self.ground = Terrain()

        fetch = Weather.fetch

    project = Project("Test", PLACE, (ROOF,), obstacles=(WOOD,), goal="energy")
    save_project(project, tmp_path / "p.json")
    source = Source()
    assert main(["run", str(tmp_path / "p.json"), "--years", "2021-2021"],
                source=source) == 0
    written = capsys.readouterr().out
    assert 'Forest "Wood"' in written and "1 obstacle" in written and source.ground.asked == 1
    many = replace(WOOD, outline=tuple((float(i), float(i * i)) for i in range(40)))
    save_project(replace(project, obstacles=(many,)), tmp_path / "p.json")
    main(["run", str(tmp_path / "p.json"), "--years", "2021-2021",
          "--no-horizon"], source=source)
    assert "40 corners" in capsys.readouterr().out and source.ground.asked == 1


def test_a_place_in_the_valley_can_be_calculated_with_a_forest():
    near, _ = valley()
    ground = ground_near(near)
    points = np.array([[0.0, 0.0, 5.0]])
    wood = replace(WOOD, outline=((60, 60), (300, 60), (300, 300), (60, 300)))
    project = replace(site(wood), location=VALLEY)
    assert sky_share(project, points, FLAT, ground).shape == (1, 12)
    assert (sky_share(project, points, FLAT, ground) < 1).all()


def test_a_file_from_before_keeps_about_the_same_light(tmp_path):
    save_project(site(WOOD), tmp_path / "p.json")
    raw = json.loads((tmp_path / "p.json").read_text())
    del raw["obstacles"][0]["light_after_10m_pct"]
    for old, new in ((None, None), (16, 63.2), (0, 0), ([4] * 12, (44.7,) * 12)):
        raw["obstacles"][0]["transparency_pct"] = old
        raw["sources"] = {"obstacles[0].transparency_pct": "default"}
        (tmp_path / "old.json").write_text(json.dumps(raw))
        project = load_project(tmp_path / "old.json")
        assert project.obstacles[0].light_after_10m_pct == (new if new is None else pytest.approx(new, abs=0.05))
        assert project.source_of("obstacles[0].light_after_10m_pct") == "default"
        check_project(project)


# Drawn


RING = Forest("Ring", ((-70, 20), (80, 25), (90, 160), (-20, 130), (-90, 150)), 18,
              holes=(((-10, 60), (40, 60), (40, 100), (-10, 100)),), x_m=5, y_m=-3)


@pytest.mark.parametrize("ground", [Ground(), Ground(0.1, -0.2), ground_near(valley()[0])],
                         ids=("flat", "slope", "real"))
def test_the_mesh_of_a_forest(ground):
    mesh = obstacle_mesh(RING, ground)
    x, y, z = mesh.vertices.T
    above = z - ground.at(x, y)
    assert np.minimum(abs(above), abs(above - 18)).max() < 1e-6  # on the ground, or at the top
    a, b, c = (mesh.vertices[mesh.triangles[:, i]] for i in range(3))
    top = (above[mesh.triangles] > 1).all(axis=1)
    size = np.abs((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]) / 2
    assert size[top].sum() == pytest.approx(forest_area(RING).area, rel=1e-6)
    # Nothing covers the clearing, and it has walls.
    middle = (a + b + c)[top][:, :2] / 3
    assert not shapely.contains_xy(shapely.box(-4, 58, 44, 96), *middle.T).any()
    walls = mesh.vertices[mesh.triangles[size < 1e-6]].reshape(-1, 3)
    assert (np.hypot(walls[:, 0] - -5, walls[:, 1] - 57) < 0.01).any()
    if ground.heights is not None:  # the top bends with the ground
        edges = np.linalg.norm(a[top] - b[top], axis=1)
        assert edges.max() < 50


def test_the_shadow_of_a_forest_has_a_hole_where_its_clearing_is():
    high = forest_shadow(RING, Ground(), 180.0, 60.0)
    away = 18 / np.tan(np.radians(60))
    assert forest_area(RING).difference(high).area < 0.1 and len(high.interiors) == 1
    [gap] = high.interiors
    assert shapely.Polygon(gap).area == pytest.approx(50 * (40 - away), rel=0.01)
    assert not len(forest_shadow(RING, Ground(), 180.0, 20.0).interiors)  # the sun is too low


def test_forests_in_the_live_view_and_over_a_day():
    pytest.importorskip("plotly")
    from pvviability.scene_figure import preview_figure, scene_figure

    ground = ground_near(valley()[0])
    turn = np.linspace(0, 2 * np.pi, 200, endpoint=False)
    far = 330 + 60 * np.sin(9 * turn)
    large = Forest("Large", tuple(zip(far * np.sin(turn), far * np.cos(turn))), holes=(
        ((-60, -60), (60, -60), (60, 60), (-60, 60)),))
    project = replace(site(large, Building("Shed", 20, 20, 5, 5, 3)), location=VALLEY)
    moment = pd.Timestamp("2026-06-21 15:00", tz="Europe/Paris")
    preview_figure(project, moment, ground=ground)
    started = time.perf_counter()
    figure = preview_figure(project, moment + pd.Timedelta(minutes=15), ground=ground)
    assert time.perf_counter() - started < 0.5
    drawn = next(t for t in figure.data if t.name == "Large")
    assert drawn.opacity == pytest.approx(1 - 0.45**2) and max(drawn.z) <= figure.layout.scene.zaxis.range[1]
    winter = preview_figure(project, pd.Timestamp("2026-01-21 12:00", tz="Europe/Paris"), ground=ground)
    assert next(t for t in winter.data if t.name == "Large").opacity == pytest.approx(1 - 0.78**2)
    started = time.perf_counter()
    day = scene_figure(project, moment.date(), ground=ground)
    assert time.perf_counter() - started < 6
    assert len(day.to_json()) < 12_000_000


def light_on_map(project, points, moment, ground):
    """Return the light that the map shows at each point, from the zones that cover it."""
    pytest.importorskip("streamlit")
    from pvviability.app.site_map import shadows
    from pvviability.geo import to_site

    light = np.ones(len(points))
    for shape in shadows(project, moment, ground)["shapes"]:
        rings = [[to_site(project.location, *c) for c in ring] for ring in shape["rings"]]
        inside = np.zeros(len(points), dtype=bool)
        for ring in rings:  # each hole takes away what the ring around it gave
            inside ^= shapely.contains_xy(shapely.Polygon(ring), *points[:, :2].T)
        light[inside] *= 1 - shape["strength"]
    return light


@pytest.mark.parametrize("ground", [Ground(), ground_near(valley()[0])], ids=("flat", "real"))
@pytest.mark.parametrize("hour, evergreen", [(8, False), (11, True), (18, False)])
def test_the_map_and_the_3d_view_show_how_dark_the_shade_is(ground, hour, evergreen):
    pytest.importorskip("plotly")
    wood = replace(RING, holes=(), evergreen=evergreen)
    project = replace(site(wood), location=VALLEY)
    moment = pd.Timestamp(f"2026-06-21 {hour}:00", tz="Europe/Paris")
    r = np.random.default_rng(4)
    points = np.column_stack([r.uniform(-140, 140, 5000), r.uniform(-60, 220, 5000), np.zeros(5000)])
    points[:, 2] = ground.at(*points[:, :2].T) + 0.03
    sun = sun_position(VALLEY, moment)
    true = direct_share(project, points, sun, ground)[:, 0]
    shown = light_on_map(project, points, moment, ground)
    # The zones end at 100, 70, 35 and 10% of the light.
    zones = len(set(shown.round(3)))
    assert zones >= 4, set(shown.round(3))
    assert (np.abs(shown - true) < 0.2).mean() > 0.97
    figure = preview_figure(project, moment, ground=ground)
    in_3d = np.ones(len(points))
    for trace in (t for t in figure.data if t.name == "Shadow"):
        corners = np.column_stack([trace.x, trace.y])[np.column_stack([trace.i, trace.j, trace.k])]
        covered = shapely.contains_xy(shapely.union_all([
            s for s in shapely.polygons(corners.astype(float)) if s.area > 1e-6]).buffer(0.01), *points[:, :2].T)
        grey = int(trace.color[4:].split(",")[0])
        in_3d[covered] = grey
    # The same zones, with the same step from light to dark.
    tones = {tone: set(in_3d[(shown > tone - 0.01) & (shown < tone + 0.01)]) for tone in set(shown.round(3))}
    common = [pd.Series(in_3d[np.abs(shown - tone) < 0.01]).mode()[0] for tone in sorted(tones, reverse=True)]
    assert common[1:] == sorted(common[1:], reverse=True) and len(set(common)) == zones
    same = sum((in_3d[np.abs(shown - tone) < 0.01] == c).sum()
               for tone, c in zip(sorted(tones, reverse=True), common))
    assert same / len(points) > 0.97


@pytest.mark.parametrize("share, zones", [(0.0, 1), (100.0, 0), (45.0, 4)])
def test_a_forest_that_lets_all_or_no_light_through(share, zones):
    found = forest_shadows(replace(RING, light_after_10m_pct=share), Ground(), 180.0, 30.0, share / 100)
    assert len(found) == zones
    if zones == 1:
        assert found[0][0] == 0
    for (_, one), (_, other) in zip(found, found[1:]):
        assert one.intersection(other).area < 1e-3


@pytest.mark.parametrize("ground", [Ground(), ground_near(valley()[0])])
def test_a_forest_without_any_trees_left_is_refused_and_breaks_nothing(ground):
    bare = Forest("Bare", ((0, 0), (50, 0), (50, 40), (0, 40)),
                  holes=(((-1, -1), (60, -1), (60, 60), (-1, 60)),))
    with pytest.raises(ProjectError, match="Bare"):
        check_project(site(bare))
    assert len(forest_mesh(bare, ground).triangles) == 0
    preview_figure(site(bare), pd.Timestamp("2026-06-21 12:00", tz="Europe/Paris"), ground=ground)


def test_a_forest_from_before_says_that_its_light_changed(tmp_path):
    f = tmp_path / "p.json"
    save_project(site(WOOD), f)
    raw = json.loads(f.read_text())
    del raw["sources"]["obstacles[0].light_after_10m_pct"], raw["obstacles"][0]["light_after_10m_pct"]
    raw["obstacles"][0]["transparency_pct"] = 30
    f.write_text(json.dumps(raw))
    project = load_project(f)
    [warning] = [w for w in check_project(project) if getattr(w, "key", "") == "warn_forest_light"]
    assert "30%" in warning and "74%" in warning and project.obstacles[0].name in warning
    # It is still there after saving, until the user gives a value.
    save_project(project, f)
    assert warning in check_project(load_project(f))
    decided = with_value(project, "obstacles[0].light_after_10m_pct", 70.0)
    assert not [w for w in check_project(decided) if getattr(w, "key", "") == "warn_forest_light"]
    # Nothing is said about a forest without a value of its own.
    raw["obstacles"][0]["transparency_pct"] = None
    f.write_text(json.dumps(raw))
    assert not [w for w in check_project(load_project(f)) if "30%" in w or "fades" in w]
