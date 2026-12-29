"""Local time at a location. Everything is stored in UTC and only shown in local time."""

from functools import cache

import pandas as pd
from timezonefinder import TimezoneFinder

from .project import Location


@cache
def _finder() -> TimezoneFinder:
    return TimezoneFinder()


def timezone_of(location: Location) -> str:
    """Return the name of the time zone, such as "Europe/Stockholm"."""
    return _finder().timezone_at(lat=location.latitude, lng=location.longitude) or "UTC"


def to_local(index: pd.DatetimeIndex, location: Location) -> pd.DatetimeIndex:
    return index.tz_convert(timezone_of(location))
