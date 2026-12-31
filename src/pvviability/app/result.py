"""The result: verdict first, then the numbers and plots behind it."""

import datetime as dt
from functools import partial

import pandas as pd
import streamlit as st

from .. import charts
from ..analysis import Simulated
from ..cli import write_hours, write_production
from ..conclusion import verdict_lines
from ..figures import (
    ENERGY, GROUPS, data_sources, energy_numbers, key_numbers, panel_groups, price_years,
    spread_note, weakest_panel)
from ..jobs import Job
from ..localtime import to_local
from ..prices import PriceError
from ..report import report_html
from ..spread import KINDS
from ..house import can_turn
from ..suggest import best_direction
from ..cli import TERRAIN
from ..weather import HorizonError, RecentError, WeatherGapError
from ..words import Message, money, translate
from .state import (
    bound, calculate, collect_job, edit, explain, go_to, harmless, label_of, outdated, price_choice, setting, t, with_file)

USE_STEP = 3  # of the setup, where the price on the bill is
LOOK = {"worth_it": (st.success, ":material/check_circle:"),
        "marginal": (st.warning, ":material/balance:"),
        "not_worth_it": (st.error, ":material/cancel:")}


def show() -> None:
    s = st.session_state
    st.header(t("page_result"))
    collect_job()
    if s.job is not None:
        _progress()
        return
    if s.failure is not None:
        _failure()
        return
    a = s.analysis
    if a is None:
        st.info(t("no_result"))
        st.button(t("page_setup"), on_click=go_to, args=("setup",))
        return
    if outdated():
        st.warning(t("outdated"))
        st.button(t("recalculate"), on_click=calculate, type="primary")

    if isinstance(a, Simulated):
        _energy(a)
        _downloads(a)
        return
    _verdict(a)
    numbers = key_numbers(a, s.language)
    energy, money_tab, panels, losses, shade = st.tabs(
        [t("tab_energy"), t("tab_money"), t("tab_panels"), t("tab_losses"), t("tab_shade")])
    with money_tab:
        _numbers(numbers, "tab_money")
        st.write(f"**{t('cases')}**  \n" + t("cases_text", **{
            name: money(a.verdict.cases[name], a.project.finance.currency, s.language)
            for name in ("low", "high")}).replace("$", r"\$"))
        _price_years(a)
        plot(t("chart_cash"), charts.cash_chart(a, s.language), t("chart_cash_note"))
        plot(t("chart_outcomes"), charts.outcome_chart(a, s.language), t("chart_outcomes_note"))
        plot(t("chart_effects"), charts.effect_chart(a, s.language), t("chart_effects_note"))
    with energy:
        _numbers(numbers, "tab_energy")
        _choose_spread()
        plot(t("chart_production"), charts.production_chart(a.simulated, s.language, s.spread),
             spread_note(a.simulated, s.spread, s.language))
        plot(t("chart_monthly"), charts.monthly_chart(a, s.language))
        _period(a)
        _suggestion(a)
    with panels:
        _panels(a.simulated)
    with losses:
        _losses(a)
    with shade:
        _shade(a)
    _downloads(a)


def _price_years(a) -> None:
    """The result with the prices of each year on its own (DS-9)."""
    years = price_years(a, st.session_state.language)
    if years is not None:
        header, rows = years
        st.write(f"**{t('chart_years')}**")
        st.caption(t("chart_years_note"))
        st.table(pd.DataFrame(rows, columns=header).set_index(header[0]))


def _energy(done: Simulated) -> None:
    """The sunlight on the panels and what becomes of it (VI-16)."""
    s = st.session_state
    numbers = energy_numbers(done, s.language)
    for start in range(0, len(ENERGY), 3):
        for column, name in zip(st.columns(3), ENERGY[start:start + 3]):
            column.metric(t(f"number_{name}"), numbers[name])
    st.caption(f"{t('disclaimer_energy')} {t('not_validated')}")
    _checks(done, energy=True)
    energy, panels, losses, shade = st.tabs(
        [t("tab_energy"), t("tab_panels"), t("tab_losses"), t("tab_shade")])
    with energy:
        _choose_spread()
        plot(t("chart_energy"), charts.energy_chart(done, s.language, s.spread),
             f"{t('chart_energy_note')} {spread_note(done, s.spread, s.language)}")
    with panels:
        _panels(done)
    with losses:
        _losses(done)
    with shade:
        _shade(done)


def _choose_spread() -> None:
    s = st.session_state
    bound(st.selectbox, "spread", t("spread"), s.spread, lambda new: s.update(spread=new),
          options=KINDS, format_func=label_of("spread_{}".format))


def _panels(done: Simulated) -> None:
    """What each panel gives, to find the ones that add little (VI-22)."""
    language = st.session_state.language
    st.write(harmless(weakest_panel(done, language)))
    if (groups := panel_groups(done, language)) is not None:
        header, rows = groups
        st.table(pd.DataFrame(rows, columns=header).set_index(header[0]))
    st.caption(t("chart_panels_note"))
    for i, surface in enumerate(done.project.surfaces):
        plot(t("chart_panels", name=surface.name), charts.panel_chart(done, i, language))


def _losses(a) -> None:
    language = st.session_state.language
    plot(t("chart_losses"), charts.loss_chart(a.simulated, language))
    plot(t("chart_heat"), charts.heat_chart(a.simulated, language))


def _shade(a) -> None:
    language = st.session_state.language
    for i, surface in enumerate(a.project.surfaces):
        plot(t("chart_layout", name=surface.name), charts.layout_chart(a.simulated, i, language))
    plot(t("chart_sun"), charts.sun_chart(a.project, 6, language, a.simulated.ground))


def _downloads(a) -> None:
    s = st.session_state
    st.divider()
    left, right = st.columns(2)
    # Streamlit makes the file on the click, when the session can no longer be read.
    left.download_button(t("download_report"), partial(report_html, [a], s.language, spread=s.spread),
                         "pvviability.html", "text/html", type="primary", width="stretch")
    right.download_button(t("download_hours"), partial(_hours, a), "pvviability.csv", "text/csv",
                          width="stretch")
    st.caption(t("report_print"))
    with st.expander(t("data_sources")):
        for line in data_sources(a, s.language):
            st.write(harmless(f"- {line}"))


def plot(title: str, chart: charts.Chart, note: str = "") -> None:
    """Show a chart, with the same numbers as a table for those who prefer or need it."""
    figure, table = chart
    st.write(f"**{title}**")
    if note:
        st.caption(note)
    st.plotly_chart(figure, theme=None, width="stretch", key=f"plot {title}",
                    config={"displaylogo": False, "displayModeBar": False})
    with st.expander(t("table")):
        st.dataframe(table, width="stretch")


def _verdict(a) -> None:
    s = st.session_state
    kind, headline, reasons = verdict_lines(a, s.language)
    box, icon = LOOK[a.verdict.kind]
    box(f"### {kind}\n{headline}", icon=icon)
    st.markdown("\n".join(f"- {reason}" for reason in reasons).replace("$", r"\$"))
    st.caption(t("disclaimer"))
    st.caption(t("not_validated"))
    _checks(a)
    if a.period.notes:
        with st.expander(t("notes")):
            for note in a.period.notes:
                st.write(harmless(f"- {translate(note, s.language)}"))


def _checks(a, energy: bool = False) -> None:
    """Show the warnings, and name the checks that were not done."""
    s = st.session_state
    unchecked = [t(key) for key, value in (
        ("fit_unknown", all(x.roof_width_m and x.roof_length_m for x in a.project.surfaces)),
        ("fuse_unknown", energy or a.project.main_fuse_kw),
        ("no_terrain", a.project.horizon_deg is not None)) if not value]
    if a.warnings or unchecked:
        st.write(f"**{t('warnings')}**")
        for warning in a.warnings:
            st.warning(harmless(translate(warning, s.language)))
        for line in unchecked:
            st.info(line)


def _numbers(numbers: dict[str, str], group: str) -> None:
    names = [n for n in GROUPS[group] if n in numbers]
    for start in range(0, len(names), 3):
        for column, name in zip(st.columns(3), names[start:start + 3]):
            column.metric(t(f"number_{name}"), numbers[name].replace("$", r"\$"))


def _period(a) -> None:
    language = st.session_state.language
    st.write(f"**{t('chart_period')}**")
    local = a.period.frame.index.tz_convert(a.period.timezone)
    first, last = local[0].date(), local[-1].date()
    left, right = st.columns(2)
    summer = min(max(dt.date(last.year, 6, 16), first), last)
    day = left.date_input(t("first_day"), summer, min_value=first, max_value=last)
    week = right.radio(t("chart_period"), [True, False], horizontal=True,
                       format_func=label_of(lambda x: "one_week" if x else "one_day"),
                       label_visibility="hidden")
    figure, table = charts.period_chart(a, day, 7 if week else 1, language)
    st.plotly_chart(figure, theme=None, width="stretch", config={"displayModeBar": False})
    if t("cloud_cover") in table:
        cover = table[t("cloud_cover")].mean()
        st.caption(f"{t('cloud_cover')}: {cover:.0f}")
    with st.expander(t("table")):
        st.dataframe(table, width="stretch")


def _suggestion(a) -> None:
    """Offer to look for a better direction and pitch (PR-6)."""
    s = st.session_state
    if not _turnable(a):
        return  # the direction of every surface follows from the house
    st.write(f"**{t('suggest_title')}**")
    st.caption(t("suggest_note"))
    job = s.get("suggest_job")
    if job is not None and s.suggest_for is a:
        if job.running:
            _suggest_progress()
        elif job.error is not None:
            st.info(t("cancelled") if job.cancelled else explain(job.error))
        else:
            currency = a.project.finance.currency
            for surface, best in zip(_turnable(a).values(), job.result):
                st.success(t(
                    "suggest_result", name=surface.name, azimuth=f"{best.azimuth_deg:g}",
                    tilt=f"{best.tilt_deg:g}", best=money(best.saving, currency, s.language),
                    now=money(best.saving_now, currency, s.language)).replace("$", r"\$"))
            return
    if job is None or s.suggest_for is not a or not job.running:
        st.button(t("suggest_start"), on_click=_start_suggestion, args=(a,))


def _turnable(a) -> dict:
    return {i: s for i, s in enumerate(a.project.surfaces) if can_turn(s)}


def _start_suggestion(a) -> None:
    numbers = list(_turnable(a))

    def work(progress):
        return [best_direction(a, number, lambda share, step, i=i: progress(
            (i + share) / len(numbers), step)) for i, number in enumerate(numbers)]

    st.session_state.suggest_job, st.session_state.suggest_for = Job(work), a


@st.fragment(run_every=0.5)
def _suggest_progress() -> None:
    job = st.session_state.suggest_job
    if not job.running:
        st.rerun()
    st.progress(job.share, t(f"running_{job.step}" if job.step else "running_wait"))
    st.button(t("cancel"), on_click=job.cancel, key="cancel_suggestion")


def _hours(a) -> bytes:
    def write(path):
        if isinstance(a, Simulated):
            write_production(a.project, a.production, path)
        else:
            write_hours(a, path)
        return path.read_bytes()

    return with_file(b"", "hours.csv", write)


@st.fragment(run_every=0.5)
def _progress() -> None:
    s = st.session_state
    if s.job is None or not s.job.running:
        st.rerun()
    step = s.job.step
    st.progress(s.job.share, t(f"running_{step}" if step else "running_wait"))
    st.button(t("cancel"), on_click=s.job.cancel)


def _bill_instead(label: str, **changes) -> None:
    """Offer to go on with the price on the bill, and ask for it if it is not known."""
    s = st.session_state

    def change():
        for name, value in ({"prices": "bill"} | changes).items():
            setattr(s.settings, name, value)
        if s.project.tariff.energy_price_per_kwh is None:
            s.page, s.step = "setup", USE_STEP
        else:
            calculate()

    st.button(t(label), on_click=change, type="primary")
    if s.project.tariff.energy_price_per_kwh is None:
        st.caption(t("bill_price_needed"))


def _failure() -> None:
    """Say what went wrong, and offer the ways around it."""
    s = st.session_state
    error = s.failure

    def around(label, **changes):
        def change():
            for name, value in changes.items():
                setattr(s.settings, name, value)
            calculate()

        st.button(t(label), on_click=change, type="primary")

    if type(error).__name__ == "Cancelled":
        st.info(t("cancelled"))
        st.button(t("recalculate"), on_click=calculate, type="primary")
        return
    st.error(t("failed"))
    key = error.args[0].key if error.args and isinstance(error.args[0], Message) else ""
    if isinstance(error, WeatherGapError):
        st.write(harmless(translate(Message("error_gaps"), s.language)))
        st.write(f"{t('gaps_longest')}:")
        longest = sorted(error.gaps, key=lambda g: -g.hours)[:5]
        starts = to_local(pd.DatetimeIndex([g.start for g in longest]), s.project.location)
        for gap, start in zip(longest, starts):
            st.write("- " + t("gap_line", hours=gap.hours, start=f"{start:%Y-%m-%d %H:%M}"))
        around("fill_gaps", accept_gaps=True)
    elif isinstance(error, HorizonError):
        st.write(explain(error))
        other = "copernicus" if s.settings.terrain == "pvgis" else "pvgis"
        around(f"use_terrain_{other}", terrain=other)
        around("skip_terrain", terrain="none")
    elif key == "error_pvgis" and s.settings.weather == "pvgis":
        st.write(explain(error))
        terrain = "copernicus" if s.settings.terrain == "pvgis" else s.settings.terrain
        around("use_open_meteo", weather="open-meteo", terrain=terrain)
    elif isinstance(error, RecentError):
        st.write(explain(error))
        last_full = dt.date.today().year - 1
        if s.project.price_year > last_full and s.project.household.meter is None:
            def earlier():
                edit("price_year", last_full)
                calculate()

            st.button(t("use_year_before", year=str(last_full)), on_click=earlier, type="primary")
        if price_choice() == "bill":
            around("skip_recent", recent=False)
        else:  # market prices need the sun of the same hours
            _bill_instead("skip_recent", recent=False)
    elif key == "error_same_period":
        st.write(explain(error))
        around("use_recent", recent=True)
        _bill_instead("use_bill_price")
    elif isinstance(error, PriceError) and price_choice() != "bill":
        st.write(explain(error))
        _bill_instead("use_bill_price")
    elif isinstance(error, (ValueError, RuntimeError)):
        st.write(explain(error))
    else:
        st.write(t("unexpected", error=f"{type(error).__name__}: {error}"))
    st.button(t("recalculate"), on_click=calculate)
    with st.expander(t("data_sources")):
        setting(st.radio, "terrain", t("use_terrain"), options=TERRAIN,
            format_func=label_of("terrain_{}".format))
        setting(st.checkbox, "recent", t("use_recent"))
