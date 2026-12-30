"""Draws the page. Streamlit runs this file again after every click."""

from dataclasses import replace
from functools import partial

import streamlit as st

from pvviability.app import advanced, compare, folders, help, result, setup, site
from pvviability.app.state import (
    PAGES, bound, explain, go_to, label_of, new_project, open_project, start_session, store, t,
    use_folder, with_file)
from pvviability.project import ProjectError, load_project, save_project
from pvviability.storage import FileExists, duplicate
from pvviability.words import LANGUAGES

SHOW = {"setup": setup, "result": result, "site": site, "compare": compare,
        "advanced": advanced, "help": help}

# Streamlit's own colour for help texts is too pale for WCAG 2.2 AA.
READABLE = """<style>
[data-testid=stCaptionContainer] { opacity: 1; }
[data-testid=stCaptionContainer] * { color: #595959; }
</style>"""


def main() -> None:
    start_session()
    s = st.session_state
    drawing = s.page == "setup" and s.step in setup.WIDE_STEPS
    st.set_page_config("pvviability", ":material/solar_power:",
                       layout="wide" if drawing else "centered")
    st.html(READABLE)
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
          lambda new: s.update(project=_renamed(new), file=None))  # the old one stays
    names = saved.names()
    left, right = st.columns(2)
    left.button(t("save"), width="stretch", on_click=_save)
    right.button(t("duplicate"), width="stretch", on_click=lambda: s.update(
        project=duplicate(s.project, names, t("copy")), file=None))
    own = folders.own_computer()
    if own:
        with st.popover(t("save_as"), width="stretch"):
            _folder("save_folder")
            name = st.text_input(t("file_name"), s.file.stem if s.file else s.project.name,
                                 key=f"file_name{s.opened}{s.file}")
            st.button(t("save_here"), type="primary", on_click=_save, args=(name,))
    _saved_or_not()
    if names:
        chosen = st.selectbox(t("open_saved"), names, index=None, placeholder="")
        left, right = st.columns(2)
        left.button(t("open"), disabled=chosen is None, width="stretch",
                    on_click=lambda: open_project(saved.load(chosen), saved.file_of(chosen)))
        with right.popover(t("delete"), disabled=chosen is None, width="stretch"):
            st.button(t("delete_sure", name=chosen or ""), on_click=_delete, args=(chosen,))
    if own:
        with st.popover(t("open_elsewhere"), width="stretch"):
            _folder("open_folder")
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


def _save(filename: str | None = None, replace_file: bool = False) -> None:
    """Save the project where it came from, or under a file name that the user chose."""
    s, saved = st.session_state, store()
    s.save_note, s.save_failed, s.save_again = None, None, None
    own_file = s.file is not None and (filename is None or saved.same_file(s.file, filename))
    if own_file:
        filename, replace_file = s.file.name, True
    elif filename is None and (old := saved.file_of(s.project.name)) is not None:
        filename = old.name  # another project has this name, so ask first
    try:
        s.file = saved.save(s.project, filename, replace_file)
        s.save_note = t("saved_as", file=str(s.file)) if folders.own_computer() else t("saved")
    except FileExists as e:
        s.save_failed, s.save_again = explain(e), filename
    except ProjectError as e:
        s.save_failed = explain(e)


def _saved_or_not() -> None:
    """Say once how the last save went."""
    s = st.session_state
    if s.get("save_note"):
        st.success(s.save_note)
        s.save_note = None
    if s.get("save_failed"):
        st.error(s.save_failed)
        if s.get("save_again"):
            name = s.save_again if s.save_again.endswith(".json") else f"{s.save_again}.json"
            st.button(t("replace_file", name=name), on_click=_save, args=(s.save_again, True))
        s.save_failed = None


def _delete(name: str) -> None:
    s, saved = st.session_state, store()
    if saved.file_of(name) == s.file:
        s.file = None
    saved.delete(name)


def _folder(key: str) -> None:
    """Let the user type a folder or choose it in a window (IN-22)."""
    s = st.session_state
    bound(st.text_input, key, t(key), str(s.folder), lambda new: use_folder(new))
    if s.get("folder_error"):
        st.error(s.folder_error)
    left, right = st.columns(2)
    left.button(t("choose_folder"), key=f"choose {key}", width="stretch", on_click=_pick_folder)
    right.button(t("standard_folder"), key=f"standard {key}", width="stretch",
                 on_click=lambda: use_folder(folders.standard_folder()))


def _pick_folder() -> None:
    s = st.session_state
    try:
        if (chosen := folders.pick_folder(s.folder)) is not None:
            use_folder(chosen)
    except folders.NoWindow:
        s.folder_error = t("error_no_window")


def _renamed(name: str):
    return replace(st.session_state.project, name=name)


def _as_file(project) -> bytes:
    def write(path):
        save_project(project, path)
        return path.read_bytes()

    return with_file(b"", "project.json", write)


main()
