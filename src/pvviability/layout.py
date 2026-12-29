"""Where every panel is, in metres from the site origin: x east, y north, z up."""

import math

import numpy as np

from .project import Project, Surface

POINTS_ACROSS = 2
POINTS_UP = 3


def axes(tilt_deg: float, azimuth_deg: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return unit vectors to the right, up the slope and out of a surface.

    Right is as seen by someone standing in front of the surface and looking at it.
    """
    tilt, azimuth = math.radians(tilt_deg), math.radians(azimuth_deg)
    right = np.array([-math.cos(azimuth), math.sin(azimuth), 0])
    up = np.array([-math.sin(azimuth) * math.cos(tilt), -math.cos(azimuth) * math.cos(tilt),
                   math.sin(tilt)])
    return right, up, np.cross(right, up)


def panel_count(project: Project, surface: Surface) -> int:
    """Return the number of panels, rounded when the size is given in kWp."""
    if surface.panel_count is not None:
        return int(surface.panel_count)
    return max(1, round(surface.kwp * 1000 / project.panel.power_w))


def panel_corners(project: Project, surface: Surface) -> np.ndarray:
    """Return the corners of every panel, with shape (panels, 4, 3).

    Rows fill from the front and the left. The corners run from lower left to lower right,
    upper right and upper left.
    """
    right, up, _ = axes(surface.tilt_deg, surface.azimuth_deg)
    width, depth = project.panel.width_m, project.panel.length_m
    if surface.landscape:
        width, depth = depth, width
    if surface.row_spacing_m is None:
        next_row = up * (depth + surface.gap_m)
    else:
        _, backwards, _ = axes(0, surface.azimuth_deg)
        next_row = backwards * surface.row_spacing_m

    count = panel_count(project, surface)
    per_row = math.ceil(count / surface.rows)
    row, column = np.divmod(np.arange(count), per_row)
    left = column * (width + surface.gap_m) - (per_row * (width + surface.gap_m)
                                               - surface.gap_m) / 2
    origin = np.array([surface.x_m, surface.y_m, surface.z_m])
    lower_left = origin + row[:, None] * next_row + left[:, None] * right
    outline = np.array([0 * right, width * right, width * right + depth * up, depth * up])
    return lower_left[:, None] + outline


def panel_points(corners: np.ndarray) -> np.ndarray:
    """Return evenly spread points on every panel, with shape (panels, points, 3)."""
    across = (np.arange(POINTS_ACROSS) + 0.5) / POINTS_ACROSS
    up = (np.arange(POINTS_UP) + 0.5) / POINTS_UP
    a, u = (grid.ravel()[None, :, None] for grid in np.meshgrid(across, up))
    start = corners[:, None, 0]
    return start + a * (corners[:, None, 1] - start) + u * (corners[:, None, 3] - start)
