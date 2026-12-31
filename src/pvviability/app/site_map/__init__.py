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
import shapely
import streamlit as st

from ...elevation import Ground
from ...geo import metres_per_degree, rectangle_from, to_map, to_site
from ...house import (
    clear_of_house, drawable_parts, drawable_surfaces, faces, part_mesh, start_on_face,
    without_surface)
from ...layout import Mesh, axes, field_corners
from ...outlines import Outline
from ...project import (
    Building, Forest, Obstacle, Project, ProjectError, RoofPart, Shape, Surface, Tree, _check_obstacle,
    free_name, monthly_transparency, with_value, without)
from ...scene import FEW_STEPS, ROUND, SHADE_STEPS, forest_shadows, obstacle_mesh, shadow, sun_position, triangulate
from ...standing import follow, stand
from ...shading import behind_terrain, forest_area, free_standing_rows, outline_corners

LOWEST_SUN_DEG = 3      # below this, shadows are drawn as if the sun stood here
FAR_FOREST_M = 150     # beyond this, the shadow of a forest is drawn with fewer steps
ARROW_M = 3.0
SAME_M = 0.01           # smaller changes come from rounding, not from the user
SAME_DEG = 0.05
KINDS = {Building: "building", Tree: "tree", Shape: "shape", Forest: "forest"}
NEW = {  # starting sizes, which the user sees and can change
    "house": {"length_m": 10.0, "width_m": 8.0, "wall_height_m": 3.0},
    "building": {"length_m": 8.0, "width_m": 6.0, "height_m": 5.0},
    "tree": {"height_m": 8.0, "crown_diameter_m": 5.0, "trunk_height_m": 2.0},
    "shape": {"height_m": 3.0}, "forest": {"height_m": 20.0}}


# What is drawn


def shapes(project: Project) -> list[dict]:
    """Return everything on the site as seen from above, the topmost last.

    corners are latitude and longitude. A tree has its centre and a point on its crown. edit says
    how the corners can move: as a box, circle or polygon, only turned, or not at all.
    """
    def on_map(points):
        return [list(to_map(project.location, x, y)) for x, y, *_ in points]

    found, possible = [], drawable_parts(project)
    for i, obstacle in enumerate(project.obstacles):
        if isinstance(obstacle, Tree):
            x, y = obstacle.x_m, obstacle.y_m
            corners = [(x, y), (x + obstacle.crown_diameter_m / 2, y)]
        else:
            corners = outline_corners(obstacle) + [obstacle.x_m, obstacle.y_m]
        found.append({"id": f"obstacles[{i}]", "kind": KINDS[type(obstacle)],
                      "name": obstacle.name, "corners": on_map(corners),
                      "edit": {Tree: "circle", Shape: "polygon", Forest: "polygon"}.get(
                          type(obstacle), "box")})
        if isinstance(obstacle, Forest):  # with the clearing around the house
            shown = clear_of_house(obstacle, tuple(possible.values())) or obstacle
            found[-1]["holes"] = [on_map(np.array(hole) + [obstacle.x_m, obstacle.y_m])
                                  for hole in shown.holes]
    found.sort(key=lambda s: s["kind"] != "forest")  # below what stands in it
    for i, part in enumerate(project.house):
        found.append({"id": f"house[{i}]", "kind": "house", "name": part.name,
                      "corners": on_map(_outline(part)), "edit": "box",
                      "lines": [on_map([*f.corners, f.corners[0]]) for f in (
                          faces(part) if i in possible else ())]})
    for i, surface in drawable_surfaces(project).items():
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


def outline_shapes(outlines: list[Outline | None], name: str) -> list[dict]:
    """Return outlines from OpenStreetMap, which lie below and can only be chosen."""
    return [{"id": f"outline[{i}]", "kind": "outline", "name": o.name or name, "edit": "none",
             "corners": [list(corner) for corner in o.corners]}
            for i, o in enumerate(outlines) if o is not None]


def shadows(project: Project, moment: pd.Timestamp, ground: Ground = Ground()) -> dict:
    """Return the outline of every shadow on the ground, and where the sun is.

    strength is the share of the light that is taken away. hidden says that the sun is up, but
    behind the mountains. Then everything is in shade.
    """
    place = project.location
    sun = sun_position(place, moment).iloc[0]
    azimuth, elevation = float(sun.azimuth), float(sun.elevation)
    hidden = bool(behind_terrain(project, sun_position(place, moment))[0])
    result = {"azimuth": azimuth, "elevation": elevation, "hidden": hidden, "shapes": []}
    if elevation <= 0 or hidden:
        return result

    found = []  # for each object, its strength and its convex solids, or its finished rings

    def add(id, strength, *solids):
        if strength > 0:
            found.append((id, strength, solids, None))

    house = tuple(drawable_parts(project).values())
    home = shapely.Point(house[0].x_m, house[0].y_m) if house else shapely.Point(0, 0)
    for i, obstacle in enumerate(project.obstacles):
        strength = 1 - monthly_transparency(obstacle)[moment.month - 1]
        if not isinstance(obstacle, Forest):
            add(f"obstacles[{i}]", strength, *_solids(obstacle))
        elif strength > 0 and (forest := clear_of_house(obstacle, house)) is not None:
            far = forest_area(forest).distance(home) > FAR_FOREST_M
            found += [(f"obstacles[{i}]", 1 - light, (), _rings(zone))
                      for light, zone in forest_shadows(
                          forest, ground, azimuth, max(elevation, LOWEST_SUN_DEG), 1 - strength,
                          FEW_STEPS if far else SHADE_STEPS)]
    for i, part in drawable_parts(project).items():
        add(f"house[{i}]", 1.0, part_mesh(part).vertices)
    for i, surface in drawable_surfaces(project).items():
        # Panels on a roof give no shade in the calculation, so they must not seem to here.
        if rows := list(free_standing_rows(replace(project, surfaces=(surface,)))):
            add(f"surfaces[{i}]", 1.0, *rows)
    hulls = iter(_cast([s for *_, solids, _ in found for s in solids], azimuth, elevation, ground))
    for id, strength, solids, rings in found:
        result["shapes"].append({"id": id, "strength": strength, "rings": [
            [list(to_map(place, x, y)) for x, y in ring]
            for ring in (rings if rings is not None else [next(hulls) for _ in solids])]})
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


def _rings(shape: shapely.Geometry) -> list[np.ndarray]:
    """Return the outlines counter-clockwise and the holes clockwise, as the map fills them."""
    return [shapely.get_coordinates(ring)[:-1]
            for part in shapely.get_parts(shapely.orient_polygons(shape))
            for ring in (part.exterior, *part.interiors)]


def _cast(solids: list, azimuth: float, elevation: float, ground: Ground) -> list[np.ndarray]:
    """Return the outline of the shadow of each convex solid, counter-clockwise.

    All of them are moved in one go, which is much faster than one at a time.
    """
    if not solids:
        return []
    solids = [np.asarray(s, dtype=float) for s in solids]
    if ground.heights is not None:  # a shadow bends, so more points than the corners are needed
        solids = [_along_edges(s) for s in solids]
    points = np.concatenate(solids)
    # A crown throws its shadow aside, not only down.
    moved = shadow(Mesh(points, np.empty((0, 3), dtype=int)), azimuth,
                   max(elevation, LOWEST_SUN_DEG), ground)[:, :2]
    owner = np.repeat(np.arange(len(solids)), [len(s) for s in solids])
    hulls = shapely.convex_hull(shapely.multipoints(moved, indices=owner))
    return [_rings(hull)[0] if hull.geom_type == "Polygon" else shapely.get_coordinates(hull)
            for hull in hulls]


def _along_edges(vertices: np.ndarray) -> np.ndarray:
    """Return points on the lines from every corner of a solid to every other."""
    a, b = np.triu_indices(len(vertices), 1)
    between = np.linspace(0, 1, 5)[:, None, None]
    return (vertices[a] * between + vertices[b] * (1 - between)).reshape(-1, 3)


def _outline(part: RoofPart) -> np.ndarray:
    box = Building("", part.x_m, part.y_m, part.length_m, part.width_m, 1,
                   rotation_deg=part.rotation_deg)
    return outline_corners(box) + [part.x_m, part.y_m]


# What the user does


def revision_of(project: Project) -> int:
    """Return a number that changes with everything drawn on the map.

    A change made to an older drawing carries the old number, and is then ignored.
    """
    drawn = (project.location, project.house, project.obstacles, project.surfaces)
    return zlib.crc32(repr(drawn).encode())


def counts_of(project: Project) -> dict[str, int]:
    """Return how many objects there are. Fewer than before means that the numbers have moved up."""
    return {group: len(getattr(project, group)) for group in ("house", "obstacles", "surfaces")}


def _renumbered(project: Project, seen) -> bool:
    """Return whether an object was removed since the user saw a drawing with these counts."""
    now = counts_of(project)
    return isinstance(seen, dict) and any(
        isinstance(count, int) and count > now.get(group, 0) for group, count in seen.items())


def apply_change(project: Project, change: dict, name: str = "",
                 ground: Ground = Ground()) -> Project:
    """Return the project after a change on the map. name is for a new object.

    A new object stands on the ground, and one whose height came from there follows it.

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
            project = _add(project, change["kind"], corners, name)
            group = "house" if change["kind"] == "house" else "obstacles"
            new = f"{group}[{len(getattr(project, group)) - 1}]"
            return project if ground.flat else stand(project, new, ground)
        group, _, number = change["id"].rstrip("]").partition("[")
        if group not in ("house", "obstacles", "surfaces"):
            return project
        item = getattr(project, group)[int(number)]
        if change["do"] == "remove":
            return remove(project, change["id"])
        if change["do"] == "move":
            key = f"{group}[{int(number)}]"
            project = _move(project, key, item, corners)
            return project if group == "surfaces" else follow(project, key, ground)
    except (ProjectError, KeyError, IndexError, ValueError, TypeError, AttributeError):
        pass
    return project


def answer(project: Project, selected: str | None, event: dict,
           names: dict[str, str], others=frozenset(),
           ground: Ground = Ground()) -> tuple[Project, str | None]:
    """Return the project and the selected object after an event from the map.

    names has the name for a new object of each kind, and others what can be selected besides
    the objects of the project. What was added is selected, and what was
    removed is not selected any more. "seen" in the event has the counts_of() the drawing that
    the user acted on.
    """
    change = event.get("change")
    if _renumbered(project, event.get("seen")):
        if not isinstance(change, dict) or change.get("do") != "add":
            change = None  # it may mean another object by now
    else:
        selected = event.get("selected", selected)
    if isinstance(change, dict):
        after = apply_change(project, change, names.get(change.get("kind"), ""), ground)
        if after is not project and change.get("do") == "add":
            group = "house" if len(after.house) > len(project.house) else "obstacles"
            selected = f"{group}[{len(getattr(after, group)) - 1}]"
        elif after is not project and change.get("do") == "remove":
            selected = None
        project = after
    known = {s["id"] for s in shapes(project)} | others
    return project, selected if selected in known else None


def _add(project: Project, kind: str, corners: list, name: str) -> Project:
    values = dict(NEW[kind])
    group = "house" if kind == "house" else "obstacles"
    entered = ["x_m", "y_m"]
    if kind in ("shape", "forest"):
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
    name = free_name([item.name for item in getattr(project, group)], name or kind)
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


def _move(project: Project, key: str, item, corners: list) -> Project:
    if isinstance(item, Surface):
        return _move_panels(project, key, item, corners)
    if isinstance(item, Tree):
        (x, y), rim = corners
        new = {"x_m": x, "y_m": y, "crown_diameter_m": 2 * math.dist((x, y), rim)}
    elif isinstance(item, (Shape, Forest)):
        old = outline_corners(item) + [item.x_m, item.y_m]
        new = np.array(corners)
        if old.shape == new.shape and np.abs((new - old) - (new - old)[0]).max() < SAME_M:
            x, y = (new - old)[0]
            new = {"x_m": item.x_m + x, "y_m": item.y_m + y}
        else:
            _check_outline(corners)
            turn = Shape("", tuple(map(tuple, new - [item.x_m, item.y_m])), 1,
                         rotation_deg=-getattr(item, "rotation_deg", 0))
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
    placed = drawable_surfaces(project)[number]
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


def remove(project: Project, id: str) -> Project:
    """Return the project without the object that the map calls "house[0]", with its panels."""
    group, _, number = id.rstrip("]").partition("[")
    number = int(number)
    if group == "house":
        name = project.house[number].name
        for i in reversed(range(len(project.surfaces))):
            if project.surfaces[i].part == name:
                project = without_surface(project, i)
    if group == "surfaces":
        return without_surface(project, number)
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
             height: int = 520, ground: Ground = Ground(),
             outlines: list[dict] = ()) -> None:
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
        "counts": counts_of(project),
        "scale": list(metres_per_degree(place)), "shapes": [*outlines, *shapes(project)],
        "sun": shadows(project, moment, ground), "selected": selected, "height": height,
        "texts": texts, "language": language, "answers": st.session_state.get(count, 0)})
