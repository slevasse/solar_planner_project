from dataclasses import replace

import pytest

from pvviability.project import (
    Battery, Finance, Household, Location, MeterData, PeakFee, Project, ProjectError, Surface,
    Tariff, Uncertainty, check_project, load_project, save_project)

BASE = Project("Test", Location(59.33, 18.07), (Surface("South", 35, 180, panel_count=20),))
FULL = replace(
    BASE, household=Household(yearly_kwh=12000, heating_kwh=6000, main_fuse_a=16),
    battery=Battery(), tariff=Tariff(contract="hourly", energy_price_per_kwh=1.1,
                                     peak_fees=(PeakFee(45.0, months=(11, 12, 1, 2, 3)),)),
    finance=Finance(installed_cost=150_000, battery_cost=60_000))


def test_full_project_survives_saving(tmp_path):
    project = replace(FULL, household=replace(
        FULL.household, meter=MeterData("2025-01-01T00:00:00+00:00", 60, (0.5, 0.25))))
    save_project(project, tmp_path / "p.json")
    loaded = load_project(tmp_path / "p.json")
    assert loaded == project
    assert loaded.source_of("household.yearly_kwh") == "user"
    assert loaded.source_of("finance.discount_rate_pct") == "default"
    assert loaded.source_of("tariff.grid_fee_per_kwh") == "default"


def test_new_sections_are_optional(tmp_path):
    save_project(BASE, tmp_path / "p.json")
    loaded = load_project(tmp_path / "p.json")
    assert loaded == BASE and loaded.battery is None and loaded.finance is None


@pytest.mark.parametrize("section, change, message", [
    ("household", {"yearly_kwh": -1}, "yearly_kwh"),
    ("household", {"heating_kwh": 13000}, "heating_kwh"),
    ("household", {"yearly_kwh": None}, "yearly_kwh"),
    ("household", {"ev_start_hour": 24}, "ev_start_hour"),
    ("battery", {"usable_kwh": 0}, "usable_kwh"),
    ("battery", {"round_trip_efficiency_pct": 101}, "round_trip_efficiency_pct"),
    ("battery", {"min_charge_pct": 100}, "min_charge_pct"),
    ("tariff", {"contract": "yearly"}, "contract"),
    ("tariff", {"energy_price_per_kwh": -0.1}, "energy_price_per_kwh"),
    ("tariff", {"peak_fees": (PeakFee(45.0, months=(13,)),)}, "months"),
    ("tariff", {"peak_fees": (PeakFee(45.0, first_hour=20, last_hour=7),)}, "last_hour"),
    ("finance", {"installed_cost": 0}, "installed_cost"),
    ("finance", {"start_date": "next year"}, "start_date"),
    ("finance", {"years": 0}, "years"),
    ("uncertainty", {"outcomes": 10}, "outcomes"),
])
def test_impossible_values_are_rejected(section, change, message):
    project = replace(FULL, **{section: replace(getattr(FULL, section), **change)})
    with pytest.raises(ProjectError, match=message):
        check_project(project)


def test_unknown_field_in_a_peak_fee(tmp_path):
    f = tmp_path / "p.json"
    save_project(FULL, f)
    f.write_text(f.read_text(encoding="utf-8").replace('"peaks"', '"tops"'), encoding="utf-8")
    with pytest.raises(ProjectError, match=r"tariff.peak_fees\[0\]"):
        load_project(f)


def test_fuse_warning():
    # 20 panels give 7.3 kW AC, or 10.6 A on three phases at 400 V.
    assert not any("fuse" in w for w in check_project(FULL))
    small = replace(FULL, household=replace(FULL.household, main_fuse_a=10))
    [warning] = [w for w in check_project(small) if "fuse" in w]
    assert "10.6 A" in warning and "electrician" in warning


def test_high_use_without_heating_gives_a_warning():
    plain = replace(FULL, household=Household(yearly_kwh=18000))
    assert any("heating_kwh" in w for w in check_project(plain))
    assert not any("heating_kwh" in w for w in check_project(FULL))


def test_swedish_rules_outside_sweden_give_a_warning():
    munich = replace(FULL, location=Location(48.14, 11.58))
    assert any("Swedish" in w for w in check_project(munich))
    assert not any("Swedish" in w for w in check_project(replace(munich, country="other")))


def test_uncertainty_defaults_follow_the_specification():
    u = Uncertainty()
    assert (u.cost_pct, u.consumption_pct, u.production_pct, u.price_growth_points) == (
        10, 15, 5, 2)
