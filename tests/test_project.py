import dataclasses
import json
from pathlib import Path

import pytest

from pvviability.project import (
    Finance, Household, Inverter, Location, Losses, Panel, Project, ProjectError, Surface,
    check_project, load_project, save_project)

EXAMPLE = Path(__file__).parents[1] / "examples" / "stockholm.json"
RAW = {
    "name": "Test", "location": {"latitude": 59.33, "longitude": 18.07},
    "surfaces": [{"name": "Roof", "tilt_deg": 35, "azimuth_deg": 180, "panel_count": 20}]}


def make(**surface):
    values = {"name": "Roof", "tilt_deg": 35, "azimuth_deg": 180, "panel_count": 20} | surface
    return Project("Test", Location(59.33, 18.07), (Surface(**values),))


def load_raw(tmp_path, **changes):
    f = tmp_path / "raw.json"
    f.write_text(json.dumps(RAW | changes), encoding="utf-8")
    return load_project(f)


def test_defaults():
    p = make()
    assert p.total_kwp == pytest.approx(8.8)
    assert p.ac_rating_kw == pytest.approx(8.8 / 1.2)
    assert p.losses.monthly_pct == (8.0,) * 12


def test_size_given_as_kwp():
    p = make(panel_count=None, kwp=5.0)
    assert check_project(p) == []
    assert p.total_kwp == 5.0


def test_round_trip(tmp_path):
    save_project(make(), tmp_path / "p.json")
    assert load_project(tmp_path / "p.json") == make()


def test_round_trip_keeps_swedish_letters(tmp_path):
    p = dataclasses.replace(make(), name="Malmö")
    save_project(p, tmp_path / "p.json")
    assert load_project(tmp_path / "p.json").name == "Malmö"


@pytest.mark.parametrize("bad", [
    {"tilt_deg": 91}, {"tilt_deg": -1}, {"azimuth_deg": 360},
    {"panel_count": 0}, {"panel_count": None}, {"kwp": 5.0},
    {"tilt_deg": "35"}, {"tilt_deg": float("nan")}, {"panel_count": 2.5},
    {"kwp": 0, "panel_count": None}])
def test_impossible_values_rejected(bad):
    with pytest.raises(ProjectError, match=next(iter(bad))):
        check_project(make(**bad))


@pytest.mark.parametrize("change, field", [
    ({"location": Location(91, 0)}, "latitude"),
    ({"location": Location(0, -181)}, "longitude"),
    ({"surfaces": ()}, "surfaces"),
    ({"panel": Panel(power_w=0)}, "power_w"),
    ({"panel": Panel(noct_c=20)}, "noct_c"),
    ({"inverter": Inverter(ac_rating_kw=0)}, "ac_rating_kw"),
    ({"inverter": Inverter(efficiency_pct=101)}, "efficiency_pct"),
    ({"losses": Losses(dirt_pct=-1)}, "dirt_pct"),
    ({"losses": Losses(cables_pct=60, snow_pct=50)}, "losses")])
def test_impossible_settings_rejected(change, field):
    with pytest.raises(ProjectError, match=field):
        check_project(dataclasses.replace(make(), **change))


def test_north_facing_warns():
    assert any("north" in w for w in check_project(make(azimuth_deg=0)))
    assert any("north" in w for w in check_project(make(azimuth_deg=316)))
    assert check_project(make()) == []
    assert check_project(make(azimuth_deg=0, tilt_deg=5)) == []


def test_unknown_key_is_named(tmp_path):
    f = tmp_path / "p.json"
    save_project(make(), f)
    f.write_text(f.read_text().replace('"tilt_deg"', '"tillt_deg"'))
    with pytest.raises(ProjectError, match="tillt_deg"):
        load_project(f)


def test_missing_required_value_is_named(tmp_path):
    with pytest.raises(ProjectError, match="longitude"):
        load_raw(tmp_path, location={"latitude": 59.33})


@pytest.mark.parametrize("changes, field", [
    ({"surfaces": 3}, "surfaces"), ({"panel": []}, "panel"),
    ({"sources": {"panel.powr_w": "default"}}, "panel.powr_w"),
    ({"sources": {"panel.power_w": "guess"}}, "panel.power_w")])
def test_wrong_structure_is_named(tmp_path, changes, field):
    with pytest.raises(ProjectError, match=field):
        load_raw(tmp_path, **changes)


def test_unreadable_files_are_explained(tmp_path):
    with pytest.raises(ProjectError, match="none.json"):
        load_project(tmp_path / "none.json")
    (tmp_path / "bad.json").write_text("{oops")
    with pytest.raises(ProjectError, match="bad.json"):
        load_project(tmp_path / "bad.json")


def test_value_sources_survive_saving(tmp_path):
    save_project(load_raw(tmp_path, panel={"power_w": 440.0}), tmp_path / "p.json")
    p = load_project(tmp_path / "p.json")
    assert p.source_of("panel.power_w") == "user"  # typed in, though equal to the default
    assert p.source_of("panel.noct_c") == "default"
    assert p.source_of("location.latitude") == "user"


def test_value_sources_of_a_project_built_in_python():
    p = dataclasses.replace(make(), panel=Panel(power_w=400.0))
    assert p.source_of("panel.power_w") == "user"
    assert p.source_of("panel.noct_c") == "default"


def test_example_is_valid():
    p = load_project(EXAMPLE)
    assert check_project(p) == []
    assert p.source_of("losses.snow_pct") == "default"


def test_energy_goal_ignores_money(tmp_path):
    unfinished = dataclasses.replace(
        make(), household=Household(yearly_kwh=-5), finance=Finance(None))
    with pytest.raises(ProjectError):
        check_project(unfinished)
    energy = dataclasses.replace(unfinished, goal="energy")
    assert check_project(energy) == []
    save_project(energy, tmp_path / "energy.json")
    assert load_project(tmp_path / "energy.json") == energy
    with pytest.raises(ProjectError, match="goal"):
        check_project(dataclasses.replace(make(), goal="fame"))
