import threading
from dataclasses import replace

import pytest
import requests

from pvviability import places
from pvviability.jobs import Job
from pvviability.library import find_panels, get_panel, read_panel, write_panel
from pvviability.places import PlaceError, search
from pvviability.project import (
    Household, Location, Panel, Project, ProjectError, Surface, check_project,
    load_project, save_project)
from pvviability.storage import FileExists, LocalStore, duplicate

PROJECT = Project("My häuschen / 1", Location(59.33, 18.07),
                  (Surface("South", 35, 180, panel_count=20),),
                  household=Household(yearly_kwh=5000))


def test_save_open_duplicate_delete(tmp_path):
    store = LocalStore(tmp_path / "projects")
    assert store.names() == []
    store.save(PROJECT)
    copy = duplicate(PROJECT, store.names())
    store.save(copy)
    store.save(duplicate(PROJECT, store.names()))
    assert store.names() == ["My häuschen / 1", "My häuschen / 1 (copy 2)",
                             "My häuschen / 1 (copy)"]
    assert store.load(PROJECT.name) == PROJECT and store.load(copy.name) == copy
    store.save(PROJECT)  # saving again replaces the file
    assert len(store.names()) == 3
    store.delete(copy.name)
    assert copy.name not in store.names()
    with pytest.raises(ProjectError, match="copy"):
        store.load(copy.name)


def test_other_files_in_the_folder_are_left_alone(tmp_path):
    (tmp_path / "notes.json").write_text("[1, 2]")
    store = LocalStore(tmp_path)
    store.save(PROJECT)
    assert store.names() == [PROJECT.name] and (tmp_path / "notes.json").exists()


def test_save_under_a_chosen_file_name(tmp_path):
    store = LocalStore(tmp_path)
    assert store.save(PROJECT, "house") == tmp_path / "house.json"
    assert store.save(PROJECT, "barn.json") == tmp_path / "barn.json"
    assert not list(tmp_path.glob("*.tmp"))
    assert load_project(tmp_path / "house.json") == PROJECT
    # Two files with one project name can still be told apart.
    assert store.names() == [f"{PROJECT.name} (barn.json)", f"{PROJECT.name} (house.json)"]
    store.delete(f"{PROJECT.name} (barn.json)")
    assert store.names() == [PROJECT.name]


@pytest.mark.parametrize("old", ("a project", "notes"))
def test_nothing_is_replaced_without_a_yes(tmp_path, old):
    store, file = LocalStore(tmp_path), tmp_path / "house.json"
    if old == "notes":
        file.write_text("my notes")
    else:
        store.save(replace(PROJECT, name="Other"), "house")
    before = file.read_bytes()
    with pytest.raises(FileExists) as e:
        store.save(PROJECT, "house")
    assert "house.json" in str(e.value) and file.read_bytes() == before
    store.save(PROJECT, "house", replace=True)
    assert load_project(file) == PROJECT


@pytest.mark.parametrize("name", ("../house", "a/b", "a\\b", "what?", " ", "."))
def test_file_names_cannot_leave_the_folder(tmp_path, name):
    folder = tmp_path / "projects"
    with pytest.raises(ProjectError):
        LocalStore(folder).save(PROJECT, name)
    assert not list(tmp_path.rglob("*.json"))


def test_a_folder_that_cannot_be_written_to(tmp_path):
    blocked = tmp_path / "file"
    blocked.write_text("not a folder")
    with pytest.raises(ProjectError, match="could not be saved"):
        LocalStore(blocked).save(PROJECT)
    assert LocalStore(blocked).names() == []


def test_the_folder_is_remembered(tmp_path, monkeypatch):
    pytest.importorskip("streamlit")
    from pvviability.app import folders

    monkeypatch.setenv("PVVIABILITY_DATA", str(tmp_path / "projects"))
    other = tmp_path / "my projects"
    other.mkdir()
    assert folders.last_folder() == tmp_path / "projects"
    folders.remember(other)
    assert folders.last_folder() == other
    other.rmdir()
    assert folders.last_folder() == tmp_path / "projects"
    (tmp_path / "settings.json").write_text("{ damaged")
    assert folders.last_folder() == tmp_path / "projects"


@pytest.mark.parametrize("address, own", [
    ("localhost", True), ("127.0.0.1", True), ("::1", True), ("0.0.0.0", False), (None, False)])
def test_other_computers_cannot_choose_folders(monkeypatch, address, own):
    """Without an address, Streamlit answers everybody."""
    pytest.importorskip("streamlit")
    from pvviability.app import folders

    monkeypatch.setattr(folders.st, "get_option", lambda name: address)
    assert folders.own_computer() is own


def test_folder_window(tmp_path, monkeypatch):
    pytest.importorskip("streamlit")
    import subprocess

    from pvviability.app import folders

    def answer(code, out):
        monkeypatch.setattr(folders.subprocess, "run", lambda command, **options:
                            subprocess.CompletedProcess(command, code, out, ""))

    answer(0, str(tmp_path) + "\n")
    assert folders.pick_folder(tmp_path) == tmp_path
    answer(0, "\n")  # the user pressed Cancel
    assert folders.pick_folder(tmp_path) is None
    answer(1, "")     # no window can be shown
    with pytest.raises(folders.NoWindow):
        folders.pick_folder(tmp_path)


def test_job_reports_progress_and_result():
    job = Job(lambda progress: (progress(0.5, "half"), 42)[1])
    job.wait(5)
    assert (job.result, job.share, job.step, job.running) == (42, 0.5, "half", False)


def test_job_can_be_cancelled():
    started, go_on = threading.Event(), threading.Event()

    def work(progress):
        progress(0.1, "first")
        started.set()
        go_on.wait(5)
        progress(0.2, "second")
        return "finished"

    job = Job(work)
    started.wait(5)
    job.cancel()
    go_on.set()
    job.wait(5)
    assert job.cancelled and job.result is None and job.step == "first"


def test_job_keeps_the_error():
    job = Job(lambda progress: 1 / 0)
    job.wait(5)
    assert isinstance(job.error, ZeroDivisionError) and not job.cancelled


def test_address_search(monkeypatch):
    monkeypatch.setattr(places, "PAUSE_S", 0)
    sent = []

    class Reply:
        def raise_for_status(self):
            pass

        def json(self):
            return [{"display_name": "Sergels torg", "lat": "59.332", "lon": "18.064"}]

    def get(url, params, headers, timeout):
        sent.append((params, headers))
        return Reply()

    [place] = search("Sergels torg", "sv", get)
    assert (place.latitude, place.longitude) == (59.332, 18.064)
    assert sent[0][0]["q"] == "Sergels torg" and "@" not in str(sent)
    assert search("  ", get=get) == [] and len(sent) == 1

    def offline(*args, **kw):
        raise requests.ConnectionError

    with pytest.raises(PlaceError, match="coordinates"):
        search("x", get=offline)


def test_panel_library(tmp_path):
    names = find_panels("sunpower x22")
    assert names and all("sunpower" in n.lower() for n in names)
    for name in [*names[:5], *find_panels("typical")]:
        panel = get_panel(name)
        check_project(Project("t", Location(59, 18), (Surface("s", 30, 180, 5),), panel=panel))
        assert 10 < panel.efficiency_pct < 25 and panel.length_m >= panel.width_m
    f = tmp_path / "panel.json"
    f.write_text(write_panel(Panel(power_w=455)))
    assert read_panel(f) == Panel(power_w=455)
    f.write_text('{"watts": 3}')
    with pytest.raises(ProjectError, match="watts"):
        read_panel(f)


def test_saving_again_uses_exactly_the_file_that_was_opened(tmp_path):
    """The names of two files may differ only in a space, which new names cannot have."""
    save_project(replace(PROJECT, name="Neighbour"), tmp_path / "house.json")
    save_project(replace(PROJECT, name="Mine"), tmp_path / "house .json")
    store = LocalStore(tmp_path)
    mine = store.file_of("Mine")
    assert store.save(replace(PROJECT, name="Mine"), mine) == mine
    assert sorted(store.names()) == ["Mine", "Neighbour"]


def test_saving_leaves_other_files_alone(tmp_path):
    (tmp_path / "notes.tmp").write_text("important")
    LocalStore(tmp_path).save(PROJECT, "notes")
    assert (tmp_path / "notes.tmp").read_text() == "important"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["notes.json", "notes.tmp"]


def test_a_chosen_folder_that_is_gone_is_not_made_again(tmp_path):
    """It may have been on a memory stick, and the file would land on the computer instead."""
    with pytest.raises(ProjectError, match="no folder"):
        LocalStore(tmp_path / "stick", create=False).save(PROJECT)
    assert not (tmp_path / "stick").exists()
    assert LocalStore(tmp_path / "standard").save(PROJECT).exists()
