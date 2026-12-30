"""VA-1 to VA-3, VA-7 and VA-9: the tool against recorded PVGIS results, with matching settings."""

import pytest
from compare import compare, cost_per_kwh, recorded, shading_losses, terrain_production
from record_pvgis import TERRAIN_SITES

ALL = list(recorded())
NAMES = [n for n in ALL if not n.startswith("horizon_tool")]
WITH_HORIZON = [n for n in ALL if n.startswith("horizon_tool")]
if not ALL:
    pytest.skip("no PVGIS reference data yet: run validation/record_pvgis.py",
                allow_module_level=True)


@pytest.fixture(scope="module", params=NAMES)
def case(request):
    return compare(request.param)


def test_all_cases_are_recorded():
    assert sum(n.startswith("hourly_tool") for n in NAMES) == 35
    assert sum(n.startswith("grid_tool") for n in NAMES) == 4
    assert len(WITH_HORIZON) == 35


def test_va1_sunlight(case):
    if case.name.startswith("grid_tool"):
        pytest.skip("VA-1 is defined against PVGIS hourly data")
    assert case.tool_poa_year == pytest.approx(case.pvgis_poa_year, rel=0.02)


def test_va2_production(case):
    assert case.tool_kwh_year == pytest.approx(case.pvgis_kwh_year, rel=0.03)
    assert max(case.month_errors()) <= 1


@pytest.mark.parametrize("name", WITH_HORIZON)
def test_va3_opaque_horizon(name):
    tool, pvgis = shading_losses(name)
    assert tool == pytest.approx(pvgis, abs=0.01)


@pytest.mark.parametrize("name", [n for n in ALL if n.startswith("grid_tool")])
def test_va7_cost_per_kwh(name):
    tool, pvgis = cost_per_kwh(recorded()[name])
    assert tool == pytest.approx(pvgis, rel=0.01)


@pytest.mark.parametrize("site", TERRAIN_SITES)
def test_va9_terrain_of_our_own(site):
    tool, pvgis = terrain_production(site)
    assert tool == pytest.approx(pvgis, rel=0.01)
