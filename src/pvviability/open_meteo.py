"""Satellite sunlight and weather from Open-Meteo, for recent years and as a second source."""

from collections.abc import Callable
from pathlib import Path

import pandas as pd
import requests

from .project import Location
from .weather import WeatherCache, WeatherData, WeatherError, _now
from .words import Message

SUN_URL = "https://satellite-api.open-meteo.com/v1/archive"
WEATHER_URL = "https://archive-api.open-meteo.com/v1/archive"
SUN_MODEL = "eumetsat_sarah3"  # the same satellite record as PVGIS 5.3, and more recent
SUN = {"shortwave_radiation": "ghi", "diffuse_radiation": "dhi"}
WEATHER = {"temperature_2m": "temp_air", "wind_speed_10m": "wind_speed",
           "cloud_cover": "cloud_pct"}
FIRST_YEAR = 1983
YEARS_PER_REQUEST = 5
TIMEOUT_S = 60


class OpenMeteoSource:
    """Horizontal sunlight, temperature, wind and cloud cover, downloaded once and cached.

    Cloud cover is for information only: satellite sunlight already includes clouds.
    """

    def __init__(self, cache_dir: Path, get: Callable = requests.get):
        self._cache = WeatherCache(cache_dir)
        self._get = get

    def fetch(self, location: Location, start_year: int, end_year: int) -> WeatherData:
        if start_year < FIRST_YEAR:
            raise WeatherError(f"Open-Meteo has data from {FIRST_YEAR}.")
        name = (f"open-meteo_{location.latitude:.4f}_{location.longitude:.4f}"
                f"_{start_year}-{end_year}")
        cached = self._cache.read(name)
        if cached is None:
            parts = [self._download(location, first, min(first + YEARS_PER_REQUEST - 1, end_year))
                     for first in range(start_year, end_year + 1, YEARS_PER_REQUEST)]
            self._cache.write_table(name, pd.concat(parts), {
                "source": "Open-Meteo.com (CC BY 4.0)",
                "database": "EUMETSAT CM SAF SARAH-3, and Copernicus reanalysis for weather",
                "downloaded_at": _now()})
            cached = self._cache.read(name)
        if cached is None:
            raise WeatherError(f"The weather cache in {self._cache.folder} could not be read back.")
        return cached

    def _download(self, location: Location, first: int, last: int) -> pd.DataFrame:
        # Every value is the average of the hour before its time, so one more day is needed.
        place = {"latitude": round(location.latitude, 4), "longitude": round(location.longitude, 4),
                 "start_date": f"{first}-01-01", "end_date": f"{last + 1}-01-01"}
        sun = self._request(SUN_URL, SUN, place | {"models": SUN_MODEL})
        weather = self._request(WEATHER_URL, WEATHER, place | {"wind_speed_unit": "ms"})
        frame = sun.join(weather)
        # The middle of the hour stands for the hour, as in the ERA5 data of PVGIS.
        frame.index = frame.index - pd.Timedelta(minutes=30)
        return frame[(frame.index.year >= first) & (frame.index.year <= last)]

    def _request(self, url: str, names: dict[str, str], params: dict) -> pd.DataFrame:
        try:
            reply = self._get(url, params=params | {"hourly": ",".join(names)}, timeout=TIMEOUT_S)
            data = reply.json()
            if data.get("error"):
                raise WeatherError(f"Open-Meteo refused the request: {data['reason']}")
            reply.raise_for_status()
            hourly = data["hourly"]
            index = pd.to_datetime(hourly["time"], utc=True)
            return pd.DataFrame({new: pd.Series(hourly[old], index, dtype=float)
                                 for old, new in names.items()})
        except (requests.RequestException, ValueError, KeyError, TypeError) as e:
            raise WeatherError(Message("error_open_meteo")) from e
