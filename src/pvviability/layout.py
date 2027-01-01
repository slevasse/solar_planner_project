"""Where every panel is, in metres from the site origin: x east, y north, z up."""

import math
from dataclasses import dataclass, replace

import numpy as np

from .project import Project, ProjectError, Surface

EARTH_RADIUS_M = 6_371_000
POINTS_ACROSS = 2
POINTS_UP = 3


@dataclass(frozen=True)
class Fit:
    """Whether the panels have room on their surface, and how many would."""

    fits: bool | None        # None: the roof size is unknown, so nothing was checked
    panels: int
    columns: int
    needed_width_m: float    # with margins
    needed_length_m: float
    most_panels: int | None  # with the same panel direction, gaps and margins
    outside: int = 0         # panels off the face of a house part, or inside another part


@dataclass(frozen=True)
class Mesh:
    """A shape in 3D, made of triangles."""

    vertices: np.ndarray   # (points, 3) in metres
    triangles: np.ndarray  # (triangles, 3), numbers of the points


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
    width, depth = panel_size(project, surface)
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


def field_corners(project: Project, surface: Surface) -> np.ndarray:
    """Return the four corners of the whole panel field, from the lower left and around it."""
    corners = panel_corners(project, surface)
    per_row = math.ceil(len(corners) / surface.rows)
    left, right = corners[0, 0], corners[per_row - 1, 1]
    top = corners[(len(corners) - 1) // per_row * per_row, 3]
    return np.array([left, right, right + top - left, top])


def check_fit(project: Project, surface: Surface) -> Fit:
    """Compare the space that the panels need with the size of the roof."""
    width, depth = panel_size(project, surface)
    step_across, step_up = width + surface.gap_m, depth + surface.gap_m
    if surface.row_spacing_m is not None:
        depth *= math.cos(math.radians(surface.tilt_deg))  # as seen from above
        step_up = surface.row_spacing_m
    count, margins = panel_count(project, surface), 2 * surface.edge_margin_m
    columns = math.ceil(count / surface.rows)
    needed_width = (columns - 1) * step_across + width + margins
    needed_length = (surface.rows - 1) * step_up + depth + margins
    if surface.part is not None:
        return _fit_on_face(project, surface, Fit(
            None, count, columns, needed_width, needed_length, None))
    if surface.roof_width_m is None or surface.roof_length_m is None:
        return Fit(None, count, columns, needed_width, needed_length, None)

    def how_many(space, size, step):
        return max(0, math.floor((space - margins - size) / step + 1e-9) + 1)

    return Fit(
        fits=needed_width <= surface.roof_width_m + 1e-9
        and needed_length <= surface.roof_length_m + 1e-9,
        panels=count, columns=columns, needed_width_m=needed_width,
        needed_length_m=needed_length,
        most_panels=how_many(surface.roof_width_m, width, step_across)
        * how_many(surface.roof_length_m, depth, step_up))


def _fit_on_face(project: Project, surface: Surface, fit: Fit) -> Fit:
    from .house import fill_face, panels_that_fit  # house needs the functions above

    outside = int((~panels_that_fit(project, surface)).sum())
    try:
        most = fill_face(project, surface).panel_count
    except ProjectError:
        most = 0
    return replace(fit, fits=outside == 0, outside=outside,
                   most_panels=most if outside else max(most, fit.panels))


def roof_from_corners(corners: list[tuple[float, float]]) -> tuple[float, float, float]:
    """Return the direction, the width and the length on the ground of a roof on a map.

    corners holds latitude and longitude. The first two are the ends of the lowest edge.
    """
    points = np.radians(np.array(corners, dtype=float))
    middle = points.mean(axis=0)
    north = (points[:, 0] - middle[0]) * EARTH_RADIUS_M
    east = (points[:, 1] - middle[1]) * EARTH_RADIUS_M * math.cos(middle[0])
    flat = np.column_stack([east, north])
    edge = flat[1] - flat[0]
    width = float(np.linalg.norm(edge))
    outward = np.array([edge[1], -edge[0]]) / width
    if outward @ (flat[0] - flat.mean(axis=0)) < 0:
        outward = -outward
    depth = float((-(flat - flat[0]) @ outward).max())
    return math.degrees(math.atan2(*outward)) % 360, width, depth


def suggest_rows(project: Project, surface: Surface) -> int:
    """Return how many rows to split the panels into, from the roof width if it is known."""
    width, _ = panel_size(project, surface)
    columns = 10
    if surface.roof_width_m is not None:
        space = surface.roof_width_m - 2 * surface.edge_margin_m - width
        columns = max(1, math.floor(space / (width + surface.gap_m) + 1e-9) + 1)
    return math.ceil(panel_count(project, surface) / columns)


def panel_size(project: Project, surface: Surface) -> tuple[float, float]:
    """Return the size of a panel across and up the slope."""
    size = project.panel.width_m, project.panel.length_m
    return size[::-1] if surface.landscape else size


def panel_points(corners: np.ndarray) -> np.ndarray:
    """Return evenly spread points on every panel, with shape (panels, points, 3)."""
    across = (np.arange(POINTS_ACROSS) + 0.5) / POINTS_ACROSS
    up = (np.arange(POINTS_UP) + 0.5) / POINTS_UP
    a, u = (grid.ravel()[None, :, None] for grid in np.meshgrid(across, up))
    start = corners[:, None, 0]
    return start + a * (corners[:, None, 1] - start) + u * (corners[:, None, 3] - start)
