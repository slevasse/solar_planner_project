"""Building outlines from OpenStreetMap, loaded only when the user asks for them (UX-11, D119)."""

import json
import math
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path

import numpy as np
import requests

from .geo import to_site
from .places import AGENT, PlaceError
from .project import Location, Project, RoofPart, Shape, free_name
from .weather import WeatherCache
from .words import Message

URL = "https://overpass-api.de/api/interpreter"
TIMEOUT_S = 25
BUSY = (429, 502, 503, 504)
FLOOR_M = 3.0
MOST_M = 500.0
WALL_M, NEIGHBOUR_M = 3.0, 5.0  # when the height is not known
LEAST_WALL_M = 2.0


@dataclass(frozen=True)
class Outline:
    corners: tuple[tuple[float, float], ...]  # latitude and longitude
    height_m: float | None
    name: str
    from_levels: bool = False  # then the height ends where the roof begins


def buildings_near(location: Location, cache_dir: Path, radius_m: int = 100,
                   get: Callable = requests.get) -> list[Outline]:
    """Return the buildings around a place. Only the coordinates are sent."""
    latitude, longitude = round(location.latitude, 5), round(location.longitude, 5)
    cache = WeatherCache(cache_dir)
    name = f"openstreetmap_{latitude:.5f}_{longitude:.5f}_{radius_m}.json"
    try:
        saved = json.loads((cache.folder / name).read_text(encoding="utf-8"))
        return [Outline(**o | {"corners": tuple(map(tuple, o["corners"]))}) for o in saved]
    except (OSError, ValueError, KeyError, TypeError):
        pass  # missing or damaged
    around = f"(around:{radius_m},{latitude:.5f},{longitude:.5f})"
    query = (f"[out:json][timeout:20];(way[building]{around};relation[building]{around};);"
             "out geom tags;")
    try:
        reply = get(URL, params={"data": query}, headers={"User-Agent": AGENT}, timeout=TIMEOUT_S)
        if reply.status_code in BUSY:
            raise PlaceError(Message("error_outlines_busy"))
        reply.raise_for_status()
        answer = reply.json()
        if "error" in answer.get("remark", ""):  # it stopped halfway
            raise PlaceError(Message("error_outlines_busy"))
        found = [outline for element in answer["elements"] for outline in _outlines(element)]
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
    found = []
    for ring in rings:
        points = ring.get("geometry") or []
        if len(points) < 4 or None in points or points[0] != points[-1]:
            continue
        corners = tuple((float(p["lat"]), float(p["lon"])) for p in points[:-1])
        found.append(Outline(corners, height, str(tags.get("name", "")), from_levels))
    return found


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
    points = _on_site(project, outline).round(2)
    known = ["x_m", "y_m", "outline"] + (["height_m"] if outline.height_m is not None else [])
    shape = Shape(outline.name or name, tuple(
        (round(float(x), 2), round(float(y), 2)) for x, y in points - points[0]),
        outline.height_m or NEIGHBOUR_M, x_m=float(points[0, 0]), y_m=float(points[0, 1]))
    return _with(project, "obstacles", shape, known)


def _on_site(project: Project, outline: Outline) -> np.ndarray:
    return np.array([to_site(project.location, *corner) for corner in outline.corners])


def _with(project: Project, group: str, item, known: list[str]) -> Project:
    items = getattr(project, group)
    item = replace(item, name=free_name([i.name for i in items], item.name))
    key = f"{group}[{len(items)}]"
    sources = {f"{key}.{f.name}": "data service" if f.name in known else "default"
               for f in fields(item) if f.name != "name"}
    return replace(project, **{group: (*items, item)}, sources=project.sources | sources)
