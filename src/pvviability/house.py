"""The house as simple parts with roofs: their faces, the panels on them, and their shape.

Every part is a convex solid. All faces, walls and drawings follow from its corners and planes.
"""

import math
from dataclasses import dataclass, replace

import numpy as np
import shapely

from .layout import Mesh, axes, panel_corners, panel_count, panel_size
from .project import (
    ROOFS, Forest, Project, ProjectError, RoofPart, Surface, _check_number, with_value, without)
from .words import Message

LIFT_M = 0.05       # panels stand this far out from the roof
TOLERANCE_M = 1e-3
INSIDE_M = 0.1      # panels less deep than this in the house may just be lying on its roof
TOUCH_M = 0.01      # parts that only touch are not in each other's way
CLEARING_M = 5.0    # no forest stands closer to the house than this
OFFSETS = 8         # starting heights to try within one row, when a face is filled

# The direction that each face looks in, clockwise from the length of its part.
FACES = {"flat": {"top": 90}, "single": {"slope": 90}, "gable": {"left": 270, "right": 90},
         "hip": {"left": 270, "right": 90, "front": 0, "back": 180}}
DERIVED = ("tilt_deg", "azimuth_deg", "x_m", "y_m", "z_m", "roof_width_m", "roof_length_m")


@dataclass(frozen=True)
class Face:
    """One flat side of a roof."""

    name: str
    corners: np.ndarray  # (n, 3), counter-clockwise from outside, starting at the lower left
    tilt_deg: float
    azimuth_deg: float


def faces(part: RoofPart) -> tuple[Face, ...]:
    """Return the sides of a roof that can carry panels, by the names in FACES."""
    corners, tilt = _corners(part), _tilt(part)
    found = []
    for name, turn in FACES[part.roof].items():
        azimuth = (part.rotation_deg + turn) % 360
        right, up, normal = axes(tilt, azimuth)
        found.append(Face(name, _polygon(corners, normal, right, up), tilt, azimuth))
    return tuple(found)


def planes(part: RoofPart) -> np.ndarray:
    """Return the planes around the solid, one (x, y, z, d) each. Inside is where xyz · p <= d."""
    corners, normals = _corners(part), [np.array([0.0, 0.0, -1.0])]
    normals += [axes(90, part.rotation_deg + turn)[2] for turn in (0, 90, 180, 270)]
    normals += [axes(_tilt(part), part.rotation_deg + turn)[2]
                for turn in FACES[part.roof].values()]
    return np.array([[*normal, (corners @ normal).max()] for normal in normals])


def part_mesh(part: RoofPart) -> Mesh:
    """Return the whole solid, with walls, roof and floor, for the 3D view and its shadow."""
    corners, points, triangles = _corners(part), [], []
    for *normal, _ in planes(part):
        right = np.cross([0, 0, 1], normal)
        if np.linalg.norm(right) < 1e-9:
            right = np.array([1.0, 0, 0])
        polygon = _polygon(corners, np.array(normal), right, np.cross(normal, right))
        first = sum(map(len, points))
        triangles += [(first, first + i, first + i + 1) for i in range(1, len(polygon) - 1)]
        points.append(polygon)
    return Mesh(np.concatenate(points), np.array(triangles))


def _tilt(part: RoofPart) -> float:
    return 0.0 if part.roof == "flat" else part.pitch_deg


def _corners(part: RoofPart) -> np.ndarray:
    turn = math.radians(part.rotation_deg)
    along = np.array([math.sin(turn), math.cos(turn), 0])
    right = np.array([math.cos(turn), -math.sin(turn), 0])
    length, width, wall = part.length_m / 2, part.width_m / 2, part.wall_height_m
    rise = math.tan(math.radians(_tilt(part)))
    outline = [(a, b) for a in (-length, length) for b in (-width, width)]
    local = {(a, b, 0.0) for a, b in outline}
    if part.roof == "single":
        local |= {(a, b, wall + (width - b) * rise) for a, b in outline}
    else:
        local |= {(a, b, wall) for a, b in outline}
        ridge = {"gable": length, "hip": length - width}.get(part.roof)
        if ridge is not None:
            local |= {(a, 0.0, wall + width * rise) for a in (-ridge, ridge)}
    return np.array([[part.x_m, part.y_m, part.z_m + h] + a * along + b * right
                     for a, b, h in sorted(local)])


def _polygon(corners, normal, right, up) -> np.ndarray:
    """Return the corners in the outermost plane along normal, in order around it."""
    out = corners @ normal
    found = corners[out > out.max() - 1e-6]
    x, y = (found - found.mean(axis=0)) @ right, (found - found.mean(axis=0)) @ up
    order = np.argsort(np.arctan2(y, x))
    first = min(range(len(order)), key=lambda i: (round(y[order[i]], 6), x[order[i]]))
    return found[np.roll(order, -first)]


# Panels on a face


def with_house(project: Project) -> Project:
    """Return the project with the place and size of every surface that belongs to a house part.

    Panels in rows of their own on a flat roof keep their pitch and direction. Forests get a
    clearing around the house.
    """
    if not project.house and all(s.part is None for s in project.surfaces):
        return project
    _check_house(project)
    sources = {f"surfaces[{i}].{name}": "house"
               for i, s in enumerate(project.surfaces) if s.part is not None
               for name in DERIVED if name not in ("tilt_deg", "azimuth_deg") or not _own_rows(s)}
    return with_clearings(replace(
        project, surfaces=tuple(_placed(project, s) for s in project.surfaces),
        sources=project.sources | sources))


def with_clearings(project: Project) -> Project:
    """Return the project with a clearing around the house in every forest.

    So it does not matter whether the house or the forest was drawn first. The forest that the
    user drew is kept in the project itself, and closes again when the house is moved. A forest
    without any trees left is taken out.
    """
    for i in reversed(range(len(project.obstacles))):
        old = project.obstacles[i]
        if not isinstance(old, Forest):
            continue
        new = clear_of_house(old, project.house)
        if new is None:
            project = without(project, "obstacles", i)
        elif new != old:
            project = with_value(project, f"obstacles[{i}].holes", new.holes, "house")
    return project


def clear_of_house(forest: Forest, house: tuple[RoofPart, ...]) -> Forest | None:
    """Return a forest with a clearing around every house part that it reaches, or None if no
    trees are left."""
    from .shading import forest_area  # it needs this module

    for part in house:
        around = replace(part, length_m=part.length_m + 2 * CLEARING_M,
                         width_m=part.width_m + 2 * CLEARING_M)
        turn = math.radians(part.rotation_deg)
        along = np.array([math.sin(turn), math.cos(turn)]) * around.length_m / 2
        across = np.array([math.cos(turn), -math.sin(turn)]) * around.width_m / 2
        corners = np.array([part.x_m, part.y_m]) + [
            -across - along, across - along, across + along, along - across]
        if forest_area(forest).intersection(shapely.Polygon(corners)).area > 0.01:
            hole = tuple((float(x), float(y)) for x, y in corners - [forest.x_m, forest.y_m])
            forest = replace(forest, holes=(*forest.holes, hole))
    return None if forest_area(forest).area < 0.01 else forest


def panels_that_fit(project: Project, surface: Surface) -> np.ndarray:
    """Return for each panel whether it lies on its face, with margins, and outside other parts."""
    area = _area(project, surface)
    count = panel_count(project, surface)
    per_row = math.ceil(count / surface.rows)
    row, column = np.divmod(np.arange(count), per_row)
    start = area.start(surface)
    step = area.width + surface.gap_m
    left = surface.across_m + column * step - (per_row * step - surface.gap_m) / 2
    free = [area.free(start + i * area.step_up) for i in range(int(row.max()) + 1)]
    return np.array([any(low - TOLERANCE_M <= x and x + area.width <= high + TOLERANCE_M
                         for low, high in free[i]) for i, x in zip(row, left)])


def fill_face(project: Project, surface: Surface) -> Surface:
    """Return the surface with the most panels that fit on its face in equal rows."""
    area = _area(project, surface)
    step = area.width + surface.gap_m
    best = (0,)
    for offset in range(OFFSETS):
        first = surface.edge_margin_m + offset * area.step_up / OFFSETS
        count = max(0, math.floor((area.length - first - area.depth) / area.step_up + 1e-6) + 1)
        heights = [first + i * area.step_up for i in range(count)]
        free = [area.free(height) for height in heights]
        for low in range(count):
            shared = free[low]
            for rows in range(1, count - low + 1):
                if rows > 1:
                    shared = [(max(a, c), min(b, d)) for a, b in shared
                              for c, d in free[low + rows - 1] if min(b, d) > max(a, c)]
                if not shared:
                    break
                left, right = max(shared, key=lambda span: span[1] - span[0])
                columns = math.floor((right - left + surface.gap_m) / step + 1e-6)
                if columns * rows > best[0]:
                    best = columns * rows, rows, (left + right) / 2, heights[low]
    if not best[0]:
        raise ProjectError(Message("error_no_room", name=surface.name))
    panels, rows, across, height = best
    filled = replace(surface, panel_count=panels, kwp=None, rows=rows,
                     across_m=float(round(across, 3)) + 0.0, up_m=None)
    if panels_that_fit(project, filled).all():
        return filled
    return replace(filled, up_m=float(round(height, 3)))


def with_panels(project: Project, part: str, face: str, name: str,
                count: int | None = None, number: int | None = None) -> Project:
    """Return the project with a number of panels on a roof face, or as many as fit without one.

    number is the surface to change, or else the first one on that face. name is for a new one.
    Panels that the user has moved stay where they are, unless the face is filled. Surfaces
    without a place and without panels, as in a new project, make room for the new one.
    """
    if number is None:
        number = next((i for i, s in enumerate(project.surfaces)
                       if (s.part, s.face) == (part, face)), None)
    if number is None:
        if count == 0:
            return project
        for i in reversed(range(len(project.surfaces))):
            s = project.surfaces[i]
            if s.part is None and s.panel_count is None and s.kwp is None:
                project = without(project, "surfaces", i)
        number = len(project.surfaces)
        project = replace(project, surfaces=(*project.surfaces, Surface(
            name, None, None, part=part, face=face)))
    if count == 0:
        return without_surface(project, number)

    key, surface = f"surfaces[{number}]", project.surfaces[number]
    placing = ("rows", "across_m", "up_m")
    if count is not None:
        moved = any(project.source_of(f"{key}.{name}") == "user" for name in placing)
        surface = replace(surface, panel_count=count, kwp=None) if moved else _in_full_rows(
            project, surface, count)
    else:
        surface = fill_face(project, surface)
    project = with_value(project, f"{key}.panel_count", surface.panel_count)
    project = with_value(project, f"{key}.kwp", None, "default")
    for name in placing:
        value = getattr(surface, name)
        if value != getattr(project.surfaces[number], name) or count is None:
            project = with_value(project, f"{key}.{name}", value, "default")
    return project


def without_surface(project: Project, number: int) -> Project:
    """Remove a surface. A project always has one, so the last one is emptied instead."""
    if len(project.surfaces) > 1:
        return without(project, "surfaces", number)
    name = project.surfaces[0].name
    project = replace(without(project, "surfaces", 0), surfaces=(Surface(name, None, None),))
    return with_value(project, "surfaces[0].z_m", 3.0, "default")


def _in_full_rows(project: Project, surface: Surface, count: int) -> Surface:
    """Place a number of panels as when the face is filled, with fewer rows."""
    try:
        surface = fill_face(project, surface)
    except ProjectError:  # nothing fits, which the checks report
        return replace(surface, panel_count=count, kwp=None)
    return replace(surface, panel_count=count,
                   rows=math.ceil(count * surface.rows / surface.panel_count))


def rename_part(project: Project, number: int, name: str) -> Project:
    """Give a house part another name, also where its panels refer to it."""
    old, name = project.house[number].name, name.strip()
    if not name or name in {p.name for i, p in enumerate(project.house) if i != number}:
        raise ProjectError(Message("error_part_name"))
    project = with_value(project, f"house[{number}].name", name)
    return replace(project, surfaces=tuple(
        replace(s, part=name) if s.part == old else s for s in project.surfaces))


def check_part(part: RoofPart) -> None:
    """Raise a ProjectError if a part cannot exist as it is."""
    _check_house(Project("", None, (), house=(part,)))


def drawable_parts(project: Project) -> dict[int, RoofPart]:
    """Return the house parts whose values are possible, by number."""
    found = {}
    for i, part in enumerate(project.house):
        try:
            check_part(part)
        except ProjectError:
            continue
        found[i] = part
    return found


def drawable_surfaces(project: Project) -> dict[int, Surface]:
    """Return the surfaces that can be drawn, by number, with their place on the house."""
    found = {}
    for i, surface in enumerate(project.surfaces):
        if surface.panel_count is None and surface.kwp is None:
            continue
        try:
            surface = with_house(replace(project, surfaces=(surface,))).surfaces[0]
        except ProjectError:
            continue
        if None not in (surface.tilt_deg, surface.azimuth_deg):
            found[i] = surface
    return found


def panels_inside(project: Project, surface: Surface) -> int:
    """Return how many panels reach into a part of the house, where no light comes."""
    corners = panel_corners(project, surface)
    points = np.concatenate([corners, corners.mean(axis=1, keepdims=True)], axis=1)
    inside = np.zeros(len(points), dtype=bool)
    for part in project.house:
        *normals, distance = planes(part).T
        inside |= (points @ np.array(normals) <= distance - INSIDE_M).all(axis=2).any(axis=1)
    return int(inside.sum())


def outline_on_face(project: Project, surface: Surface) -> np.ndarray:
    """Return the outline of the face, from the middle of the lowest edge of the panels."""
    area = _area(project, surface)
    return area.outline - [surface.across_m, area.start(surface)]


def start_on_face(project: Project, surface: Surface) -> float:
    """Return how far up the face the lowest edge of the panels is."""
    return _area(project, surface).start(surface)


def can_turn(surface: Surface) -> bool:
    """Return whether the panels may get another direction without turning the house."""
    return surface.part is None or _own_rows(surface)


def _own_rows(surface: Surface) -> bool:
    return surface.face == "top" and surface.row_spacing_m is not None


def _placed(project: Project, surface: Surface) -> Surface:
    if surface.part is None:
        return surface
    area = _area(project, surface)
    x, y, z = area.base + surface.across_m * area.right + area.start(surface) * area.up
    own = _own_rows(surface)
    return replace(
        surface, tilt_deg=surface.tilt_deg if own else area.face.tilt_deg,
        azimuth_deg=area.azimuth_deg, x_m=float(x), y_m=float(y), z_m=float(z),
        # On a slope, panels lie on the roof.
        row_spacing_m=surface.row_spacing_m if own else None,
        roof_width_m=float(np.ptp(area.outline[:, 0])), roof_length_m=area.length)


@dataclass(frozen=True)
class _Area:
    """A face seen straight on, in metres across from its middle and up from its lowest edge."""

    face: Face
    azimuth_deg: float
    base: np.ndarray                  # the point (0, 0), where panels stand
    right: np.ndarray
    up: np.ndarray
    outline: np.ndarray               # (n, 2), counter-clockwise
    blocked: tuple[np.ndarray, ...]   # outlines of the other parts that cut through the face
    margin: float
    width: float                      # of one panel
    depth: float
    step_up: float                    # from one row to the next

    @property
    def length(self) -> float:
        return float(self.outline[:, 1].max())

    def start(self, surface: Surface) -> float:
        """Return how far up the lowest row begins."""
        if surface.up_m is not None:
            return surface.up_m
        if self.face.name != "top":
            return self.margin
        return (self.length - (surface.rows - 1) * self.step_up - self.depth) / 2

    def free(self, bottom: float) -> list[tuple[float, float]]:
        """Return where a row of panels fits, as spans from left to right."""
        low, high = -math.inf, math.inf
        for (x1, y1), (x2, y2) in zip(self.outline, np.roll(self.outline, -1, axis=0)):
            long = math.hypot(x2 - x1, y2 - y1)
            in_x, in_y = (y1 - y2) / long, (x2 - x1) / long  # points into the face
            # Both ends of the row must lie far enough inside every edge.
            least = min(in_y * (y - y1) for y in (bottom, bottom + self.depth))
            needed = self.margin - least + in_x * x1
            if abs(in_x) < 1e-9:
                if needed > TOLERANCE_M:
                    return []
            elif in_x > 0:
                low = max(low, needed / in_x)
            else:
                high = min(high, needed / in_x)
        spans = [(low, high)] if high > low else []
        for outline in self.blocked:
            inside = _clipped(_clipped(outline, (0, -1), -bottom), (0, 1), bottom + self.depth)
            if len(inside):
                left, right = inside[:, 0].min(), inside[:, 0].max()
                spans = [(a, b) for low, high in spans
                         for a, b in ((low, min(high, left)), (max(low, right), high)) if b > a]
        return spans


def _area(project: Project, surface: Surface) -> _Area:
    part = next((p for p in project.house if p.name == surface.part), None)
    if part is None:
        raise ProjectError(Message("error_part_unknown", name=surface.name, part=surface.part))
    face = next((f for f in faces(part) if f.name == surface.face), None)
    if face is None:
        raise ProjectError(Message("error_face_unknown", name=surface.name, part=surface.part))
    own = _own_rows(surface)
    azimuth = face.azimuth_deg
    if own and surface.azimuth_deg is not None:
        azimuth = surface.azimuth_deg
    right, up, normal = axes(face.tilt_deg, azimuth)
    across, height = face.corners @ right, face.corners @ up
    middle, low = (across.min() + across.max()) / 2, height.min()
    base = (face.corners[0] + (middle - across[0]) * right + (low - height[0]) * up
            + LIFT_M * normal)

    def seen(points):
        return np.stack([(points - base) @ right, (points - base) @ up], axis=1)

    blocked = []
    for other in project.house:
        if other.name != part.name:
            cut = face.corners + LIFT_M * normal
            for *plane, distance in planes(other):
                cut = _clipped(cut, plane, distance - TOUCH_M)
            if len(cut):
                blocked.append(seen(cut))
    width, depth = panel_size(project, surface)
    step_up = depth + surface.gap_m
    if own:
        depth *= math.cos(math.radians(surface.tilt_deg or 0))  # as seen from above
        step_up = surface.row_spacing_m
    return _Area(face, azimuth, base, right, up, seen(face.corners), tuple(blocked),
                 surface.edge_margin_m, width, depth, step_up)


def _clipped(polygon: np.ndarray, normal, distance: float) -> np.ndarray:
    """Return the part of a convex polygon where normal · p <= distance."""
    out = polygon @ np.asarray(normal, dtype=float) - distance
    points = []
    for i in range(len(polygon)):
        j = (i + 1) % len(polygon)
        if out[i] <= 0:
            points.append(polygon[i])
        if out[i] * out[j] < 0:
            points.append(polygon[i] + (polygon[j] - polygon[i]) * out[i] / (out[i] - out[j]))
    return np.array(points).reshape(-1, polygon.shape[1])


def _check_house(project: Project) -> None:
    names = [part.name for part in project.house]
    for part in project.house:
        where = Message("for_part", name=part.name)
        if names.count(part.name) > 1:
            raise ProjectError(Message("error_part_twice", name=part.name))
        if part.roof not in ROOFS:
            raise ProjectError(f"roof{where} must be one of: {', '.join(ROOFS)}.")
        for name in ("x_m", "y_m", "z_m", "rotation_deg"):
            _check_number(name, getattr(part, name), where=where)
        for name in ("length_m", "width_m"):
            _check_number(name, getattr(part, name), above=0, where=where)
        _check_number("wall_height_m", part.wall_height_m, 0, where=where)
        if part.roof != "flat":
            _check_number("pitch_deg", part.pitch_deg, high=80, above=0, where=where)
        if part.roof == "hip" and part.length_m < part.width_m:
            raise ProjectError(Message("error_hip", name=part.name))
    for s in project.surfaces:
        if s.part is not None:
            where = Message("for_surface", name=s.name)
            for name in ("across_m", "up_m", "gap_m", "edge_margin_m", "rows"):
                if name != "up_m" or s.up_m is not None:
                    _check_number(name, getattr(s, name), where=where)
            if _own_rows(s):
                _check_number("row_spacing_m", s.row_spacing_m, above=0, where=where)
                _check_number("tilt_deg", s.tilt_deg, 0, 90, where=where)
