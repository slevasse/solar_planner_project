"""The 3D view of the site, drawn with Plotly."""

import datetime as dt
from dataclasses import replace

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from .house import drawable_parts, drawable_surfaces, part_mesh, with_house
from .layout import panel_corners
from .project import Project, Tree, monthly_transparency
from .scene import Mesh, house_mesh, obstacle_mesh, panel_cells, shadow, sun_path, sun_position
from .words import month_names, text

STEP_MS = 100               # playback time per step
LOWEST_SHADOW_DEG = 3       # below this, shadows are too long to draw
GROUND = np.array([226, 232, 214])
SHADE = np.array([120, 128, 118])
LIT = np.array([46, 110, 190])
DARK = np.array([18, 26, 46])


def scene_figure(project: Project, day: dt.date, minutes: int = 15,
                 language: str = "en") -> go.Figure:
    """Return the scene for one day, with a time slider and playback."""
    project = with_house(project)
    sun = sun_path(project.location, day, minutes)
    scene = _Scene(project, project.surfaces, project.house, sun, day.month, language)
    start = int(np.argmax(sun.elevation)) if len(sun) else None
    now = scene.moving(start) if len(sun) else scene.dark()
    figure = go.Figure(scene.fixed + now)
    numbers = list(range(len(scene.fixed), len(scene.fixed) + len(now)))
    labels = [f"{t:%H:%M}" for t in sun.index]
    figure.frames = [go.Frame(data=scene.moving(i, complete=False), traces=numbers, name=label)
                     for i, label in enumerate(labels)]
    _add_controls(figure, labels, start, language)
    title = f"{project.name}, {day.day} {month_names(language)[day.month - 1]} {day.year}"
    figure.update_layout(title=title, margin={"l": 10, "r": 10, "t": 50, "b": 90},
                         **scene.layout())
    return figure


def preview_figure(project: Project, moment: pd.Timestamp, language: str = "en") -> go.Figure:
    """Return the scene at one moment, also while the project is unfinished (UX-9).

    What cannot be drawn yet is left out. The camera stays where the user turned it.
    """
    sun = sun_position(project.location, moment)
    scene = _Scene(project, tuple(drawable_surfaces(project).values()),
                   tuple(drawable_parts(project).values()), sun, moment.month, language)
    figure = go.Figure(scene.fixed + (scene.moving(0) if sun.elevation.iloc[0] > 0
                                      else scene.dark()))
    figure.update_layout(uirevision="site", margin={"l": 0, "r": 0, "t": 0, "b": 0},
                         **scene.layout())
    return figure


class _Scene:
    """What is drawn: fixed holds what never changes, and moving() what follows the sun."""

    def __init__(self, project, surfaces, house, sun, month, language):
        project = replace(project, surfaces=surfaces, house=house)
        self.surfaces, self.sun, self.language = surfaces, sun, language
        meshes = [obstacle_mesh(o) for o in project.obstacles]
        clear = [monthly_transparency(o)[month - 1] for o in project.obstacles]
        self.cells = [panel_cells(project, s, sun) for s in surfaces]
        self.panels = [_cell_mesh(c.corners) for c in self.cells]
        houses = [house_mesh(project, s) for s in surfaces]
        parts = [part_mesh(part) for part in house]

        everything = np.concatenate([np.zeros((1, 3)) if not (meshes or self.panels or parts)
                                     else np.empty((0, 3)), *(m.vertices for m in [
                                         *meshes, *self.panels, *parts, *filter(None, houses)])])
        self.centre = (everything.min(axis=0) + everything.max(axis=0))[:2] / 2
        self.reach = max(15.0, 1.3 * np.abs(everything[:, :2] - self.centre).max())

        self.fixed = [_ground(self.centre, self.reach, text("ground", language)),
                      _north(self.centre, self.reach, text("north", language))]
        self.fixed += [_draw(m, o.name, "#5d8a4a" if isinstance(o, Tree) else "#b9a48c",
                             opacity=max(0.1, 1 - c))
                       for m, o, c in zip(meshes, project.obstacles, clear)]
        self.fixed += [_draw(m, text("house", language), "#d9cbb8") for m in houses if m]
        self.fixed += [_draw(m, part.name, "#d9cbb8") for m, part in zip(parts, house)]
        if project.horizon_deg is not None:
            self.fixed.append(_terrain(project.horizon_deg, self.centre, self.reach,
                                       text("terrain", language)))

        self.casts = [(m, c) for m, c in zip(meshes, clear) if c < 1]
        self.casts += [(house or _cell_mesh(panel_corners(project, s)), 0.0)
                       for s, house in zip(surfaces, houses) if s.part is None]
        self.casts += [(m, 0.0) for m in parts]

    def moving(self, i, complete=True):
        """Return what changes with time. Playback steps leave out what stays the same."""
        azimuth, elevation = self.sun.azimuth.iloc[i], self.sun.elevation.iloc[i]
        centre, reach, language = self.centre, self.reach, self.language
        traces = [_sun(azimuth, elevation, centre, reach, text("sun", language))]
        for k, (mesh, share) in enumerate(self.casts):
            # Later shadows lie slightly higher, so that they do not flicker.
            points = shadow(mesh, azimuth, max(elevation, LOWEST_SHADOW_DEG), 0.02 + 0.002 * k)
            points[:, :2] = np.clip(points[:, :2], centre - reach, centre + reach)
            colour = _rgb(GROUND * share + SHADE * (1 - share))
            if complete:
                traces.append(_draw(Mesh(points, mesh.triangles), text("shadow", language),
                                    colour, flat=True))
            else:
                x, y, _ = points.T.astype("float32")
                traces.append(go.Mesh3d(x=x, y=y))
        for cell, mesh, surface in zip(self.cells, self.panels, self.surfaces):
            lit = cell.lit[:, i, None]
            colours = np.repeat([_rgb(c) for c in DARK + (LIT - DARK) * lit], 2)
            traces.append(_draw(mesh, surface.name, None, flat=True, facecolor=colours)
                          if complete else go.Mesh3d(facecolor=colours))
        return traces

    def dark(self):
        """Return the panels while the sun is down."""
        return [_draw(m, s.name, _rgb(DARK), flat=True)
                for m, s in zip(self.panels, self.surfaces)]

    def layout(self) -> dict:
        axis, (x, y), reach = {"visible": False}, self.centre, self.reach
        return {"showlegend": False, "scene": {
            "xaxis": axis | {"range": [x - reach, x + reach]},
            "yaxis": axis | {"range": [y - reach, y + reach]},
            "zaxis": axis | {"range": [0, reach]},
            "aspectmode": "manual", "aspectratio": {"x": 1.6, "y": 1.6, "z": 0.8},
            "camera": {"eye": {"x": 0.8, "y": -1.9, "z": 1.0},
                       "center": {"x": 0, "y": 0, "z": -0.25}}}}


def _add_controls(figure: go.Figure, labels: list[str], start: int | None,
                  language: str) -> None:
    if not labels:
        figure.add_annotation(text=text("scene_none", language), showarrow=False)
        return
    jump = {"mode": "immediate", "frame": {"duration": 0, "redraw": True},
            "transition": {"duration": 0}}
    play = jump | {"frame": {"duration": STEP_MS, "redraw": True}, "fromcurrent": True}
    slider = {
        "active": start, "currentvalue": {"prefix": f"{text('time', language)}: "}, "x": 0.22,
        "len": 0.78, "ticklen": 0, "minorticklen": 0, "font": {"size": 14},
        "steps": [{"label": label, "method": "animate", "args": [[label], jump]}
                  for label in labels]}
    buttons = [{"label": text("play", language), "method": "animate", "args": [None, play]},
               {"label": text("pause", language), "method": "animate", "args": [[None], jump]}]
    figure.update_layout(sliders=[slider], updatemenus=[{
        "type": "buttons", "direction": "left", "x": 0, "y": 0, "xanchor": "left",
        "yanchor": "top", "pad": {"t": 20}, "buttons": buttons}])


def _draw(mesh: Mesh, name: str, colour, opacity: float = 1.0, flat: bool = False, **more):
    x, y, z = mesh.vertices.T
    i, j, k = mesh.triangles.T
    light = {"ambient": 1, "diffuse": 0, "specular": 0} if flat else {"ambient": 0.6}
    return go.Mesh3d(x=x, y=y, z=z, i=i, j=j, k=k, name=name, color=colour, opacity=opacity,
                     flatshading=True, lighting=light, hoverinfo="name", **more)


def _cell_mesh(corners: np.ndarray) -> Mesh:
    first = 4 * np.arange(len(corners))[:, None]
    triangles = np.stack([first + [0, 1, 2], first + [0, 2, 3]], axis=1).reshape(-1, 3)
    return Mesh(corners.reshape(-1, 3), triangles)


def _ground(centre, reach, name):
    square = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)]) * reach + centre
    return _draw(Mesh(np.c_[square, np.zeros(4)], np.array([(0, 1, 2), (0, 2, 3)])),
                 name, _rgb(GROUND), flat=True)


def _north(centre, reach, name):
    x, y = centre + [0.85 * reach, 0.6 * reach]
    return go.Scatter3d(x=[x, x], y=[y, y + 0.3 * reach], z=[0.1, 0.1], name=name,
                        mode="lines+text", text=["", "N"], textfont={"size": 20},
                        line={"width": 8, "color": "#b03030"}, hoverinfo="name")


def _terrain(heights, centre, reach, name):
    """Draw the terrain as a line around the scene, at its true angle from the centre."""
    count = 72
    azimuth = np.arange(count + 1) * 360 / count
    angle = np.interp(azimuth, np.arange(len(heights)) * 360 / len(heights), heights, period=360)
    turn = np.radians(azimuth)
    return go.Scatter3d(x=centre[0] + reach * np.sin(turn), y=centre[1] + reach * np.cos(turn),
                        z=reach * np.tan(np.radians(angle)), name=name, mode="lines",
                        line={"width": 5, "color": "#7a6a58"}, hoverinfo="name")


def _sun(azimuth, elevation, centre, reach, name):
    turn, height = np.radians(azimuth), np.radians(elevation)
    return go.Scatter3d(x=[centre[0] + 0.95 * reach * np.sin(turn) * np.cos(height)],
                        y=[centre[1] + 0.95 * reach * np.cos(turn) * np.cos(height)],
                        z=[0.95 * reach * np.sin(height)], name=name, mode="markers",
                        marker={"size": 14, "color": "#f5b301"}, hoverinfo="name")


def _rgb(colour) -> str:
    return "rgb({},{},{})".format(*(int(round(float(c))) for c in colour))
