"""Shade from obstacles, terrain and other panel rows, for points in metres.

A point sees the sun, and every direction of the sky, along a straight ray. Each obstacle
that the ray crosses lets through its own share of the light. In a forest, light fades with the
distance: every 10 m let through the same share of what is left. A forest stands on the ground
and follows it, so the functions here take the ground too.
"""

from functools import lru_cache

import numpy as np
import pandas as pd
import shapely

from .elevation import Ground
from .house import part_mesh, planes
from .layout import panel_corners, panel_points
from .project import (
    Building, Forest, Obstacle, Project, RoofPart, Shape, Tree, monthly_transparency)
from .words import Message

SKY_STEP_AZIMUTH_DEG = 3
SKY_STEP_ELEVATION_DEG = 2
FOREST_STEP_M, FOREST_STEP = 2.0, 0.03  # between points on its top: metres, or share of the distance
FOREST_WAYS = 360    # directions. With more of them, a forest is seen in whole degrees
FOREST_BLOCK = 2_000_000  # crossings tested at a time
FOREST_LIGHT_M = 10  # the light through a forest is given for this distance
LOWEST_RAY_DEG, RAY_RATIO = 0.25, 1.02  # the heights for which the way through a forest is calculated


def sun_directions(azimuth_deg, elevation_deg) -> np.ndarray:
    """Return unit vectors that point at the sun, with shape (directions, 3)."""
    azimuth, elevation = np.radians(np.atleast_1d(azimuth_deg)), np.radians(
        np.atleast_1d(elevation_deg))
    return np.stack([np.sin(azimuth) * np.cos(elevation), np.cos(azimuth) * np.cos(elevation),
                     np.sin(elevation) * np.ones_like(azimuth)], axis=1)


def direct_share(project: Project, points: np.ndarray, sun: pd.DataFrame,
                 ground: Ground = Ground()) -> np.ndarray:
    """Return the share of direct light that reaches each point, with shape (points, hours).

    sun has the columns azimuth and elevation in degrees. Hours with the sun below a flat
    horizon get 1, because there is no direct light to block.
    """
    share = np.ones((len(points), len(sun)))
    up = np.flatnonzero(sun.elevation.to_numpy() > 0)
    azimuth, elevation = sun.azimuth.to_numpy()[up], sun.elevation.to_numpy()[up]
    month = sun.index.month.to_numpy()[up] - 1
    directions = sun_directions(azimuth, elevation)
    seen = np.ones((len(points), len(up)))
    for near, amount, share_left in _hits(project, points, directions, ground):
        seen[:, near] *= _light(amount, np.asarray(share_left)[month[near]])
    seen[:, behind_terrain(project, sun)[up]] = 0
    share[:, up] = seen
    return share


def behind_terrain(project: Project, sun: pd.DataFrame) -> np.ndarray:
    """Return for each moment whether hills or mountains hide the sun while it is up."""
    if project.horizon_deg is None:
        return np.zeros(len(sun), dtype=bool)
    elevation = sun.elevation.to_numpy()
    return (elevation > 0) & (elevation < _horizon_height(project, sun.azimuth.to_numpy()))


def sky_share(project: Project, points: np.ndarray, normal: np.ndarray,
              ground: Ground = Ground()) -> np.ndarray:
    """Return the share of even sky light that reaches each point, with shape (points, 12).

    Only the sky in front of the surface counts, weighted by its angle to the surface.
    """
    azimuth, elevation = (grid.ravel() for grid in np.meshgrid(
        np.arange(SKY_STEP_AZIMUTH_DEG / 2, 360, SKY_STEP_AZIMUTH_DEG),
        np.arange(SKY_STEP_ELEVATION_DEG / 2, 90, SKY_STEP_ELEVATION_DEG)))
    directions = sun_directions(azimuth, elevation)
    weight = (directions @ normal).clip(0) * np.cos(np.radians(elevation))
    in_front = weight > 0
    azimuth, elevation, directions, weight = (
        x[in_front] for x in (azimuth, elevation, directions, weight))

    open_sky = np.ones(len(weight))
    if project.horizon_deg is not None:
        above = elevation + SKY_STEP_ELEVATION_DEG / 2 - _horizon_height(project, azimuth)
        open_sky = (above / SKY_STEP_ELEVATION_DEG).clip(0, 1)

    hits = list(_hits(project, points, directions, ground))
    result = np.empty((len(points), 12))
    known = {}  # months with the same transparencies share one calculation
    for month in range(12):
        key = tuple(transparency[month] for *_, transparency in hits)
        if key not in known:
            seen = np.ones((len(points), len(weight)))
            for (near, amount, _), value in zip(hits, key):
                seen[:, near] *= _light(amount, value)
            known[key] = seen @ (weight * open_sky) / weight.sum()
        result[:, month] = known[key]
    return result


def blocked_sky(project: Project, azimuth_deg: np.ndarray, elevation_deg: np.ndarray,
                month: int, ground: Ground = Ground()) -> np.ndarray:
    """Return how much light the obstacles stop in each direction, seen from the panels.

    The result has shape (elevations, azimuths). Terrain is left out.
    """
    points = [panel_points(panel_corners(project, s)).reshape(-1, 3) for s in project.surfaces]
    if project.house:  # the middle of two roof faces is inside the house
        points = np.stack([p.mean(axis=0) for p in points])
    else:
        points = np.concatenate(points).mean(axis=0, keepdims=True)
    above_level = np.maximum(elevation_deg, 0.01)  # crosses() needs rays that climb
    azimuth, elevation = (grid.ravel() for grid in np.meshgrid(azimuth_deg, above_level))
    seen = np.ones((len(points), len(azimuth)))
    for near, amount, share_left in _hits(project, points, sun_directions(azimuth, elevation),
                                          ground, also_hidden=True):
        seen[:, near] *= _light(amount, share_left[month - 1])
    return 1 - seen.mean(axis=0).reshape(len(elevation_deg), len(azimuth_deg))


def apply_shading(light: pd.DataFrame, direct_share, sky_share) -> pd.DataFrame:
    """Return the light from surface_irradiance with shade applied.

    direct_share has one value per hour, and sky_share one per month. Where the sun is
    blocked, the bright sky around it is blocked too, so the sky light drops to that of a
    surface in shade. It never rises above the unshaded value.
    """
    sky = np.asarray(sky_share)[light.index.month - 1]
    in_shade = np.minimum(light.poa_sky_diffuse, light.poa_sky_in_shade)
    out = light.copy()
    out["poa_direct"] = light.poa_direct * direct_share
    out["poa_sky_diffuse"] = sky * (light.poa_sky_diffuse * direct_share
                                    + in_shade * (1 - direct_share))
    out["poa_sky_in_shade"] = sky * light.poa_sky_in_shade
    out["poa_global"] = out.poa_direct + out.poa_sky_diffuse + out.poa_ground_diffuse
    return out


def _light(amount: np.ndarray, share) -> np.ndarray:
    """Return the light left behind an obstacle: its share where the ray hits it, or for a
    forest its share once for every FOREST_LIGHT_M of trees."""
    return np.where(amount, share, 1) if amount.dtype == bool else share ** amount


def crosses(obstacle: Obstacle, points: np.ndarray, directions: np.ndarray,
            ground: Ground = Ground()) -> np.ndarray:
    """Return whether each ray crosses the obstacle, with shape (points, directions).

    Every direction must point above the horizontal.
    """
    return _whole(_crossing(obstacle, points, directions, ground), points, directions)


def crosses_part(part: RoofPart, points: np.ndarray, directions: np.ndarray) -> np.ndarray:
    """Return whether each ray crosses a part of the house."""
    return _whole(_crossing_part(part, points, directions), points, directions)


def _whole(crossing, points, directions) -> np.ndarray:
    near, amount = crossing
    every = np.zeros((len(points), len(directions)), dtype=bool)
    every[:, near] = amount > 0
    return every


def _crossing(obstacle: Obstacle, points, directions, ground) -> tuple[np.ndarray, np.ndarray]:
    """Return the numbers of the directions that pass near, and which of those rays cross. For a
    forest, how many times FOREST_LIGHT_M each of them goes through trees."""
    if isinstance(obstacle, Forest):
        return _crossing_forest(obstacle, points, directions, ground)
    base = np.array([obstacle.x_m, obstacle.y_m, obstacle.z_m])
    middle = base + [0, 0, obstacle.height_m / 2]
    if isinstance(obstacle, Tree):
        reach = obstacle.crown_diameter_m / 2 + obstacle.trunk_diameter_m / 2
        return _near(middle, np.hypot(reach, obstacle.height_m / 2), points, directions,
                     lambda d: _crosses_tree(obstacle, base, points, d))

    corners = outline_corners(obstacle)
    reach = np.hypot(*corners.T).max()
    return _near(middle, np.hypot(reach, obstacle.height_m / 2), points, directions,
                 lambda d: _crosses_prism(corners + base[:2], obstacle, points, d))


def _crossing_part(part: RoofPart, points, directions) -> tuple[np.ndarray, np.ndarray]:
    corners = part_mesh(part).vertices
    middle = (corners.min(axis=0) + corners.max(axis=0)) / 2
    reach = np.linalg.norm(corners - middle, axis=1).max()
    return _near(middle, reach, points, directions,
                 lambda d: crosses_planes(planes(part), points, d))


def _crossing_forest(forest: Forest, points, directions, ground):
    azimuth = np.degrees(np.arctan2(directions[:, 0], directions[:, 1])).round(6) % 360
    metres = forest_depth(forest, ground, points, azimuth,
                          np.degrees(np.arcsin(directions[:, 2].clip(-1, 1))))
    near = np.flatnonzero(metres.any(axis=0))
    return near, metres[:, near] / FOREST_LIGHT_M


def forest_depth(forest: Forest, ground: Ground, points: np.ndarray, azimuth_deg: np.ndarray,
                 elevation_deg: np.ndarray) -> np.ndarray:
    """Return how many metres each ray goes through a forest, with shape (points, directions).

    A ray is in the forest where it is over its area and below its top. The ground under the
    forest counts as forest too. For each compass direction, the way is calculated for a row of
    heights, and read in between.
    """
    ways, at = np.unique(azimuth_deg, return_inverse=True)
    if len(ways) > FOREST_WAYS:
        ways, at = np.unique(np.round(azimuth_deg) % 360, return_inverse=True)
    edges, turn = _forest_edges(forest), np.radians(ways)
    metres = np.zeros((len(points), len(at)))
    if not len(edges):
        return metres
    compass = np.stack([np.sin(turn), np.cos(turn)], axis=1)
    count = max(1, FOREST_BLOCK // max(1, len(ways) * max(len(edges), 100)))
    for i in range(0, len(points), count):
        block = points[i:i + count]
        rays = _rays_to_edges(edges, block, compass)
        pieces = _forest_pieces(forest, ground, block, compass, *rays)
        metres[i:i + count] = _read_depth(*pieces, len(block), len(ways), at, elevation_deg)
    return metres


def _rays_to_edges(edges, points, ways) -> tuple[np.ndarray, np.ndarray]:
    """Return every crossing with an edge: the number of the ray, and the distance, by ray."""
    # A ray is cut by an edge if the ends of the edge lie on different sides of it, and ahead.
    ends = edges[None] - points[:, None, None, :2]                      # (points, edges, 2, 2)
    side = np.einsum("peic,ac->paei", ends[..., ::-1] * [1, -1], ways)  # across the ray
    along = np.einsum("peic,ac->paei", ends, ways)
    left = side >= 0
    p, a, e = np.nonzero(left[..., 0] != left[..., 1])
    (s1, s2), (d1, d2) = side[p, a, e].T, along[p, a, e].T
    distance = (d1 * s2 - d2 * s1) / (s2 - s1)
    ahead = distance > 0
    ray, distance = (p * len(ways) + a)[ahead], distance[ahead]
    order = np.lexsort((distance, ray))
    return ray[order], distance[order]


def _forest_pieces(forest, ground, points, ways, ray, distance):
    """Cut the part of each ray over the forest into short pieces.

    Return for each piece the number of the ray, its length seen from above, and how high the top
    of the forest is seen at its two ends, in degrees.
    """
    # From an odd number of edges on, counted from the far end, a ray is in the forest.
    count = np.bincount(ray, minlength=len(points) * len(ways))
    first = np.cumsum(count) - count
    left = count[ray] - (np.arange(len(ray)) - first[ray])
    starts_inside = np.flatnonzero(count % 2)
    enters, leaves = left % 2 == 0, left % 2 == 1
    ray = np.r_[starts_inside, ray[enters]]
    start = np.r_[np.zeros(len(starts_inside)), distance[enters]]
    # Each way out belongs to the way in just before it.
    out = np.r_[first[starts_inside], np.flatnonzero(enters) + 1]
    assert leaves[out].all()
    end = distance[out]

    steps = [0.0]
    while len(end) and steps[-1] < end.max():
        steps.append(steps[-1] + max(FOREST_STEP_M, FOREST_STEP * steps[-1]))
    steps = np.array(steps)
    low, high = np.searchsorted(steps, start, "right"), np.searchsorted(steps, end, "left")
    pieces = high - low + 1
    which = np.repeat(np.arange(len(ray)), pieces)
    number = np.arange(len(which)) - np.repeat(np.cumsum(pieces) - pieces, pieces)
    after = steps[np.minimum(low[which] + number, len(steps) - 1)]
    before = np.where(number == 0, start[which], steps[low[which] + number - 1])
    after = np.where(number == pieces[which] - 1, end[which], after)

    p, a = np.divmod(ray[which], len(ways))

    def height(d):
        x, y = (points[p, :2] + d[:, None] * ways[a]).T
        return np.degrees(np.arctan2(ground.at(x, y) + forest.height_m - points[p, 2],
                                     np.maximum(d, 1e-9)))

    return ray[which], after - before, height(before), height(after)


def _read_depth(ray, length, one, other, points: int, ways: int, at, elevation_deg):
    """Return the metres through the forest for each point and direction.

    A piece counts whole for a ray below both ends of its top, and in part between them.
    """
    metres = np.zeros((points, len(at)))
    lowest, top = np.minimum(one, other), np.maximum(one, other)
    seen = top > 0
    if not seen.any():
        return metres
    ray, length, lowest, top = ray[seen], length[seen], lowest[seen], top[seen]
    lowest = np.minimum(lowest, top - 1e-3)
    highest = np.zeros(points * ways)
    np.maximum.at(highest, ray, top)
    rows = 2 + int(np.ceil(np.log(max(1.0, top.max() / LOWEST_RAY_DEG)) / np.log(RAY_RATIO)))
    heights = LOWEST_RAY_DEG * RAY_RATIO ** np.arange(rows)

    # Seen as a function of the height of the ray, each piece is level and then falls evenly to
    # nothing. Two sums from the highest row down give all of them together.
    whole, part = np.searchsorted(heights, lowest, "right"), np.searchsorted(heights, top, "left")
    steep = length / (top - lowest)

    def total(changes):
        values = sum(np.bincount(ray * (rows + 1) + row, weight, points * ways * (rows + 1))
                     for row, weight in changes)
        return np.cumsum(values.reshape(points * ways, rows + 1)[:, ::-1], axis=1)[:, ::-1][:, 1:]

    # Row k gets what is noted at k + 1 and higher.
    table = (total([(whole, length - steep * top), (part, steep * top)])
             - heights * total([(whole, -steep), (part, steep)]))
    table = table.clip(0).reshape(points, ways, rows)
    highest = highest.reshape(points, ways)

    for p in range(points):
        below = np.flatnonzero(elevation_deg < highest[p, at])
        way, height = at[below], np.maximum(elevation_deg[below], LOWEST_RAY_DEG)
        row = np.clip((np.log(height / LOWEST_RAY_DEG) / np.log(RAY_RATIO)).astype(int), 0, rows - 2)
        end = np.minimum(heights[row + 1], highest[p, way])  # there is nothing above the top
        last = np.where(end < heights[row + 1], 0, table[p, way, row + 1])
        share = ((height - heights[row]) / np.maximum(end - heights[row], 1e-9)).clip(0, 1)
        flat = table[p, way, row] * (1 - share) + last * share
        metres[p, below] = flat / np.cos(np.radians(elevation_deg[below]))
    return metres


@lru_cache(maxsize=256)
def forest_area(forest: Forest) -> shapely.Geometry:
    """Return the forest seen from above, on the site, without its clearings."""
    whole = shapely.make_valid(shapely.Polygon(forest.outline))
    clearings = [shapely.make_valid(shapely.Polygon(hole)) for hole in forest.holes]
    if clearings:
        whole = whole.difference(shapely.union_all(clearings))
    return shapely.transform(whole, lambda corners: corners + [forest.x_m, forest.y_m])


@lru_cache(maxsize=256)
def _forest_edges(forest: Forest) -> np.ndarray:
    """Return the ends of all edges, with shape (edges, 2, 2)."""
    rings = [ring for part in shapely.get_parts(forest_area(forest)) if part.geom_type == "Polygon"
             for ring in (part.exterior, *part.interiors)]
    lines = [shapely.get_coordinates(ring) for ring in rings]
    return np.concatenate([np.stack([line[:-1], line[1:]], axis=1) for line in lines]
                          or [np.empty((0, 2, 2))])


def crosses_planes(planes: np.ndarray, points: np.ndarray, directions: np.ndarray) -> np.ndarray:
    """Test a convex solid: a ray crosses it if it enters the last plane before it leaves one."""
    enter = np.zeros((len(points), len(directions)))
    leave = np.full_like(enter, np.inf)
    beside = np.zeros(enter.shape, dtype=bool)
    for *normal, distance in planes:
        speed, room = directions @ normal, distance - points @ normal
        out, into = speed > 1e-12, speed < -1e-12
        leave[:, out] = np.minimum(leave[:, out], room[:, None] / speed[out])
        enter[:, into] = np.maximum(enter[:, into], room[:, None] / speed[into])
        beside |= (room < 0)[:, None] & ~(out | into)
    return (leave > enter + 1e-9) & ~beside


def outline_corners(obstacle: Building | Shape | Forest) -> np.ndarray:
    """Return the corners seen from above, turned but not yet moved to their place."""
    if isinstance(obstacle, Building):
        w, l = obstacle.width_m / 2, obstacle.length_m / 2
        outline = np.array([(-w, -l), (w, -l), (w, l), (-w, l)])
    else:
        outline = np.array(obstacle.outline, dtype=float)
    turn = np.radians(getattr(obstacle, "rotation_deg", 0))  # a forest has none
    clockwise = np.array([[np.cos(turn), np.sin(turn)], [-np.sin(turn), np.cos(turn)]])
    return outline @ clockwise.T


def panels_in_obstacles(project: Project) -> list[Message]:
    """Return a warning for every building or forest that has panels inside it.

    No sun reaches them there, which is nearly always a mistake in the drawing. The surfaces must
    have their place already.
    """
    found = []
    for surface in project.surfaces:
        middles = panel_corners(project, surface).mean(axis=1)
        for o in project.obstacles:
            if isinstance(o, Tree):
                continue
            area = forest_area(o) if isinstance(o, Forest) else shapely.Polygon(
                outline_corners(o) + [o.x_m, o.y_m])
            low = -np.inf if isinstance(o, Forest) else o.z_m
            high = o.height_m + (0 if isinstance(o, Forest) else o.z_m)
            inside = (shapely.contains_xy(area, *middles[:, :2].T)
                      & (middles[:, 2] > low) & (middles[:, 2] < high))
            if inside.any():
                found.append(Message("warn_in_obstacle", count=int(inside.sum()),
                                     name=surface.name, obstacle=o.name))
    return found


def _hits(project: Project, points, directions, ground, also_hidden=False):
    """Yield for each obstacle and panel row the directions that it can block, the amount of it
    on each of those rays, and the monthly share of light it lets through, for _light(). What the
    terrain hides is left out, unless it is asked for."""
    for obstacle in project.obstacles:
        if also_hidden or not hidden_by_terrain(project, obstacle, points):
            yield *_crossing(obstacle, points, directions, ground), monthly_transparency(obstacle)
    for part in project.house:
        yield *_crossing_part(part, points, directions), (0.0,) * 12
    every = np.arange(len(directions))
    for corners in free_standing_rows(project):
        yield every, _crosses_rectangle(corners, points, directions), (0.0,) * 12


def hidden_by_terrain(project: Project, obstacle: Obstacle, points: np.ndarray) -> bool:
    """Return whether an obstacle lies wholly behind the horizon, seen from all points.

    Then it changes nothing. One sky step is kept as a margin, because the calculation also
    counts parts of a step.
    """
    if isinstance(obstacle, Forest):
        return False
    if isinstance(obstacle, Tree):
        reach = (obstacle.crown_diameter_m + obstacle.trunk_diameter_m) / 2
    else:
        reach = np.hypot(*outline_corners(obstacle).T).max()
    above = obstacle.z_m + obstacle.height_m - points[:, 2].min()
    if above <= 0:
        return True  # every ray climbs from the points
    if project.horizon_deg is None:
        return False
    middle = points[:, :2].mean(axis=0)
    reach += np.hypot(*(points[:, :2] - middle).T).max()
    way = np.array([obstacle.x_m, obstacle.y_m]) - middle
    distance = np.hypot(*way)
    if distance <= reach + 0.01:
        return False
    half = np.degrees(np.arcsin(reach / distance))
    azimuth = np.degrees(np.arctan2(*way)) + np.linspace(-half, half, 2 + int(2 * half))
    # Between the listed directions the horizon is a straight line, so its lowest point is at one.
    steps = np.arange(len(project.horizon_deg)) * 360 / len(project.horizon_deg)
    turned = np.abs((steps - azimuth.mean() + 180) % 360 - 180)
    lowest = min(_horizon_height(project, azimuth % 360).min(),
                 min((h for h, t in zip(project.horizon_deg, turned) if t <= half), default=90))
    highest = np.degrees(np.arctan(above / (distance - reach)))
    return bool(highest + SKY_STEP_ELEVATION_DEG < lowest)


def _horizon_height(project: Project, azimuth_deg):
    heights = project.horizon_deg
    return np.interp(azimuth_deg, np.arange(len(heights)) * 360 / len(heights), heights,
                     period=360)


def _near(middle, radius, points, directions, test) -> tuple[np.ndarray, np.ndarray]:
    """Run a test only for directions that pass near a sphere around the obstacle."""
    centre = points.mean(axis=0)
    spread = np.linalg.norm(points - centre, axis=1).max()
    offset = middle - centre
    along = (directions @ offset).clip(0)
    distance = np.linalg.norm(offset - along[:, None] * directions, axis=1)
    near = np.flatnonzero(distance <= radius + spread + 1e-6)
    return near, (test(directions[near]) if len(near) else np.zeros((len(points), 0), dtype=bool))


def _inside_heights(points, directions, bottom, top):
    """Return the distances at which each ray enters and leaves a range of heights."""
    height, climb = points[:, 2, None], directions[None, :, 2]
    return ((bottom - height) / climb).clip(0), (top - height) / climb


def _crosses_prism(corners, obstacle, points, directions) -> np.ndarray:
    """Test an upright shape: its outline against the part of the ray at its height."""
    enter, leave = _inside_heights(
        points, directions, obstacle.z_m, obstacle.z_m + obstacle.height_m)
    start_x = points[:, 0, None] + enter * directions[:, 0]
    start_y = points[:, 1, None] + enter * directions[:, 1]
    step_x, step_y = (leave - enter) * directions[:, 0], (leave - enter) * directions[:, 1]

    inside = np.zeros(enter.shape, dtype=bool)
    cuts = np.zeros(enter.shape, dtype=bool)
    for (x1, y1), (x2, y2) in zip(corners, np.roll(corners, -1, axis=0)):
        # An odd number of edges to one side means that the start is inside the outline.
        if y1 != y2:
            beside = (y1 > start_y) != (y2 > start_y)
            inside ^= beside & (start_x < x1 + (start_y - y1) * (x2 - x1) / (y2 - y1))
        # Two lines cross when the ends of each lie on different sides of the other.
        edge_x, edge_y = x2 - x1, y2 - y1
        from_edge = edge_x * (start_y - y1) - edge_y * (start_x - x1)
        to_edge = from_edge + edge_x * step_y - edge_y * step_x
        first = step_x * (y1 - start_y) - step_y * (x1 - start_x)
        second = first + step_x * edge_y - step_y * edge_x
        cuts |= (from_edge * to_edge < 0) & (first * second <= 0)
    return (leave > enter) & (inside | cuts)


def _crosses_tree(tree: Tree, base, points, directions) -> np.ndarray:
    crown_height = tree.height_m - tree.trunk_height_m
    crown_middle = base + [0, 0, tree.trunk_height_m + crown_height / 2]
    radii = np.array([tree.crown_diameter_m, tree.crown_diameter_m, crown_height]) / 2

    # Crown: scale it to a ball of radius 1 and find the closest point of the ray.
    start, step = (points - crown_middle) / radii, directions / radii
    closest = (-(start @ step.T) / (step ** 2).sum(axis=1)).clip(0)
    crown = sum((start[:, i, None] + closest * step[:, i]) ** 2 for i in range(3)) <= 1

    # Trunk: the same seen from above, for the part of the ray at its height.
    enter, leave = _inside_heights(points, directions, base[2], crown_middle[2])
    start, step = points[:, :2] - base[:2], directions[:, :2]
    closest = -(start @ step.T) / np.maximum((step ** 2).sum(axis=1), 1e-12)
    closest = np.clip(closest, enter, np.maximum(leave, enter))
    distance = sum((start[:, i, None] + closest * step[:, i]) ** 2 for i in range(2))
    return crown | ((leave > enter) & (distance <= (tree.trunk_diameter_m / 2) ** 2))


def free_standing_rows(project: Project):
    """Yield the corners of every free-standing panel row, as one rectangle."""
    for surface in project.surfaces:
        if surface.row_spacing_m is None:
            continue
        corners = panel_corners(project, surface)
        per_row = -(-len(corners) // surface.rows)
        for first in range(0, len(corners), per_row):
            row = corners[first:first + per_row]
            yield np.array([row[0, 0], row[-1, 1], row[-1, 2], row[0, 3]])


def _crosses_rectangle(corners, points, directions) -> np.ndarray:
    right, up = corners[1] - corners[0], corners[3] - corners[0]
    normal = np.cross(right, up)
    facing = directions @ normal
    facing = np.where(np.abs(facing) < 1e-12, 1e-12, facing)
    offset = points - corners[0]
    distance = -(offset @ normal)[:, None] / facing
    across = ((offset @ right)[:, None] + distance * (directions @ right)) / (right @ right)
    along = ((offset @ up)[:, None] + distance * (directions @ up)) / (up @ up)
    # A point on the rectangle itself is at distance 0 and must not shade itself.
    return ((distance > 1e-6) & (across >= 0) & (across <= 1) & (along >= 0) & (along <= 1))
