"""Buildings and forests from OpenStreetMap, loaded only when the user asks (UX-11, UX-13, UX-14)."""

import json
import math
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path

import numpy as np
import requests
import shapely

from .elevation import Ground
from .geo import metres_per_degree, to_map, to_site
from .house import CLEARING_M
from .places import AGENT, PlaceError
from .project import (
    Forest, Location, Obstacle, Project, RoofPart, Shape, Tree, _tuples, free_name, without)
from .shading import forest_area
from .standing import base_of, stand
from .weather import WeatherCache
from .words import Message

URL = "https://overpass-api.de/api/interpreter"
TIMEOUT_S = 25
BUSY = (429, 502, 503, 504)
FLOOR_M = 3.0
MOST_M = 500.0
WALL_M, NEIGHBOUR_M = 3.0, 5.0  # when the height is not known
LEAST_WALL_M = 2.0
LEAST_AREA_M2 = 1.0
MOST_BUILDINGS = 300  # created in one step
MOST_FORESTS = 100
LEAST_FOREST_M2 = 100.0
STRAIGHT_M = 2.0      # corners this close to a straight line are left out
SITE_CLEARING_M = 15.0  # around the site, if there is no house
LEAST_OVERLAP_M = 1.0   # a narrower one with the house comes from drawing it by hand
OWN_M = 20.0          # a building this near the centre may be the user's own


@dataclass(frozen=True)
class Outline:
    """A building in OpenStreetMap."""

    corners: tuple[tuple[float, float], ...]  # latitude and longitude
    height_m: float | None
    name: str
    from_levels: bool = False  # then the height ends where the roof begins


@dataclass(frozen=True)
class Wood:
    """A forest in OpenStreetMap."""

    corners: tuple[tuple[float, float], ...]            # latitude and longitude
    holes: tuple[tuple[tuple[float, float], ...], ...]  # the clearings
    evergreen: bool | None  # None: not known
    height_m: float | None
    name: str


def buildings_near(location: Location, cache_dir: Path, radius_m: int = 100,
                   get: Callable = requests.get) -> list[Outline]:
    """Return the buildings around a place. Only the coordinates are sent."""
    def question(place):
        around = f"(around:{radius_m},{place})"
        return f"(way[building]{around};relation[building]{around};);"

    def read(elements):
        return [outline for element in elements for outline in _outlines(element)]

    return _load(Outline, "full", location, radius_m, cache_dir, get, question, read)


def forests_near(location: Location, cache_dir: Path, radius_m: int = 100,
                 get: Callable = requests.get) -> list[Wood]:
    """Return the forests around a place, cut off at the distance."""
    def question(place):
        # The edge of a forest can be far away on every side, so those around the place count too.
        kinds = ("[natural=wood]", "[landuse=forest]")
        where = (f"(around:{radius_m},{place})", "(pivot.here)")
        return f"is_in({place})->.here;(" + "".join(
            f"{element}{at}{kind};" for element in ("way", "relation") for at in where
            for kind in kinds) + ");"

    def read(elements):
        return [wood for element in elements for wood in _woods(element, location, radius_m)]

    return _load(Wood, "forests", location, radius_m, cache_dir, get, question, read)


def _load(cls, kind: str, location: Location, radius_m: int, cache_dir: Path, get: Callable,
          question: Callable[[str], str], read: Callable[[list], list]) -> list:
    """Ask OpenStreetMap once, and keep the answer."""
    latitude, longitude = round(location.latitude, 5), round(location.longitude, 5)
    cache = WeatherCache(cache_dir)
    name = f"openstreetmap-{kind}_{latitude:.5f}_{longitude:.5f}_{radius_m}.json"
    try:
        saved = json.loads((cache.folder / name).read_text(encoding="utf-8"))
        return [cls(**{k: _tuples(v) for k, v in item.items()}) for item in saved]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass  # missing or damaged
    query = (f"[out:json][timeout:20];{question(f'{latitude:.5f},{longitude:.5f}')}"
             "out geom;")  # a shorter form leaves out the pieces of relations
    try:
        reply = get(URL, params={"data": query}, headers={"User-Agent": AGENT}, timeout=TIMEOUT_S)
        if reply.status_code in BUSY:
            raise PlaceError(Message("error_outlines_busy"))
        reply.raise_for_status()
        answer = reply.json()
        if "error" in answer.get("remark", ""):  # it stopped halfway
            raise PlaceError(Message("error_outlines_busy"))
        found = read(answer["elements"])
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as e:
        raise PlaceError(Message("error_outlines")) from e
    cache.folder.mkdir(parents=True, exist_ok=True)
    cache.replace(name, lambda f: f.write_text(json.dumps([asdict(o) for o in found]),
                                               encoding="utf-8"))
    return found


def _outlines(element: dict) -> list[Outline]:
    """Read one building. It may have several outlines, or none that can be used."""
    tags = element.get("tags") or {}
    rings = [element] if element.get("type") == "way" else [
        m for m in element.get("members") or () if m.get("role") == "outer"]
    height, from_levels = _height(tags)
    return [Outline(corners, height, str(tags.get("name", "")), from_levels)
            for corners in _closed([ring.get("geometry") or [] for ring in rings])]


def _closed(lines: list[list]) -> list[tuple]:
    """Return the corners of closed outlines, and join pieces that only close together."""
    found, open_ = [], []
    for line in lines:
        if len(line) < 2 or None in line:
            continue
        points = [(float(p["lat"]), float(p["lon"])) for p in line]
        if points[0] != points[-1]:
            open_.append(shapely.LineString(points))
        elif len(points) > 3:
            found.append(shapely.Polygon(points))
    found += shapely.polygonize(open_).geoms
    return [corners for shape in found if (corners := _corners(shape))]


def _corners(shape: shapely.Polygon) -> tuple | None:
    """Return the corners of an outline, or none if there is no area in it."""
    if not shape.is_valid:  # it crosses itself. The largest part is the building
        parts = [p for p in shapely.get_parts(shapely.make_valid(shape)) if p.geom_type == "Polygon"]
        if not parts:
            return None
        shape = max(parts, key=lambda p: p.area)
    corners = tuple(shape.exterior.coords)[:-1]
    north, east = metres_per_degree(Location(*corners[0]))
    return corners if shape.area * north * east >= LEAST_AREA_M2 else None


def _woods(element: dict, location: Location, radius_m: float) -> list[Wood]:
    """Read one forest, cut off at the distance. It may fall into several parts."""
    tags = element.get("tags") or {}
    members = [element | {"role": "outer"}] if element.get("type") == "way" else (
        element.get("members") or ())
    outer, inner = (shapely.union_all([
        shapely.make_valid(shapely.Polygon([to_site(location, *c) for c in corners]))
        for corners in _closed([m.get("geometry") or [] for m in members
                                if (m.get("role") == "inner") == clearing])])
        for clearing in (False, True))
    near = shapely.Point(0, 0).buffer(radius_m).intersection(outer).difference(inner)
    cycle, leaves = tags.get("leaf_cycle"), tags.get("leaf_type")
    evergreen = (cycle == "evergreen" if cycle in ("evergreen", "deciduous") else
                 {"needleleaved": True, "broadleaved": False}.get(leaves))

    def on_map(ring):
        return tuple(to_map(location, x, y) for x, y in ring.coords[:-1])

    return [Wood(on_map(part.exterior), tuple(map(on_map, part.interiors)), evergreen,
                 _height({"height": tags.get("height", "")})[0], str(tags.get("name", "")))
            for part in _parts(near.simplify(STRAIGHT_M))]


def _parts(area: shapely.Geometry) -> list[shapely.Polygon]:
    """Return the pieces of a forest that are large and wide enough to matter."""
    return [part for part in shapely.get_parts(area) if part.geom_type == "Polygon"
            and part.area >= LEAST_FOREST_M2 and not part.buffer(-STRAIGHT_M).is_empty]


def _height(tags: dict) -> tuple[float | None, bool]:
    for tag, unit, from_levels in (("height", 1.0, False), ("building:levels", FLOOR_M, True)):
        written = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*(?:m|meters?|metres?)?\s*",
                               str(tags.get(tag, "")))
        if written and 0 < (height := float(written[1].replace(",", ".")) * unit) <= MOST_M:
            return height, from_levels
    return None, False


def as_house(project: Project, outline: Outline, name: str) -> tuple[Project, float]:
    """Add the smallest rectangle around an outline as a house part.

    Also return the share of the rectangle that the outline covers, from 0 to 1.
    """
    points = _on_site(project, outline)
    best = None
    for i in range(len(points)):  # one side of the smallest rectangle lies along an edge
        edge = points[(i + 1) % len(points)] - points[i]
        if np.hypot(*edge) < 0.01:
            continue
        along = edge / np.hypot(*edge)
        axes = np.array([along, [along[1], -along[0]]])
        seen = points @ axes.T
        low, high = seen.min(axis=0), seen.max(axis=0)
        if best is None or np.prod(high - low) < best[0]:
            best = np.prod(high - low), high - low, (low + high) / 2 @ axes, along
    area, (length, width), (x, y), along = best
    if width > length:
        length, width, along = width, length, np.array([along[1], -along[0]])
    part = RoofPart(outline.name or name, round(float(x), 2), round(float(y), 2),
                    round(float(length), 2), round(float(width), 2), WALL_M,
                    rotation_deg=round(math.degrees(math.atan2(*along)) % 180, 1) % 180)
    if outline.height_m is not None:
        roof = 0.0 if outline.from_levels else width / 2 * math.tan(math.radians(part.pitch_deg))
        part = replace(part, wall_height_m=round(max(LEAST_WALL_M, outline.height_m - roof), 1))
    known = ["x_m", "y_m", "length_m", "width_m", "rotation_deg"]
    known += ["wall_height_m"] if outline.height_m is not None else []
    x, y = points.T
    covered = abs((x * np.roll(y, -1) - np.roll(x, -1) * y).sum()) / 2
    return _with(project, "house", part, known), float(covered / area)


def as_neighbour(project: Project, outline: Outline, name: str) -> Project:
    """Add an outline as an obstacle with its exact form."""
    known = ["x_m", "y_m", "outline"] + (["height_m"] if outline.height_m is not None else [])
    return _with(project, "obstacles", _shape(project, outline, name), known)


def _shape(project: Project, outline: Outline, name: str) -> Shape:
    points = _on_site(project, outline).round(2)
    return Shape(outline.name or name, tuple(
        (round(float(x), 2), round(float(y), 2)) for x, y in points - points[0]),
        outline.height_m or NEIGHBOUR_M, x_m=float(points[0, 0]), y_m=float(points[0, 1]))


@dataclass(frozen=True)
class Created:
    """A project with the objects that were added to it, and how many of each kind of doubt."""

    project: Project
    added: int
    unknown: int   # of those added, how many have no known height
    skipped: int   # drawn already
    left_out: int  # too many. These are the farthest
    unsure: int = 0  # of the forests, how many have an unknown kind of tree
    on_house: int = 0  # not added, because they would cover the user's own house


def create_buildings(project: Project, outlines: list[Outline | None], ground: Ground,
                     name: str, before: tuple[Obstacle, ...] = ()) -> Created:
    """Add all outlines as obstacles that stand on the ground, the nearest first (UX-13).

    before has what was created earlier, as it was then. It is not created again, also if the
    user has moved or removed it since. The house of the user is never covered: OpenStreetMap
    often has one outline for a whole row of houses.
    """
    outlines = [o for o in outlines if o is not None]
    shapes = [shapely.Polygon(_on_site(project, o)) for o in outlines]
    taken = _drawn(project) + _areas(before)
    moved = {o.outline for i, o in enumerate(project.obstacles) if isinstance(o, Shape)
             and project.source_of(f"obstacles[{i}].outline") == "data service"
             and "user" in (project.source_of(f"obstacles[{i}].{a}_m") for a in "xy")}
    house = shapely.union_all([shapely.Polygon(base_of(part)) for part in project.house])
    added = unknown = skipped = left_out = on_house = 0
    for i in np.argsort(shapely.distance(shapes, shapely.Point(0, 0)), kind="stable"):
        if _covered(shapes[i], taken) or (moved and _shape(project, outlines[i], name).outline in moved):
            skipped += 1
        elif not house.intersection(shapes[i]).buffer(-LEAST_OVERLAP_M / 2).is_empty:
            on_house += 1
        elif added == MOST_BUILDINGS:
            left_out += 1
        else:
            project = as_neighbour(project, outlines[i], name)
            project = stand(project, f"obstacles[{len(project.obstacles) - 1}]", ground)
            taken.append(shapes[i])
            added += 1
            unknown += outlines[i].height_m is None
    return Created(project, added, unknown, skipped, left_out, on_house=on_house)


def create_forests(project: Project, woods: list[Wood], name: str,
                   before: tuple[Obstacle, ...] = ()) -> Created:
    """Add all forests as obstacles, the nearest first, with a clearing around the house (UX-14).

    Where a forest stands already, no second one is added, nor where one was created before.
    """
    taken = _areas(o for o in (*project.obstacles, *before) if isinstance(o, Forest))
    house = [shapely.Polygon(base_of(part)).buffer(CLEARING_M) for part in project.house]
    taken += house or [shapely.Point(0, 0).buffer(SITE_CLEARING_M)]
    areas = [shapely.make_valid(shapely.Polygon(
        _metres(project, wood.corners), [_metres(project, hole) for hole in wood.holes]))
        for wood in woods]
    added = unknown = unsure = skipped = left_out = 0
    for i in np.argsort(shapely.distance(areas, shapely.Point(0, 0)), kind="stable"):
        wood = woods[i]
        parts = _parts(areas[i].difference(shapely.union_all(taken)))
        skipped += not parts
        for part in parts:
            if added == MOST_FORESTS:
                left_out += 1
                continue
            project = _with(project, "obstacles", _forest(part, wood, name), [
                "x_m", "y_m", "outline", "holes",
                *(["height_m"] if wood.height_m is not None else []),
                *(["evergreen"] if wood.evergreen is not None else [])])
            taken.append(part)
            added += 1
            unknown += wood.height_m is None
            unsure += wood.evergreen is None
    return Created(project, added, unknown, skipped, left_out, unsure)


def _forest(area: shapely.Polygon, wood: Wood, name: str) -> Forest:
    x, y = np.round(area.exterior.coords[0], 2)

    def corners(ring):
        return tuple((round(float(a - x), 2), round(float(b - y), 2)) for a, b in ring.coords[:-1])

    given = {} if wood.height_m is None else {"height_m": wood.height_m}
    return Forest(wood.name or name, corners(area.exterior), x_m=float(x), y_m=float(y),
                  holes=tuple(map(corners, area.interiors)), evergreen=bool(wood.evergreen), **given)


def own_building(project: Project, outlines: list[Outline | None]) -> int | None:
    """Return the number of the outline that is probably the user's own house.

    It is the one at the site origin, or else the nearest. None if a house is drawn, if the
    building is drawn as something else, or if there is none close by.
    """
    if project.house:
        return None
    apart = {i: shapely.Polygon(_on_site(project, o)).distance(shapely.Point(0, 0))
             for i, o in enumerate(outlines) if o is not None}
    nearest = min(apart, key=apart.get, default=None)
    if nearest is None or apart[nearest] > OWN_M or _covered(
            shapely.Polygon(_on_site(project, outlines[nearest])), _drawn(project)):
        return None
    return nearest


def without_created(project: Project, created: tuple[Obstacle, ...]) -> Project:
    """Remove what was created in one step, also if it got another height, name or place since.

    If the user gave it another outline, it is left alone.
    """
    known = {mark for o in created for mark in _marks(o)}
    return without(project, "obstacles", *(
        i for i, o in enumerate(project.obstacles) if known.intersection(_marks(o))))


def _marks(obstacle: Obstacle) -> tuple:
    """Return the two signs of a created object: its outline with its name, and with its place."""
    form = type(obstacle), getattr(obstacle, "outline", None)
    return (*form, obstacle.name), (*form, obstacle.x_m, obstacle.y_m)


def _areas(obstacles) -> list[shapely.Geometry]:
    return [forest_area(o) if isinstance(o, Forest) else shapely.Polygon(base_of(o))
            for o in obstacles]


def _drawn(project: Project) -> list[shapely.Polygon]:
    """Return the buildings on the site, seen from above."""
    return [shapely.Polygon(base_of(item)) for item in (*project.house, *project.obstacles)
            if not isinstance(item, (Tree, Forest))]


def _covered(shape: shapely.Polygon, taken: list[shapely.Polygon]) -> bool:
    """Return whether more than half of a shape lies on what is drawn already."""
    near = [other for other in taken if other.intersects(shape)]
    return bool(near) and shapely.union_all(near).intersection(shape).area > shape.area / 2


def _on_site(project: Project, outline: Outline) -> np.ndarray:
    return _metres(project, outline.corners)


def _metres(project: Project, corners) -> np.ndarray:
    return np.array([to_site(project.location, *corner) for corner in corners])


def _with(project: Project, group: str, item, known: list[str]) -> Project:
    items = getattr(project, group)
    item = replace(item, name=free_name([i.name for i in items], item.name))
    key = f"{group}[{len(items)}]"
    sources = {f"{key}.{f.name}": "data service" if f.name in known else "default"
               for f in fields(item) if f.name != "name"}
    return replace(project, **{group: (*items, item)}, sources=project.sources | sources)
