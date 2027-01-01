"""The guided setup: only what the tool cannot know (UX-1)."""

from dataclasses import replace

import folium
import streamlit as st
from streamlit_folium import st_folium

from .. import places
from ..consumption import read_meter
from ..localtime import timezone_of
from ..prices import ZONES
from ..project import CONTRACTS, GOALS, Battery, ProjectError, check_project
from ..tables import TableError, read_table
from ..words import number, translate
from . import roof
from .state import (
    bound, calculate, choose_place, choose_prices, edit, energy_only, explain, harmless, in_sweden, label_of,
    missing, needs_bill_price, place_changed, price_choice, project_input, t, with_file)

STEPS = ("place", "roof", "size", "use", "cost")
ENERGY_STEPS = STEPS[:3]
WIDE_STEPS = (1, 2)  # with the map and the 3D view beside each other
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
    (_place, roof.roof, roof.size, _use, _cost)[s.step]()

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
        st.warning(harmless(translate(warning, s.language)))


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
            st.button(harmless(place.name), key=f"found{i}", type="tertiary", on_click=choose_place,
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
        if s.project.house or s.project.obstacles:
            st.caption(t("place_moves_drawing"))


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
    if needs_bill_price():
        project_input(st.number_input, "tariff.energy_price_per_kwh", t("bill_price"),
                      decimal=True, min_value=0.0, step=0.05, format="%.3f")
        st.caption(t("bill_price_help"))
    if price_choice() == "bill":
        st.button(t("use_market_prices"), type="tertiary", on_click=_to_market_prices)
    else:
        if price_choice() != "file" or s.settings.price_file is not None:
            st.caption(t(f"prices_now_{price_choice()}"))
        else:
            st.warning(t("price_file_needed"))
            st.button(t("choose_price_file"), on_click=_to_sources)
        if price_choice() != "file":
            zone = s.project.tariff.zone
            options = list(dict.fromkeys([*ZONES, *([zone] if zone else [])]))
            project_input(st.selectbox, "tariff.zone", t("field.tariff.zone"), options=options,
                          help=t("zone_guess") if s.project.source_of("tariff.zone") != "user"
                          else None)
        st.button(t("use_bill_price"), type="tertiary", on_click=choose_prices, args=("bill",))
    project_input(st.number_input, "tariff.grid_fee_per_kwh", t("grid_fee"), decimal=True,
                  min_value=0.0, step=0.01, format="%.3f")


def _to_market_prices() -> None:
    if in_sweden(st.session_state.project):
        choose_prices("elprisetjustnu")
        return
    _to_sources()


def _to_sources() -> None:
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
        st.info(harmless(translate(note, s.language)))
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


