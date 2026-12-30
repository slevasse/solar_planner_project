"""The site as 3D shapes, with the sun's path and shadows. Independent of any plotting tool."""

import datetime as dt
from dataclasses import dataclass

import numpy as np
import pandas as pd
import pvlib
from scipy.spatial import cKDTree

from .elevation import Elevation, Ground
from .layout import Mesh, axes, check_fit, panel_corners
from .localtime import timezone_of
from .project import Location, Obstacle, Project, Surface, Tree
from .shading import behind_terrain, direct_share, outline_corners, sun_directions

ROUND = 12           # sides of trunks and crowns
CELLS_ACROSS = 4     # cells per panel for drawing shadows on it
CELLS_UP = 6
HOUSE_GAP_M = 0.05   # keeps the roof visibly behind the panels
LANDSCAPE_CELL_M = 100
LEAST_STEEP = 0.05   # of the sun against the ground, about 3 degrees
SPLIT_M = 10         # longest edge of what throws a shadow on uneven ground
RAY_STEPS = 48


@dataclass(frozen=True)
class PanelCells:
    corners: np.ndarray  # (cells, 4, 3) in metres
    lit: np.ndarray      # (cells, times), share of direct light from 0 to 1


def obstacle_mesh(obstacle: Obstacle) -> Mesh:
    base = np.array([obstacle.x_m, obstacle.y_m, obstacle.z_m])
    if not isinstance(obstacle, Tree):
        corners = outline_corners(obstacle)
        return _prism(corners, triangulate(corners), base, obstacle.height_m)

    turn = np.arange(ROUND) * 2 * np.pi / ROUND
    circle = np.stack([np.cos(turn), np.sin(turn)], axis=1)
    trunk = _prism(circle * obstacle.trunk_diameter_m / 2, triangulate(circle), base,
                   obstacle.trunk_height_m + 0.1)
    crown_height = obstacle.height_m - obstacle.trunk_height_m
    levels = np.linspace(-np.pi / 2, np.pi / 2, ROUND // 2 + 1)
    crown = np.concatenate([np.c_[circle * np.cos(a), np.full(ROUND, np.sin(a))] for a in levels])
    crown = (crown * np.array([obstacle.crown_diameter_m, obstacle.crown_diameter_m,
                               crown_height]) / 2
             + base + [0, 0, obstacle.trunk_height_m + crown_height / 2])
    rings = [_ring(level * ROUND, (level + 1) * ROUND, ROUND) for level in range(len(levels) - 1)]
    return Mesh(np.concatenate([trunk.vertices, crown]),
                np.concatenate([trunk.triangles, *(r + len(trunk.vertices) for r in rings)]))


def house_mesh(project: Project, surface: Surface) -> Mesh | None:
    """Return the building under a roof surface, down to the ground.

    Its size is that of the roof if it is known, and otherwise of the panels with margins. It is
    for show only: it lies behind the panels, so it gives them no shade.
    """
    if surface.part is not None or surface.row_spacing_m is not None or surface.z_m <= 0 or surface.tilt_deg > 80:
        return None  # on a house part that is drawn itself, on the ground, or on a wall
    right, up, normal = axes(surface.tilt_deg, surface.azimuth_deg)
    fit = check_fit(project, surface)
    width = surface.roof_width_m or fit.needed_width_m
    length = surface.roof_length_m or fit.needed_length_m
    base = np.array([surface.x_m, surface.y_m, surface.z_m]) - surface.edge_margin_m * up
    base = base - HOUSE_GAP_M * normal
    left_edge, right_edge = base - right * width / 2, base + right * width / 2
    roof = np.array([left_edge, right_edge, right_edge + up * length, left_edge + up * length])
    ground = roof * [1, 1, 0]
    top = np.array([(0, 1, 2), (0, 2, 3)])
    return Mesh(np.concatenate([ground, roof]), np.concatenate([top, top + 4, _ring(0, 4, 4)]))


def shadow(mesh: Mesh, azimuth_deg: float, elevation_deg: float, ground: Ground = Ground(),
           lift_m: float = 0.0) -> np.ndarray:
    """Return the points of a mesh moved along the sunrays to the ground, or lift_m above it."""
    sun = sun_directions(azimuth_deg, elevation_deg)[0]
    if ground.heights is not None:
        return _shadow_on_hills(mesh.vertices, sun, ground, lift_m)
    x, y, z = mesh.vertices.T
    height = (z - ground.at(x, y) - lift_m).clip(0)
    # On a slope that faces away from the sun, shadows would have no end.
    steep = max(sun[2] - ground.at(sun[0], sun[1]), LEAST_STEEP)
    points = mesh.vertices - (height / steep)[:, None] * sun
    points[:, 2] = ground.at(points[:, 0], points[:, 1]) + lift_m
    return points


def _shadow_on_hills(points: np.ndarray, sun: np.ndarray, ground: Ground,
                     lift_m: float) -> np.ndarray:
    """Follow the ray from every point away from the sun, to where it first meets the ground."""
    def above(distance):
        p = points - distance[:, None] * sun
        return p[:, 2] - ground.at(p[:, 0], p[:, 1]) - lift_m

    longest = max(1.0, (points[:, 2].max() - ground.heights.height_m.min()) / sun[2])
    steps = np.r_[0, np.geomspace(0.5, longest, RAY_STEPS)]
    near = np.zeros(len(points))          # still above the ground here
    far = np.where(above(near) <= 0, 0.0, np.inf)
    for step in steps[1:]:
        open_ = np.flatnonzero(np.isinf(far))
        if not len(open_):
            break
        p = points[open_] - step * sun
        down = p[:, 2] <= ground.at(p[:, 0], p[:, 1]) + lift_m
        far[open_[down]], near[open_[~down]] = step, step
    far = np.where(np.isinf(far), longest, far)
    for _ in range(20):  # halve the last step, down to millimetres
        middle = (near + far) / 2
        up = above(middle) > 0
        near, far = np.where(up, middle, near), np.where(up, far, middle)
    found = points - far[:, None] * sun
    found[:, 2] = ground.at(found[:, 0], found[:, 1]) + lift_m
    return found


def split(mesh: Mesh, longest_m: float = SPLIT_M) -> Mesh:
    """Return the same shape with short edges, whose shadow can bend over uneven ground."""
    points, triangles = mesh.vertices, mesh.triangles
    while True:
        edges = np.sort(triangles[:, [[0, 1], [1, 2], [2, 0]]], axis=2)
        lengths = np.linalg.norm(points[edges[..., 0]] - points[edges[..., 1]], axis=2)
        long = lengths.max(axis=1) > longest_m
        if not long.any():
            return Mesh(points, triangles)
        halved, at = np.unique(edges[long].reshape(-1, 2), axis=0, return_inverse=True)
        a, b, c = triangles[long].T
        ab, bc, ca = (len(points) + at.reshape(-1, 3)).T
        points = np.concatenate([points, points[halved].mean(axis=1)])
        triangles = np.concatenate([triangles[~long], *(np.column_stack(t) for t in (
            (a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)))])


def ground_mesh(ground: Ground, centre: np.ndarray, reach_m: float, across: int = 60) -> Mesh:
    """Return the ground around a point: one square, or a net where it is uneven."""
    count = 1 if ground.heights is None else across
    line = np.linspace(-reach_m, reach_m, count + 1)
    x, y = (v.ravel() for v in np.meshgrid(centre[0] + line, centre[1] + line))
    return Mesh(np.column_stack([x, y, ground.at(x, y)]), _net(count + 1))


def _net(count: int) -> np.ndarray:
    """Return the triangles between the points of a square net."""
    first = (np.arange(count - 1)[:, None] * count + np.arange(count - 1)).reshape(-1, 1)
    return np.concatenate([first + [0, 1, count + 1], first + [0, count + 1, count]])


def footed(mesh: Mesh, ground: Ground) -> Mesh:
    """Let the base of a mesh reach down to the lowest ground under it."""
    points = mesh.vertices.copy()
    z = points[:, 2]
    lowest = z <= z.min() + 1e-6
    points[lowest, 2] = min(z.min(), ground.lowest(points[lowest]))
    return Mesh(points, mesh.triangles)


def joined(meshes: list[Mesh]) -> Mesh:
    """Return several meshes as one."""
    first = np.cumsum([0, *(len(m.vertices) for m in meshes[:-1])])
    return Mesh(np.concatenate([m.vertices for m in meshes]),
                np.concatenate([m.triangles + n for m, n in zip(meshes, first)]))


def landscape_mesh(near: Elevation, reach_m: float = 5000) -> Mesh:
    """Return the land around the site, with heights from the ground at the site itself."""
    count = 2 * round(reach_m / LANDSCAPE_CELL_M) + 1
    line = np.linspace(-reach_m, reach_m, count)
    x, y = (v.ravel() for v in np.meshgrid(line, line))
    # The average of nine cells, so that single roofs and trees do not stand out as spikes.
    found = cKDTree(np.column_stack([near.x_m, near.y_m])).query(np.column_stack([x, y]), 9)[1]
    height = near.height_m[found].mean(axis=1)
    height = height - height[len(height) // 2]
    return Mesh(np.column_stack([x, y, height]), _net(count))


def sun_position(location: Location, moment: pd.Timestamp) -> pd.DataFrame:
    """Return the sun's azimuth and elevation at one moment, also when it is down."""
    sun = pvlib.solarposition.get_solarposition(
        pd.DatetimeIndex([moment]), location.latitude, location.longitude)
    return pd.DataFrame({"azimuth": sun.azimuth, "elevation": 90 - sun.zenith})


def sun_path(location: Location, day: dt.date, minutes: int = 15) -> pd.DataFrame:
    """Return the sun's azimuth and elevation for one local day, while it is up."""
    times = pd.date_range(pd.Timestamp(day), pd.Timestamp(day) + pd.Timedelta(days=1),
                          freq="D", tz=timezone_of(location))
    index = pd.date_range(times[0], times[1], freq=f"{minutes}min", inclusive="left")
    sun = pvlib.solarposition.get_solarposition(index, location.latitude, location.longitude)
    path = pd.DataFrame({"azimuth": sun.azimuth, "elevation": 90 - sun.zenith})
    return path[path.elevation > 0]


def hours_of_sun(project: Project, day: dt.date) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Return when the sun reaches the house on one day, to 5 minutes. Only the terrain counts."""
    path = sun_path(project.location, day, 5)
    seen = ~behind_terrain(project, path)
    first = np.flatnonzero(seen & ~np.r_[False, seen[:-1]])
    last = np.flatnonzero(seen & ~np.r_[seen[1:], False])
    return [(path.index[a], path.index[b]) for a, b in zip(first, last)]


def panel_cells(project: Project, surface: Surface, sun: pd.DataFrame) -> PanelCells:
    """Split every panel into cells and find the direct light on each one."""
    corners = panel_corners(project, surface)
    start = corners[:, None, None, 0]
    across = (corners[:, 1] - corners[:, 0])[:, None, None] / CELLS_ACROSS
    up = (corners[:, 3] - corners[:, 0])[:, None, None] / CELLS_UP
    column = np.arange(CELLS_ACROSS)[None, :, None, None]
    row = np.arange(CELLS_UP)[None, None, :, None]
    first = (start + column * across + row * up)
    cells = np.stack([first, first + across, first + across + up, first + up], axis=3)
    cells = cells.reshape(-1, 4, 3)

    normal = axes(surface.tilt_deg, surface.azimuth_deg)[2]
    in_front = sun_directions(sun.azimuth, sun.elevation) @ normal > 0
    return PanelCells(cells, direct_share(project, cells.mean(axis=1), sun) * in_front)


def triangulate(outline) -> np.ndarray:
    """Fill an outline with triangles, by cutting off one corner at a time."""
    points = np.asarray(outline, dtype=float)
    left = list(range(len(points)))
    x, y = points.T
    if (x * np.roll(y, -1) - np.roll(x, -1) * y).sum() < 0:
        left.reverse()  # work counter-clockwise

    def turn(a, b, c):
        return ((points[b][0] - points[a][0]) * (points[c][1] - points[a][1])
                - (points[b][1] - points[a][1]) * (points[c][0] - points[a][0]))

    triangles = []
    while len(left) > 3:
        for i in range(len(left)):
            a, b, c = left[i - 1], left[i], left[(i + 1) % len(left)]
            others = (p for p in left if p not in (a, b, c))
            if turn(a, b, c) > 0 and not any(
                    min(turn(a, b, p), turn(b, c, p), turn(c, a, p)) >= 0 for p in others):
                break
        else:
            i, a, b, c = 1, *left[:3]  # an outline that crosses itself: fill it roughly
        triangles.append((a, b, c))
        del left[i]
    return np.array(triangles + [tuple(left)])


def _prism(outline, cap, base, height) -> Mesh:
    count = len(outline)
    bottom = np.c_[outline, np.zeros(count)] + base
    return Mesh(np.concatenate([bottom, bottom + [0, 0, height]]),
                np.concatenate([cap, cap + count, _ring(0, count, count)]))


def _ring(lower: int, upper: int, count: int) -> np.ndarray:
    """Return the triangles between two rings of points."""
    i = np.arange(count)
    j = (i + 1) % count
    return np.concatenate([np.c_[lower + i, lower + j, upper + j],
                           np.c_[lower + i, upper + j, upper + i]])
