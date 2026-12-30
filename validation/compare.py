"""Compare the tool with the recorded PVGIS results.

Run `python validation/compare.py` to print the differences as a table.
"""

import json
from dataclasses import dataclass, fields, replace
from functools import cache
from pathlib import Path

import numpy as np
from record_pvgis import DATA, HOURLY_YEARS, RESULTS, SITES, TERRAIN_SITES

from pvviability.economics import cash_flow
from pvviability.elevation import CopernicusSource
from pvviability.production import simulate
from pvviability.project import Finance, Inverter, Losses, Panel, Project, Surface
from pvviability.value import YearlyValue
from pvviability.weather import PvgisSource, fill_gaps


@dataclass(frozen=True)
class Case:
    name: str
    database: str
    tool_poa_year: float     # kWh/m2
    pvgis_poa_year: float
    tool_kwh_month: tuple[float, ...]
    pvgis_kwh_month: tuple[float, ...]

    @property
    def tool_kwh_year(self) -> float:
        return sum(self.tool_kwh_month)

    @property
    def pvgis_kwh_year(self) -> float:
        return sum(self.pvgis_kwh_month)

    def month_errors(self) -> list[float]:
        """Return each month's difference as a share of its VA-2 limit. Above 1 fails."""
        year = self.pvgis_kwh_year
        return [abs(tool - ref) / (0.005 * year if ref < 0.03 * year else 0.05 * ref)
                for tool, ref in zip(self.tool_kwh_month, self.pvgis_kwh_month, strict=True)]


def recorded(folder: Path = DATA) -> dict[str, dict]:
    path = folder / RESULTS
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _no_download(*_, **__):
    raise ValueError("reference data must be recorded first")


@cache
def _weather(site: str, first: int, last: int, folder: Path):
    data = PvgisSource(folder, _no_download).fetch((SITES | TERRAIN_SITES)[site], first, last)
    return fill_gaps(data.frame, first, last)[0], data.database


def _project(name: str, ref: dict) -> Project:
    """Return a project with the same settings as PVGIS."""
    surface = Surface("Reference", ref["tilt_deg"], ref["azimuth_deg"], kwp=1.0)
    horizon = ref.get("horizon_deg")
    return Project(
        name, SITES[ref["site"]], (surface,),
        panel=Panel(temp_coeff_pct_per_c=-0.3015, noct_c=44.17),
        inverter=Inverter(ac_rating_kw=1000.0, efficiency_pct=100.0),  # so high it never limits
        losses=Losses(cables_pct=14.0, dirt_pct=0.0, snow_pct=0.0, mismatch_pct=0.0),
        horizon_deg=tuple(horizon) if horizon else None)


def _matching_weather(name: str, ref: dict, folder: Path):
    weather, database = _weather(ref["site"], *ref["years"], folder)
    if database != ref["database"]:
        raise ValueError(f"{name}: weather is from {database}, results from {ref['database']}")
    return weather


def compare(name: str, folder: Path = DATA) -> Case:
    """Compare sunlight and production without shade, for VA-1 and VA-2."""
    ref = recorded(folder)[name]
    weather = _matching_weather(name, ref, folder)
    result = simulate(_project(name, ref), weather)
    return Case(
        name=name, database=ref["database"],
        tool_poa_year=result.stages_kwh["sunlight"],  # for 1 kWp, the same number as kWh/m2
        pvgis_poa_year=sum(ref["poa_month"]),
        tool_kwh_month=tuple(result.monthly()),
        pvgis_kwh_month=tuple(ref["kwh_month"]))


def shading_losses(name: str, folder: Path = DATA) -> tuple[float, float]:
    """Return the share of sunlight lost to terrain in the tool and in PVGIS, for VA-3."""
    results = recorded(folder)
    ref = results[name]
    open_site = results[name.replace("horizon_tool", "hourly_tool")]
    stages = simulate(_project(name, ref), _matching_weather(name, ref, folder)).stages_kwh
    return (1 - stages["shading"] / stages["sunlight"],
            1 - sum(ref["poa_month"]) / sum(open_site["poa_month"]))


def terrain_production(site: str, folder: Path = DATA) -> tuple[float, float]:
    """Return yearly kWh with the tool's own horizon and with that of PVGIS, for VA-9."""
    location, weather = TERRAIN_SITES[site], _weather(site, *HOURLY_YEARS, folder)[0]
    sources = (CopernicusSource(folder, _no_download),
               PvgisSource(folder, _no_download, _no_download))
    ref = {"site": "Stockholm", "tilt_deg": 35, "azimuth_deg": 180}
    years = HOURLY_YEARS[1] - HOURLY_YEARS[0] + 1
    tool, pvgis = (float(simulate(replace(
        _project("VA-9", ref), location=location,
        horizon_deg=source.fetch_horizon(location).heights_deg), weather).ac_kwh.sum()) / years
        for source in sources)
    return tool, pvgis


def cost_per_kwh(ref: dict) -> tuple[float, float]:
    """Return the cost per kWh in the tool and in PVGIS, for VA-7.

    Both use the production from PVGIS, because VA-2 already compares production.
    """
    yearly, price = sum(ref["kwh_month"]), ref["price"]
    # PVGIS counts ageing in its 14% loss, and has no inverter replacement or price growth.
    project = replace(
        _project("VA-7", ref | {"horizon_deg": None}),
        panel=Panel(first_year_loss_pct=0.0, yearly_loss_pct=0.0),
        finance=Finance(
            installed_cost=float(price["systemcost"]), subsidy=0.0, years=price["lifetime"],
            discount_rate_pct=float(price["interest"]), maintenance_pct=2.0, cost_growth_pct=0.0,
            inverter_replacement_cost=0.0))

    def only_production(scale, use, health):
        zero = np.zeros(np.shape(scale))
        return YearlyValue(**{f.name: zero for f in fields(YearlyValue)}
                           | {"produced_kwh": zero + yearly * scale})

    return float(cash_flow(project, only_production, None, 1.0).cost_per_kwh[0]), ref[
        "cost_per_kwh"]


def table(folder: Path = DATA) -> str:
    lines = ["| Case | Database | Sunlight (limit 2%) | Production (limit 3%) "
             "| Worst month, share of its limit | Result |",
             "| --- | --- | --- | --- | --- | --- |"]
    shading = ["", "| Case | Lost to terrain, tool | Lost to terrain, PVGIS "
               "| Difference (limit 1 point) | Result |", "| --- | --- | --- | --- | --- |"]
    for name in recorded(folder):
        if name.startswith("horizon_tool"):
            tool, pvgis = shading_losses(name, folder)
            result = "pass" if abs(tool - pvgis) <= 0.01 else "FAIL"
            shading.append(f"| {name} | {tool:.1%} | {pvgis:.1%} | {100 * (tool - pvgis):+.2f} "
                           f"| {result} |")
            continue
        c = compare(name, folder)
        poa = c.tool_poa_year / c.pvgis_poa_year - 1
        kwh = c.tool_kwh_year / c.pvgis_kwh_year - 1
        month = max(c.month_errors())
        # The spec sets VA-1 against hourly data only.
        poa_ok = abs(poa) <= 0.02 or name.startswith("grid_tool")
        result = "pass" if poa_ok and abs(kwh) <= 0.03 and month <= 1 else "FAIL"
        lines.append(f"| {name} | {c.database} | {poa:+.1%} | {kwh:+.1%} | {month:.0%} | {result} |")
    terrain = ["", "| Site | Yearly kWh, own terrain | Yearly kWh, terrain of PVGIS "
               "| Difference (limit 1%) | Result |", "| --- | --- | --- | --- | --- |"]
    for site in TERRAIN_SITES:
        tool, pvgis = terrain_production(site, folder)
        result = "pass" if abs(tool / pvgis - 1) <= 0.01 else "FAIL"
        terrain.append(f"| {site} | {tool:.0f} | {pvgis:.0f} | {tool / pvgis - 1:+.1%} "
                       f"| {result} |")
    cost = ["", "| Case | Cost per kWh, tool | Cost per kWh, PVGIS | Difference (limit 1%) "
            "| Result |", "| --- | --- | --- | --- | --- |"]
    for name, ref in recorded(folder).items():
        if "cost_per_kwh" in ref:
            tool, pvgis = cost_per_kwh(ref)
            result = "pass" if abs(tool / pvgis - 1) <= 0.01 else "FAIL"
            cost.append(f"| {name} | {tool:.4f} | {pvgis:.4f} | {tool / pvgis - 1:+.1%} "
                        f"| {result} |")
    return "\n".join(lines + shading + terrain + cost)


if __name__ == "__main__":
    print(table() if recorded() else "No reference data yet. Run validation/record_pvgis.py first.")
