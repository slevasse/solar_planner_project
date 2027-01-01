"""The interface with stored data instead of the services. Started by docs/screenshots.py.

PVGIS does not answer here, as in the guide "Your first result", so that the ways around it show.
"""

import runpy
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE.parent / "tests")]

import example  # noqa: E402
from conftest import valley  # noqa: E402

import pvviability.app  # noqa: E402
from pvviability.analysis import Sources  # noqa: E402
from pvviability.app import state  # noqa: E402
from pvviability.weather import WeatherError  # noqa: E402
from pvviability.words import Message  # noqa: E402


class Silent:
    """A service that does not answer."""

    def fetch(self, location, start_year, end_year):
        raise WeatherError(Message("error_pvgis"))


class Heights(example.Land):
    """The terrain at both example places."""

    def fetch(self, location, reach_m, cell_m):
        if location.latitude < 50:
            return valley()[cell_m > 30]
        return super().fetch(location, reach_m, cell_m)


class MadeUpPrices:
    """Prices that follow no real market: high in the morning and evening, low at noon."""

    name, first = "elprisetjustnu.se", pd.Timestamp("2022-11-01", tz="Europe/Stockholm")

    def fetch(self, zone, start, end):
        index = pd.date_range(start, end, freq="h", inclusive="left")
        day = 0.18 * np.cos((index.hour - 19) / 6 * np.pi)
        year = 0.25 * np.cos((index.dayofyear - 15) / 365 * 2 * np.pi)
        level = {0: 0.50, 1: 0.65, 2: 0.45}
        return pd.Series(np.array([level[y % 3] for y in index.year]) + day + year, index)


def sources(project, settings):
    sun, heights = example.Sun(), Heights()
    market = MadeUpPrices() if settings.prices == "elprisetjustnu" else None
    return Sources(Silent() if settings.weather == "pvgis" else sun, heights, sun, market,
                   ground=heights)


state.make_sources, state.elevation_source = sources, Heights
runpy.run_path(str(Path(pvviability.app.__file__).parent / "main.py"), run_name="__main__")
