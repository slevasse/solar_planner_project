"""The 3D view of the site, drawn with Plotly."""

import datetime as dt
from dataclasses import replace

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from .elevation import Elevation, Ground
from .house import drawable_parts, drawable_surfaces, part_mesh, with_house
from .project import Project, Tree, monthly_transparency
from .scene import (
    Mesh, footed, ground_mesh, house_mesh, joined, landscape_mesh, obstacle_mesh, panel_cells,
    shadow, split, sun_path, sun_position)
from .shading import behind_terrain, free_standing_rows
from .words import month_names, text

# Without the second one, Plotly shows a button that uploads the drawing to its own cloud (QU-7).
CONFIG = {"displaylogo": False, "showSendToCloud": False}
STEP_MS = 100               # playback time per step
LOWEST_SHADOW_DEG = 3       # below this, shadows are too long to draw
GROUND = np.array([226, 232, 214])
SHADE = np.array([120, 128, 118])
LIT = np.array([46, 110, 190])
DARK = np.array([18, 26, 46])
MANY = 30                   # objects. More are drawn as a few traces, or the view gets slow
HOME_M = 40                 # around the house. The view starts here on a large site
LANDSCAPE_M = 5000
LAND = [[0, "#c9dcb8"], [0.35, "#9dbb86"], [0.7, "#b8a483"], [1, "#efece6"]]


def scene_figure(project: Project, day: dt.date, minutes: int = 15,
                 language: str = "en", ground: Ground = Ground()) -> go.Figure:
    """Return the scene for one day, with a time slider and playback."""
    project = with_house(project)
    sun = sun_path(project.location, day, minutes)
    scene = _Scene(project, project.surfaces, project.house, sun, day.month, language, ground)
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


def preview_figure(project: Project, moment: pd.Timestamp, language: str = "en",
                   ground: Ground = Ground()) -> go.Figure:
    """Return the scene at one moment, also while the project is unfinished (UX-9).

    What cannot be drawn yet is left out. The camera stays where the user turned it.
    """
    sun = sun_position(project.location, moment)
    scene = _Scene(project, tuple(drawable_surfaces(project).values()),
                   tuple(drawable_parts(project).values()), sun, moment.month, language,
                   ground)
    figure = go.Figure(scene.fixed + (scene.moving(0) if sun.elevation.iloc[0] > 0
                                      else scene.dark()))
    figure.update_layout(uirevision="site", margin={"l": 0, "r": 0, "t": 0, "b": 0},
                         **scene.layout())
    return figure


def landscape_figure(project: Project, near: Elevation, day: dt.date,
                     language: str = "en") -> go.Figure:
    """Return the land for 5 km around in true proportions, with the path of the sun above it."""
    land, reach = landscape_mesh(near, LANDSCAPE_M), LANDSCAPE_M
    x, y, z = land.vertices.T.astype("float32")
    i, j, k = land.triangles.T
    sun = sun_path(project.location, day, 15)
    turn, height = np.radians(sun.azimuth), np.radians(sun.elevation)
    figure = go.Figure([
        go.Mesh3d(x=x, y=y, z=z, i=i, j=j, k=k, intensity=z, name=text("ground", language),
                  colorscale=LAND, showscale=False, hoverinfo="name",
                  lighting={"ambient": 0.55, "diffuse": 0.9, "specular": 0.02},
                  lightposition={"x": -1e5, "y": 1e5, "z": 1e5}),
        go.Scatter3d(x=[0, 0], y=[0, 0], z=[0, 0.12 * reach], name=text("house", language),
                     mode="lines+text", text=["", text("house", language)],
                     textfont={"size": 16}, line={"width": 6, "color": "#b03030"},
                     hoverinfo="name"),
        go.Scatter3d(x=reach * np.sin(turn) * np.cos(height),
                     y=reach * np.cos(turn) * np.cos(height), z=reach * np.sin(height),
                     name=text("sun", language), mode="lines+markers",
                     marker={"size": [6 if t.minute == 0 else 0 for t in sun.index],
                             "color": "#f5b301"},
                     line={"width": 4, "color": "#f5b301"},
                     customdata=[f"{t:%H:%M}" for t in sun.index],
                     hovertemplate="%{customdata}<extra></extra>"),
        _north(np.zeros(2), reach, Ground(), text("north", language), float(z.max()))])
    axis, low = {"visible": False}, float(z.min())
    high = max(float(z.max()), reach * float(np.sin(height).max()) if len(sun) else 0.0, 1.0)
    figure.update_layout(showlegend=False, uirevision="land",
                         margin={"l": 0, "r": 0, "t": 0, "b": 0}, scene={
        "xaxis": axis | {"range": [-reach, reach]}, "yaxis": axis | {"range": [-reach, reach]},
        "zaxis": axis | {"range": [low, 1.02 * high]}, "aspectmode": "manual",
        "aspectratio": {"x": 1.6, "y": 1.6, "z": 0.8 * (1.02 * high - low) / reach},
        "camera": {"eye": {"x": 0.7, "y": -1.7, "z": 1.0},
                   "center": {"x": 0, "y": 0, "z": -0.2}}})
    return figure


class _Scene:
    """What is drawn: fixed holds what never changes, and moving() what follows the sun."""

    def __init__(self, project, surfaces, house, sun, month, language, ground):
        project = replace(project, surfaces=surfaces, house=house)
        self.surfaces, self.sun, self.language, self.ground = surfaces, sun, language, ground
        plain = [obstacle_mesh(o) for o in project.obstacles]
        meshes = [footed(m, ground) for m in plain]
        clear = [monthly_transparency(o)[month - 1] for o in project.obstacles]
        self.cells = [panel_cells(project, s, sun) for s in surfaces]
        self.panels = [_cell_mesh(c.corners) for c in self.cells]
        houses = [m and footed(m, ground) for m in (house_mesh(project, s) for s in surfaces)]
        plain_parts = [part_mesh(part) for part in house]
        parts = [footed(m, ground) for m in plain_parts]

        everything = np.concatenate([np.zeros((1, 3)) if not (meshes or self.panels or parts)
                                     else np.empty((0, 3)), *(m.vertices for m in [
                                         *meshes, *self.panels, *parts, *filter(None, houses)])])
        self.centre = (everything.min(axis=0) + everything.max(axis=0))[:2] / 2
        self.reach = max(15.0, 1.3 * np.abs(everything[:, :2] - self.centre).max())
        own = [*self.panels, *parts]
        self.home = np.concatenate([m.vertices for m in own]).mean(axis=0) if own else np.r_[
            self.centre, 0]
        self.near = max(HOME_M, max((1.3 * np.abs(m.vertices[:, :2] - self.home[:2]).max()
                                     for m in own), default=0))

        self.hidden = behind_terrain(project, sun)
        self.fixed = [_north(self.centre, self.reach, ground, text("north", language))]
        looks = [("#5d8a4a" if isinstance(o, Tree) else "#b9a48c", max(0.1, 1 - c))
                 for o, c in zip(project.obstacles, clear)]
        names = [o.name for o in project.obstacles]
        if len(meshes) <= MANY:
            self.fixed += [_draw(m, name, colour, opacity=opacity)
                           for m, name, (colour, opacity) in zip(meshes, names, looks)]
        else:
            for look in dict.fromkeys(looks):
                same = [i for i, other in enumerate(looks) if other == look]
                self.fixed.append(_merged([meshes[i] for i in same], [names[i] for i in same],
                                          *look))
        self.fixed += [_draw(m, text("house", language), "#d9cbb8") for m in houses if m]
        self.fixed += [_draw(m, part.name, "#d9cbb8") for m, part in zip(parts, house)]
        if project.horizon_deg is not None:
            self.fixed.append(_terrain(project.horizon_deg, self.centre, self.reach,
                                       text("terrain", language)))

        # The drawn walls may reach deeper than the calculation counts, so they throw no shadow.
        self.casts = [(m, c) for m, c in zip(plain, clear) if c < 1]
        self.casts += [(m, 0.0) for m in plain_parts]
        # Only what the calculation counts: a roof that is not drawn as a house part gives no
        # shade there. Plotly cuts long shadows off at the edge of the view.
        rows = list(free_standing_rows(project))
        self.casts += [(_cell_mesh(np.array(rows)), 0.0)] if rows else []
        self.casts = [(joined([m for m, c in self.casts if c == share]), share)
                      for share in dict.fromkeys(c for _, c in self.casts)]
        if ground.heights is not None:
            self.casts = [(split(m), share) for m, share in self.casts]

    def moving(self, i, complete=True):
        """Return what changes with time. Playback steps leave out what stays the same."""
        azimuth, elevation = self.sun.azimuth.iloc[i], self.sun.elevation.iloc[i]
        centre, reach, language = self.centre, self.reach, self.language
        traces = [_sun(azimuth, elevation, centre, reach, text("sun", language))]
        for k, (mesh, share) in enumerate(self.casts):
            # Later shadows lie slightly higher, so that they do not flicker.
            lift = 0.02 + 0.002 * k
            points = shadow(mesh, azimuth, max(elevation, LOWEST_SHADOW_DEG), self.ground, lift)
            if self.hidden[i]:  # everything is in shade, so nothing throws a shadow of its own
                points = np.repeat(points[:1], len(points), axis=0)
            colour = _rgb(GROUND * share + SHADE * (1 - share))
            if complete:
                traces.append(_draw(Mesh(points, mesh.triangles), text("shadow", language),
                                    colour, flat=True))
            else:
                x, y, z = points.T.astype("float32")
                traces.append(go.Mesh3d(x=x, y=y, z=None if self.ground.flat else z))
        land = SHADE if self.hidden[i] else GROUND
        traces.append(_ground(centre, reach, self.ground, text("ground", language), land)
                      if complete else go.Mesh3d(color=_rgb(land)))
        for cell, mesh, surface in zip(self.cells, self.panels, self.surfaces):
            lit = cell.lit[:, i, None]
            colours = np.repeat([_rgb(c) for c in DARK + (LIT - DARK) * lit], 2)
            traces.append(_draw(mesh, surface.name, None, flat=True, facecolor=colours)
                          if complete else go.Mesh3d(facecolor=colours))
        return traces

    def dark(self):
        """Return the ground and the panels while the sun is down."""
        land = _ground(self.centre, self.reach, self.ground, text("ground", self.language), GROUND)
        return [land] + [_draw(m, s.name, _rgb(DARK), flat=True)
                for m, s in zip(self.panels, self.surfaces)]

    def layout(self) -> dict:
        axis, (x, y), reach = {"visible": False}, self.centre, self.reach
        heights = ground_mesh(self.ground, self.centre, reach).vertices[:, 2]
        low, high = min(0, heights.min()), max(reach, heights.max())
        return {"showlegend": False, "scene": {
            "xaxis": axis | {"range": [x - reach, x + reach]},
            "yaxis": axis | {"range": [y - reach, y + reach]},
            "zaxis": axis | {"range": [low, high]}, "aspectmode": "manual",
            "aspectratio": {"x": 1.6, "y": 1.6, "z": 0.8 * (high - low) / reach},
            "camera": self.camera(low, high)}}

    def camera(self, low: float, high: float) -> dict:
        """Look at the whole site if it is small, and otherwise at the house from nearby."""
        eye, middle = np.array([0.8, -1.9, 1.0]), np.array([0, 0, -0.25])
        if self.reach > 1.5 * self.near:
            # The unit of the camera is the scene, which is 1.6 wide.
            at = np.r_[self.home[:2] - self.centre, self.home[2] - (low + high) / 2] * 0.8 / self.reach
            share = self.near / self.reach
            eye, middle = at + share * (eye - middle), at
        return {"eye": dict(zip("xyz", map(float, eye))), "center": dict(zip("xyz", map(float, middle)))}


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
    light |= {"facenormalsepsilon": 0, "vertexnormalsepsilon": 0}  # or thin triangles are left out
    return go.Mesh3d(x=x, y=y, z=z, i=i, j=j, k=k, name=name, color=colour, opacity=opacity,
                     flatshading=True, lighting=light, hoverinfo="name", **more)


def _merged(meshes: list[Mesh], names: list[str], colour, opacity: float) -> go.Mesh3d:
    """Draw many objects as one, with the name of each where the user points."""
    trace = _draw(joined(meshes), names[0], colour, opacity)
    trace.text = [name for m, name in zip(meshes, names) for _ in m.vertices]
    trace.hoverinfo = "text"
    return trace


def _cell_mesh(corners: np.ndarray) -> Mesh:
    first = 4 * np.arange(len(corners))[:, None]
    triangles = np.stack([first + [0, 1, 2], first + [0, 2, 3]], axis=1).reshape(-1, 3)
    return Mesh(corners.reshape(-1, 3), triangles)


def _ground(centre, reach, ground, name, colour):
    trace = _draw(ground_mesh(ground, centre, reach), name, _rgb(colour), flat=True)
    if ground.heights is not None:  # the light shows hills and hollows
        trace.lighting.update(ambient=0.75, diffuse=0.4)
        trace.flatshading = False
    return trace


def _north(centre, reach, ground, name, lift=0.1):
    x, y = centre + [0.85 * reach, 0.6 * reach]
    end = y + 0.3 * reach
    return go.Scatter3d(x=[x, x], y=[y, end], z=[ground.at(x, y) + lift, ground.at(x, end) + lift],
                        name=name,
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
