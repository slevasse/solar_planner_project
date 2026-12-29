import numpy as np
import pytest

from pvviability.layout import panel_corners, panel_points
from pvviability.project import Location, Panel, Project, Surface


def corners(**surface):
    values = {"name": "Roof", "tilt_deg": 0, "azimuth_deg": 180, "gap_m": 0.0} | surface
    s = Surface(**values)
    panel = Panel(length_m=2.0, width_m=1.0)
    return panel_corners(Project("Test", Location(59, 18), (s,), panel=panel), s)


def test_one_panel_facing_south():
    c = corners(panel_count=1, tilt_deg=30, x_m=5, y_m=1, z_m=3)
    # lower left, lower right, upper right, upper left, seen from in front of the panel
    up = 2 * np.cos(np.radians(30))
    assert c[0] == pytest.approx(np.array(
        [[4.5, 1, 3], [5.5, 1, 3], [5.5, 1 + up, 4], [4.5, 1 + up, 4]]))


def test_one_panel_facing_east():
    c = corners(panel_count=1, tilt_deg=90, azimuth_deg=90)
    # facing east, the right-hand side seen from in front is north
    assert c[0] == pytest.approx(np.array([[0, -.5, 0], [0, .5, 0], [0, .5, 2], [0, -.5, 2]]))


def test_rows_on_one_plane_with_gaps():
    c = corners(panel_count=5, rows=2, gap_m=0.1)
    assert c.shape == (5, 4, 3)
    assert c[0, 0] == pytest.approx([-1.6, 0, 0])   # three panels and two gaps, centred
    assert c[1, 0] == pytest.approx([-0.5, 0, 0])
    assert c[3, 0] == pytest.approx([-1.6, 2.1, 0])  # second row, further up the slope


def test_free_standing_rows():
    c = corners(panel_count=4, rows=2, tilt_deg=30, row_spacing_m=4)
    assert c[2] - c[0] == pytest.approx(np.tile([0, 4, 0], (4, 1)))  # behind, at equal height


def test_landscape():
    c = corners(panel_count=1, landscape=True)
    assert np.ptp(c[0], axis=0) == pytest.approx([2, 1, 0])


def test_panel_count_from_kwp():
    assert len(corners(kwp=5.0)) == 11  # 440 W each
    assert len(corners(kwp=0.1)) == 1


def test_points_lie_inside_the_panel():
    points = panel_points(corners(panel_count=2))
    assert points.shape == (2, 6, 3)
    assert points[0, :, 0].min() > -1 and points[0, :, 0].max() < 0
    assert points[0].mean(axis=0)[:2] == pytest.approx([-0.5, 1])
