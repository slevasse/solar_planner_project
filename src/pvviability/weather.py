"""Hourly weather and the terrain horizon: common interfaces, sources, cache and gap filling."""

import json
import os
import tempfile
import zlib
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

import numpy as np
import pandas as pd
import pvlib
import requests

from .project import Location
from .words import Message

COLUMNS = ["ghi", "dhi", "temp_air", "wind_speed"]
MAX_INTERPOLATED_HOURS = 3

PVGIS_NAME = "PVGIS 5.3"
PVGIS_URL = "https://re.jrc.ec.europa.eu/api/v5_3/"
PVGIS_YEARS = (2005, 2023)
PVGIS_TIMEOUT_S = 120  # 19 years of hourly data take longer than pvlib's 30 s default allows for
HORIZON_STEPS = 48  # one height every 7.5 degrees, as PVGIS supplies


@dataclass(frozen=True)
class WeatherData:
    """Hourly weather at a place, and where it came from."""

    frame: pd.DataFrame  # UTC index; columns ghi, dhi (W/m2), temp_air (C), wind_speed (m/s)
    source: str          # "PVGIS 5.3"
    database: str        # such as "PVGIS-SARAH3"
    downloaded_at: str   # ISO date-time, UTC


@dataclass(frozen=True)
class HorizonData:
    """How high the land stands in every direction, and where that came from."""

    heights_deg: tuple[float, ...]  # at equal steps clockwise from north
    source: str
    downloaded_at: str


class WeatherError(RuntimeError):
    """Weather data that cannot be had or used. The message is written for the user."""

    def __str__(self) -> str:
        return "".join(map(str, self.args))  # the message, and sometimes a hint


@dataclass(frozen=True)
class Gap:
    """Hours without weather data."""

    start: pd.Timestamp  # first missing hour, UTC
    hours: int


class RecentError(WeatherError):
    """There is no sunlight for the period that is compared with prices and use."""


class HorizonError(WeatherError):
    """The terrain could not be downloaded. The rest can go on without it."""


class WeatherGapError(WeatherError):
    """Hours are missing in a row, and nobody has agreed to fill them with averages."""

    def __init__(self, gaps: tuple[Gap, ...]):
        self.gaps = gaps
        shown = [f"{g.hours} hours from {g.start:%Y-%m-%d %H:%M} UTC" for g in gaps[:5]]
        if len(gaps) > 5:
            shown.append(f"{len(gaps) - 5} more")
        super().__init__(f"The weather data has long gaps: {', '.join(shown)}.")


class WeatherSource(Protocol):
    """Gives hourly weather for whole years, both included."""

    def fetch(self, location: Location, start_year: int, end_year: int) -> WeatherData: ...


class HorizonSource(Protocol):
    """Gives the height of the land around a place."""

    def fetch_horizon(self, location: Location, reach_km: float = 60) -> HorizonData: ...


class WeatherCache:
    """Downloaded data on disk, as a table with a JSON file that says where it came from."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def read(self, name: str) -> WeatherData | None:
        """Return the cached data, or None if it is missing or damaged."""
        try:
            info = json.loads((self.folder / f"{name}.json").read_text(encoding="utf-8"))
            frame = pd.read_csv(self.folder / f"{name}.csv.gz", index_col="time_utc")
            frame.index = pd.to_datetime(frame.index, utc=True)
            return WeatherData(frame=frame, **info)
        except (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError):
            return None

    def write_table(self, name: str, frame: pd.DataFrame, info: dict) -> None:
        """Store a table, and next to it what is known about it."""
        self.folder.mkdir(parents=True, exist_ok=True)
        # The JSON file goes last, because the cache counts only when both files exist.
        self.replace(f"{name}.csv.gz", lambda f: frame.to_csv(
            f, index_label="time_utc", compression="gzip"))
        self.replace(f"{name}.json", lambda f: f.write_text(
            json.dumps(info, indent=2), encoding="utf-8"))

    def replace(self, filename: str, write: Callable[[Path], object]) -> None:
        """Write to a temporary file and rename it, so no half-written file is left behind."""
        handle, temporary = tempfile.mkstemp(dir=self.folder, suffix=".tmp")
        os.close(handle)
        try:
            write(Path(temporary))
            os.replace(temporary, self.folder / filename)
        finally:
            Path(temporary).unlink(missing_ok=True)


class PvgisSource:
    """Horizontal sunlight, weather and terrain from PVGIS, downloaded once and then cached."""

    def __init__(self, cache_dir: Path, get: Callable = pvlib.iotools.get_pvgis_hourly,
                 get_horizon: Callable = pvlib.iotools.get_pvgis_horizon):
        self._cache = WeatherCache(cache_dir)
        self._get = get
        self._get_horizon = get_horizon

    def fetch(self, location: Location, start_year: int, end_year: int) -> WeatherData:
        first, last = PVGIS_YEARS
        if not first <= start_year <= end_year <= last:
            raise WeatherError(Message("error_pvgis_years", first=first, last=last,
                                       start=start_year, end=end_year))

        place = self._place(location)
        name = f"{place}_{start_year}-{end_year}"
        cached = self._cache.read(name)
        if cached is None:
            self._cache.write_table(
                name, *self._download(location, start_year, end_year, place))
            cached = self._cache.read(name)  # so the first run uses exactly what later runs will
        if cached is None:
            raise WeatherError(f"The weather cache in {self._cache.folder} could not be read back.")
        return cached

    def fetch_horizon(self, location: Location, reach_km: float = 60) -> HorizonData:
        """Return the horizon of PVGIS, which decides itself how far it looks."""
        name = f"{self._place(location)}_horizon.json"
        try:
            info = json.loads((self._cache.folder / name).read_text(encoding="utf-8"))
            return HorizonData(**info | {"heights_deg": tuple(info["heights_deg"])})
        except (OSError, ValueError, KeyError, TypeError):
            pass  # missing or damaged, so download it
        try:
            heights, _ = self._get_horizon(
                latitude=round(location.latitude, 4), longitude=round(location.longitude, 4),
                url=PVGIS_URL, timeout=PVGIS_TIMEOUT_S)
            even = np.interp(np.arange(HORIZON_STEPS) * 360 / HORIZON_STEPS,
                             heights.index, heights, period=360)
        except (requests.RequestException, ValueError, KeyError) as e:
            raise self._explain(e) from e
        data = HorizonData(tuple(float(h) for h in even), PVGIS_NAME, _now())
        self._cache.folder.mkdir(parents=True, exist_ok=True)
        self._cache.replace(name, lambda f: f.write_text(json.dumps(asdict(data)), encoding="utf-8"))
        return data

    @staticmethod
    def _place(location: Location) -> str:
        return f"pvgis-5.3_{location.latitude:.4f}_{location.longitude:.4f}"

    @staticmethod
    def _explain(e: Exception, hint: str = "") -> WeatherError:
        # pvlib passes on PVGIS's own explanation as an HTTPError without a response.
        # A service notice instead of data shows up as a ValueError or KeyError.
        if isinstance(e, requests.HTTPError) and e.response is None:
            return WeatherError(f"PVGIS refused the request: {e}")
        return WeatherError(Message("error_pvgis"), hint)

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
            raise self._explain(e, self._cached_years_hint(place)) from e
        return frame, {"source": PVGIS_NAME, "database": database, "downloaded_at": _now()}

    def _cached_years_hint(self, place: str) -> str:
        years = sorted(f.stem.removeprefix(f"{place}_")
                       for f in self._cache.folder.glob(f"{place}_*.json")
                       if not f.stem.endswith("_horizon"))
        if not years:
            return ""
        return f" Data for this place is already downloaded for: {', '.join(years)}."


class PvgisFile:
    """Hourly data that the user downloaded from the PVGIS website, as CSV or JSON."""

    def __init__(self, path: Path):
        self._path = Path(path)

    def fetch(self, location: Location, start_year: int, end_year: int) -> WeatherData:
        try:
            data, metadata = pvlib.iotools.read_pvgis_hourly(self._path)
            info = metadata["inputs"]
            place = info.get("location", info)
            slope = str(info.get("Slope", "0")).split()[0]
            distance = max(abs(float(place["latitude"]) - location.latitude),
                           abs(float(place["longitude"]) - location.longitude))
        except (OSError, ValueError, KeyError, TypeError, IndexError) as e:
            raise WeatherError(f"{self._path} is not an hourly data file from PVGIS.") from e
        if "poa_direct" not in data or float(slope) != 0:
            raise WeatherError("Download the PVGIS file again with slope 0 and with "
                               '"Radiation components" ticked.')
        if distance > 0.1:
            raise WeatherError(f"{self._path} is for another place than the project.")
        frame = pd.DataFrame({"ghi": data["poa_direct"] + data["poa_sky_diffuse"],
                              "dhi": data["poa_sky_diffuse"], "temp_air": data["temp_air"],
                              "wind_speed": data["wind_speed"]})
        database = info.get("radiation_database") or info["meteo_data"]["radiation_db"]
        changed = datetime.fromtimestamp(self._path.stat().st_mtime, UTC)
        return WeatherData(frame, f"{PVGIS_NAME}, from the file {self._path.name}", database,
                           changed.isoformat(timespec="seconds"))


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def fill_gaps(frame: pd.DataFrame, start_year: int, end_year: int,
              accept_long: bool = False) -> tuple[pd.DataFrame, tuple[Gap, ...]]:
    """Return a frame with every hour of the given years, and the gaps that were filled."""
    return fill_period(frame, pd.Timestamp(f"{start_year}-01-01", tz="UTC"),
                       pd.Timestamp(f"{end_year + 1}-01-01", tz="UTC"), accept_long)


def fill_period(frame: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp,
                accept_long: bool = False,
                from_days: bool = False) -> tuple[pd.DataFrame, tuple[Gap, ...]]:
    """Return a frame with every hour from start until end, and the gaps that were filled.

    Gaps of up to 3 hours are interpolated. Longer ones raise WeatherGapError unless
    accept_long is set, and then get the average for the same date and hour in other years. With
    from_days, they are read in between the same hour of the days before and after.
    """
    hours = pd.date_range(start, end, freq="h", inclusive="left")
    in_period = frame[frame.index.floor("h").isin(hours)]
    if in_period.empty:
        raise WeatherError("There is no weather data for "
                           f"{start:%Y} to {end - pd.Timedelta(hours=1):%Y}.")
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
        average = (full.groupby(index.hour).transform(
            lambda values: values.interpolate(limit_direction="both")) if from_days else
            full.groupby([index.month, index.day, index.hour]).transform("mean"))
        filled = full.where(~is_long, full.fillna(average))
        if filled[is_long].isna().any(axis=None):
            raise WeatherError(Message("error_gap_unfilled"))
    return filled.interpolate(limit_direction="both"), gaps
