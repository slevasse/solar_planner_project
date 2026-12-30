"""The live 3D view beside the map (UX-9)."""

import time
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from pvviability.elevation import Elevation, Ground
from pvviability.project import Building, Location, Project, RoofPart, Surface

pytest.importorskip("plotly")
from pvviability.scene_figure import (  # noqa: E402
    landscape_figure, preview_figure, scene_figure)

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
    near = Elevation(x, y, 300 + 0.2 * x, 90, "test", "")
    started = time.perf_counter()
    figure = landscape_figure(drawn(), near, NOON.date())
    assert time.perf_counter() - started < 1
    land, path = trace(figure, "Ground"), trace(figure, "Sun")
    assert max(land.z) == pytest.approx(1000, abs=20)
    ratio, ranges = figure.layout.scene.aspectratio, figure.layout.scene
    scale = [r / (axis.range[1] - axis.range[0]) for r, axis in (
        (ratio.x, ranges.xaxis), (ratio.y, ranges.yaxis), (ratio.z, ranges.zaxis))]
    assert scale == pytest.approx([scale[0]] * 3)  # true proportions
    assert len(path.x) > 50 and "House" in names(figure)
