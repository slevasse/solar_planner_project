"""The 3D view of the site, drawn with Plotly."""

import datetime as dt

import numpy as np
import plotly.graph_objects as go

from .layout import panel_corners
from .project import Project, Tree, monthly_transparency
from .scene import Mesh, obstacle_mesh, panel_cells, shadow, sun_path

STEP_MS = 100               # playback time per step
LOWEST_SHADOW_DEG = 3       # below this, shadows are too long to draw
GROUND = np.array([226, 232, 214])
SHADE = np.array([120, 128, 118])
LIT = np.array([46, 110, 190])
DARK = np.array([18, 26, 46])


def scene_figure(project: Project, day: dt.date, minutes: int = 15) -> go.Figure:
    """Return the scene for one day, with a time slider and playback."""
    sun = sun_path(project.location, day, minutes)
    meshes = [obstacle_mesh(o) for o in project.obstacles]
    clear = [monthly_transparency(o)[day.month - 1] for o in project.obstacles]
    cells = [panel_cells(project, s, sun) for s in project.surfaces]
    panels = [_cell_mesh(c.corners) for c in cells]

    everything = np.concatenate([m.vertices for m in meshes + panels])
    centre = (everything.min(axis=0) + everything.max(axis=0))[:2] / 2
    reach = max(15.0, 1.3 * np.abs(everything[:, :2] - centre).max())

    fixed = [_ground(centre, reach), _north(centre, reach)]
    fixed += [_draw(m, o.name, "#5d8a4a" if isinstance(o, Tree) else "#b9a48c",
                    opacity=max(0.1, 1 - c))
              for m, o, c in zip(meshes, project.obstacles, clear)]
    if project.horizon_deg is not None:
        fixed.append(_terrain(project.horizon_deg, centre, reach))

    casts = [(m, c) for m, c in zip(meshes, clear) if c < 1]
    casts += [(_cell_mesh(panel_corners(project, s)), 0.0) for s in project.surfaces]

    def moving(i, complete=True):
        """Return what changes with time. Playback steps leave out what stays the same."""
        azimuth, elevation = sun.azimuth.iloc[i], sun.elevation.iloc[i]
        traces = [_sun(azimuth, elevation, centre, reach)]
        for k, (mesh, share) in enumerate(casts):
            # Later shadows lie slightly higher, so that they do not flicker.
            points = shadow(mesh, azimuth, max(elevation, LOWEST_SHADOW_DEG), 0.02 + 0.002 * k)
            points[:, :2] = np.clip(points[:, :2], centre - reach, centre + reach)
            colour = _rgb(GROUND * share + SHADE * (1 - share))
            if complete:
                traces.append(_draw(Mesh(points, mesh.triangles), "Shadow", colour, flat=True))
            else:
                x, y, _ = points.T.astype("float32")
                traces.append(go.Mesh3d(x=x, y=y))
        for cell, mesh, surface in zip(cells, panels, project.surfaces):
            lit = cell.lit[:, i, None]
            colours = np.repeat([_rgb(c) for c in DARK + (LIT - DARK) * lit], 2)
            traces.append(_draw(mesh, surface.name, None, flat=True, facecolor=colours)
                          if complete else go.Mesh3d(facecolor=colours))
        return traces

    start = int(np.argmax(sun.elevation)) if len(sun) else None
    now = moving(start) if len(sun) else [
        _draw(m, s.name, _rgb(DARK), flat=True) for m, s in zip(panels, project.surfaces)]
    figure = go.Figure(fixed + now)
    numbers = list(range(len(fixed), len(fixed) + len(now)))
    labels = [f"{t:%H:%M}" for t in sun.index]
    figure.frames = [go.Frame(data=moving(i, complete=False), traces=numbers, name=label)
                     for i, label in enumerate(labels)]
    _add_controls(figure, labels, start)
    axis = {"visible": False}
    figure.update_layout(
        title=f"{project.name}, {day:%d %B %Y}, local time", showlegend=False,
        margin={"l": 10, "r": 10, "t": 50, "b": 90},
        scene={"xaxis": axis | {"range": [centre[0] - reach, centre[0] + reach]},
               "yaxis": axis | {"range": [centre[1] - reach, centre[1] + reach]},
               "zaxis": axis | {"range": [0, reach]},
               "aspectmode": "manual", "aspectratio": {"x": 1.6, "y": 1.6, "z": 0.8},
               "camera": {"eye": {"x": 0.8, "y": -1.9, "z": 1.0},
                          "center": {"x": 0, "y": 0, "z": -0.25}}})
    return figure


def _add_controls(figure: go.Figure, labels: list[str], start: int | None) -> None:
    if not labels:
        figure.add_annotation(text="The sun does not rise on this day", showarrow=False)
        return
    jump = {"mode": "immediate", "frame": {"duration": 0, "redraw": True},
            "transition": {"duration": 0}}
    play = jump | {"frame": {"duration": STEP_MS, "redraw": True}, "fromcurrent": True}
    figure.update_layout(
        sliders=[{"active": start, "currentvalue": {"prefix": "Time: "}, "x": 0.16, "len": 0.84,
                  "ticklen": 0, "minorticklen": 0, "font": {"size": 14}, "steps": [
            {"label": label, "method": "animate", "args": [[label], jump]} for label in labels]}],
        updatemenus=[{"type": "buttons", "direction": "left", "x": 0, "y": 0,
                      "xanchor": "left", "yanchor": "top", "pad": {"t": 20}, "buttons": [
                          {"label": "Play", "method": "animate", "args": [None, play]},
                          {"label": "Pause", "method": "animate", "args": [[None], jump]}]}])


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


def _ground(centre, reach):
    square = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)]) * reach + centre
    return _draw(Mesh(np.c_[square, np.zeros(4)], np.array([(0, 1, 2), (0, 2, 3)])),
                 "Ground", _rgb(GROUND), flat=True)


def _north(centre, reach):
    x, y = centre + [0.85 * reach, 0.6 * reach]
    return go.Scatter3d(x=[x, x], y=[y, y + 0.3 * reach], z=[0.1, 0.1], name="North",
                        mode="lines+text", text=["", "N"], textfont={"size": 20},
                        line={"width": 8, "color": "#b03030"}, hoverinfo="name")


def _terrain(heights, centre, reach):
    """Draw the terrain as a line around the scene, at its true angle from the centre."""
    count = 72
    azimuth = np.arange(count + 1) * 360 / count
    angle = np.interp(azimuth, np.arange(len(heights)) * 360 / len(heights), heights, period=360)
    turn = np.radians(azimuth)
    return go.Scatter3d(x=centre[0] + reach * np.sin(turn), y=centre[1] + reach * np.cos(turn),
                        z=reach * np.tan(np.radians(angle)), name="Terrain", mode="lines",
                        line={"width": 5, "color": "#7a6a58"}, hoverinfo="name")


def _sun(azimuth, elevation, centre, reach):
    turn, height = np.radians(azimuth), np.radians(elevation)
    return go.Scatter3d(x=[centre[0] + 0.95 * reach * np.sin(turn) * np.cos(height)],
                        y=[centre[1] + 0.95 * reach * np.cos(turn) * np.cos(height)],
                        z=[0.95 * reach * np.sin(height)], name="Sun", mode="markers",
                        marker={"size": 14, "color": "#f5b301"}, hoverinfo="name")


def _rgb(colour) -> str:
    return "rgb({},{},{})".format(*(int(round(float(c))) for c in colour))
