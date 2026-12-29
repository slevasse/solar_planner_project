"""VA-1 and VA-2: the tool against recorded PVGIS results, with matching settings."""

import pytest
from compare import compare, recorded

NAMES = list(recorded())
if not NAMES:
    pytest.skip("no PVGIS reference data yet: run validation/record_pvgis.py",
                allow_module_level=True)


@pytest.fixture(scope="module", params=NAMES)
def case(request):
    return compare(request.param)


def test_all_cases_are_recorded():
    assert sum(n.startswith("hourly_tool") for n in NAMES) == 35
    assert sum(n.startswith("grid_tool") for n in NAMES) == 4


def test_va1_sunlight(case):
    if case.name.startswith("grid_tool"):
        pytest.skip("VA-1 is defined against PVGIS hourly data")
    assert case.tool_poa_year == pytest.approx(case.pvgis_poa_year, rel=0.02)


def test_va2_production(case):
    assert case.tool_kwh_year == pytest.approx(case.pvgis_kwh_year, rel=0.03)
    assert max(case.month_errors()) <= 1
