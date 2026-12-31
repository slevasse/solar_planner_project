"""The example house of the guides, with stored sunlight and terrain.

The figures in the guides are calculated from this by tests/test_guides.py, and the pictures by
docs/screenshots.py, both without internet. "python docs/example.py" downloads the data again,
which is needed when the tool gets a new price year. The figures then change a little.
"""

import sys
from dataclasses import replace
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd

from pvviability.analysis import Sources, analyse, simulate_production
from pvviability.elevation import CopernicusSource, Elevation, horizon_from
from pvviability.open_meteo import OpenMeteoSource
from pvviability.project import (
    Battery, Finance, Household, Project, load_project, with_value)
from pvviability.weather import PVGIS_YEARS, HorizonData, WeatherData

ROOT = Path(__file__).parent.parent
DATA = Path(__file__).parent / "data" / "stockholm.npz"
HOUSE = ROOT / "examples" / "stockholm_l_house.json"
VALUES = {"ghi": 1, "dhi": 1, "temp_air": 10, "wind_speed": 10, "cloud_pct": 1}  # steps per unit
LAND = {"near": (5500, 30), "far": (60000, 240)}  # metres to each side, and between heights
EMPTY = -9999
MONEY = {  # what the guide "Your first result" tells the reader to enter
    "household.main_fuse_a": 20,
    "household.yearly_kwh": 14000,
    "household.heating_kwh": 9333,
    "tariff.contract": "fixed",
    "tariff.zone": "SE3",
    "tariff.energy_price_per_kwh": 0.80,
    "finance.installed_cost": 95000,
}


class Sun:
    """Stored sunlight for the example house, in place of PVGIS and Open-Meteo."""

    def fetch(self, location, start_year, end_year):
        saved = _file()
        index = pd.date_range(f"{saved['first_year']}-01-01 00:30", periods=len(saved["ghi"]),
                              freq="h", tz="UTC", name="time_utc")
        if end_year > index[-1].year:
            raise ValueError(f"docs/data ends with {index[-1].year}. See docs/example.py.")
        frame = pd.DataFrame({
            name: np.where(saved[name] == EMPTY, np.nan, saved[name] / steps)
            for name, steps in VALUES.items()}, index)
        return WeatherData(
            frame[str(start_year):str(end_year)], "Open-Meteo.com (CC BY 4.0)",
            "EUMETSAT CM SAF SARAH-3, and Copernicus reanalysis for weather",
            str(saved["downloaded_at"]))


class Land:
    """Stored terrain around the example house, in place of the Copernicus tiles."""

    def fetch(self, location, reach_m, cell_m):
        saved, name = _file(), "near" if cell_m == 30 else "far"
        x, y = np.meshgrid(saved[f"{name}_x"] / 10, saved[f"{name}_y"] / 10)
        return Elevation(x.ravel(), y.ravel(), saved[f"{name}_height"].ravel() / 10, cell_m,
                         "Copernicus GLO-30", str(saved["downloaded_at"]))

    def fetch_horizon(self, location, reach_km):
        near, far = (self.fetch(location, reach, cell) for reach, cell in LAND.values())
        return HorizonData(horizon_from(near, far, reach_m=1000 * reach_km),
                           far.source, far.downloaded_at)


@cache
def _file():
    with np.load(DATA, allow_pickle=False) as saved:
        return {name: saved[name] for name in saved}


def sources() -> Sources:
    return Sources(Sun(), Land(), Sun(), ground=Land())


def with_money(project: Project) -> Project:
    """Return the project with everything that the guide tells the reader to enter."""
    project = replace(project, household=project.household or Household(),
                      finance=project.finance or Finance(None))
    for name, value in MONEY.items():
        project = with_value(project, name, value)
    return project


@cache
def energy():
    """Return the result of the guide for the question "How much energy?"."""
    project = replace(load_project(HOUSE), goal="energy")
    return simulate_production(project, sources(), PVGIS_YEARS, accept_gaps=True)


@cache
def money():
    """Return the result of the guide for the question "Is it worth it?"."""
    return analyse(with_money(load_project(HOUSE)), sources(), PVGIS_YEARS, accept_gaps=True)


def with_battery(project: Project) -> Project:
    """Return the project of the guide with the battery that the page about batteries adds."""
    return replace(project, battery=Battery(),
                   finance=replace(project.finance, battery_cost=60000))


@cache
def battery():
    """Return the result of the same house with a battery."""
    project = with_battery(with_money(load_project(HOUSE)))
    return analyse(project, sources(), PVGIS_YEARS, accept_gaps=True)


def download(cache_dir: Path) -> None:
    """Fetch the data from the services and store it in whole numbers."""
    place = load_project(HOUSE).location
    sun, land = OpenMeteoSource(cache_dir), CopernicusSource(cache_dir)
    first, last = PVGIS_YEARS
    frame = pd.concat([sun.fetch(place, first, last).frame,
                       sun.fetch(place, last + 1, Project.price_year).frame])
    saved = {name: np.where(frame[name].isna(), EMPTY, np.round(frame[name] * steps)).astype("i2")
             for name, steps in VALUES.items()}
    for name, (reach, cell) in LAND.items():
        cells = land.fetch(place, reach, cell)
        x, y = (np.round(v * 10).astype("i4") for v in (cells.x_m, cells.y_m))
        lines = np.unique(x), np.unique(y)
        in_order = np.lexsort((x, y))  # the cells come tile by tile
        saved[f"{name}_x"], saved[f"{name}_y"] = lines
        saved[f"{name}_height"] = np.round(cells.height_m[in_order] * 10).astype("i2").reshape(
            len(lines[1]), len(lines[0]))
    DATA.parent.mkdir(exist_ok=True)
    np.savez_compressed(DATA, first_year=first, downloaded_at=cells.downloaded_at, **saved)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python docs/example.py FOLDER, where the downloads are kept meanwhile")
    download(Path(sys.argv[1]))
