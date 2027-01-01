"""Reading CSV files from users: separators, decimal commas and local times."""

import csv
from pathlib import Path

import pandas as pd

from .words import Message


class TableError(ValueError):
    """A file that cannot be used. The message is written for the user."""


def read_table(path: Path) -> pd.DataFrame:
    """Read a CSV file with any separator, as texts. A title above the table is skipped."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = path.read_text(encoding="cp1252")
    except OSError as e:
        raise TableError(f"Could not read {path}: {e.strerror}.") from e
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) < 3:
        raise TableError(Message("error_table_short", file=Path(path).name))
    middle = lines[len(lines) // 2]
    separator = max(";\t,", key=lambda s: (middle.count(s), -";\t,".index(s)))
    if middle.count(";"):
        separator = ";"  # commas are then decimal commas
    rows = list(csv.reader(lines, delimiter=separator))
    width = len(rows[len(rows) // 2])
    if width < 2:
        raise TableError(Message("error_table_columns", file=Path(path).name))
    start = next(i for i, row in enumerate(rows) if len(row) == width)  # skips a title above
    names = [name.strip() for name in rows[start]]
    return pd.DataFrame([row for row in rows[start + 1:] if len(row) == width], columns=names)


def pick_columns(table: pd.DataFrame, time_column, use_column) -> tuple[str, str]:
    """Return the names of the column with times and the one with values, or say what to choose."""
    names = ", ".join(table.columns)
    for name in (time_column, use_column):
        if name is not None and name not in table.columns:
            raise TableError(Message("error_no_column", name=name, names=names))
    if time_column is None or use_column is None:
        if len(table.columns) != 2:
            raise TableError(Message("error_which_column", names=names))
        time_column = time_column or table.columns[0]
        use_column = use_column or table.columns[1]
    return time_column, use_column


def numbers(column: pd.Series, name: str, allow_negative: bool = False) -> pd.Series:
    """Turn texts such as "1 234,5" into numbers. Empty cells become NaN."""
    text = column.str.replace(r"[\s\u00a0]", "", regex=True)
    if text.str.contains(",").any() and not text.str.contains(".", regex=False).any():
        text = text.str.replace(",", ".")
    values = pd.to_numeric(text.where(text != ""), errors="coerce")
    if values.isna().any() and (bad := text[values.isna() & (text != "") & text.notna()]).size:
        raise TableError(Message("error_cell", value=bad.iloc[0], name=name))
    if not allow_negative and (values < 0).any():
        raise TableError(Message("error_negative", name=name))
    return values


def utc_times(column: pd.Series, timezone: str) -> tuple[pd.DatetimeIndex, list[str]]:
    """Turn local times into UTC. Also returns notes for the user about how they were read."""
    text = column.str.strip().str.split(r"\s+-\s+", regex=True).str[0]  # such as "00:00 - 01:00"
    try:
        if text.str.contains(r"(?:Z|[+-]\d\d:?\d\d)$", regex=True).all():
            return pd.DatetimeIndex(pd.to_datetime(text, utc=True, format="ISO8601")), []
        day_first = bool(text.str.match(r"\d{1,2}[./]\d{1,2}[./]\d{4}").iloc[0])
        times = pd.DatetimeIndex(pd.to_datetime(text, dayfirst=day_first, format="mixed"))
    except (ValueError, TypeError) as e:
        raise TableError(Message("error_time", value=text.iloc[0])) from e

    skipped = times.tz_localize(timezone, nonexistent="NaT", ambiguous=True).isna()
    if skipped.any():
        winter = pd.Timestamp(f"{times[0].year}-01-01", tz=timezone).utcoffset()
        return (times - winter).tz_localize("UTC"), [Message("note_standard_time")]
    # When the clock goes back, the first of two equal times is summer time.
    summer = ~times.duplicated(keep="first")
    return times.tz_localize(timezone, ambiguous=summer).tz_convert("UTC"), []
