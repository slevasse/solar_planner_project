"""The site in 3D, and the buildings, trees and hills that give shade."""

import datetime as dt
import math
from dataclasses import MISSING, fields, replace

import pandas as pd
import streamlit as st

from .. import charts
from ..project import Building, Forest, ProjectError, Shape, Tree, check_project
from ..scene import hours_of_sun, landscape, sun_path
from ..scene_figure import landscape_figure, scene_figure
from ..words import Message, month_names, number
from .result import plot
from .site_map.live import live_scene
from .state import (
    bound, edit, explain, ground, label_of, land, missing, project_input, read_numbers, surfaces,
    t, with_horizon)

LIGHT = ("transparency_pct", "light_after_10m_pct")
KINDS = {"buildings": Building, "trees": Tree, "forests": Forest, "shapes": Shape}
DEFAULTS = {"trunk_height_m": 2.0, "crown_diameter_m": 5.0}  # when left empty


def show() -> None:
    s = st.session_state
    st.header(t("page_site"))
    project = s.project
    place = project.location
    ready = None not in (place.latitude, place.longitude) and all(
        x.azimuth_deg is not None and x.tilt_deg is not None
        and (x.panel_count or x.kwp) for x in surfaces())
    if not ready:
        first = [m for m in missing() if m in {
            t("missing_place"), t("missing_azimuth"), t("missing_tilt"), t("missing_size")}]
        st.info(t("missing", names=", ".join(first)))
    else:
        _scene()
    st.button(t("change_on_map"), icon=":material/edit_location:", on_click=_to_map)
    with st.expander(t("obstacles_table")):
        _obstacles()
    if None not in (place.latitude, place.longitude):
        with st.expander(t("shadow_title")):
            shadow_ruler()
    _horizon()
    if ready:
        month = st.selectbox(t("month"), range(1, 13), index=5,
                             format_func=dict(enumerate(month_names(s.language), 1)).get)
        plot(t("chart_sun"), charts.sun_chart(
            with_horizon(s.project), month, s.language, ground()))


def _to_map() -> None:
    st.session_state.page, st.session_state.step = "setup", 1


def _scene() -> None:
    s = st.session_state
    st.subheader(t("scene_title"))
    day = st.date_input(t("scene_day"), dt.date(dt.date.today().year, 6, 21))
    try:
        # The picture does not depend on electricity use and cost, which may still be missing.
        check_project(replace(s.project, goal="energy", household=None, finance=None))
    except ProjectError as e:
        st.error(explain(e))
        return
    found = land()
    used = found and found.terrain
    project = with_horizon(s.project)
    ready = used is not None
    view = st.segmented_control(t("scene_view"), ("near", "landscape"), default="near",
                                format_func=label_of("view_{}".format), required=True,
                                disabled=not ready, key="scene_view")
    if view == "landscape" and ready:
        reach = st.segmented_control(t("landscape_km"), (5, 10, 20), default=5, required=True,
                                     format_func="{} km".format, key="landscape_km")
        shown = landscape(found.terrain.near, found.terrain.far, 1000 * reach,
                          1000 * s.project.horizon_km)
        figure = landscape_figure(project, shown, day, s.language)
    else:
        view = "near"
        figure = scene_figure(project, day, language=s.language, ground=ground())
    # Streamlit's own chart turns back to the first view when the time or the day changes.
    live_scene(figure, f"scene {s.opened} {view}", t(f"scene_alt_{view}"), 640)
    st.caption(t("scene_note" if view == "near" else "landscape_note"))
    if project.horizon_deg is not None:
        st.caption(sunlight(project, day))
    terrain_note(used)


def sunlight(project, day: dt.date) -> str:
    """Say when the sun reaches the house on this day, over the mountains."""
    spans = hours_of_sun(project, day)
    if not spans:
        return t("sun_never")
    return t("sun_hours", hours=f" {t('and')} ".join(
        t("from_to", first=f"{a:%H:%M}", last=f"{b:%H:%M}") for a, b in spans))


def terrain_note(used) -> None:
    """Say how the ground slopes, or why it is drawn flat. used: the terrain in the picture."""
    s = st.session_state
    found = land()
    if found is None:
        if None not in (s.project.location.latitude, s.project.location.longitude):
            st.caption(t("terrain_left_out" if s.project.horizon_deg is None else "ground_left_out"))
        return
    if found.terrain is not used:  # it arrived while the picture was drawn
        st.rerun()
    if found.job.running:
        _wait_for_land()
        return
    if found.job.error is not None:
        st.caption(f"{t('terrain_not_loaded')} {explain(found.job.error)}")
        st.button(t("try_again"), on_click=lambda: s.update(land=None), type="tertiary")
        return
    if with_horizon(s.project).horizon_deg is None:
        st.caption(t("horizon_missing"))
    slope = ground()
    fall = 100 * math.hypot(slope.east, slope.north)
    way = math.degrees(math.atan2(-slope.east, -slope.north)) % 360
    st.caption(t("ground_flat") if fall < 1 else t(
        "ground_slope", fall=number(fall, s.language), direction=direction(way).lower()))


@st.fragment(run_every=1)
def _wait_for_land() -> None:
    found = st.session_state.land
    if found is None or not found.job.running:
        st.rerun()
    st.caption(t("terrain_loading"))


def direction(azimuth_deg: float) -> str:
    names = ("north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest")
    return t(names[round(azimuth_deg / 45) % 8])


def _obstacles() -> None:
    s = st.session_state
    st.caption(t("obstacles_note"))
    with st.form("obstacles"):
        tables = {}
        for kind, cls in KINDS.items():
            st.write(f"**{t(kind)}**")
            if kind in ("forests", "shapes"):
                st.caption(t("shapes_note") + (" " + t("holes_note") if kind == "forests" else ""))
            old = [o for o in s.project.obstacles if isinstance(o, cls)]
            tables[kind] = st.data_editor(
                _table(cls, old), num_rows="dynamic", hide_index=True, width="stretch",
                key=f"{s.opened}.{kind}.{hash(tuple(old))}", column_config=_columns(cls))
        st.caption(t("transparency_help"))
        if not st.form_submit_button(t("apply"), type="primary"):
            return
    try:
        obstacles = tuple(o for kind, cls in KINDS.items() for o in _read(cls, tables[kind]))
        changed = replace(s.project, obstacles=obstacles, sources={
            k: v for k, v in s.project.sources.items() if not k.startswith("obstacles")})
        _check_obstacles(changed)
    except ProjectError as e:
        st.error(explain(e))
        return
    s.project = changed
    st.rerun()


def _check_obstacles(project) -> None:
    """Check the obstacles even when the rest of the project is not filled in yet."""
    from ..project import _check_obstacle

    for obstacle in project.obstacles:
        _check_obstacle(obstacle)


def _table(cls, obstacles) -> pd.DataFrame:
    rows = [{f.name: _to_cell(f.name, getattr(o, f.name)) for f in fields(cls)}
            for o in obstacles]
    table = pd.DataFrame(rows, columns=[f.name for f in fields(cls)])
    for f in fields(cls):
        table[f.name] = table[f.name].astype(
            "object" if f.name in ("name", "outline", "holes", *LIGHT)
            else bool if f.name == "evergreen" else float)
    return table


def _to_cell(name: str, value):
    if name == "outline":
        return written_corners(value)
    if name == "holes":
        return written_holes(value)
    if name in LIGHT:
        values = value if isinstance(value, tuple) else () if value is None else (value,)
        return " ".join(f"{v:g}" for v in values)
    return value


def _columns(cls) -> dict:
    # No column is marked as required: Streamlit then drops unfinished rows without a word.
    config = {}
    for f in fields(cls):
        label = t("name") if f.name == "name" else t(f"field.obstacles.{f.name}")
        if f.name in ("name", "outline", "holes"):
            config[f.name] = st.column_config.TextColumn(label)
        elif f.name in LIGHT:
            config[f.name] = st.column_config.TextColumn(f"{label} (%)")
        elif f.name == "evergreen":
            config[f.name] = st.column_config.CheckboxColumn(label, default=False)
        else:
            unit = "°" if f.name.endswith("_deg") else "m"
            default = f.default if f.default is not MISSING else DEFAULTS.get(f.name)
            config[f.name] = st.column_config.NumberColumn(
                f"{label} ({unit})", default=default, format="%g")
    return config


def _read(cls, table: pd.DataFrame) -> list:
    """Make obstacles from the rows. Skip blank rows, and say what an unfinished row lacks."""
    needed = [f.name for f in fields(cls) if f.default is MISSING and f.name not in DEFAULTS]
    found = []
    for at_row, row in enumerate(table.to_dict("records"), 1):
        values = {k: v for k, v in row.items() if not _is_empty(v)}
        lacking = [name for name in needed if name not in values]
        if lacking == needed:
            continue
        if lacking:
            kind = next(k for k, c in KINDS.items() if c is cls)
            raise ProjectError(Message(
                "error_row", row=str(at_row), table=Message(kind), names=tuple(
                    Message("name" if n == "name" else f"field.obstacles.{n}") for n in lacking)))
        for name, read in (("outline", corners_from), ("holes", holes_from), *((n, read_numbers) for n in LIGHT)):
            if name in values:
                values[name] = read(str(values[name]))
        found.append(cls(**{k: v for k, v in DEFAULTS.items() if k in row} | values))
    return found


def _is_empty(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip()) or (
        isinstance(value, float) and math.isnan(value))


def written_corners(outline) -> str:
    """Write corners as "0,0 5,0 5,3", as corners_from() reads them."""
    return " ".join(f"{x:g},{y:g}" for x, y in outline)


def corners_from(written: str):
    """Read "0,0 5,0 5,3" as corners. The checks catch what is wrong."""
    try:
        return tuple(tuple(float(v) for v in pair.split(",")) for pair in written.split())
    except ValueError:
        return written


def written_holes(holes) -> str:
    return "; ".join(map(written_corners, holes))


def holes_from(written: str):
    """Read the corners of several clearings, with a semicolon between them."""
    return tuple(corners_from(part) for part in written.split(";") if part.strip())


def shadow_ruler(use=None) -> None:
    """Height from the length of a shadow (part of SH-12). use(height) takes over the result."""
    s = st.session_state
    st.caption(t("shadow_note"))
    left, middle, right = st.columns(3)
    length = left.number_input(t("shadow_length"), min_value=0.0, value=None, step=0.5,
                               format="%g")
    day = middle.date_input(t("day"), dt.date.today(), key="shadow_day")
    time = right.time_input(t("shadow_time"), dt.time(12), step=300)
    if not length:
        return
    path = sun_path(s.project.location, day, 5)
    at = [e for moment, e in zip(path.index, path.elevation)
          if (moment.hour, moment.minute) == (time.hour, time.minute - time.minute % 5)]
    if not at or at[0] < 5:
        st.warning(t("shadow_low"))
        return
    height = length * math.tan(math.radians(at[0]))
    st.success(t("shadow_height", elevation=number(at[0], s.language),
                 height=number(height, s.language, 1)))
    if use is not None:
        st.button(t("use_height"), on_click=use, args=(round(height, 1),))


def _horizon() -> None:
    s = st.session_state
    with st.expander(t("horizon_title")):
        st.caption(t("horizon_note"))
        own = s.project.horizon_deg if s.project.source_of("horizon_deg") == "user" else None
        bound(st.text_input, "horizon", t("field.horizon_deg"),
              " ".join(f"{h:g}" for h in own or ()), _set_horizon)
        if isinstance(s.get("bad_horizon"), str):
            st.error(s.bad_horizon)
        if own is not None:
            return
        if s.settings.terrain == "copernicus":
            project_input(st.number_input, "horizon_km", t("horizon_km"), decimal=True,
                          min_value=1.0, max_value=100.0, step=5.0, format="%g",
                          help=t("horizon_km_help"))
        else:
            st.caption(t("horizon_km_unused", source=t(f"terrain_{s.settings.terrain}")))
        _about_horizon()


def _about_horizon() -> None:
    """Say how high the mountains stand, and whether a longer distance would matter."""
    s = st.session_state
    found = land()
    if found is None or found.terrain is None:
        return
    if (heights := found.terrain.horizon_deg) is None:
        st.warning(t("horizon_missing"))
        return
    highest = max(heights)
    if highest < 0.5:
        st.write(t("horizon_flat"))
    else:
        way = heights.index(highest) * 360 / len(heights)
        st.write(t("horizon_highest", height=number(highest, s.language),
                   direction=direction(way).lower()))
    half = s.project.horizon_km / 2
    if s.settings.terrain == "copernicus" and not found.job.running:
        st.write(t("horizon_outer", more=number(found.terrain.outer_deg, s.language, 1),
                   half=number(half, s.language, 0 if half == int(half) else 1)))


def _set_horizon(written: str) -> None:
    s = st.session_state
    s.bad_horizon = None
    values = read_numbers(written) if written.strip() else None
    if values is None:
        edit("horizon_deg", None, "default")
        return
    values = values if isinstance(values, tuple) else (values,)
    if any(isinstance(v, str) or not 0 <= v < 90 for v in values):
        s.bad_horizon = t("error_cell", value=written, name=t("field.horizon_deg"))
        return
    edit("horizon_deg", values)
