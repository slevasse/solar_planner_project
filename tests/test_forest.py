"""Forests: one object with an outline, clearings and a top that follows the ground (SH-15)."""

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
    monthly_transparency, save_project)
from pvviability.scene import forest_mesh, forest_shadow, obstacle_mesh
from pvviability.scene_figure import preview_figure
from pvviability.shading import (
    blocked_sky, direct_share, forest_area, forest_height, sky_share)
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


def test_a_forest_gives_the_same_shade_as_a_building_of_its_size():
    box = Building("Box", 0, -45, length_m=30, width_m=40, height_m=15, transparency_pct=4)
    r = np.random.default_rng(1)
    points = np.column_stack([r.uniform(-50, 50, 12), r.uniform(-20, 40, 12), r.uniform(0, 8, 12)])
    for count in (300, 3000):  # exact directions, and then whole degrees
        sun = suns(r.uniform(0, 360, count), r.uniform(0.5, 60, count))
        a, b = (direct_share(site(o), points, sun) for o in (WOOD, box))
        off = np.zeros(a.shape, dtype=bool)
        for turn, rise in ((0.51, 0), (-0.51, 0), (0, 0.51), (0, -0.51)):
            near = sun.assign(azimuth=sun.azimuth + turn, elevation=(sun.elevation + rise).clip(0.1))
            off |= direct_share(site(box), points, near) != b
        assert (a == b)[~off].all() and 0.02 < (b < 1).mean() < 0.9
        if count == 300:
            assert (a == b).all()
    sky = [sky_share(site(o), points, FLAT)[:, 6] for o in (WOOD, box)]
    assert sky[0] == pytest.approx(sky[1], abs=1e-9)


def test_light_through_a_forest():
    assert monthly_transparency(WOOD)[6] == pytest.approx(0.04)   # two crowns in a row
    assert monthly_transparency(WOOD)[0] == pytest.approx(0.36)
    assert monthly_transparency(replace(WOOD, evergreen=True)) == (0.01,) * 12
    assert monthly_transparency(replace(WOOD, transparency_pct=10.0)) == (0.1,) * 12
    # A forest around a clearing is crossed twice, but takes its share once.
    ring = Forest("Ring", SQUARE, 15, holes=(((-10, -50), (10, -50), (10, -40), (-10, -40)),))
    assert seen(site(ring), (0, 0, 0), 180, 5) == pytest.approx(0.04)
    assert seen(site(ring), (0, 0, 0), 180, 5, month=1) == pytest.approx(0.36)


def test_a_clearing_is_open_to_the_sky():
    ring = Forest("Ring", ((-50, -50), (50, -50), (50, 50), (-50, 50)), 20,
                  holes=(((-10, -10), (10, -10), (10, 10), (-10, 10)),))
    edge = np.degrees(np.arctan(20 / 10))
    assert seen(site(ring), (0, 0, 0), [90, 90, 0], [edge + 0.1, edge - 0.1, 80]).tolist() == [
        1, 0.04, 1]
    assert seen(site(replace(ring, holes=())), (0, 0, 0), 90, 89) == 0.04  # under the trees
    # Above the trees, only what lies lower than the trees is hidden.
    assert seen(site(replace(ring, holes=())), (0, 0, 25), 90, 1) == 1
    # A clearing that reaches past the edge of the forest makes no forest there.
    past = replace(ring, holes=(((40, -10), (80, -10), (80, 10), (40, 10)),))
    assert seen(site(past), (45, 0, 0), 90, 5) == 1


def test_the_top_follows_the_ground():
    hill = Ground(0, -0.2)  # the ground rises to the south
    above, below = WOOD, Forest("Wood", tuple((x, -y) for x, y in SQUARE), 15)
    top = [forest_height(f, hill, np.zeros((1, 3)), np.array([a]))[0, 0]
           for f, a in ((above, 180.0), (below, 0.0))]
    assert top[0] == pytest.approx(np.degrees(np.arctan((15 + 6) / 30)), abs=0.01)
    assert top[1] == pytest.approx(np.degrees(np.arctan((15 - 6) / 30)), abs=0.01)
    # The same slope as a net of heights gives the same answer.
    line = np.arange(-300, 301, 30.0)
    x, y = np.meshgrid(line, line)
    real = Ground(0, -0.2, Heights(line, hill.at(x, y)))
    assert forest_height(above, real, np.zeros((1, 3)), np.array([180.0]))[
        0, 0] == pytest.approx(top[0], abs=0.01)


def test_a_hill_inside_the_forest_counts():
    line = np.arange(-600, 601, 30.0)
    x, y = np.meshgrid(line, line)
    ground = Ground(heights=Heights(line, 60.0 * (1 - np.abs(y + 300) / 90).clip(0)))
    wood = Forest("Wood", ((-50, -500), (50, -500), (50, -100), (-50, -100)), 20)
    [[top]] = forest_height(wood, ground, np.zeros((1, 3)), np.array([180.0]))
    assert top == pytest.approx(np.degrees(np.arctan(80 / 300)), abs=0.3)  # 14.9°, not 11.3°


def test_forest_height_against_plain_ray_marching():
    ground = ground_near(valley()[0])
    r = np.random.default_rng(3)
    turn = np.sort(r.uniform(0, 2 * np.pi, 40))
    far = r.uniform(120, 300, 40)
    wood = Forest("Wood", tuple(zip(far * np.sin(turn), far * np.cos(turn))), 18, holes=(
        ((-80, -90), (90, -80), (70, 90), (-60, 70)),), x_m=20, y_m=-10)
    points = np.array([[0, 0, 3.0], [30, -40, 5.0], [400, 100, ground.at(400, 100) + 2]])
    azimuth = np.arange(0.5, 360, 7)
    area = shapely.transform(shapely.Polygon(wood.outline, wood.holes), lambda c: c + [20, -10])
    t = np.arange(0.25, 900, 0.5)
    for point, got in zip(points, forest_height(wood, ground, points, azimuth)):
        for a, value in zip(np.radians(azimuth), got):
            x, y = point[0] + t * np.sin(a), point[1] + t * np.cos(a)
            inside = shapely.contains_xy(area, x, y)
            slope = (ground.at(x, y) + 18 - point[2]) / t
            wanted = np.degrees(np.arctan(slope[inside].max())) if inside.any() else -90
            assert value == pytest.approx(wanted, abs=0.35)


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
                  {"evergreen": 1}, {"transparency_pct": 101}, {"holes": 5}):
        with pytest.raises(ProjectError):
            check_project(site(replace(ring, **wrong)))


@pytest.mark.parametrize("language, title", [("en", "Forests: Ring"), ("sv", "Skogar: Ring")])
def test_forests_are_listed_among_the_inputs(language, title):
    ring = Forest("Ring", SQUARE, holes=(SQUARE,))
    rows = {i.label: i.value for i in all_inputs(site(ring), language=language) if i.section == title}
    assert len(rows) == 7 and any("36" in value for value in rows.values())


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
    assert dark[0, 0] == pytest.approx(0.96) and dark[2, 0] == 0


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
    assert drawn.opacity == pytest.approx(0.96) and max(drawn.z) <= figure.layout.scene.zaxis.range[1]
    winter = preview_figure(project, pd.Timestamp("2026-01-21 12:00", tz="Europe/Paris"), ground=ground)
    assert next(t for t in winter.data if t.name == "Large").opacity == pytest.approx(0.64)
    started = time.perf_counter()
    day = scene_figure(project, moment.date(), ground=ground)
    assert time.perf_counter() - started < 6
    assert len(day.to_json()) < 12_000_000


@pytest.mark.parametrize("ground", [Ground(), ground_near(valley()[0])])
def test_a_forest_without_any_trees_left_is_refused_and_breaks_nothing(ground):
    bare = Forest("Bare", ((0, 0), (50, 0), (50, 40), (0, 40)),
                  holes=(((-1, -1), (60, -1), (60, 60), (-1, 60)),))
    with pytest.raises(ProjectError, match="Bare"):
        check_project(site(bare))
    assert len(forest_mesh(bare, ground).triangles) == 0
    preview_figure(site(bare), pd.Timestamp("2026-06-21 12:00", tz="Europe/Paris"), ground=ground)
