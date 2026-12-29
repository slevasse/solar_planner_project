import threading

import pytest
import requests

from pvviability import places
from pvviability.jobs import Job
from pvviability.library import find_panels, get_panel, read_panel, write_panel
from pvviability.places import PlaceError, search
from pvviability.project import (
    Household, Location, Panel, Project, ProjectError, Surface, check_project)
from pvviability.storage import LocalStore, duplicate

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
