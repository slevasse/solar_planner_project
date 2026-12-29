"""Electricity use: a typical household, a meter file, and loads that will be added."""

from datetime import timedelta
from functools import cache
from importlib.resources import files
from pathlib import Path

import numpy as np
import pandas as pd

from .project import Household, MeterData
from .tables import TableError, numbers, pick_columns, read_table, utc_times

HEATING_LIMIT_C = 17.0  # no heating on days warmer than this, as in Swedish degree days
HOT_WATER_SHARE = 0.2   # of the electricity for heating, spread evenly over the year
MAX_INTERPOLATED_HOURS = 3
STEPS_MINUTES = (15, 30, 60)


def typical_use(household: Household, index: pd.DatetimeIndex, timezone: str,
                temp_air: pd.Series) -> pd.Series:
    """Return today's use in kWh per hour, for an hourly UTC index.

    Without meter data, it is the use of a real house, scaled to the yearly figure. Measured
    days are repeated on the nearest date with the same weekday.
    """
    local = index.tz_convert(timezone)
    if household.meter is not None:
        return pd.Series(_repeat_days(_meter_days(household.meter, timezone), local), index)
    appliances = household.yearly_kwh - household.heating_kwh
    use = pd.Series(_repeat_days(_profile(), local) * appliances, index)
    return use + _heating(household.heating_kwh, index, temp_air)


def added_loads(household: Household, index: pd.DatetimeIndex, timezone: str,
                temp_air: pd.Series) -> pd.Series:
    """Return the use of a future electric car and heat pump, in kWh per hour."""
    return (_car(household, index.tz_convert(timezone), index)
            + _heating(household.heat_pump_kwh, index, temp_air))


def _heating(yearly_kwh: float, index: pd.DatetimeIndex, temp_air: pd.Series) -> pd.Series:
    """Spread heating over the cold hours, by the average temperature of the last 24 hours."""
    average = pd.Series(np.asarray(temp_air), index).rolling(24, min_periods=1).mean()
    cold = (HEATING_LIMIT_C - average).clip(lower=0)
    hours_per_year = 365.25 * 24
    even = pd.Series(1 / hours_per_year, index)
    if cold.sum() == 0:
        return yearly_kwh * even
    years = len(index) / hours_per_year
    return yearly_kwh * (HOT_WATER_SHARE * even
                         + (1 - HOT_WATER_SHARE) * cold / cold.sum() * years)


def _car(household: Household, local: pd.DatetimeIndex, index: pd.DatetimeIndex) -> pd.Series:
    daily = household.ev_kwh / 365
    hours = np.arange(24)
    power = household.ev_power_kw
    by_order = np.clip(daily - hours * power, 0, power)  # kWh in each hour after the start
    return pd.Series(by_order[(local.hour - household.ev_start_hour) % 24], index)


@cache
def _profile() -> pd.DataFrame:
    """Return the use of a typical house in 2019, as shares of the year."""
    source = files("pvviability") / "data" / "household_profile.csv"
    with source.open(encoding="utf-8") as f:
        days = pd.read_csv(f, index_col="day_of_2019")
    days.columns = days.columns.astype(int)
    days.index = pd.date_range("2019-01-01", periods=len(days))
    return days / days.to_numpy().sum()


def _meter_days(meter: MeterData, timezone: str) -> pd.DataFrame:
    hourly = meter_series(meter).resample("h").sum().tz_convert(timezone)
    days = hourly.groupby([hourly.index.tz_localize(None).normalize(), hourly.index.hour])
    table = days.mean().unstack().reindex(columns=range(24))
    whole = table[table.notna().sum(axis=1) >= 23]
    return whole.interpolate(axis=1, limit_direction="both")


def _repeat_days(days: pd.DataFrame, local: pd.DatetimeIndex) -> np.ndarray:
    """Return the value for each hour, from the day nearest in the year with that weekday."""
    dates = local.tz_localize(None).normalize()
    unique = dates.unique()
    first = days.index[0]
    row = np.asarray(unique.day_of_year - first.day_of_year) % 365
    row += (np.asarray(unique.day_of_week) - first.day_of_week - row + 3) % 7 - 3
    row = np.where(row < 0, row + 7, row)
    beyond = np.maximum(row - (len(days) - 1), 0)
    row -= -(-beyond // 7) * 7  # whole weeks back, so the weekday stays right
    return days.to_numpy()[row][unique.get_indexer(dates), local.hour]


def meter_series(meter: MeterData) -> pd.Series:
    """Return the measured kWh per step, with a UTC index."""
    index = pd.date_range(meter.start_utc, periods=len(meter.kwh),
                          freq=f"{meter.step_minutes}min").tz_convert("UTC")
    return pd.Series(meter.kwh, index, dtype=float)


def read_meter(path: Path, timezone: str, time_column: str | None = None,
               use_column: str | None = None,
               accept_gaps: bool = False) -> tuple[MeterData, tuple[str, ...]]:
    """Read a CSV file with one time and one kWh value per row. Return it with notes.

    Times without an offset are local, or standard time if the file ignores daylight saving.
    """
    table = read_table(Path(path))
    time_column, use_column = pick_columns(table, time_column, use_column)
    use = numbers(table[use_column], use_column)
    times, notes = utc_times(table[time_column], timezone)
    series = pd.Series(use.to_numpy(), times).sort_index()
    if series.index.has_duplicates:
        raise TableError("The meter file has more than one value for the same time.")

    step = series.index.to_series().diff().mode()
    minutes = step.iloc[0].total_seconds() / 60 if len(step) else 0
    if minutes not in STEPS_MINUTES:
        raise TableError("The meter file must have one value per hour, half hour or 15 minutes.")
    full = series.reindex(pd.date_range(series.index[0], series.index[-1],
                                        freq=f"{int(minutes)}min"))
    if len(full.dropna()) != len(series):
        raise TableError("The times in the meter file are not evenly spaced.")
    full, gap_note = _fill(full, minutes / 60, timezone, accept_gaps)
    meter = MeterData(full.index[0].isoformat(), int(minutes),
                      tuple(float(v) for v in full.round(4)))
    return meter, tuple(notes + gap_note)


def _fill(series: pd.Series, step_hours: float, timezone: str,
          accept_gaps: bool) -> tuple[pd.Series, list[str]]:
    missing = series.isna()
    if not missing.any():
        return series, []
    run = (missing != missing.shift()).cumsum()
    hours = missing.groupby(run).transform("size") * step_hours
    longest = hours[missing].max()
    is_long = missing & (hours > MAX_INTERPOLATED_HOURS)
    if is_long.any() and not accept_gaps:
        start = hours[missing].idxmax().tz_convert(timezone)
        raise TableError(f"The meter file has a gap of {longest:g} hours near "
                         f"{start:%Y-%m-%d %H:%M}. Accept gaps to fill it with the average for "
                         "the same weekday and time.")
    if is_long.any():
        local = series.index.tz_convert(timezone)
        average = series.groupby([local.day_of_week, local.hour, local.minute]).transform("mean")
        series = series.where(~is_long, average.fillna(series.mean()))
    total = missing.sum() * step_hours
    return (series.interpolate(limit_direction="both"),
            [f"{total:g} missing hours in the meter file were filled."])


def covers_a_year(meter: MeterData) -> bool:
    return len(meter.kwh) * timedelta(minutes=meter.step_minutes) >= timedelta(days=364)
