"""Every setting, with its unit and where the value came from (IN-16)."""

import datetime as dt
from dataclasses import MISSING, fields, replace
from typing import get_args, get_type_hints

import pandas as pd
import streamlit as st

from .. import house, inputs, library
from ..cli import TERRAIN
from ..inputs import from_rules, in_words, unit_of
from ..project import (
    CONTRACTS, COUNTRIES, STRATEGIES, Battery, PeakFee, ProjectError, Surface, check_project, value_of)
from ..prices import (
    ENTSOE_HELP, ENTSOE_LOGIN, TOKEN_VARIABLE, UNITS, ZONES, EntsoePrices, PriceError)
from ..weather import PVGIS_YEARS
from ..words import translate
from .state import (
    bound, cache_dir, edit, energy_only, explain, label_of, missing, read_numbers, rules_for,
    setting, t, token_of)

ELSEWHERE = ("name", "meter", "peak_fees", "part", "face")  # shown in another way or on another page


def show() -> None:
    s = st.session_state
    st.header(t("page_advanced"))
    st.caption(t("advanced_note"))
    if not missing():
        try:
            for warning in check_project(s.project):
                st.warning(translate(warning, s.language))
        except ProjectError as e:
            st.error(explain(e))

    with st.expander(t("data_sources"), expanded=s.get("show_sources", False)):
        _data_sources()
    with st.expander(t("surfaces")):
        _surfaces()
    with st.expander(t("section_panel")):
        _library()
        _group("panel", s.project.panel)
    for name in ("inverter", "losses"):
        with st.expander(t(f"section_{name}")):
            _group(name, getattr(s.project, name))
    if energy_only():
        return
    with st.expander(t("section_household")):
        _group("household", s.project.household)
    with st.expander(t("section_battery")):
        bound(st.checkbox, "battery.on", t("want_battery"), s.project.battery is not None,
              lambda on: s.update(project=replace(s.project, battery=Battery() if on else None)))
        if s.project.battery is not None:
            _group("battery", s.project.battery)
    with st.expander(t("section_tariff")):
        _group("tariff", s.project.tariff)
        _peak_fees()
    for name in ("finance", "uncertainty"):
        with st.expander(t(f"section_{name}")):
            _group(name, getattr(s.project, name))
    with st.expander(t("section_project")):
        for name in ("country", "price_year"):
            _field(name, f"field.{name}", {"country": str, "price_year": int}[name])


def _group(section: str, owner, path: str = "") -> None:
    kinds = get_type_hints(type(owner))
    for f in fields(owner):
        on_part = getattr(owner, "part", None) is not None
        # The place of panels on a house part follows from the house.
        hidden = f.name in (house.DERIVED if on_part else inputs.ON_FACE)
        if f.name not in ELSEWHERE and not hidden:
            group = path.split("[")[0] or section
            _field(f"{path or section}.{f.name}", f"field.{group}.{f.name}", kinds[f.name],
                   optional=f.default is None or f.default is MISSING)


def _field(key: str, label_key: str, kind, optional: bool = False) -> None:
    """Show one value of the project as label, input and source."""
    s = st.session_state
    project, name = s.project, key.split(".")[-1]
    value = value_of(project, key)
    kind = next((k for k in get_args(kind) if k is not type(None)), kind)
    currency = project.finance.currency
    unit = unit_of(name, currency)
    label = t(label_key) + (f" ({unit})" if unit else "")
    used = from_rules(project, key, rules_for(project)) if value is None and _ready(key) else None

    def change(new):
        edit(key, new, "default" if new is None and optional else "user")

    row, source = st.columns([4, 1], vertical_alignment="bottom")
    with row:
        if kind is bool:
            bound(st.checkbox, key, label, value, change)
        elif name == "snow_pct":
            values = value if isinstance(value, tuple) else (value,)
            bound(st.text_input, key, label, " ".join(f"{v:g}" for v in values),
                  lambda new: change(read_numbers(new)), help=t("snow_help"))
        elif name in ("contract", "country", "zone", "strategy"):
            choices = {"contract": CONTRACTS, "country": COUNTRIES, "zone": tuple(ZONES),
                       "strategy": STRATEGIES}[name]
            bound(st.selectbox, key, label, value, change, options=choices,
                  placeholder=t("not_set"),
                  format_func=str if name == "zone" else label_of(f"{name}_{{}}".format))
        elif name == "start_date":
            bound(st.date_input, key, label, dt.date.fromisoformat(value),
                  lambda new: change(new.isoformat()) if new else None)
        elif kind is str:
            bound(st.text_input, key, label, value, change)
        elif kind is int:
            bound(st.number_input, key, label, None if value is None else int(value), change,
                  step=1, placeholder=t("not_set"))
        else:
            bound(st.number_input, key, label, None if value is None else float(value), change,
                  format="%g", step=_step(name), help=t(
                      "uses_when_empty", value=in_words(used, s.language, name))
                  if used is not None else None,
                  placeholder=t("not_set") if used is None
                  else in_words(used, s.language, name))
    by_law = used is not None and key.split(".")[-1] in ("energy_tax_per_kwh", "vat_pct", "subsidy")
    source.caption(t("source_rules" if by_law else f"source_{project.source_of(key)}"))


def _ready(key: str) -> bool:
    """Return whether the values that an empty field is worked out from are there."""
    project = st.session_state.project
    if key == "inverter.ac_rating_kw" or key == "finance.inverter_replacement_cost":
        return all(x.panel_count or x.kwp for x in project.surfaces)
    return key != "finance.subsidy" or project.finance.installed_cost is not None


def _step(name: str) -> float:
    if name.endswith(("_per_kwh", "gap_m", "_per_cycle_pct", "_per_c")):
        return 0.01
    if unit_of(name, "money") == "money":
        return 1000.0
    return 0.1 if name.endswith("_m") else 1.0


def _surfaces() -> None:
    s = st.session_state
    st.caption(t("obstacles_note"))
    for i, surface in enumerate(s.project.surfaces):
        path = f"surfaces[{i}]"
        bound(st.text_input, f"{path}.name", t("name"), surface.name,
              lambda new, path=path: edit(f"{path}.name", new))
        _group("surfaces", surface, path)
        if len(s.project.surfaces) > 1:
            st.button(t("remove_surface"), key=f"remove{i}", on_click=_remove_surface, args=(i,))
        st.divider()
    st.button(t("add_surface"), on_click=_add_surface)


def _add_surface() -> None:
    s = st.session_state
    name = t("surface_new", number=len(s.project.surfaces) + 1)
    first = s.project.surfaces[0]
    s.project = replace(s.project, surfaces=(*s.project.surfaces, Surface(
        name, first.tilt_deg, None, z_m=first.z_m)))


def _remove_surface(number: int) -> None:
    s = st.session_state
    left = tuple(x for i, x in enumerate(s.project.surfaces) if i != number)
    # The sources are stored by number, so those of later surfaces move one step down.
    sources = {}
    for key, source in s.project.sources.items():
        if key.startswith("surfaces["):
            i = int(key[9:key.index("]")])
            if i == number:
                continue
            key = f"surfaces[{i - (i > number)}]{key[key.index(']') + 1:]}"
        sources[key] = source
    s.project = replace(s.project, surfaces=left, sources=sources)
    s.opened += 1


def _library() -> None:
    s = st.session_state
    st.caption(t("panel_library_note"))
    words = st.text_input(t("panel_search"))
    found = library.find_panels(words)
    chosen = st.selectbox(t("panel_pick"), found, format_func=lambda n: n.replace("_", " "))
    st.button(t("panel_use"), disabled=chosen is None,
              on_click=lambda: _use_panel(library.get_panel(chosen)))
    file = st.file_uploader(t("panel_file"), type=["json"])
    if file is not None and st.button(t("panel_use"), key="use_file"):
        try:
            _use_panel(library.read_panel(file.name, file.getvalue().decode("utf-8")))
            st.rerun()
        except (ProjectError, UnicodeDecodeError) as e:
            st.error(t("replace_failed", reason=explain(e)))
    st.download_button(t("panel_save"), library.write_panel(s.project.panel), "panel.json",
                       "application/json")


def _use_panel(panel) -> None:
    for f in fields(panel):
        edit(f"panel.{f.name}", getattr(panel, f.name))


def _peak_fees() -> None:
    s = st.session_state
    st.write(f"**{t('peak_fees')}**")
    st.caption(t("peak_fees_note"))
    names = [f.name for f in fields(PeakFee)]
    fees = s.project.tariff.peak_fees
    rows = [{n: " ".join(map(str, fee.months)) if n == "months" else getattr(fee, n)
             for n in names} for fee in fees]
    config = {n: st.column_config.NumberColumn(t(f"field.peak_fee.{n}"), required=True, default=d)
              for n, d in (("price_per_kw", None), ("peaks", 3), ("first_hour", 0),
                           ("last_hour", 24))}
    config["months"] = st.column_config.TextColumn(
        t("field.peak_fee.months"), default="1 2 3 4 5 6 7 8 9 10 11 12", required=True)
    config["weekdays_only"] = st.column_config.CheckboxColumn(
        t("field.peak_fee.weekdays_only"), default=False)
    table = pd.DataFrame(rows, columns=names).astype({
        "price_per_kw": float, "peaks": float, "first_hour": float, "last_hour": float,
        "months": object, "weekdays_only": bool})
    with st.form("peak_fees", border=False):
        edited = st.data_editor(table, num_rows="dynamic", hide_index=True, column_config=config,
                                key=f"{s.opened}.fees.{hash(fees)}", width="stretch")
        if not st.form_submit_button(t("apply")):
            return
    try:
        new = tuple(PeakFee(float(r["price_per_kw"]), int(r["peaks"]),
                            tuple(int(m) for m in str(r["months"]).split()),
                            int(r["first_hour"]), int(r["last_hour"]), bool(r["weekdays_only"]))
                    for r in edited.to_dict("records"))
    except (TypeError, ValueError):
        st.error(t("error_cell", value="?", name=t("peak_fees")))
        return
    edit("tariff.peak_fees", new)
    st.rerun()


def _token() -> None:
    """Explain how to get an ENTSO-E token, and check it (UX-12)."""
    s = st.session_state
    st.write(t("entsoe_why"))
    st.markdown("\n".join(f"{n}. {t(f'entsoe_step_{n}')}" for n in range(1, 5)))
    left, right = st.columns(2)
    left.link_button(t("entsoe_login"), ENTSOE_LOGIN, width="stretch")
    right.link_button(t("entsoe_help"), ENTSOE_HELP, width="stretch")
    st.caption(t("entsoe_official"))
    setting(st.text_input, "token", t("entsoe_token"), type="password")
    if not s.settings.token.strip() and token_of(s.settings):
        st.info(t("token_from_computer", name=TOKEN_VARIABLE))
    if st.button(t("check_token"), disabled=token_of(s.settings) is None):
        try:
            EntsoePrices(token_of(s.settings), cache_dir()).check_token()
        except PriceError as e:
            st.error(explain(e))
        else:
            st.success(t("token_works"))


def _data_sources() -> None:
    s = st.session_state
    setting(st.radio, "weather", t("weather_source"), options=["pvgis", "open-meteo", "file"],
            format_func=label_of("weather_{}".format))
    if s.settings.weather == "file":
        if (file := st.file_uploader(t("weather_file"), type=["csv"])) is not None:
            s.settings.weather_file = file.getvalue()
    bound(
        st.slider, "years", t("weather_years"), (s.settings.first_year, s.settings.last_year),
        lambda new: (setattr(s.settings, "first_year", new[0]),
                     setattr(s.settings, "last_year", new[1])),
        min_value=PVGIS_YEARS[0], max_value=PVGIS_YEARS[1])
    setting(st.checkbox, "accept_gaps", t("accept_gaps"))
    setting(st.radio, "terrain", t("use_terrain"), options=TERRAIN,
            format_func=label_of("terrain_{}".format), help=t("terrain_help"))
    if energy_only():
        return
    setting(st.checkbox, "recent", t("use_recent"))
    setting(st.radio, "prices", t("prices_from"), options=["bill", "entsoe", "file"],
            format_func=label_of("prices_{}".format))
    if s.settings.prices == "entsoe":
        _token()
        if s.project.source_of("tariff.zone") != "user":
            st.caption(f"{t('field.tariff.zone')}: {s.project.tariff.zone or t('not_set')}. "
                       + t("zone_guess"))
    elif s.settings.prices == "file":
        if (file := st.file_uploader(t("price_file"), type=["csv", "txt"])) is not None:
            s.settings.price_file = file.getvalue()
        setting(st.selectbox, "price_unit", t("price_unit"), options=list(UNITS))
