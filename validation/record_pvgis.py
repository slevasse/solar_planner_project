"""Download the PVGIS reference data for VA-1 to VA-3, VA-7 and VA-9, once.

Run `python validation/record_pvgis.py`. If it stops halfway, run it again:
finished downloads are kept in validation/data.
"""

import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import pvlib
import requests

from pvviability.elevation import CopernicusSource
from pvviability.project import Location
from pvviability.weather import PVGIS_TIMEOUT_S, PVGIS_URL, PVGIS_YEARS, PvgisSource

DATA = Path(__file__).parent / "data"
RESULTS = "results.json"

SITES = {
    "Malmö": Location(55.61, 13.00),
    "Stockholm": Location(59.33, 18.07),
    "Kiruna": Location(67.86, 20.23),
    "Munich": Location(48.14, 11.58),
    "Seville": Location(37.39, -5.98)}
# For VA-9: a flat site and a mountain site.
TERRAIN_SITES = {"Stockholm": SITES["Stockholm"], "Chamonix": Location(45.9237, 6.8694)}
HOURLY_YEARS = (2021, 2023)
ORIENTATIONS = [(0, 180), (35, 90), (35, 180), (35, 270), (90, 90), (90, 180), (90, 270)]
GRID_SITES = ("Stockholm", "Seville")
GRID_ORIENTATIONS = [(35, 180), (90, 90)]
# Opaque terrain for VA-3, in degrees at every 30 degrees clockwise from north.
HORIZON = (0, 0, 5, 10, 15, 20, 25, 20, 15, 10, 5, 0)
SETTINGS = {"peakpower": 1, "loss": 14, "pvtechchoice": "crystSi2025", "mountingplace": "free"}
# For the electricity cost in VA-7. PVGIS adds yearly maintenance of 2% of the cost by itself.
PRICE = {"pvprice": 1, "systemcost": 15000, "interest": 4, "lifetime": 25}
PAUSE_S = 1


def record(folder: Path = DATA) -> None:
    source = PvgisSource(folder)
    for site, location in SITES.items():
        print(f"{site}: hourly weather")
        source.fetch(location, *HOURLY_YEARS)
        if site in GRID_SITES:
            source.fetch(location, *PVGIS_YEARS)

    for site, location in TERRAIN_SITES.items():
        print(f"{site}: terrain")
        source.fetch(location, *HOURLY_YEARS)
        source.fetch_horizon(location)
        CopernicusSource(folder).fetch_horizon(location)

    jobs = [(hourly_tool, site, *o) for site in SITES for o in ORIENTATIONS]
    jobs += [(horizon_tool, site, *o) for site in SITES for o in ORIENTATIONS]
    jobs += [(grid_tool, site, *o) for site in GRID_SITES for o in GRID_ORIENTATIONS]
    path = folder / RESULTS
    results = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    for tool, site, tilt, azimuth in jobs:
        key = f"{tool.__name__} {site} {tilt} {azimuth}"
        if key in results:
            continue
        print(key)
        results[key] = {
            "tool": tool.__name__, "site": site, "tilt_deg": tilt, "azimuth_deg": azimuth,
            "pvgis_version": "5.3", "settings": SETTINGS,
            "horizon_deg": HORIZON if tool is horizon_tool else None,
            "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"),
            **tool(SITES[site], tilt, azimuth)}
        path.write_text(json.dumps(results, indent=1, ensure_ascii=False) + "\n",
                        encoding="utf-8")
        time.sleep(PAUSE_S)


def hourly_tool(location: Location, tilt: float, azimuth: float, horizon=None) -> dict:
    """Average PVGIS's hourly results (seriescalc) into kWh/m2 and kWh per month."""
    data, meta = pvlib.iotools.get_pvgis_hourly(
        location.latitude, location.longitude, start=HOURLY_YEARS[0], end=HOURLY_YEARS[1],
        surface_tilt=tilt, surface_azimuth=azimuth, components=False,
        usehorizon=horizon is not None, userhorizon=horizon,
        pvcalculation=True, url=PVGIS_URL, timeout=PVGIS_TIMEOUT_S, **SETTINGS)
    years = HOURLY_YEARS[1] - HOURLY_YEARS[0] + 1
    monthly = data.groupby(data.index.month)[["poa_global", "P"]].sum() / 1000 / years
    return {"database": meta["inputs"]["meteo_data"]["radiation_db"],
            "years": list(HOURLY_YEARS),
            "poa_month": monthly["poa_global"].tolist(), "kwh_month": monthly["P"].tolist()}


def horizon_tool(location: Location, tilt: float, azimuth: float) -> dict:
    """The hourly tool again, with the same terrain uploaded."""
    return hourly_tool(location, tilt, azimuth, HORIZON)


def grid_tool(location: Location, tilt: float, azimuth: float) -> dict:
    """Get monthly averages from PVGIS's grid-connected tool (PVcalc)."""
    reply = requests.get(PVGIS_URL + "PVcalc", timeout=PVGIS_TIMEOUT_S, params=SETTINGS | PRICE | {
        "lat": location.latitude, "lon": location.longitude, "angle": tilt,
        "aspect": azimuth - 180,  # PVGIS counts from south, with west positive
        "usehorizon": 0, "outputformat": "json"})
    reply.raise_for_status()
    reply = reply.json()
    source = reply["inputs"]["meteo_data"]
    months = sorted(reply["outputs"]["monthly"]["fixed"], key=lambda m: m["month"])
    return {"database": source["radiation_db"], "years": [source["year_min"], source["year_max"]],
            "price": PRICE, "cost_per_kwh": reply["outputs"]["totals"]["fixed"]["LCOE_pv"],
            "poa_month": [m["H(i)_m"] for m in months], "kwh_month": [m["E_m"] for m in months]}


if __name__ == "__main__":
    try:
        record()
    except (RuntimeError, ValueError, KeyError, requests.RequestException) as e:
        sys.exit(f"PVGIS did not give the expected reply. Run this again later. ({e!r})")
