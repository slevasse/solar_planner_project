"""Buildings, trees and house parts stand on the ground, on every side (SH-16)."""

import math
from dataclasses import replace

import numpy as np
import shapely

from .elevation import Ground
from .house import drawable_surfaces
from .project import Building, Forest, Obstacle, Project, RoofPart, Tree, with_value
from .shading import outline_corners

CLEAR_M = 3.0        # a building of unknown height rises at least this far above all ground
CLEAR_WALL_M = 2.0   # the same for the walls of a house
BESIDE_M = 1.0       # what stands this close to the panels on a roof stands on the roof
TOUCH_M = 0.1        # house parts closer than this belong together

Old = dict  # for each object, the value and the source of each changed field, and the new value


def base_of(item: RoofPart | Obstacle) -> np.ndarray:
    """Return the corners of what stands on the ground, seen from above. A tree has one."""
    if isinstance(item, Tree):
        return np.array([[item.x_m, item.y_m]])
    if isinstance(item, RoofPart):
        item = Building("", item.x_m, item.y_m, item.length_m, item.width_m, 1,
                        rotation_deg=item.rotation_deg)
    return outline_corners(item) + [item.x_m, item.y_m]


def set_heights(project: Project, ground: Ground, before: Old | None = None
                ) -> tuple[Project, Old]:
    """Stand all house parts and obstacles on the ground, except what stands on the house.

    Also return what is needed to put the old heights back, together with what was known before.
    """
    old = dict(before or {})
    names = _names(project)
    for key, name in names.items():
        after = stand(project, key, ground)
        for at in {k.rpartition(".")[0] for k, source in after.sources.items()
                   if k.endswith(("z_m", "height_m")) and k.rpartition(".")[0] in names}:
            _remember(old.setdefault(names[at], {}), project, after, at)
        project = after
    old = {name: changes for name, changes in old.items() if changes}
    return project, old


def _remember(changes: dict, project: Project, after: Project, key: str) -> None:
    """Note for one object which heights are new, and what they were at first."""
    for field in ("z_m", "height_m", "wall_height_m"):
        at = f"{key}.{field}"
        if not hasattr(_item(project, key), field):
            continue
        was, now = (getattr(_item(p, key), field) for p in (project, after))
        if was != now or project.sources.get(at) != after.sources.get(at):
            first = changes.get(field, (was, project.sources.get(at)))[:2]
            changes[field] = (*first, now)


def restore_heights(project: Project, old: Old) -> Project:
    """Put back the heights from before set_heights, except those that were changed since."""
    for key, name in _names(project).items():
        for field, (value, source, new) in old.get(name, {}).items():
            at = f"{key}.{field}"
            by_user = field == "z_m" and project.source_of(at) != "data service"
            if by_user or getattr(_item(project, key), field) != new:
                continue
            project = with_value(project, at, value, source or "default")
            if source is None:
                project = replace(project, sources={
                    k: v for k, v in project.sources.items() if k != at})
    return project


def stand(project: Project, key: str, ground: Ground) -> Project:
    """Return the project with one object, such as "obstacles[2]", on the lowest ground under it.

    A height counts from there, as in OpenStreetMap. If it is only a default, it grows until the
    object also shows above the highest ground under it. What stands on a house part moves up
    and down with it.
    """
    item = _item(project, key)
    if isinstance(item, Forest):
        return project  # it follows the ground by itself
    if key.startswith("house"):
        corners = _touching(project, item)
    elif _on_house(project, item):
        return project
    else:
        corners = base_of(item)
    lowest = math.floor(10 * ground.lowest(corners) + 1e-6) / 10 + 0.0
    if key.startswith("house") and lowest != item.z_m:
        for i, obstacle in enumerate(project.obstacles):
            if not isinstance(obstacle, Forest) and _part_under(project, obstacle) == item:
                project = with_value(project, f"obstacles[{i}].z_m", round(
                    obstacle.z_m + lowest - item.z_m, 2), "data service")
    project = with_value(project, f"{key}.z_m", lowest, "data service")
    if isinstance(item, Tree):
        return project
    height, clear = ("wall_height_m", CLEAR_WALL_M) if isinstance(item, RoofPart) else (
        "height_m", CLEAR_M)
    if project.source_of(f"{key}.{height}") == "default":
        needed = math.ceil(10 * (ground.highest(base_of(item)) - lowest + clear) - 1e-6) / 10
        if needed > getattr(item, height):
            project = with_value(project, f"{key}.{height}", needed, "default")
    return project


def follow(project: Project, key: str, ground: Ground) -> Project:
    """Stand an object on the ground again after a change, if its height came from there."""
    if isinstance(_item(project, key), Forest) or (
            project.source_of(f"{key}.z_m") != "data service"):
        return project
    if key.startswith("house"):  # parts that touch share one level
        for i in range(len(project.house)):
            if project.source_of(f"house[{i}].z_m") == "data service":
                project = stand(project, f"house[{i}]", ground)
        return project
    return stand(project, key, ground)


def _item(project: Project, key: str) -> RoofPart | Obstacle:
    group, _, number = key.rstrip("]").partition("[")
    return getattr(project, group)[int(number)]


def _names(project: Project) -> dict[str, tuple]:
    """Return a name for every key, one that stays when other objects are removed."""
    names = {}
    for group in ("house", "obstacles"):
        seen = []
        for i, item in enumerate(getattr(project, group)):
            names[f"{group}[{i}]"] = group, item.name, seen.count(item.name)
            seen.append(item.name)
    return names


def _touching(project: Project, part: RoofPart) -> np.ndarray:
    """Return the corners of all house parts that hang together with this one."""
    outlines = [shapely.Polygon(base_of(p)) for p in project.house]
    together, waiting = [], [project.house.index(part)]
    while waiting:
        i = waiting.pop()
        together.append(i)
        waiting += [j for j, other in enumerate(outlines) if j not in (*together, *waiting)
                    and outlines[i].distance(other) < TOUCH_M]
    return np.concatenate([base_of(project.house[i]) for i in together])


def _on_house(project: Project, obstacle: Obstacle) -> bool:
    """Return whether an object stands on the house, such as a chimney."""
    if _part_under(project, obstacle) is not None:
        return True
    if obstacle.z_m <= 0:
        return False
    # A roof that was only chosen from the pictures has no house part, only panels.
    from .scene import house_mesh  # it needs a drawable roof

    middle = shapely.Point(base_of(obstacle).mean(axis=0))
    roofs = [house_mesh(project, s) for s in drawable_surfaces(project).values()]
    return any(shapely.convex_hull(shapely.multipoints(roof.vertices[:, :2])).distance(middle)
               < BESIDE_M for roof in roofs if roof is not None)


def _part_under(project: Project, obstacle: Obstacle) -> RoofPart | None:
    """Return the first house part that the middle of an object lies on."""
    middle = shapely.Point(base_of(obstacle).mean(axis=0))
    return next((p for p in project.house if shapely.Polygon(base_of(p)).contains(middle)), None)
