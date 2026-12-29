"""Up to four saved designs side by side (VI-13)."""

from functools import partial

import pandas as pd
import streamlit as st

from .. import charts
from ..analysis import analyse
from ..figures import GROUPS, key_numbers
from ..jobs import Job
from ..report import report_html
from .result import plot
from .state import explain, make_sources, store, t

MOST = 4


def show() -> None:
    s = st.session_state
    st.header(t("page_compare"))
    names = store().names()
    if len(names) < 2:
        st.info(t("compare_none"))
        return
    chosen = st.multiselect(t("compare_pick"), names, max_selections=MOST)
    if st.button(t("calculate"), type="primary",
                 disabled=len(chosen) < 2 or s.get("compare_job") is not None):
        _start(chosen)
    if s.get("compare_job") is not None:
        _progress()
        return
    if s.get("compare_error"):
        st.error(s.compare_error)
    if not s.compared:
        return

    analyses = list(s.compared.values())
    numbers = {name: key_numbers(a, s.language) for name, a in s.compared.items()}
    table = pd.DataFrame({name: [
        t(a.verdict.kind), *(numbers[name].get(n, "–") for group in GROUPS.values()
                             for n in group)] for name, a in s.compared.items()},
        [t("verdict"), *(t(f"number_{n}") for group in GROUPS.values() for n in group)])
    st.table(table.replace(r"\$", r"\\$", regex=True))
    plot(t("npv"), charts.compare_chart(analyses, s.language), t("compare_range"))
    st.caption(t("compare_nothing"))
    st.download_button(t("download_report"), partial(report_html, analyses, s.language),
                       "pvviability.html", "text/html")


def _start(names: list[str]) -> None:
    s = st.session_state
    settings, saved = s.settings, store()
    projects = [saved.load(name) for name in names]

    def work(progress):
        results = {}
        for i, project in enumerate(projects):
            def part(share, step, i=i):
                progress((i + share) / len(projects), step)

            results[project.name] = analyse(
                project, make_sources(project, settings),
                (settings.first_year, settings.last_year), settings.accept_gaps, progress=part)
        return results

    s.compared, s.compare_error, s.compare_job = {}, None, Job(work)


@st.fragment(run_every=0.5)
def _progress() -> None:
    s = st.session_state
    job = s.compare_job
    if job is None or not job.running:
        if job is not None:
            s.compared = job.result or {}
            s.compare_error = t("cancelled") if job.cancelled else (
                explain(job.error) if job.error else None)
            s.compare_job = None
        st.rerun()
    st.progress(job.share, t(f"running_{job.step}" if job.step else "running_wait"))
    st.button(t("cancel"), on_click=job.cancel, key="cancel_compare")
