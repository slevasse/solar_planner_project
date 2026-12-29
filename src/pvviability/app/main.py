"""Draws the page. Streamlit runs this file again after every click."""

from dataclasses import replace
from functools import partial

import streamlit as st

from pvviability.app import advanced, compare, help, result, setup, site
from pvviability.app.state import (
    PAGES, bound, explain, go_to, label_of, new_project, open_project, start_session, store, t,
    with_file)
from pvviability.project import ProjectError, load_project, save_project
from pvviability.storage import duplicate
from pvviability.words import LANGUAGES

SHOW = {"setup": setup, "result": result, "site": site, "compare": compare,
        "advanced": advanced, "help": help}

# Streamlit's own colour for help texts is too pale for WCAG 2.2 AA.
READABLE = """<style>
[data-testid=stCaptionContainer] { opacity: 1; }
[data-testid=stCaptionContainer] * { color: #595959; }
</style>"""


def main() -> None:
    st.set_page_config("pvviability", ":material/solar_power:", layout="centered")
    st.html(READABLE)
    start_session()
    with st.sidebar:
        _sidebar()
    SHOW[st.session_state.page].show()


def _sidebar() -> None:
    s = st.session_state
    st.title(t("app_title"))
    bound(st.radio, "page", t("starting_page"), s.page, go_to, options=PAGES,
          format_func=label_of("page_{}".format), label_visibility="collapsed")
    st.divider()
    _projects()
    st.divider()
    bound(st.selectbox, "language", t("language"), s.language,
          lambda new: s.update(language=new), options=list(LANGUAGES),
          format_func=LANGUAGES.get)


def _projects() -> None:
    s, saved = st.session_state, store()
    bound(st.text_input, "name", t("project_name"), s.project.name,
          lambda new: s.update(project=_renamed(new)))
    names = saved.names()
    left, right = st.columns(2)
    if left.button(t("save"), width="stretch"):
        try:
            saved.save(s.project)
            st.success(t("saved"))
            names = saved.names()
        except (ProjectError, OSError) as e:
            st.error(explain(e))
    right.button(t("duplicate"), width="stretch",
                 on_click=lambda: s.update(project=duplicate(s.project, names, t("copy"))))
    if names:
        chosen = st.selectbox(t("open_saved"), names, index=None, placeholder="")
        left, right = st.columns(2)
        left.button(t("open"), disabled=chosen is None, width="stretch",
                    on_click=lambda: open_project(saved.load(chosen)))
        with right.popover(t("delete"), disabled=chosen is None, width="stretch"):
            st.button(t("delete_sure", name=chosen or ""), on_click=lambda: saved.delete(chosen))
    st.button(t("new_project"), width="stretch",
              on_click=lambda: open_project(new_project(t("my_home"))))
    st.download_button(t("download_project"), partial(_as_file, s.project),
                       f"{s.project.name or 'project'}.json", "application/json",
                       width="stretch")
    with st.expander(t("upload_project")):
        file = st.file_uploader(t("upload_project"), type=["json"], key=f"upload{s.opened}",
                                label_visibility="collapsed")
    if file is not None:
        try:
            project = with_file(file.getvalue(), file.name, load_project)
        except ProjectError as e:
            st.error(t("replace_failed", reason=explain(e)))
        else:
            open_project(project)
            st.rerun()


def _renamed(name: str):
    return replace(st.session_state.project, name=name)


def _as_file(project) -> bytes:
    def write(path):
        save_project(project, path)
        return path.read_bytes()

    return with_file(b"", "project.json", write)


main()
