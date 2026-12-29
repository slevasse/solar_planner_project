"""Hourly sunlight and weather: the common interface, the PVGIS download and its cache."""

import json
import os
import tempfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

import pandas as pd
import pvlib
import requests

from .project import Location

COLUMNS = ["ghi", "dhi", "temp_air", "wind_speed"]
MAX_INTERPOLATED_HOURS = 3

PVGIS_URL = "https://re.jrc.ec.europa.eu/api/v5_3/"
PVGIS_YEARS = (2005, 2023)
PVGIS_TIMEOUT_S = 120  # 19 years of hourly data take longer than pvlib's 30 s default allows for


@dataclass(frozen=True)
class WeatherData:
    frame: pd.DataFrame  # UTC index; columns ghi, dhi (W/m2), temp_air (C), wind_speed (m/s)
    source: str          # "PVGIS 5.3"
    database: str        # such as "PVGIS-SARAH3"
    downloaded_at: str   # ISO date-time, UTC


class WeatherError(RuntimeError):
    """Weather data that cannot be had or used. The message is written for the user."""


@dataclass(frozen=True)
class Gap:
    start: pd.Timestamp  # first missing hour, UTC
    hours: int


class WeatherGapError(WeatherError):
    def __init__(self, gaps: tuple[Gap, ...]):
        self.gaps = gaps
        shown = [f"{g.hours} hours from {g.start:%Y-%m-%d %H:%M} UTC" for g in gaps[:5]]
        if len(gaps) > 5:
            shown.append(f"{len(gaps) - 5} more")
        super().__init__(f"The weather data has long gaps: {', '.join(shown)}.")


class WeatherSource(Protocol):
    def fetch(self, location: Location, start_year: int, end_year: int) -> WeatherData: ...


class PvgisSource:
    """Horizontal sunlight and weather from PVGIS, downloaded once per place and period."""

    def __init__(self, cache_dir: Path, get: Callable = pvlib.iotools.get_pvgis_hourly):
        self._cache_dir = Path(cache_dir)
        self._get = get

    def fetch(self, location: Location, start_year: int, end_year: int) -> WeatherData:
        first, last = PVGIS_YEARS
        if not first <= start_year <= end_year <= last:
            raise WeatherError(f"PVGIS has data for {first} to {last}, "
                               f"so it cannot supply {start_year} to {end_year}.")

        place = f"pvgis-5.3_{location.latitude:.4f}_{location.longitude:.4f}"
        name = f"{place}_{start_year}-{end_year}"
        cached = self._read(name)
        if cached is None:
            self._write(name, *self._download(location, start_year, end_year, place))
            cached = self._read(name)  # so the first run uses exactly what later runs will
        if cached is None:
            raise WeatherError(f"The weather cache in {self._cache_dir} could not be read back.")
        return cached

    def _download(self, location, start_year, end_year, place) -> tuple[pd.DataFrame, dict]:
        try:
            data, metadata = self._get(
                latitude=round(location.latitude, 4), longitude=round(location.longitude, 4),
                start=start_year, end=end_year, surface_tilt=0, components=True,
                usehorizon=False, url=PVGIS_URL, timeout=PVGIS_TIMEOUT_S)
            frame = pd.DataFrame({
                "ghi": data["poa_direct"] + data["poa_sky_diffuse"],
                "dhi": data["poa_sky_diffuse"],
                "temp_air": data["temp_air"],
                "wind_speed": data["wind_speed"]})
            database = metadata["inputs"]["meteo_data"]["radiation_db"]
        except (requests.RequestException, ValueError, KeyError) as e:
            # pvlib passes on PVGIS's own explanation as an HTTPError without a response.
            # A service notice instead of data shows up as a ValueError or KeyError.
            if isinstance(e, requests.HTTPError) and e.response is None:
                raise WeatherError(f"PVGIS refused the request: {e}") from e
            raise WeatherError("PVGIS could not be reached. Try again later."
                               + self._cached_years_hint(place)) from e
        return frame, {"source": "PVGIS 5.3", "database": database,
                       "downloaded_at": datetime.now(UTC).isoformat(timespec="seconds")}

    def _cached_years_hint(self, place: str) -> str:
        years = sorted(f.stem.removeprefix(f"{place}_")
                       for f in self._cache_dir.glob(f"{place}_*.json"))
        if not years:
            return ""
        return f" Data for this place is already downloaded for: {', '.join(years)}."

    def _read(self, name: str) -> WeatherData | None:
        """Return the cached data, or None if it is missing or damaged."""
        try:
            info = json.loads((self._cache_dir / f"{name}.json").read_text(encoding="utf-8"))
            frame = pd.read_csv(self._cache_dir / f"{name}.csv.gz", index_col="time_utc")
            frame.index = pd.to_datetime(frame.index, utc=True)
            return WeatherData(frame=frame[COLUMNS], **info)
        except (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError):
            return None

    def _write(self, name: str, frame: pd.DataFrame, info: dict) -> None:
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        # The JSON file goes last, because the cache counts only when both files exist.
        self._replace(f"{name}.csv.gz", lambda f: frame.to_csv(
            f, index_label="time_utc", compression="gzip"))
        self._replace(f"{name}.json", lambda f: f.write_text(
            json.dumps(info, indent=2), encoding="utf-8"))

    def _replace(self, filename: str, write: Callable[[Path], object]) -> None:
        """Write to a temporary file and rename it, so no half-written file is left behind."""
        handle, temporary = tempfile.mkstemp(dir=self._cache_dir, suffix=".tmp")
        os.close(handle)
        try:
            write(Path(temporary))
            os.replace(temporary, self._cache_dir / filename)
        finally:
            Path(temporary).unlink(missing_ok=True)


def fill_gaps(frame: pd.DataFrame, start_year: int, end_year: int,
              accept_long: bool = False) -> tuple[pd.DataFrame, tuple[Gap, ...]]:
    """Return a frame with every hour of the given years, and the gaps that were filled.

    Gaps of up to 3 hours are interpolated. Longer ones raise WeatherGapError unless
    accept_long is set, and then get the average for the same date and hour in other years.
    """
    hours = pd.date_range(f"{start_year}-01-01", f"{end_year + 1}-01-01",
                          freq="h", tz="UTC", inclusive="left")
    in_period = frame[frame.index.floor("h").isin(hours)]
    if in_period.empty:
        raise WeatherError(f"There is no weather data for {start_year} to {end_year}.")
    if in_period.index.floor("h").has_duplicates:
        raise WeatherError("The weather data has more than one value for the same hour.")

    # Present hours keep their timestamp. Missing ones get the usual minute offset.
    stamps = in_period.index.to_series(index=in_period.index.floor("h"))
    offset = (stamps - stamps.index).mode()[0]
    index = pd.DatetimeIndex(stamps.reindex(hours).fillna(hours.to_series() + offset),
                             name=frame.index.name)
    full = in_period.set_axis(in_period.index.floor("h")).reindex(hours).set_axis(index)

    missing = full.isna().any(axis=1)
    if not missing.any():
        return full, ()
    run = (missing != missing.shift()).cumsum()
    length = missing.groupby(run).transform("size")
    is_start = missing & (run != run.shift())
    gaps = tuple(Gap(start, int(length[start])) for start in index[is_start])

    is_long = missing & (length > MAX_INTERPOLATED_HOURS)
    if is_long.any() and not accept_long:
        raise WeatherGapError(tuple(g for g in gaps if g.hours > MAX_INTERPOLATED_HOURS))

    filled = full
    if is_long.any():
        average = full.groupby([index.month, index.day, index.hour]).transform("mean")
        filled = full.where(~is_long, full.fillna(average))
        if filled[is_long].isna().any(axis=None):
            raise WeatherError("The weather data has a long gap that no other year can fill. "
                               "Choose other years or a longer period.")
    return filled.interpolate(limit_direction="both"), gaps
