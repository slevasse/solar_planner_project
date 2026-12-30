"""The live 3D view beside the map (UX-9)."""

import time
from dataclasses import replace

import pandas as pd
import pytest

from pvviability.project import Building, Location, Project, RoofPart, Surface

pytest.importorskip("plotly")
from pvviability.scene_figure import preview_figure, scene_figure  # noqa: E402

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
