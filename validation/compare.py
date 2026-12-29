"""Compare the tool with the recorded PVGIS results.

Run `python validation/compare.py` to print the differences as a table.
"""

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from record_pvgis import DATA, RESULTS, SITES

from pvviability.production import simulate
from pvviability.project import Inverter, Losses, Panel, Project, Surface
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


@cache
def _weather(site: str, first: int, last: int, folder: Path):
    def no_download(**_):
        raise ValueError("reference data must be recorded first")
    data = PvgisSource(folder, no_download).fetch(SITES[site], first, last)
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
    return "\n".join(lines + shading)


if __name__ == "__main__":
    print(table() if recorded() else "No reference data yet. Run validation/record_pvgis.py first.")
