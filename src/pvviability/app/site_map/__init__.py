"""The map on which the house, the panels and the obstacles are drawn (VI-5, UX-10).

Python works out every shape and shadow. The script in editor.js draws them, lets the user move
their corners, and reports the new corners. Nothing else is decided there.
"""

import math
import zlib
from collections.abc import Callable
from dataclasses import fields, replace
from functools import cache
from importlib.resources import files

import numpy as np
import pandas as pd
import pvlib
import streamlit as st

from ...geo import metres_per_degree, rectangle_from, to_map, to_site
from ...house import faces, part_mesh, start_on_face, with_house
from ...layout import Mesh, axes, field_corners, panel_corners
from ...project import (
    Building, Obstacle, Project, ProjectError, RoofPart, Shape, Surface, Tree, _check_obstacle,
    monthly_transparency, with_value, without)
from ...scene import ROUND, house_mesh, obstacle_mesh, shadow, triangulate
from ...shading import free_standing_rows, outline_corners

LOWEST_SUN_DEG = 3      # below this, shadows are drawn as if the sun stood here
ARROW_M = 3.0
SAME_M = 0.01           # smaller changes come from rounding, not from the user
SAME_DEG = 0.05
KINDS = {Building: "building", Tree: "tree", Shape: "shape"}
NEW = {  # starting sizes, which the user sees and can change
    "house": {"length_m": 10.0, "width_m": 8.0, "wall_height_m": 3.0},
    "building": {"length_m": 8.0, "width_m": 6.0, "height_m": 5.0},
    "tree": {"height_m": 8.0, "crown_diameter_m": 5.0, "trunk_height_m": 2.0},
    "shape": {"height_m": 3.0}}


# What is drawn


def shapes(project: Project) -> list[dict]:
    """Return everything on the site as seen from above, the topmost last.

    corners are latitude and longitude. A tree has its centre and a point on its crown. edit says
    how the corners can move: as a box, circle or polygon, only turned, or not at all.
    """
    def on_map(points):
        return [list(to_map(project.location, x, y)) for x, y, *_ in points]

    found = []
    for i, obstacle in enumerate(project.obstacles):
        if isinstance(obstacle, Tree):
            x, y = obstacle.x_m, obstacle.y_m
            corners = [(x, y), (x + obstacle.crown_diameter_m / 2, y)]
        else:
            corners = outline_corners(obstacle) + [obstacle.x_m, obstacle.y_m]
        found.append({"id": f"obstacles[{i}]", "kind": KINDS[type(obstacle)],
                      "name": obstacle.name, "corners": on_map(corners),
                      "edit": {Tree: "circle", Shape: "polygon"}.get(type(obstacle), "box")})
    for i, part in enumerate(project.house):
        found.append({"id": f"house[{i}]", "kind": "house", "name": part.name,
                      "corners": on_map(_outline(part)), "edit": "box",
                      "lines": [on_map([*f.corners, f.corners[0]]) for f in _faces(part)]})
    for i, surface in _placed(project).items():
        corners = field_corners(project, surface)
        middle = corners.mean(axis=0)[:2]
        turn = math.radians(surface.azimuth_deg)
        ahead = middle + ARROW_M * np.array([math.sin(turn), math.cos(turn)])
        found.append({
            "id": f"surfaces[{i}]", "kind": "surface", "name": surface.name,
            "corners": on_map(corners), "edit": "turn" if surface.part is None else "slide",
            # Panels that lie flat face no direction.
            "arrow": on_map([middle, ahead]) if surface.tilt_deg else None})
    return found


def shadows(project: Project, moment: pd.Timestamp) -> dict:
    """Return the outline of every shadow on flat ground, and where the sun is.

    strength is the share of the light that is taken away.
    """
    place = project.location
    sun = pvlib.solarposition.get_solarposition(
        pd.DatetimeIndex([moment]), place.latitude, place.longitude).iloc[0]
    azimuth, elevation = float(sun.azimuth), 90 - float(sun.zenith)
    result = {"azimuth": azimuth, "elevation": elevation, "shapes": []}
    if elevation <= 0:
        return result

    def add(id, strength, *solids):
        rings = []
        for vertices in solids:
            points = _cast(np.asarray(vertices, dtype=float), azimuth, elevation)
            rings.append([list(to_map(place, x, y)) for x, y in _hull(points)])
        if strength > 0:
            result["shapes"].append({"id": id, "strength": strength, "rings": rings})

    for i, obstacle in enumerate(project.obstacles):
        add(f"obstacles[{i}]", 1 - monthly_transparency(obstacle)[moment.month - 1],
            *_solids(obstacle))
    for i, part in enumerate(project.house):
        if _faces(part):
            add(f"house[{i}]", 1.0, part_mesh(part).vertices)
    for i, surface in _placed(project).items():
        if surface.part is not None:
            continue  # in the shadow of its house
        if surface.row_spacing_m is not None:
            add(f"surfaces[{i}]", 1.0,
                *free_standing_rows(replace(project, surfaces=(surface,))))
        else:
            mesh = house_mesh(project, surface)
            add(f"surfaces[{i}]", 1.0, mesh.vertices if mesh
                else panel_corners(project, surface).reshape(-1, 3))
    return result


def _solids(obstacle: Obstacle) -> list[np.ndarray]:
    """Return the corners of convex solids that make up an obstacle together."""
    vertices = obstacle_mesh(obstacle).vertices
    if isinstance(obstacle, Building):
        return [vertices]
    if isinstance(obstacle, Tree):
        return [vertices[:2 * ROUND], vertices[2 * ROUND:]]  # trunk and crown
    half = len(vertices) // 2
    return [np.concatenate([vertices[t], vertices[t + half]])
            for t in triangulate(outline_corners(obstacle))]


def _cast(vertices: np.ndarray, azimuth: float, elevation: float) -> np.ndarray:
    """Return where the corners' shadows fall on the ground. A crown throws its shadow aside."""
    return shadow(Mesh(vertices, np.empty((0, 3), dtype=int)), azimuth,
                  max(elevation, LOWEST_SUN_DEG))[:, :2]


def _hull(points: np.ndarray) -> list[tuple[float, float]]:
    """Return the convex outline around points, counter-clockwise."""
    ordered = sorted({(round(x, 4), round(y, 4)) for x, y in points})

    def half(points):
        line = []
        for p in points:
            while len(line) > 1 and ((line[-1][0] - line[-2][0]) * (p[1] - line[-2][1])
                                     <= (line[-1][1] - line[-2][1]) * (p[0] - line[-2][0])):
                line.pop()
            line.append(p)
        return line[:-1]

    return half(ordered) + half(ordered[::-1])


def _outline(part: RoofPart) -> np.ndarray:
    box = Building("", part.x_m, part.y_m, part.length_m, part.width_m, 1,
                   rotation_deg=part.rotation_deg)
    return outline_corners(box) + [part.x_m, part.y_m]


def _faces(part: RoofPart) -> tuple:
    """Return the faces of a part, or none while its values are impossible."""
    try:
        with_house(Project("", None, (), house=(part,)))
    except ProjectError:
        return ()
    return faces(part)


def _placed(project: Project) -> dict[int, Surface]:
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


# What the user does


def revision_of(project: Project) -> int:
    """Return a number that changes with everything drawn on the map.

    A change made to an older drawing carries the old number, and is then ignored.
    """
    drawn = (project.location, project.house, project.obstacles, project.surfaces)
    return zlib.crc32(repr(drawn).encode())


def apply_change(project: Project, change: dict, name: str = "") -> Project:
    """Return the project after a change on the map. name is for a new object.

    change comes from the browser: "revision", "do" ("add", "move" or "remove"), "id" or "kind",
    and "corners" in latitude and longitude. One that makes no sense changes nothing.
    """
    try:
        if change["revision"] != revision_of(project):
            return project
        corners = [to_site(project.location, float(lat), float(lon))
                   for lat, lon in change.get("corners") or ()]
        if not np.isfinite(corners).all():
            return project
        if change["do"] == "add":
            return _add(project, change["kind"], corners, name)
        group, _, number = change["id"].rstrip("]").partition("[")
        if group not in ("house", "obstacles", "surfaces"):
            return project
        item = getattr(project, group)[int(number)]
        if change["do"] == "remove":
            return _remove(project, group, int(number))
        if change["do"] == "move":
            return _move(project, f"{group}[{int(number)}]", item, corners)
    except (ProjectError, KeyError, IndexError, ValueError, TypeError, AttributeError):
        pass
    return project


def answer(project: Project, selected: str | None, event: dict,
           names: dict[str, str]) -> tuple[Project, str | None]:
    """Return the project and the selected object after an event from the map.

    names has the name for a new object of each kind. What was added is selected, and what was
    removed is not selected any more.
    """
    selected = event.get("selected", selected)
    change = event.get("change")
    if isinstance(change, dict):
        after = apply_change(project, change, names.get(change.get("kind"), ""))
        if after is not project and change.get("do") == "add":
            group = "house" if len(after.house) > len(project.house) else "obstacles"
            selected = f"{group}[{len(getattr(after, group)) - 1}]"
        elif after is not project and change.get("do") == "remove":
            selected = None
        project = after
    return project, selected if selected in {s["id"] for s in shapes(project)} else None


def _add(project: Project, kind: str, corners: list, name: str) -> Project:
    values = dict(NEW[kind])
    group = "house" if kind == "house" else "obstacles"
    entered = ["x_m", "y_m"]
    if kind == "shape":
        _check_outline(corners)
        x, y = corners[0]
        values["outline"] = tuple((round(a - x, 2), round(b - y, 2)) for a, b in corners)
        entered.append("outline")
    elif len(corners) == 4:
        x, y, *size = rectangle_from(corners)
        values |= dict(zip(("length_m", "width_m", "rotation_deg"), _rounded(*size)))
        entered += ["length_m", "width_m", "rotation_deg"]
    else:
        [(x, y)] = corners
        if kind != "tree" and project.house:
            values["rotation_deg"] = project.house[0].rotation_deg
    names = {item.name for item in getattr(project, group)}
    name, number = name or kind, 2
    while name in names:
        name = f"{_without_number(name)} {number}"
        number += 1
    cls = RoofPart if kind == "house" else next(c for c, k in KINDS.items() if k == kind)
    item = cls(name=name, x_m=round(x, 2), y_m=round(y, 2), **values)
    if kind != "house":
        _check_obstacle(item)
    key = f"{group}[{len(getattr(project, group))}]"
    sources = {f"{key}.{f.name}": "user" if f.name in entered else "default"
               for f in fields(cls) if f.name != "name"}
    return replace(project, **{group: (*getattr(project, group), item)},
                   sources=project.sources | sources)


def _check_outline(corners: list) -> None:
    """Refuse an outline that crosses itself, which the 3D view cannot fill."""
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    edges = list(zip(corners, corners[1:] + corners[:1]))
    for i, (a, b) in enumerate(edges):
        for c, d in edges[i + 2:len(edges) - (i == 0)]:
            if side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0:
                raise ProjectError("The outline crosses itself.")


def _without_number(name: str) -> str:
    """Return a name without the number at its end."""
    first, _, last = name.rpartition(" ")
    return first if first and last.isdigit() else name


def _move(project: Project, key: str, item, corners: list) -> Project:
    if isinstance(item, Surface):
        return _move_panels(project, key, item, corners)
    if isinstance(item, Tree):
        (x, y), rim = corners
        new = {"x_m": x, "y_m": y, "crown_diameter_m": 2 * math.dist((x, y), rim)}
    elif isinstance(item, Shape):
        old = outline_corners(item) + [item.x_m, item.y_m]
        new = np.array(corners)
        if old.shape == new.shape and np.abs((new - old) - (new - old)[0]).max() < SAME_M:
            x, y = (new - old)[0]
            new = {"x_m": item.x_m + x, "y_m": item.y_m + y}
        else:
            _check_outline(corners)
            turn = replace(item, rotation_deg=-item.rotation_deg,
                           outline=tuple(map(tuple, new - [item.x_m, item.y_m])))
            outline = tuple((round(float(x), 2), round(float(y), 2))
                            for x, y in outline_corners(turn))
            _check_obstacle(replace(item, outline=outline))
            return with_value(project, f"{key}.outline", outline)
    else:
        new = dict(zip(("x_m", "y_m", "length_m", "width_m", "rotation_deg"),
                       rectangle_from(corners)))
    for name, value in new.items():
        old, turn = getattr(item, name), name == "rotation_deg"
        apart = abs((value - old + 180) % 360 - 180) if turn else abs(value - old)
        if apart >= (SAME_DEG if turn else SAME_M):
            [value] = _rounded(**{name: value}) if turn else [round(value, 2)]
            project = with_value(project, f"{key}.{name}", value)
    return project


def _move_panels(project: Project, key: str, surface: Surface, corners: list) -> Project:
    """Slide panels over their roof face, or move and turn those that are not on a house part."""
    number = int(key[9:-1])
    placed = _placed(project)[number]
    old = field_corners(project, placed)[:, :2]
    new = np.array(corners)
    if new.shape != old.shape:
        raise ProjectError("The panels have four corners.")
    x, y = new.mean(axis=0) - old.mean(axis=0)
    if surface.part is not None:
        right, up, _ = axes(placed.tilt_deg, placed.azimuth_deg)
        flat = up[:2] if surface.row_spacing_m is None else axes(0, placed.azimuth_deg)[1][:2]
        across = float(np.dot([x, y], right[:2]))
        along = float(np.dot([x, y], flat) / np.dot(flat, flat))
        if abs(across) >= SAME_M:
            project = with_value(project, f"{key}.across_m", round(surface.across_m + across, 2))
        if abs(along) >= SAME_M:
            project = with_value(
                project, f"{key}.up_m", round(max(0.0, start_on_face(project, placed) + along), 2))
        return project
    turned = math.degrees(math.atan2(*(new[0] - new[3])))
    if abs((turned - placed.azimuth_deg + 180) % 360 - 180) >= 0.5:
        project = with_value(project, f"{key}.azimuth_deg", float(round(turned) % 360))
        x, y = (new[0] + new[1]) / 2 - (old[0] + old[1]) / 2
    for name, value in (("x_m", x), ("y_m", y)):
        if abs(value) >= SAME_M:
            project = with_value(project, f"{key}.{name}", round(getattr(surface, name) + value, 2))
    return project


def _remove(project: Project, group: str, number: int) -> Project:
    if group == "house":
        name = project.house[number].name
        for i in reversed(range(len(project.surfaces))):
            if project.surfaces[i].part == name:
                project = _remove(project, "surfaces", i)
    if group == "surfaces" and len(project.surfaces) == 1:
        # A project always has a surface, so the last one is emptied instead.
        old = project.surfaces[0]
        project = replace(project, surfaces=(Surface(old.name, None, None),), sources={
            k: v for k, v in project.sources.items() if not k.startswith("surfaces[")})
        return with_value(project, "surfaces[0].z_m", 3.0, "default")
    return without(project, group, number)


def _rounded(length_m=None, width_m=None, rotation_deg=None) -> list[float]:
    sizes = [round(v, 2) for v in (length_m, width_m) if v is not None]
    return sizes + ([] if rotation_deg is None else [round(rotation_deg, 1) % 360])


# The component


def _source(name: str) -> str:
    return (files(__package__) / name).read_text(encoding="utf-8")


@cache
def _editor():
    """Return the component, with its libraries, so that nothing is loaded from the web."""
    return st.components.v2.component(
        "pvviability_site_map", html='<div class="site-map"></div>',
        css=_source("vendor/leaflet.css") + "\n" + _source("editor.css"),
        js=_source("vendor/leaflet.js") + "\n" + _source("editor.js"))


def site_map(project: Project, moment: pd.Timestamp, selected: str | None, key: str,
             on_event: Callable[[dict], None], texts: dict[str, str], language: str,
             height: int = 520) -> None:
    """Show the map. on_event gets what the user did, for answer()."""
    count = f"{key}_answers"

    def event():
        # The count makes the data new, so the map also draws again after a refused change.
        st.session_state[count] = st.session_state.get(count, 0) + 1
        if (sent := st.session_state[key].event) is not None:
            on_event(sent)

    place = project.location
    _editor()(key=key, on_event_change=event, data={
        "revision": revision_of(project), "origin": [place.latitude, place.longitude],
        "scale": list(metres_per_degree(place)), "shapes": shapes(project),
        "sun": shadows(project, moment), "selected": selected, "height": height,
        "texts": texts, "language": language, "answers": st.session_state.get(count, 0)})
