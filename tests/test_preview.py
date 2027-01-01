"""The live 3D view beside the map (UX-9)."""

import datetime as dt
import time
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from conftest import VALLEY, valley

from pvviability.elevation import Elevation, Ground, horizon_from
from pvviability.project import Building, Location, Project, RoofPart, Surface
from pvviability.scene import hours_of_sun, landscape, sun_position
from pvviability.shading import behind_terrain

pytest.importorskip("plotly")
from pvviability.scene_figure import (  # noqa: E402
    SHADED, landscape_figure, preview_figure, scene_figure)

STOCKHOLM = Location(59.33, 18.07)
BOX = Building("Box", 0, -12, length_m=2, width_m=4, height_m=3)
HOUSES = tuple(RoofPart(f"Part {i}", 14 * i, 0, 12, 9, 3, rotation_deg=90) for i in range(3))
NOON = pd.Timestamp("2025-06-21 12:00", tz="Europe/Stockholm")


def drawn(**values):
    return Project("Test", STOCKHOLM, **{"surfaces": (Surface("New", None, None),)} | values)


def names(figure):
    return [trace.name for trace in figure.data]


def test_preview_is_quick_and_has_no_playback():
    project = drawn(house=HOUSES, obstacles=tuple(
        Building(f"Box {i}", 5 * i, -15, 3, 3, 4) for i in range(10)), surfaces=(
        Surface("A", None, None, panel_count=20, rows=2, part="Part 0", face="right"),
        Surface("B", None, None, panel_count=20, rows=2, part="Part 1", face="right")))
    preview_figure(project, NOON)
    started = time.perf_counter()
    figure = preview_figure(project, NOON)
    assert time.perf_counter() - started < 0.3
    assert not figure.frames and not figure.layout.sliders and not figure.layout.updatemenus
    assert {"A", "B", "Part 2", "Box 9", "Sun"} <= set(names(figure))
    assert figure.layout.uirevision is not None  # keeps the camera


def test_preview_works_before_anything_is_chosen():
    assert "Ground" in names(preview_figure(drawn(), NOON))
    assert "Part 0" in names(preview_figure(drawn(house=HOUSES[:1]), NOON))
    broken = drawn(house=(replace(HOUSES[0], pitch_deg=95),))
    assert "Part 0" not in names(preview_figure(broken, NOON))


def test_preview_at_night_has_neither_sun_nor_shadows():
    figure = preview_figure(drawn(house=HOUSES), NOON - pd.Timedelta(hours=12))
    assert "Sun" not in names(figure) and "Shadow" not in names(figure)
    assert "Shadow" in names(preview_figure(drawn(house=HOUSES), NOON))


def test_the_live_view_and_the_day_view_agree():
    project = drawn(house=HOUSES[:1], obstacles=(BOX,), surfaces=(
        Surface("A", None, None, panel_count=8, part="Part 0", face="right"),))
    day = scene_figure(project, NOON.date())
    frame = next(f for f in day.frames if f.name == "15:00")
    live = preview_figure(project, NOON + pd.Timedelta(hours=3))
    assert list(live.data[-1].facecolor) == list(frame.data[-1].facecolor)


# Terrain (VI-19)


def trace(figure, name):
    return next(t for t in figure.data if t.name == name)


def test_the_ground_slopes_in_both_views():
    project, ground = drawn(house=HOUSES[:1], obstacles=(BOX,)), Ground(0, -0.2)
    ready = replace(project, surfaces=(
        Surface("A", None, None, panel_count=8, part="Part 0", face="right"),))
    for figure in (preview_figure(project, NOON, ground=ground),
                   scene_figure(ready, NOON.date(), ground=ground)):
        land = trace(figure, "Ground")
        assert max(land.z) == pytest.approx(-min(land.z), rel=0.8) and min(land.z) < -2
        assert figure.layout.scene.zaxis.range[0] <= min(land.z)
        cast = [t for t in figure.data if t.name == "Shadow"][0]
        x, y, z = (np.asarray(v, dtype=float) for v in (cast.x, cast.y, cast.z))
        assert z == pytest.approx(-0.2 * y, abs=0.1)
    # Playback moves the shadows along the slope too.
    frame = scene_figure(ready, NOON.date(), ground=ground).frames[30]
    assert frame.data[1].z is not None
    assert scene_figure(ready, NOON.date()).frames[30].data[1].z is None


def test_landscape_figure():
    line = np.arange(-5490, 5500, 90.0)
    x, y = (v.ravel() for v in np.meshgrid(line, line))
    near = Elevation(x, y, 300 + 0.05 * x, 90, "test", "")
    figure = landscape_figure(drawn(), landscape(near, near, 5000), NOON.date())
    land, path = trace(figure, "Ground"), trace(figure, "Path of the sun")
    assert np.min(land.z) == pytest.approx(50, abs=5) and np.max(land.z) == pytest.approx(550, abs=5)
    ratio, ranges = figure.layout.scene.aspectratio, figure.layout.scene
    scale = [r / (axis.range[1] - axis.range[0]) for r, axis in (
        (ratio.x, ranges.xaxis), (ratio.y, ranges.yaxis), (ratio.z, ranges.zaxis))]
    assert scale == pytest.approx([scale[0]] * 3)  # true proportions
    assert len(path.x) > 50
    # Lines every 20 m, with a height on every 100 m. Both count from the sea.
    assert land.contours.z.show and land.contours.z.size == 20 and land.contours.z.start % 20 == 0
    heights = trace(figure, "Height above sea level")
    assert set(heights.text) == {"100 m", "200 m", "300 m", "400 m", "500 m"}
    for x, z, label in zip(heights.x, heights.z, heights.text):
        assert 300 + 0.05 * x == pytest.approx(float(label.split()[0]), abs=5)
        assert z == pytest.approx(float(label.split()[0]), abs=80)
    assert "300 m" in trace(figure, "House").text[-1]


def test_landscape_on_flat_land_and_in_the_polar_night():
    x, y = (v.ravel() for v in np.meshgrid(np.arange(-5490, 5500, 90.0), np.arange(-5490, 5500, 90.0)))
    near = Elevation(x, y, 0 * x, 90, "test", "")
    dark = replace(drawn(), location=Location(69.65, 18.96))
    figure = landscape_figure(dark, landscape(near, near, 5000), dt.date(2025, 12, 21))
    assert not figure.frames and figure.layout.annotations
    assert "0 m" in trace(figure, "House").text[-1]


def test_mountain_shadows_move_over_the_landscape():
    project, land = in_the_valley(), landscape(*valley(), 5000)
    started = time.perf_counter()
    figure = landscape_figure(project, land, dt.date(2026, 6, 21), "sv")
    assert time.perf_counter() - started < 3
    assert len(figure.to_json()) < 4_000_000
    shares = {f.name: np.mean(np.asarray(f.data[0].surfacecolor) < SHADED) for f in figure.frames}
    assert shares["06:30"] > 0.5 and shares["13:45"] < 0.1 and shares["20:30"] > 0.5
    assert figure.layout.sliders[0].steps[0].label == figure.frames[0].name
    # Every frame changes the land and the sun, and nothing else.
    assert {tuple(figure.data[n].name for n in f.traces) for f in figure.frames} == {("Mark", "Sol")}


# Mountains in front of the sun (VI-20)


def in_the_valley(**values):
    return replace(drawn(house=HOUSES[:1], obstacles=(BOX,)), location=VALLEY,
                   horizon_deg=horizon_from(*valley()), **values)


@pytest.mark.parametrize("time, hidden", [("07:00", True), ("12:00", False), ("20:00", True)])
def test_no_sunlight_from_behind_the_mountains(time, hidden):
    moment = pd.Timestamp(f"2026-06-21 {time}", tz="Europe/Paris")
    project = replace(in_the_valley(), surfaces=(
        Surface("A", None, None, panel_count=8, part="Part 0", face="right"),))
    sun = sun_position(VALLEY, moment)
    assert sun.elevation.iloc[0] > 5 and behind_terrain(project, sun).tolist() == [hidden]
    figure = preview_figure(project, moment)
    day = scene_figure(project, moment.date())
    frame = next(f for f in day.frames if f.name == time)
    dark = "rgb(120,128,118)"
    for traces, numbers in ((figure.data, range(len(figure.data))), (frame.data, frame.traces)):
        named = {day.data[n].name if traces is frame.data else figure.data[n].name: t
                 for n, t in zip(numbers, traces)}
        assert (named["Ground"].color == dark) == hidden
        cast = np.ptp(np.asarray(named["Shadow"].x, dtype=float))
        assert cast < 1e-6 if hidden else cast > 1  # nothing throws a shadow of its own
        assert (set(named["A"].facecolor) == {"rgb(18,26,46)"}) == hidden


def test_when_the_sun_reaches_the_house():
    [(first, last)] = hours_of_sun(in_the_valley(), dt.date(2026, 6, 21))
    assert (first.hour, last.hour) == (8, 18)
    flat = replace(in_the_valley(), horizon_deg=None)
    [(first, last)] = hours_of_sun(flat, dt.date(2026, 6, 21))
    assert (first.hour, last.hour) == (5, 21)
    # A peak in the middle of the day parts the sunlight in two.
    peak = tuple(80.0 if i == 24 else 0.0 for i in range(48))
    assert len(hours_of_sun(replace(flat, horizon_deg=peak), dt.date(2026, 6, 21))) == 2
    assert hours_of_sun(replace(flat, horizon_deg=(60.0,)), dt.date(2026, 12, 21)) == []


def test_on_a_large_site_the_view_starts_at_the_house():
    small = preview_figure(drawn(house=HOUSES[:1]), NOON).layout.scene
    far = Building("Far", 400, 0, 10, 10, 8)
    large = preview_figure(drawn(house=HOUSES[:1], obstacles=(far,)), NOON).layout.scene
    assert small.camera.eye.y == -1.9
    middle = (large.xaxis.range[0] + large.xaxis.range[1]) / 2
    wide = large.xaxis.range[1] - large.xaxis.range[0]
    assert middle + large.camera.center.x * wide / 1.6 == pytest.approx(0, abs=1)
    away = np.hypot(large.camera.eye.x - large.camera.center.x,
                    large.camera.eye.y - large.camera.center.y) * wide / 1.6
    assert 50 < away < 200


def test_thin_triangles_are_drawn_too():
    """By default, Plotly leaves them out, and roofs and shadows get holes."""
    figure = preview_figure(drawn(house=HOUSES, obstacles=(BOX,)), NOON)
    meshes = [t for t in figure.data if t.type == "mesh3d"]
    assert meshes and all(t.lighting.facenormalsepsilon == 0 for t in meshes)
