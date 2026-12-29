from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pytest
from openpyxl import load_workbook

from pvviability.economics import cash_flow, internal_rate_of_return, payback_years, subsidy
from pvviability.project import (
    Battery, Finance, Household, Inverter, Location, Panel, Project, Surface)
from pvviability.rules import load_rules
from pvviability.value import YearlyValue

RULES = load_rules("SE")
SHEET = Path(__file__).parents[1] / "validation" / "economics_cases.xlsx"
PROJECT = Project("Test", Location(59.33, 18.07), (Surface("S", 35, 180, panel_count=20),),
                  panel=Panel(first_year_loss_pct=0, yearly_loss_pct=0),
                  household=Household(yearly_kwh=8000), finance=Finance(installed_cost=150_000))


def table(**values):
    """Stands in for the energy calculation: the same amounts, in proportion to production."""
    def read(production, use, health):
        shape = np.broadcast_shapes(np.shape(production), np.shape(use), np.shape(health))
        zero = np.zeros(shape)
        return YearlyValue(**{f.name: values.get(f.name, 0) * np.broadcast_to(production, shape)
                              + zero for f in fields(YearlyValue)})
    return read


def spreadsheet():
    return [(sheet.title, {row[0].value: row[1].value for row in sheet["A1:B27"] if row[0].value})
            for sheet in load_workbook(SHEET, data_only=True)]


@pytest.mark.parametrize("name, case", spreadsheet())
def test_va8_against_an_independent_spreadsheet(name, case):
    battery = Battery(life_years=case["Battery life"]) if case["Battery life"] else None
    finance = Finance(
        installed_cost=case["Installed cost"], battery_cost=case["Battery cost"],
        other_costs=case["Other costs"], deduction_persons=case["Persons"], years=case["Years"],
        discount_rate_pct=100 * case["Discount rate"], removal_cost=case["Removal"],
        purchase_growth_pct=100 * case["Purchase growth"],
        export_growth_pct=100 * case["Export growth"], cost_growth_pct=100 * case["Cost growth"],
        maintenance_pct=100 * case["Maintenance share"], yearly_costs=case["Yearly costs"],
        inverter_replacement_year=case["Inverter year"],
        inverter_replacement_cost=case["Inverter cost"],
        battery_replacement_cost=case["Battery replacement"])
    flow = cash_flow(
        replace(PROJECT, battery=battery, finance=finance),
        table(cost_without=case["Purchase saving, year 1"],
              export_income=case["Export income, year 1"],
              produced_kwh=case["Production, every year"]), RULES, 1.0)
    limit = 0.001  # 0.1%, from the specification
    assert flow.net_present_value[0] == pytest.approx(case["net_present_value"], rel=limit)
    assert flow.internal_rate_of_return() == pytest.approx(
        case["internal_rate_of_return"], rel=limit)
    assert flow.payback_years() == pytest.approx(case["payback"], rel=limit)
    assert flow.cost_per_kwh[0] == pytest.approx(case["cost_per_kwh"], rel=limit)
    if case["last_discounted_sum"] < 0:
        assert flow.payback_years(discounted=True) is None
    else:
        assert flow.payback_years(discounted=True) == pytest.approx(
            case["discounted_payback"], rel=limit)


def test_deduction():
    def amount(cost, battery=0.0, **changes):
        finance = replace(PROJECT.finance, **changes)
        return float(subsidy(replace(PROJECT, finance=finance), RULES, cost, battery))

    assert amount(100_000) == pytest.approx(14_550)
    assert amount(100_000, 50_000) == pytest.approx(14_550 + 24_250)
    assert amount(100_000, 100_000) == 50_000  # one person
    assert amount(100_000, 100_000, deduction_persons=2) == pytest.approx(63_050)
    assert amount(100_000, 100_000, subsidy=1000.0) == 1000
    assert float(subsidy(PROJECT, None, 100_000, 0.0)) == 0  # no rules for this country


def test_ageing_lowers_every_year():
    aged = replace(PROJECT, panel=Panel(first_year_loss_pct=1, yearly_loss_pct=0.4))
    flow = cash_flow(aged, table(produced_kwh=1000), RULES, 1.0)
    assert flow.produced_kwh[0, [0, 1, 2, 25]] == pytest.approx([0, 990, 986, 894])


def test_worn_battery_is_replaced_at_the_end_of_its_life():
    seen = []

    def read(production, use, health):
        seen.append(np.broadcast_to(health, np.shape(production)))
        return table(cycles=250)(production, use, health)

    battery = Battery(life_years=10, yearly_fade_pct=1, fade_per_cycle_pct=0.004)
    project = replace(PROJECT, battery=battery, inverter=Inverter(ac_rating_kw=5),
                      finance=Finance(installed_cost=100_000, battery_cost=50_000,
                                      maintenance_pct=0, cost_growth_pct=0,
                                      inverter_replacement_cost=0))
    flow = cash_flow(project, read, RULES, 1.0)
    health = seen[-1][0]
    assert health[[0, 1, 9, 10, 11]] == pytest.approx([1, 0.98, 0.82, 1, 0.98])
    assert np.flatnonzero(flow.costs[0]).tolist() == [0, 10, 20]


def test_flows_without_an_answer():
    assert internal_rate_of_return(np.array([-100.0, 10, 10])) is None  # worse than -50%
    assert internal_rate_of_return(np.array([-100.0, -1, -1])) is None
    assert payback_years(np.array([-100.0, 10, 10])) is None
    assert payback_years(np.array([-100.0, 50, 100])) == pytest.approx(1.5)
    # Paid back once, then negative again because of a replacement.
    assert payback_years(np.array([-100.0, 110, -50, 80])) == pytest.approx(2.5)


def test_cost_per_kwh_against_the_textbook_formula():
    """VA-7 in advance: PVGIS spreads the cost as a loan and adds 2% maintenance a year."""
    from compare import cost_per_kwh

    ref = {"site": "Stockholm", "tilt_deg": 35, "azimuth_deg": 180, "kwh_month": [80.0] * 12,
           "price": {"systemcost": 15000, "interest": 4, "lifetime": 25}, "cost_per_kwh": 1.0}
    per_year = 0.04 / (1 - 1.04 ** -25)
    assert cost_per_kwh(ref)[0] == pytest.approx(15000 * (per_year + 0.02) / 960)
