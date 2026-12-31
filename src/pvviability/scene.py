"""The site as 3D shapes, with the sun's path and shadows. Independent of any plotting tool."""

import datetime as dt
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd
import pvlib
import shapely
import shapely.affinity
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree

from .elevation import BENDING, EARTH_RADIUS_M, FAR_M, Elevation, Ground
from .layout import Mesh, axes, check_fit, panel_corners
from .localtime import timezone_of
from .project import Forest, Location, Obstacle, Project, Surface, Tree
from .shading import (
    FOREST_LIGHT_M, behind_terrain, direct_share, forest_area, outline_corners, sun_directions)

ROUND = 12           # sides of trunks and crowns
CELLS_ACROSS = 4     # cells per panel for drawing shadows on it
CELLS_UP = 6
HOUSE_GAP_M = 0.05   # keeps the roof visibly behind the panels
FOREST_CELL_M = 30   # widest piece of the top of a forest on uneven ground
FOREST_CELLS = 400   # at most about this many. A large forest gets wider pieces
FOREST_LEVELS = 4
SHADE_STEPS = (1.0, 0.7, 0.35, 0.1)  # the light where one zone of a forest shadow meets the next
FEW_STEPS = (1.0, 0.35)              # for forests far away, and for a whole day
LAND_POINTS = 101     # of the landscape, along each side
CONTOURS = (5, 20), (10, 50), (20, 100), (50, 200), (100, 500), (200, 1000), (500, 2000)
MOST_LINES = 30
LOWEST_M = -1e6      # stands for no land at all
LEAST_STEEP = 0.05   # of the sun against the ground, about 3 degrees
SPLIT_M = 10         # longest edge of what throws a shadow on uneven ground
RAY_STEPS = 48
BULGE_M, BULGE = 0.02, 0.0008  # how far a drawn shadow stays above the ground, and more far away
# Shares of the three corners, for points spread over a triangle.
WITHIN = np.array([(a, b, 4 - a - b) for a in range(5) for b in range(5 - a)]) / 4


@dataclass(frozen=True)
class PanelCells:
    """The panels cut into small squares, and how much sun each gets over the day."""

    corners: np.ndarray  # (cells, 4, 3) in metres
    lit: np.ndarray      # (cells, times), share of direct light from 0 to 1


def obstacle_mesh(obstacle: Obstacle, ground: Ground = Ground()) -> Mesh:
    """Return the shape of an obstacle for the 3D view, and for its shadow in the drawings."""
    if isinstance(obstacle, Forest):
        return forest_mesh(obstacle, ground)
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


@lru_cache(maxsize=64)
def forest_mesh(forest: Forest, ground: Ground, levels: int = 1) -> Mesh:
    """Return the top and the sides of a forest, cut into pieces that follow uneven ground.

    levels is the number of pieces from the bottom to the top of a side.
    """
    return _wood_mesh(forest_area(forest), lambda x, y: forest.height_m, ground, levels)


def _wood_mesh(area: shapely.Geometry, height, ground: Ground, levels: int) -> Mesh:
    """Return the mesh of trees on an area. height(x, y) is their height above the ground."""
    if area.is_empty:
        return Mesh(np.empty((0, 3)), np.empty((0, 3), dtype=int))
    if ground.heights is None:
        pieces = area
    else:
        size = max(FOREST_CELL_M, np.sqrt(area.area / FOREST_CELLS))
        x1, y1, x2, y2 = area.bounds
        west, south = (v.ravel() for v in np.meshgrid(
            np.arange(x1, x2 + size, size), np.arange(y1, y2 + size, size)))
        pieces = shapely.intersection(area, shapely.box(west, south, west + size, south + size))
    triangles = shapely.get_parts(shapely.constrained_delaunay_triangles(pieces))
    corners = shapely.get_coordinates(triangles).reshape(-1, 4, 2)[:, :3]
    points, at = np.unique(corners.reshape(-1, 2).round(4), axis=0, return_inverse=True)
    at = at.reshape(-1, 3)
    at = at[(at != np.roll(at, 1, axis=1)).all(axis=1)]
    # An edge of only one triangle lies on the outline, and there is a side below it.
    edges = at[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    _, first, count = np.unique(np.sort(edges, axis=1), axis=0, return_index=True, return_counts=True)
    a, b = edges[first[count == 1]].T
    base = ground.at(*points.T) * np.ones(len(points))
    tall = np.maximum(height(*points.T), 0) * np.ones(len(points))
    rings = [np.column_stack([points, base + tall * k / levels])
             for k in range(levels, -1, -1)]
    sides = [np.concatenate([np.column_stack([a + low, b + low, b + low - len(points)]),
                             np.column_stack([a + low, b + low - len(points), a + low - len(points)])])
             for low in len(points) * np.arange(1, levels + 1)]
    return _only_used(Mesh(np.concatenate(rings), np.concatenate([at, *sides])))


def _only_used(mesh: Mesh) -> Mesh:
    """Return the mesh without the points that no triangle needs."""
    used, triangles = np.unique(mesh.triangles, return_inverse=True)
    return Mesh(mesh.vertices[used], triangles.reshape(-1, 3))


def without_bottom(mesh: Mesh) -> Mesh:
    """Return a mesh without the triangles it stands on. They add nothing to its shadow."""
    low = mesh.vertices[:, 2] <= mesh.vertices[:, 2].min() + 1e-6
    return _only_used(Mesh(mesh.vertices, mesh.triangles[~low[mesh.triangles].all(axis=1)]))


@lru_cache(maxsize=32)
def forest_shadow(forest: Forest, ground: Ground, azimuth_deg: float,
                  elevation_deg: float) -> shapely.Geometry:
    """Return the shadow of a forest on the ground as one shape, the ground under it included."""
    return _as_shape(forest_mesh(forest, ground, cast_levels(ground)), ground, azimuth_deg,
                     elevation_deg)


@lru_cache(maxsize=64)
def forest_shadows(forest: Forest, ground: Ground, azimuth_deg: float, elevation_deg: float,
                   light: float, steps: tuple[float, ...] = SHADE_STEPS
                   ) -> tuple[tuple[float, shapely.Geometry], ...]:
    """Return the zones of the shadow of a forest, from light to dark, with the light in each.

    light is what 10 m of the forest let through.
    """
    if light >= 1:
        return ()
    whole = forest_shadow(forest, ground, azimuth_deg, elevation_deg)
    found = []
    for tone, inner in zip(zone_tones(light, steps), (*zone_depths(light, steps)[1:], None)):
        mesh = None if inner is None else denser_mesh(
            forest, inner, ground, azimuth_deg, elevation_deg)
        dark = shapely.Polygon() if mesh is None else _as_shape(
            mesh, ground, azimuth_deg, elevation_deg).intersection(whole)
        found.append((tone, whole.difference(dark)))
        whole = dark
    return tuple((tone, zone) for tone, zone in found if zone.area > 0.01)


def zone_depths(light: float, steps: tuple[float, ...] = SHADE_STEPS) -> tuple[float, ...]:
    """Return how many metres of forest a ray crosses at least in each zone."""
    if light <= 0:
        return (0.0,)
    return tuple(FOREST_LIGHT_M * np.log(step) / np.log(light) for step in steps)


def zone_tones(light: float, steps: tuple[float, ...] = SHADE_STEPS) -> tuple[float, ...]:
    """Return the light to draw in each zone: the middle between its ends."""
    if light <= 0:
        return (0.0,)
    return tuple((a + b) / 2 for a, b in zip(steps, (*steps[1:], 0.0)))


def denser_mesh(forest: Forest, metres: float, ground: Ground, azimuth_deg: float,
                elevation_deg: float) -> Mesh | None:
    """Return the part of a forest that only rays with at least so many metres of trees meet.

    A ray crosses that much if one of its points is in the forest, and the point so many metres
    on is in the forest too. So it is the part that the forest shares with itself after a move
    along the ray. A ray that leaves a forest and enters it again counts as two short ones.
    """
    turn, rise = np.radians(azimuth_deg), np.radians(elevation_deg)
    east, north = metres * np.cos(rise) * np.array([np.sin(turn), np.cos(turn)])
    area = forest_area(forest)
    area = area.intersection(shapely.affinity.translate(area, -east, -north))
    parts = [p for p in shapely.get_parts(area) if p.geom_type == "Polygon" and p.area > 0.01]

    def height(x, y):
        uphill = ground.at(x + east, y + north) - ground.at(x, y)
        return forest.height_m + np.minimum(0, uphill - metres * np.sin(rise))

    if not parts:
        return None
    mesh = _wood_mesh(shapely.multipolygons(parts), height, ground,
                      min(2, cast_levels(ground)))  # its edge needs less care than the outer one
    trees = height(*mesh.vertices[:, :2].T) > 0
    keep = np.broadcast_to(trees, len(mesh.vertices))[mesh.triangles].any(axis=1)
    return _only_used(Mesh(mesh.vertices, mesh.triangles[keep])) if keep.any() else None


def _as_shape(mesh: Mesh, ground: Ground, azimuth_deg: float,
              elevation_deg: float) -> shapely.Geometry:
    """Return the shadow of a mesh on the ground as one shape."""
    points = shadow(mesh, azimuth_deg, elevation_deg, ground)[:, :2]
    triangles = shapely.polygons(points[mesh.triangles])
    whole = shapely.union_all(triangles[shapely.area(triangles) > 1e-6])
    # Take away the slits between pieces, and corners that nobody can see.
    return whole.buffer(0.05, join_style="mitre").buffer(-0.05, join_style="mitre").simplify(0.05)


def cast_levels(ground: Ground) -> int:
    """Return how many pieces the side of a forest needs, so that its shadow bends with the ground."""
    return 1 if ground.heights is None else FOREST_LEVELS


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

    longest = np.maximum(1.0, (points[:, 2] - ground.heights.height_m.min()) / sun[2])
    near = np.zeros(len(points))          # still above the ground here
    far = np.where(above(near) <= 0, 0.0, np.inf)
    for share in np.linspace(0, 1, RAY_STEPS):
        open_ = np.flatnonzero(np.isinf(far))
        if not len(open_):
            break
        step = 0.5 * (2 * longest[open_]) ** share  # from half a metre to the longest
        p = points[open_] - step[:, None] * sun
        down = p[:, 2] <= ground.at(p[:, 0], p[:, 1]) + lift_m
        far[open_[down]], near[open_[~down]] = step[down], step[~down]
    far = np.where(np.isinf(far), longest, far)
    moving = np.flatnonzero(far > 0)
    for _ in range(14):  # halve the last step, down to millimetres nearby and centimetres far away
        middle = (near[moving] + far[moving]) / 2
        p = points[moving] - middle[:, None] * sun
        up = p[:, 2] - ground.at(p[:, 0], p[:, 1]) - lift_m > 0
        near[moving[up]], far[moving[~up]] = middle[up], middle[~up]
    found = points - far[:, None] * sun
    found[:, 2] = ground.at(found[:, 0], found[:, 1]) + lift_m
    return found


def above_ground(points: np.ndarray, triangles: np.ndarray, ground: Ground) -> np.ndarray:
    """Raise the points of a shadow where the ground bulges through the flat pieces between them.

    Only the height for the drawing changes, not the place.
    """
    if ground.heights is None or not len(triangles):
        return points
    corners = points[triangles]
    inside = np.einsum("sk,tkc->stc", WITHIN, corners)
    deep = (ground.at(inside[..., 0], inside[..., 1]) - inside[..., 2]).max(axis=0)
    clear = BULGE_M + BULGE * np.hypot(*corners[:, 0, :2].T)  # the drawn ground has flat pieces too
    raised = np.zeros(len(points))
    np.maximum.at(raised, triangles, (deep + clear).clip(0)[:, None])
    return points + raised[:, None] * [0, 0, 1]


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
    """Return the ground around a point: one square, or a net where it is uneven.

    The net has a line wherever the heights are known, so it cannot cut off a ridge.
    """
    lines = []
    for middle in centre:
        low, high = middle - reach_m, middle + reach_m
        if ground.heights is None:
            lines.append(np.array([low, high]))
            continue
        known = ground.heights.line_m
        step = known[1] - known[0]
        step /= max(2, round(across * step / (2 * reach_m)))
        first = np.floor((low - known[0]) / step) + 1
        between = known[0] + step * np.arange(first, np.ceil((high - known[0]) / step))
        lines.append(np.array([low, *between, high]))
    x, y = (v.ravel() for v in np.meshgrid(*lines))
    return Mesh(np.column_stack([x, y, ground.at(x, y)]), _net(len(lines[0]), len(lines[1])))


def _net(across: int, up: int) -> np.ndarray:
    """Return the triangles between the points of a net."""
    first = (np.arange(up - 1)[:, None] * across + np.arange(across - 1)).reshape(-1, 1)
    return np.concatenate([first + [0, 1, across + 1], first + [0, across + 1, across]])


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


@dataclass(frozen=True, eq=False)
class Land:
    """The land around a site, in heights above sea level on square nets."""

    line_m: np.ndarray     # (n,), from the site to the east and to the north
    height_m: np.ndarray   # (n, n), rows from south to north
    around_m: np.ndarray   # (m,), the same for the wider land, which also throws shade
    around_height_m: np.ndarray


def landscape(near: Elevation, far: Elevation, reach_m: float, shade_m: float = FAR_M) -> Land:
    """Return the land out to reach_m to every side. Mountains count for shade out to shade_m."""
    line = np.linspace(-reach_m, reach_m, LAND_POINTS)
    widest = max(reach_m, min(shade_m, far.x_m.max(), far.y_m.max()))
    count = int(np.ceil(widest / far.cell_m))
    around = np.linspace(-widest, widest, 2 * count + 1)
    inner = min(near.x_m.max(), near.y_m.max()) - 2 * near.cell_m
    fine, coarse = (cKDTree(np.column_stack([part.x_m, part.y_m])) for part in (near, far))

    def heights(line):
        x, y = np.meshgrid(line, line)
        points, found = np.column_stack([x.ravel(), y.ravel()]), np.empty(x.size)
        close = np.abs(points).max(axis=1) <= inner
        # The average of nine cells, so that single roofs and trees do not stand out as spikes.
        found[close] = near.height_m[fine.query(points[close], 9)[1]].mean(axis=1)
        distance, cells = coarse.query(points[~close], 4)
        weight = 1 / np.maximum(distance, 1) ** 2
        found[~close] = (far.height_m[cells] * weight).sum(axis=1) / weight.sum(axis=1)
        return found.reshape(x.shape)

    return Land(line, heights(line), around, heights(around))


def land_in_sun(land: Land, azimuth_deg: float, elevation_deg: float) -> np.ndarray:
    """Return which points of the land the sun reaches, in the shape of its heights.

    The land is cut into strips that point towards the sun. In a strip, a point is in shade if
    anything nearer the sun reaches above the ray to it. Heights are measured from the plane
    through the site, so the curve of the earth lowers what is far away.
    """
    turn, slope = np.radians(azimuth_deg), np.tan(np.radians(elevation_deg))
    east, north = np.sin(turn), np.cos(turn)
    reach, step = land.line_m[-1], land.line_m[1] - land.line_m[0]
    side = np.sqrt(2) * reach + step
    top = land.around_height_m.max() - land.height_m.min()
    farthest = min(np.sqrt(2) * land.around_m[-1], side + top / max(slope, 1e-3)) + step
    along, across = np.arange(-side, farthest, step), np.arange(-side, side + step, step)
    u, v = np.meshgrid(along, across)
    x, y = u * east + v * north, u * north - v * east

    height = _between(land.around_m, land.around_height_m, x, y)
    inside = np.maximum(np.abs(x), np.abs(y)) <= reach
    height[inside] = _between(land.line_m, land.height_m, x[inside], y[inside])
    ray = height - _drop(x, y) - u * slope  # the same for all points on one ray
    ray = np.maximum.accumulate(ray[:, ::-1], axis=1)[:, ::-1]
    nearer = np.column_stack([ray[:, 1:], np.full(len(ray), -np.inf)])  # not the point itself

    x, y = np.meshgrid(land.line_m, land.line_m)
    u, v = x * east + y * north, x * north - y * east
    highest = map_coordinates(nearer.clip(LOWEST_M), [(v + side) / step, (u + side) / step],
                              order=1, mode="nearest")
    return land.height_m - _drop(x, y) - u * slope >= highest


def _between(line, heights, x, y) -> np.ndarray:
    """Return heights between the points of a net, and far below everything outside it."""
    step = line[1] - line[0]
    return map_coordinates(heights, [(y - line[0]) / step, (x - line[0]) / step], order=1,
                           cval=LOWEST_M)


def _drop(x, y):
    return BENDING * (x**2 + y**2) / (2 * EARTH_RADIUS_M)


def contour_step(low_m: float, high_m: float) -> tuple[float, float]:
    """Return the metres between contour lines, and between those with a height on them."""
    for step in CONTOURS:
        if high_m - low_m <= MOST_LINES * step[0]:
            break
    return step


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


def panel_cells(project: Project, surface: Surface, sun: pd.DataFrame,
                ground: Ground = Ground()) -> PanelCells:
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
    return PanelCells(cells, direct_share(project, cells.mean(axis=1), sun, ground) * in_front)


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
