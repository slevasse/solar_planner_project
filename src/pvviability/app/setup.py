"""The guided setup: only what the tool cannot know (UX-1)."""

import math
from dataclasses import replace

import folium
import streamlit as st
from folium.plugins import Draw
from streamlit_folium import st_folium

from .. import places
from ..consumption import read_meter
from ..layout import check_fit, roof_from_corners, suggest_rows
from ..localtime import timezone_of
from ..project import CONTRACTS, GOALS, Battery, ProjectError, check_project
from ..tables import TableError, read_table
from ..words import number, translate
from . import pictures
from .state import (
    bound, calculate, choose_place, edit, energy_only, explain, label_of, missing, place_changed, project_input,
    t, with_file)

STEPS = ("place", "roof", "size", "use", "cost")
ENERGY_STEPS = STEPS[:3]
DIRECTIONS = {  # in the places of a compass, with the picture in the middle
    "northwest": 315, "north": 0, "northeast": 45, "west": 270, None: None, "east": 90,
    "southwest": 225, "south": 180, "southeast": 135}
PITCHES = {"flat": 0, "low": 15, "medium": 27, "steep": 38, "very_steep": 50, "wall": 90}
MIDDLE_OF_SWEDEN = (62.0, 15.5)


def show() -> None:
    s = st.session_state
    st.header(t("page_setup"))
    bound(st.radio, "goal", t("goal"), s.project.goal, _choose_goal, options=GOALS,
          horizontal=True, format_func=label_of("goal_{}".format))
    if energy_only():
        st.caption(t("goal_note"))
    names = ENERGY_STEPS if energy_only() else STEPS
    bound(st.radio, "step", t("page_setup"), s.step, lambda new: s.update(step=new),
          options=range(len(names)), horizontal=True, label_visibility="collapsed",
          format_func=[f"{i}. {t(f'step_{name}')}" for i, name in enumerate(names, 1)]
          .__getitem__)
    st.subheader(t(f"step_{STEPS[s.step]}"))
    (_place, _roof, _size, _use, _cost)[s.step]()

    st.divider()
    back, onward, _, go = st.columns([1, 1, 1, 2])
    back.button(t("back"), disabled=s.step == 0, width="stretch",
                on_click=lambda: s.update(step=s.step - 1))
    onward.button(t("next"), disabled=s.step == len(names) - 1, width="stretch",
                  on_click=lambda: s.update(step=s.step + 1))
    left = missing()
    go.button(t("calculate"), type="primary", disabled=bool(left), width="stretch",
              on_click=calculate)
    if left:
        st.caption(t("missing", names=", ".join(left)))
        return
    try:
        warnings = check_project(s.project)
    except ProjectError as e:
        st.error(explain(e))
        return
    for warning in warnings:
        st.warning(translate(warning, s.language))


def _choose_goal(goal: str) -> None:
    """Change the goal and nothing else, so that no value is lost."""
    s = st.session_state
    edit("goal", goal)
    if goal == "energy":
        s.step = min(s.step, len(ENERGY_STEPS) - 1)


def _place() -> None:
    s = st.session_state
    with st.form("address", border=False):
        address = st.text_input(t("address"), help=t("address_note"))
        if st.form_submit_button(t("search")):
            try:
                s.found = places.search(address, s.language)
            except places.PlaceError as e:
                s.found = None
                st.error(explain(e))
            else:
                if len(s.found) == 1:
                    choose_place(s.found[0].latitude, s.found[0].longitude)
                elif not s.found:
                    st.info(t("search_none"))
    st.caption(t("address_note"))
    if len(s.get("found") or []) > 1:
        st.write(t("search_pick"))
        for i, place in enumerate(s.found):
            st.button(place.name, key=f"found{i}", type="tertiary", on_click=choose_place,
                      args=(place.latitude, place.longitude))

    if st.toggle(t("map_pick")):
        _map()
    left, right = st.columns(2)
    for column, name in ((left, "latitude"), (right, "longitude")):
        with column:
            project_place = getattr(s.project.location, name)
            bound(st.number_input, f"location.{name}", t(name), project_place,
                  lambda new, name=name: (edit(f"location.{name}", new), place_changed()),
                  format="%.5f", step=0.001,
                  min_value=-90.0 if name == "latitude" else -180.0,
                  max_value=90.0 if name == "latitude" else 180.0)
    place = s.project.location
    if None not in (place.latitude, place.longitude):
        st.success(t("place_chosen", latitude=f"{place.latitude:.4f}",
                     longitude=f"{place.longitude:.4f}"))
        if s.project.country == "other" and not energy_only():
            st.warning(t("not_sweden"))


def _map() -> None:
    st.caption(f"{t('map_click')} {t('map_note')}")
    place = st.session_state.project.location
    known = None not in (place.latitude, place.longitude)
    centre = (place.latitude, place.longitude) if known else MIDDLE_OF_SWEDEN
    view = folium.Map(centre, zoom_start=17 if known else 4)
    if known:
        folium.CircleMarker(centre, radius=9, color="#1757ac", fill=True).add_to(view)
    clicked = (st_folium(view, height=380, width=None, returned_objects=["last_clicked"],
                         key=f"map{centre}") or {}).get("last_clicked")
    if clicked:
        new = round(clicked["lat"], 5), round((clicked["lng"] + 180) % 360 - 180, 5)
        if new != (place.latitude, place.longitude):
            choose_place(*new)
            st.rerun()


def _roof() -> None:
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
    st.caption(t("more_surfaces"))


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
    _resize("roof_width_m", round(width, 1))
    _resize("roof_length_m", round(length, 1))


def _choose_pitch(pitch: float) -> None:
    edit("surfaces[0].tilt_deg", pitch)
    if pitch == 0 and st.session_state.project.surfaces[0].azimuth_deg is None:
        edit("surfaces[0].azimuth_deg", 180, "default")  # lying flat, the direction is no matter


def _size() -> None:
    s = st.session_state
    surface = s.project.surfaces[0]
    if surface.kwp is not None:
        st.info(t("size_kwp", kwp=number(surface.kwp, s.language, 1)))
    else:
        bound(st.number_input, "surfaces[0].panel_count", t("size_panels"), surface.panel_count,
              lambda new: _resize("panel_count", new), min_value=1, step=1, help=t("size_help"))
        st.caption(t("size_help"))
    known = surface.panel_count is not None or surface.kwp is not None
    if known:
        st.write(t("size_result", kwp=number(s.project.surface_kwp(surface), s.language, 1),
                   power=f"{s.project.panel.power_w:g}"))

    st.write(f"**{t('optional_checks')}**")
    left, middle, right = st.columns(3)
    for column, name in ((left, "width"), (middle, "length")):
        value = getattr(surface, f"roof_{name}_m")
        with column:
            bound(st.number_input, f"surfaces[0].roof_{name}_m", t(f"roof_{name}"),
                  None if value is None else float(value),
                  lambda new, name=name: _resize(f"roof_{name}_m", new), min_value=0.1, step=0.5,
                  format="%g")
    with right:
        project_input(st.number_input, "surfaces[0].rows", t("panel_rows"), min_value=1, step=1)
    if known and None not in (surface.tilt_deg, surface.azimuth_deg):
        fit = check_fit(s.project, surface)
        if fit.fits is None:
            st.caption(t("fit_unknown"))
        elif fit.fits:
            st.success(t("fit_yes", count=fit.most_panels))
        else:
            st.warning(t("fit_no", count=fit.most_panels))
    if energy_only():
        return
    project_input(st.number_input, "household.main_fuse_a", t("main_fuse"), decimal=True,
                  min_value=1.0, step=1.0, format="%g")
    if s.project.main_fuse_kw is None:
        st.caption(t("fuse_unknown"))
    elif known:
        fine = s.project.ac_rating_kw <= s.project.main_fuse_kw
        (st.success if fine else st.warning)(t("fuse_ok" if fine else "fuse_bad"))


def _resize(name: str, value) -> None:
    """Change the panels or the roof, and spread the panels over a fitting number of rows."""
    edit(f"surfaces[0].{name}", value)
    project = st.session_state.project
    surface = project.surfaces[0]
    if surface.panel_count is not None and project.source_of("surfaces[0].rows") != "user":
        edit("surfaces[0].rows", suggest_rows(project, surface), "default")


def _use() -> None:
    s = st.session_state
    household = s.project.household
    from_meter = bound(
        st.radio, "use_from_meter", t("use_how"),
        s.get("use_meter", False) or household.meter is not None, _choose_use,
        options=[False, True], format_func=label_of(lambda x: "use_meter" if x else "use_yearly"))
    if from_meter:
        _meter()
    else:
        bound(st.number_input, "household.yearly_kwh", t("use_kwh"),
              None if household.yearly_kwh is None else float(household.yearly_kwh),
              _change_use, min_value=1.0, step=500.0, format="%g")
        st.caption(t("use_help"))
        if household.yearly_kwh is not None:
            heated = bound(st.checkbox, "heated", t("heated_with_power"),
                           household.heating_kwh > 0, _choose_heating)
            if heated:
                project_input(st.number_input, "household.heating_kwh", t("heating_part"),
                              decimal=True, min_value=0.0, max_value=float(household.yearly_kwh),
                              step=500.0, format="%g")
                st.caption(t("heating_help"))

    project_input(st.radio, "tariff.contract", t("contract"), options=CONTRACTS,
                  format_func=label_of("contract_{}".format))
    if s.project.tariff.contract == "unknown":
        st.caption(t("contract_unknown_note"))
    if s.settings.prices == "bill":
        project_input(st.number_input, "tariff.energy_price_per_kwh", t("bill_price"),
                      decimal=True, min_value=0.0, step=0.05, format="%.3f")
        st.caption(t("bill_price_help"))
        st.button(t("use_market_prices"), type="tertiary", on_click=_to_market_prices)
    project_input(st.number_input, "tariff.grid_fee_per_kwh", t("grid_fee"), decimal=True,
                  min_value=0.0, step=0.01, format="%.3f")


def _to_market_prices() -> None:
    st.session_state.page, st.session_state.show_sources = "advanced", True


def _change_use(kwh: float | None) -> None:
    share = _heating_share()
    edit("household.yearly_kwh", kwh)
    if share:
        edit("household.heating_kwh", round((kwh or 0) * share))


def _heating_share() -> float:
    household = st.session_state.project.household
    return household.heating_kwh / household.yearly_kwh if household.yearly_kwh else 0.0


def _choose_heating(heated: bool) -> None:
    yearly = st.session_state.project.household.yearly_kwh
    edit("household.heating_kwh", round(yearly * 2 / 3) if heated else 0,
         "default" if heated else "user")


def _choose_use(from_meter: bool) -> None:
    st.session_state.use_meter = from_meter
    if not from_meter:
        edit("household.meter", None, "default")


def _meter() -> None:
    s = st.session_state
    meter = s.project.household.meter
    if meter is not None:
        days = len(meter.kwh) * meter.step_minutes / 1440
        st.success(t("meter_done", kwh=number(sum(meter.kwh), s.language),
                     days=number(days, s.language)))
    if None in (s.project.location.latitude, s.project.location.longitude):
        st.info(t("missing", names=t("missing_place")))  # its clock decides how times are read
        return
    file = st.file_uploader(t("meter_upload"), type=["csv", "txt"])
    st.caption(t("meter_private"))
    if file is None:
        return
    try:
        columns = list(with_file(file.getvalue(), file.name, read_table).columns)
    except TableError as e:
        st.error(explain(e))
        return
    left, right = st.columns(2)
    time = left.selectbox(t("meter_time"), columns)
    use = right.selectbox(t("meter_value"), columns, index=len(columns) - 1)
    gaps = st.checkbox(t("meter_gaps"))
    if not st.button(t("meter_read")):
        return
    try:
        meter, notes = with_file(file.getvalue(), file.name, lambda path: read_meter(
            path, timezone_of(s.project.location), time, use, gaps))
    except TableError as e:
        st.error(explain(e))
        return
    s.project = replace(s.project, household=replace(
        s.project.household, meter=meter, yearly_kwh=None, heating_kwh=0.0))
    edit("household.meter", meter)
    for note in notes:
        st.info(translate(note, s.language))
    if not notes:
        st.rerun()


def _cost() -> None:
    s = st.session_state
    f = s.project.finance
    if s.project.country == "other":
        project_input(st.text_input, "finance.currency", t("currency"))

    def amount(key, label, step=1000.0):
        project_input(st.number_input, f"finance.{key}", f"{label} ({f.currency})", decimal=True,
                      min_value=0.0, step=step, format="%g")

    amount("installed_cost", t("cost_solar"), 5000.0)
    st.caption(t("cost_help"))
    if bound(st.checkbox, "battery", t("want_battery"), s.project.battery is not None,
             _choose_battery):
        left, right = st.columns(2)
        with left:
            project_input(st.number_input, "battery.usable_kwh", t("battery_size"), decimal=True,
                          min_value=0.1, step=1.0, format="%g")
        with right:
            amount("battery_cost", t("cost_battery"), 5000.0)
    if s.project.country == "SE":
        project_input(st.number_input, "finance.deduction_persons", t("persons"), min_value=0,
                      max_value=10, step=1)
    else:
        for key, label in (("tariff.energy_tax_per_kwh", t("energy_tax")),
                           ("tariff.vat_pct", t("vat"))):
            project_input(st.number_input, key, label, decimal=True, min_value=0.0, format="%g",
                          step=0.01 if "tax" in key else 1.0)
        amount("subsidy", t("subsidy"))
    st.write(f"**{t('outside_quote')}**")
    amount("other_costs", t("other_costs"))
    amount("yearly_costs", t("yearly_costs"), 100.0)
    amount("removal_cost", t("removal_cost"))


def _choose_battery(wanted: bool) -> None:
    s = st.session_state
    s.project = replace(s.project, battery=Battery() if wanted else None)
    if not wanted:
        edit("finance.battery_cost", 0.0, "default")


