"""The steps "Roof" and "Size": the map and the live 3D view, with a field for every value.

What can be dragged on the map can also be typed here, so no step needs a mouse (WCAG 2.5.7).
"""

import datetime as dt
import math
from dataclasses import MISSING, fields, replace

import folium
import pandas as pd
import streamlit as st
from folium.plugins import Draw
from streamlit_folium import st_folium

from .. import house
from ..house import with_clearings
from ..standing import follow, restore_heights, set_heights, stand
from ..inputs import unit_of
from ..layout import check_fit, roof_from_corners, suggest_rows
from ..localtime import timezone_of
from ..outlines import (
    Created, Outline, Wood, as_house, as_neighbour, buildings_near, create_buildings,
    create_forests, forests_near, own_building, without_created)
from ..places import PlaceError
from ..project import (
    ROOFS, Building, Forest, ProjectError, RoofPart, Shape, Surface, Tree, _check_obstacle)
from ..scene import sun_position
from ..scene_figure import preview_figure
from ..shading import behind_terrain, panels_in_obstacles
from ..words import number, translate
from . import pictures
from .site import (
    corners_from, direction, holes_from, shadow_ruler, sunlight, terrain_note, written_corners,
    written_holes)
from .site_map import KINDS, answer, outline_shapes, remove, site_map
from .site_map.live import live_scene
from .state import (
    bound, cache_dir, edit, energy_only, explain, ground, harmless, label_of, land, project_input,
    read_numbers, t, with_horizon)

DIRECTIONS = {  # in the places of a compass, with the picture in the middle
    "northwest": 315, "north": 0, "northeast": 45, "west": 270, None: None, "east": 90,
    "southwest": 225, "south": 180, "southeast": 135}
PITCHES = {"flat": 0, "low": 15, "medium": 27, "steep": 38, "very_steep": 50, "wall": 90}
HEIGHT = 520
NARROW = 736                # pixels, for what does not need the full page
LONGEST_WAIT_S = 60         # for the terrain, before new objects are created without it
WHOLE_ENOUGH = 0.9          # share of a rectangle, below which the user is told
RACK_PITCH, RACK_SPACING_M = 15.0, 2.5
MAP_TEXTS = ("tools", "house", "building", "tree", "shape", "forest", "surface", "remove", "hint",
             "hint_add", "hint_shape", "hint_selected", "hint_outline", "outline", "sun", "night",
             "hidden")


def roof() -> None:
    """Show the step Roof: the map, the 3D view and the fields for the house."""
    s = st.session_state
    if _views():
        _selected()
    if s.project.house:
        return
    with st.container(width=NARROW), st.expander(t("roof_quick"), expanded=True):
        _quick()


def size() -> None:
    """Show the step Size: the same views, and the fields for the panels."""
    s = st.session_state
    drawing = _views()
    with st.container(width=NARROW):
        for i, part in house.drawable_parts(s.project).items():
            for face in house.faces(part):
                _face(part, face)
        _landscape()
        loose = [i for i, x in enumerate(s.project.surfaces) if x.part is None]
        if s.project.house:
            # An empty surface only waits for the first panels on the house.
            loose = [i for i in loose if s.project.surfaces[i].panel_count is not None
                     or s.project.surfaces[i].kwp is not None]
        for i in loose:
            if len(s.project.surfaces) > 1:
                st.write(harmless(f"**{s.project.surfaces[i].name}**"))
            _loose(i)
        _total()
    if drawing:
        _selected()


# The map and the 3D view


def _views() -> bool:
    """Show both views for one moment. Return whether there is a place to show."""
    s = st.session_state
    place = s.project.location
    if None in (place.latitude, place.longitude):
        st.info(t("draw_needs_place"))
        return False
    moment = _moment()
    used = (found := land()) and found.terrain
    left, right = st.columns(2)
    with left:
        site_map(with_horizon(s.project), moment, s.selected, "site_map", _on_map,
                 {name: t(f"map_{name}") for name in MAP_TEXTS}, s.language, HEIGHT, ground(),
                 outline_shapes(_outlines(), t("map_outline")))
        _from_openstreetmap()
    with right:
        try:
            figure = preview_figure(with_horizon(s.project), moment, s.language, ground())
        except ProjectError as e:
            st.error(explain(e))
        else:
            live_scene(figure, "preview", t("preview_alt"), HEIGHT)
            st.caption(t("scene_note"))
        terrain_note(used)
        _heights()
    clear = with_clearings(replace(
        s.project, surfaces=tuple(house.drawable_surfaces(s.project).values()),
        house=tuple(house.drawable_parts(s.project).values())))
    for warning in panels_in_obstacles(clear):
        st.warning(harmless(translate(warning, s.language)))
    if s.map_note:
        st.warning(s.map_note)
        s.map_note = None
    return True


def _outlines() -> list:
    """Return the outlines from OpenStreetMap that are shown for this place."""
    s = st.session_state
    return s.outlines[1] if s.outlines and s.outlines[0] == s.project.location else []


def _from_openstreetmap() -> None:
    """Show what OpenStreetMap knows within a distance, or create all of it in one step."""
    s = st.session_state
    with st.container(border=True):
        bound(st.slider, "around_m", t("around_m"), s.around_m, _set_around, min_value=50,
              max_value=500, step=50, format="%d m", help=t("around_help"))
        if _outlines():
            st.button(t("hide_outlines"), on_click=lambda: s.update(outlines=None),
                      width="stretch")
        elif st.button(t("show_outlines"), width="stretch"):
            if found := _ask(buildings_near):
                s.outlines = s.project.location, found
                st.rerun()
        left, right = st.columns(2)
        if left.button(t("create_buildings"), help=t("create_buildings_help"), width="stretch"):
            if found := _ask(buildings_near):
                _create_buildings(found)
                st.rerun()
        if right.button(t("create_forests"), help=t("create_forests_help"), width="stretch"):
            if found := _ask(forests_near):
                _create_forests(found)
                st.rerun()
        if s.created_note:
            st.success(s.created_note)
            s.created_note = None
        for kind in s.created:
            left = without_created(s.project, _created(kind)).obstacles
            there = len(s.project.obstacles) - len(left)
            if there:
                st.button(t(f"remove_created_{kind}", count=there), icon=":material/undo:",
                          on_click=_remove_created, args=(kind,))


def _created(kind: str, here: bool = False) -> tuple:
    """Return what was created of one kind, as it was then. here leaves out other places."""
    s = st.session_state
    return tuple(o for place, o in s.created.get(kind, ())
                 if not here or place == s.project.location)


def _set_around(distance: int) -> None:
    st.session_state.update(around_m=distance, outlines=None)


def _ask(source) -> list | None:
    """Load what lies around the site, or say why there is nothing."""
    s = st.session_state
    try:
        with st.spinner(t("outlines_loading")):
            found = source(s.project.location, cache_dir(), s.around_m)
            if (terrain := land()) is not None:  # new objects stand on the ground
                terrain.job.wait(LONGEST_WAIT_S)
    except PlaceError as e:
        st.error(explain(e))
        return None
    if not found:
        st.info(t("outlines_none", distance=s.around_m))
    return found


def _create_buildings(outlines: list[Outline]) -> None:
    s = st.session_state
    own = own_building(s.project, outlines)
    mine = [] if own is None else [outlines[own]]
    others = [o for i, o in enumerate(outlines) if i != own]
    made = create_buildings(s.project, others, ground(), t("map_building"),
                            _created("buildings", here=True))
    _take_over("buildings", made, [("unknown", made.unknown), ("on_house", made.on_house)])
    s.outlines = (s.project.location, mine) if mine else None
    if mine:
        s.selected = "outline[0]"
        s.created_note += " " + t("created_own")


def _create_forests(woods: list[Wood]) -> None:
    made = create_forests(st.session_state.project, woods, t("map_forest"),
                          _created("forests", here=True))
    _take_over("forests", made, [("height", made.unknown), ("unsure", made.unsure)])


def _take_over(kind: str, made: Created, notes: list[tuple[str, int]]) -> None:
    """Keep what was created, and say what the user should know about it."""
    s = st.session_state
    new = made.project.obstacles[len(s.project.obstacles):]
    s.created[kind] = (*s.created.get(kind, ()), *((s.project.location, o) for o in new))
    s.project, s.selected = made.project, None
    notes = [*notes, ("skipped", made.skipped), ("left_out", made.left_out)]
    s.created_note = " ".join([t(f"created_{kind}", count=made.added), *(
        t(f"created_{name}", count=count) for name, count in notes if count)])


def _remove_created(kind: str) -> None:
    s = st.session_state
    s.project, s.selected = without_created(s.project, _created(kind)), None
    del s.created[kind]


def _use_outline(as_mine: bool) -> None:
    """Turn the chosen outline into a house part or an obstacle."""
    s = st.session_state
    number_ = int(s.selected[8:-1])
    outline = _outlines()[number_]
    if as_mine:
        s.project, share = as_house(s.project, outline, t("house"))
        s.selected = f"house[{len(s.project.house) - 1}]"
        if share < WHOLE_ENOUGH:
            s.map_note = t("outline_covers", share=number(100 * share, s.language))
    else:
        s.project = as_neighbour(s.project, outline, t("map_building"))
        s.selected = f"obstacles[{len(s.project.obstacles) - 1}]"
    if not ground().flat:
        s.project = stand(s.project, s.selected, ground())
    s.outlines[1][number_] = None  # the others keep their numbers


def _heights() -> None:
    """Let the user stand everything on the sloping ground. It never happens by itself (D116)."""
    s = st.session_state
    left, right = st.columns(2)
    if not ground().flat and (s.project.house or s.project.obstacles):
        left.button(t("set_heights"), on_click=_set_heights, help=t("set_heights_help"),
                    width="stretch")
    if s.old_heights:
        right.button(t("undo_heights"), on_click=_undo_heights, width="stretch")


def _set_heights() -> None:
    s = st.session_state
    s.project, s.old_heights = set_heights(s.project, ground(), s.old_heights)


def _undo_heights() -> None:
    s = st.session_state
    s.project, s.old_heights = restore_heights(s.project, s.old_heights), None


def _moment() -> pd.Timestamp:
    """Let the user choose the moment for the shadows on the map and in 3D."""
    s = st.session_state
    left, middle, right = st.columns([1, 2, 2], vertical_alignment="bottom")
    with left:
        bound(st.date_input, "shade_day", t("shade_day"), s.shade_day,
              lambda new: s.update(shade_day=new or s.shade_day))
    with middle:
        bound(st.slider, "shade_time", t("shade_time"), s.shade_time,
              lambda new: s.update(shade_time=new), min_value=dt.time(0), max_value=dt.time(23, 45),
              step=dt.timedelta(minutes=15), format="HH:mm")
    moment = pd.Timestamp.combine(s.shade_day, s.shade_time).tz_localize(
        timezone_of(s.project.location), ambiguous=True, nonexistent="shift_forward")
    sun = sun_position(s.project.location, moment).iloc[0]
    project = with_horizon(s.project)
    where = (t("sun_at", azimuth=number(sun.azimuth, s.language),
               direction=direction(sun.azimuth).lower(),
               elevation=number(sun.elevation, s.language))
             if sun.elevation > 0 else t("sun_down"))
    if behind_terrain(project, sun_position(s.project.location, moment))[0]:
        where += " " + t("sun_hidden")
    right.caption(where)
    # The line comes with the terrain. Without a place of its own, it would push the map aside,
    # and Streamlit would build a new one.
    with st.container():
        if project.horizon_deg is not None:
            st.caption(sunlight(project, s.shade_day))
    return moment


def _on_map(event: dict) -> None:
    s = st.session_state
    before = s.project
    names = {"house": t("house"), "building": t("map_building"), "tree": t("map_tree"),
             "shape": t("map_shape"), "forest": t("map_forest")}
    others = {f"outline[{i}]" for i, o in enumerate(_outlines()) if o is not None}
    s.project, s.selected = answer(before, s.selected, event, names, others, ground())
    change = event.get("change") or {}
    shape = change.get("kind") in ("shape", "forest") or isinstance(
        _item(s.selected), (Shape, Forest))
    if shape and s.project is before and change.get("do") in ("add", "move"):
        s.map_note = t("outline_crosses")


def _item(id: str | None):
    """Return the object that the map calls "house[0]", "obstacles[2]" or "surfaces[1]"."""
    if id is None:
        return None
    group, _, at = id.rstrip("]").partition("[")
    items = _outlines() if group == "outline" else getattr(st.session_state.project, group)
    return items[int(at)] if int(at) < len(items) else None


# The fields of the selected object


def _selected() -> None:
    s = st.session_state
    project = s.project
    if _item(s.selected) is None:
        s.selected = None
    ids = [None, *(f"{group}[{i}]" for group in ("house", "obstacles", "surfaces")
                   for i, x in enumerate(getattr(project, group))
                   if group != "surfaces" or x.panel_count is not None or x.kwp is not None),
           *(f"outline[{i}]" for i, o in enumerate(_outlines()) if o is not None)]
    if len(ids) == 1:
        return
    if s.selected not in ids:
        s.selected = None

    def label(id):
        item = _item(id)
        if item is None:
            return t("nothing_selected")
        if isinstance(item, Outline):
            return f"{t('map_outline')} {int(id[8:-1]) + 1}" + (f": {item.name}" * bool(item.name))
        kind = {RoofPart: "house", Surface: "surface"}.get(type(item)) or KINDS[type(item)]
        return f"{t(f'map_{kind}')}: {item.name}"

    labels = {id: label(id) for id in ids}
    with st.container(border=True):
        bound(st.selectbox, "selected", t("selected"), s.selected,
              lambda new: s.update(selected=new), options=ids, format_func=labels.get)
        if s.name_note:
            st.error(s.name_note)
            s.name_note = None
        if (item := _item(s.selected)) is None:
            return
        if isinstance(item, Outline):
            st.write(t("outline_what"))
            left, right = st.columns(2)
            left.button(t("outline_house"), on_click=_use_outline, args=(True,), width="stretch")
            right.button(t("outline_neighbour"), on_click=_use_outline, args=(False,),
                         width="stretch")
            return
        _fields(s.selected, item)
        if isinstance(item, (Building, Tree, Shape)):
            with st.expander(t("shadow_title")):
                shadow_ruler(lambda height, key=s.selected: edit(f"{key}.height_m", height))
        st.button(t("remove_selected"), icon=":material/delete:", on_click=_remove)


def _fields(key: str, item) -> None:
    group = key.partition("[")[0]
    names = [f.name for f in fields(item) if f.name != "name"]
    if group == "surfaces":
        names = ["x_m", "y_m", "z_m", "azimuth_deg", "tilt_deg", "rows"]
        if item.part is not None:
            names = ["across_m", "up_m", "rows"]
            if house.can_turn(item):
                names += ["azimuth_deg", "tilt_deg", "row_spacing_m"]
    if isinstance(item, RoofPart) and item.roof == "flat":
        names.remove("pitch_deg")
    empty = {f.name for f in fields(item) if f.default is None or f.default is MISSING}
    names = ["name", *names]
    for first in range(0, len(names), 4):
        for column, name in zip(st.columns(4, vertical_alignment="bottom"),
                                names[first:first + 4]):
            with column:
                _one(key, item, group, name, name in empty)


def _one(key: str, item, group: str, name: str, may_be_empty: bool) -> None:
    value = getattr(item, name)
    unit = unit_of(name, "")
    label = t("name" if name == "name" else f"field.{group}.{name}") + (
        f" ({unit})" if unit else "")
    at = f"{key}.{name}"

    def change(new):
        if new is None and not may_be_empty:
            return  # shows the old value again
        if name in ("rotation_deg", "azimuth_deg") and new is not None:
            new %= 360
        _change(at, new)

    if name == "name":
        bound(st.text_input, f"field.{at}", label, value, lambda new: _rename(key, new))
    elif name == "roof":
        bound(st.selectbox, f"field.{at}", label, value, change, options=ROOFS,
              format_func=label_of("roof_{}".format))
    elif name == "evergreen":
        bound(st.checkbox, f"field.{at}", label, value, change)
    elif name == "outline":
        bound(st.text_input, f"field.{at}", label, written_corners(value),
              lambda new: change(corners_from(new)), help=t("shapes_note"))
    elif name == "holes":
        bound(st.text_input, f"field.{at}", label, written_holes(value),
              lambda new: change(holes_from(new)), help=t("holes_note"))
    elif name in ("transparency_pct", "light_after_10m_pct"):
        values = value if isinstance(value, tuple) else () if value is None else (value,)
        bound(st.text_input, f"field.{at}", label, " ".join(f"{v:g}" for v in values),
              lambda new: change(read_numbers(new) if new.strip() else None),
              help=t("transparency_help"))
    elif name == "rows":
        bound(st.number_input, f"field.{at}", label, value, change, step=1, min_value=1)
    else:
        turn = name in ("rotation_deg", "azimuth_deg", "tilt_deg", "pitch_deg")
        bound(st.number_input, f"field.{at}", label, None if value is None else float(value), change,
              step=1.0 if turn else 0.1 if group == "surfaces" else 0.5, format="%g",
              placeholder=t("not_set"))


def _change(key: str, value) -> None:
    """Change a value of an object, or say why it is impossible and keep the old one."""
    s = st.session_state
    before = s.project
    edit(key, value)
    try:
        item = _item(key.rpartition(".")[0])
        if isinstance(item, RoofPart):
            house.check_part(item)
        elif isinstance(item, (Building, Tree, Shape, Forest)):
            _check_obstacle(item)
        elif item.part is not None:
            house.with_house(replace(s.project, surfaces=(item,)))
    except ProjectError as e:
        s.project, s.name_note = before, explain(e)
        return
    if key.startswith(("house", "obstacles")) and not key.endswith((".z_m", "height_m")):
        s.project = follow(s.project, key.rpartition(".")[0], ground())


def _rename(key: str, name: str) -> None:
    s = st.session_state
    try:
        if key.startswith("house["):
            s.project = house.rename_part(s.project, int(key[6:-1]), name)
        elif name.strip():
            edit(f"{key}.name", name.strip())
    except ProjectError as e:
        s.name_note = explain(e)


def _remove() -> None:
    s = st.session_state
    s.project, s.selected = remove(s.project, s.selected), None


# Without a drawing


def _quick() -> None:
    """Direction and pitch from pictures, without drawing the house (UX-2)."""
    surface = st.session_state.project.surfaces[0]
    st.write(f"**{t('roof_direction')}**")
    st.caption(t("roof_direction_help"))
    names = list(DIRECTIONS)
    for row in range(3):
        for column, name in zip(st.columns(
                4, vertical_alignment="center"), names[3 * row:3 * row + 3]):
            with column:
                if name is None:
                    pictures.show(pictures.roof_from_above(surface.azimuth_deg), 110)
                    continue
                st.button(t(name), key=f"direction_{name}", width="stretch",
                          type="primary" if surface.azimuth_deg == DIRECTIONS[name]
                          else "secondary",
                          on_click=edit, args=("surfaces[0].azimuth_deg", DIRECTIONS[name]))
    st.write(f"**{t('roof_pitch')}**")
    for column, (name, pitch) in zip(st.columns(len(PITCHES)), PITCHES.items()):
        with column:
            pictures.show(pictures.roof_from_the_side(pitch), 100)
            st.button(f"{t(f'pitch_{name}')}  \n{pitch}°", key=f"pitch_{name}", width="stretch",
                      type="primary" if surface.tilt_deg == pitch else "secondary",
                      on_click=_choose_pitch, args=(pitch,))
    left, right = st.columns(2)
    with left:
        project_input(st.number_input, "surfaces[0].azimuth_deg", t("degrees_direction"),
                      decimal=True, min_value=0.0, max_value=359.9, step=1.0, format="%g")
    with right:
        project_input(st.number_input, "surfaces[0].tilt_deg", t("degrees_pitch"),
                      decimal=True, min_value=0.0, max_value=90.0, step=1.0, format="%g")
    if st.toggle(t("roof_map")):
        _roof_map()


def _roof_map() -> None:
    """Direction and size from the corners of the roof on a map (UX-3)."""
    s = st.session_state
    place, surface = s.project.location, s.project.surfaces[0]
    if None in (place.latitude, place.longitude, surface.tilt_deg) or surface.tilt_deg > 80:
        st.info(t("roof_map_needs"))
        return
    st.caption(t("roof_map_note"))
    st.caption(t("map_note"))
    view = folium.Map((place.latitude, place.longitude), zoom_start=19)
    others = {name: False for name in ("polyline", "rectangle", "circle", "marker",
                                       "circlemarker")}
    Draw(draw_options=others | {"polygon": True}).add_to(view)
    drawn = (st_folium(view, height=420, width=None, key="roof_map", returned_objects=[
        "last_active_drawing"]) or {}).get("last_active_drawing")
    if not drawn or drawn["geometry"]["type"] != "Polygon":
        return
    ring = drawn["geometry"]["coordinates"][0][:-1]
    azimuth, width, depth = roof_from_corners([(lat, lon) for lon, lat in ring])
    length = depth / math.cos(math.radians(surface.tilt_deg))
    st.success(t("roof_map_result", azimuth=f"{azimuth:.0f}",
                 width=number(width, s.language, 1), length=number(length, s.language, 1)))
    st.button(t("use_values"), on_click=_use_roof, args=(azimuth, width, length))


def _use_roof(azimuth: float, width: float, length: float) -> None:
    edit("surfaces[0].azimuth_deg", float(round(azimuth) % 360))
    _resize(0, "roof_width_m", round(width, 1))
    _resize(0, "roof_length_m", round(length, 1))


def _choose_pitch(pitch: float) -> None:
    edit("surfaces[0].tilt_deg", pitch)
    if pitch == 0 and st.session_state.project.surfaces[0].azimuth_deg is None:
        edit("surfaces[0].azimuth_deg", 180, "default")  # lying flat, the direction is no matter


# The panels


def _face(part: RoofPart, face: house.Face) -> None:
    """Let the user choose the number of panels on one face of a roof."""
    s = st.session_state
    if face.name == "top":
        name = t("panels_flat", part=part.name)
    else:
        name = t("panels_side", part=part.name, direction=direction(face.azimuth_deg).lower())
    here = [i for i, x in enumerate(s.project.surfaces)
            if (x.part, x.face) == (part.name, face.name)] or [None]
    for i in here:
        surface = None if i is None else s.project.surfaces[i]
        label = name if len(here) == 1 else harmless(f"{name}: {surface.name}")
        key = f"{part.name}.{face.name}.{i}"
        if surface is not None and surface.kwp is not None:
            st.info(f"{label}. " + t("size_kwp", kwp=number(surface.kwp, s.language, 1)))
            continue

        def choose(count, i=i):
            s.project = house.with_panels(s.project, part.name, face.name, name, count, i)

        def fill(i=i, label=label):
            try:
                choose(None, i)
            except ProjectError as e:
                s.map_note = explain(e)

        left, right = st.columns([3, 1], vertical_alignment="bottom")
        with left:
            bound(st.number_input, f"panels.{key}", label, surface.panel_count if surface else 0,
                  lambda new, choose=choose: choose(new or 0), min_value=0, step=1)
        right.button(t("fill"), key=f"fill.{key}", on_click=fill, width="stretch",
                     help=t("fill_help"))
        if surface is None:
            continue
        if face.name == "top":
            bound(st.checkbox, f"racks.{key}", t("on_racks"), surface.row_spacing_m is not None,
                  lambda on, i=i, choose=choose, count=surface.panel_count: (
                      _racks(i, on, part), choose(count)), help=t("on_racks_help"))
        try:
            fit = check_fit(s.project, house.with_house(
                replace(s.project, surfaces=(surface,))).surfaces[0])
        except ProjectError as e:  # from a file that was edited by hand
            st.error(explain(e))
            continue
        if not fit.fits:
            st.warning(t("fit_face_no", count=fit.outside or surface.panel_count))


def _racks(i: int, on: bool, part: RoofPart) -> None:
    """Put panels on a flat roof on tilted racks, facing the side nearest to the equator."""
    key = f"surfaces[{i}]"
    equator = 180 if st.session_state.project.location.latitude >= 0 else 0
    best = min(((part.rotation_deg + 90 * k) % 360 for k in range(4)),
               key=lambda a: abs((a - equator + 180) % 360 - 180))
    for name, value in (("row_spacing_m", RACK_SPACING_M), ("tilt_deg", RACK_PITCH),
                        ("azimuth_deg", best)):
        edit(f"{key}.{name}", value if on else None, "default")


def _landscape() -> None:
    """One choice for all panels on the house."""
    s = st.session_state
    here = [i for i, x in enumerate(s.project.surfaces) if x.part is not None]
    if here:
        def change(on):
            for i in here:
                edit(f"surfaces[{i}].landscape", on)

        bound(st.checkbox, "landscape", t("field.surfaces.landscape"),
              all(s.project.surfaces[i].landscape for i in here), change)


def _loose(i: int) -> None:
    """Number of panels and size of the roof for a surface that is not on a drawn house."""
    s = st.session_state
    key, surface = f"surfaces[{i}]", s.project.surfaces[i]
    if surface.kwp is not None:
        st.info(t("size_kwp", kwp=number(surface.kwp, s.language, 1)))
    else:
        bound(st.number_input, f"{key}.panel_count", t("size_panels"), surface.panel_count,
              lambda new: _resize(i, "panel_count", new), min_value=1, step=1, help=t("size_help"))
        st.caption(t("size_help"))
    st.write(f"**{t('optional_checks')}**")
    left, middle, right = st.columns(3)
    for column, name in ((left, "width"), (middle, "length")):
        value = getattr(surface, f"roof_{name}_m")
        with column:
            bound(st.number_input, f"{key}.roof_{name}_m", t(f"roof_{name}"),
                  None if value is None else float(value),
                  lambda new, name=name: _resize(i, f"roof_{name}_m", new), min_value=0.1,
                  step=0.5, format="%g")
    with right:
        project_input(st.number_input, f"{key}.rows", t("panel_rows"), min_value=1, step=1)
    if None in (surface.tilt_deg, surface.azimuth_deg) or (
            surface.panel_count is None and surface.kwp is None):
        return
    if s.project.house and (count := house.panels_inside(s.project, surface)):
        st.warning(t("warn_in_house", count=count, name=surface.name))
        st.button(t("remove_loose"), key=f"remove_loose.{i}", on_click=_remove_loose, args=(i,))
    fit = check_fit(s.project, surface)
    if fit.fits is None:
        st.caption(t("fit_unknown"))
    elif fit.fits:
        st.success(t("fit_yes", count=fit.most_panels))
    else:
        st.warning(t("fit_no", count=fit.most_panels))


def _remove_loose(i: int) -> None:
    s = st.session_state
    s.project, s.selected = house.without_surface(s.project, i), None


def _resize(i: int, name: str, value) -> None:
    """Change the panels or the roof, and spread the panels over a fitting number of rows."""
    edit(f"surfaces[{i}].{name}", value)
    project = st.session_state.project
    surface = project.surfaces[i]
    if surface.panel_count is not None and project.source_of(f"surfaces[{i}].rows") != "user":
        edit(f"surfaces[{i}].rows", suggest_rows(project, surface), "default")


def _total() -> None:
    s = st.session_state
    project = s.project
    sized = [x for x in project.surfaces if x.panel_count is not None or x.kwp is not None]
    if sized:
        st.write(t("size_result", kwp=number(sum(map(project.surface_kwp, sized)), s.language, 1),
                   power=f"{project.panel.power_w:g}"))
    if energy_only():
        return
    project_input(st.number_input, "household.main_fuse_a", t("main_fuse"), decimal=True,
                  min_value=1.0, step=1.0, format="%g")
    if project.main_fuse_kw is None:
        st.caption(t("fuse_unknown"))
    elif len(sized) == len(project.surfaces):
        fine = project.ac_rating_kw <= project.main_fuse_kw
        (st.success if fine else st.warning)(t("fuse_ok" if fine else "fuse_bad"))
