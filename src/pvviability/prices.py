"""Electricity spot prices without VAT, in the project's currency per kWh."""

import hashlib
import io
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Callable
from functools import cache
from importlib.resources import files
from pathlib import Path
from typing import Protocol

import numpy as np
import pandas as pd
import requests

from .tables import TableError, numbers, pick_columns, read_table, utc_times
from .words import Message

ENTSOE_URL = "https://web-api.tp.entsoe.eu/api"
ECB_URL = "https://data-api.ecb.europa.eu/service/data/EXR/D.{currency}.EUR.SP00.A"
TIMEOUT_S = 60
MAX_DAYS = 360  # ENTSO-E allows one year per request
TOKEN_VARIABLE = "ENTSOE_TOKEN"
ENTSOE_LOGIN = "https://transparency.entsoe.eu/"
ENTSOE_HELP = "https://transparencyplatform.zendesk.com/hc/en-us/articles/12845911031188"
CHECKED_DAY = pd.Timestamp("2025-01-15", tz="UTC")  # any day with prices will do

ZONES = {
    "SE1": "10Y1001A1001A44P", "SE2": "10Y1001A1001A45N",
    "SE3": "10Y1001A1001A46L", "SE4": "10Y1001A1001A47J"}
UNITS = {"öre/kWh": 0.01, "SEK/kWh": 1.0, "SEK/MWh": 0.001}


class PriceError(RuntimeError):
    """Prices that cannot be had or used. The message is written for the user."""


class PriceSource(Protocol):
    name: str

    def fetch(self, zone: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series: ...


@cache
def _pattern() -> np.ndarray:
    source = files("pvviability") / "data" / "price_pattern.csv"
    with source.open(encoding="utf-8") as f:
        return pd.read_csv(f, index_col="month").to_numpy()


def typical_prices(index: pd.DatetimeIndex, timezone: str, average: float) -> pd.Series:
    """Return an estimate: average Swedish price movements over the day and year."""
    local = index.tz_convert(timezone)
    shape = _pattern()[local.month - 1, local.hour]
    return pd.Series(average * shape / shape.mean(), index)


def read_prices(path: Path, timezone: str, unit: str = "SEK/kWh",
                time_column: str | None = None, price_column: str | None = None) -> pd.Series:
    """Read a CSV file with spot prices without VAT. Negative prices are allowed."""
    if unit not in UNITS:
        raise PriceError(f"The unit must be one of: {', '.join(UNITS)}.")
    try:
        table = read_table(Path(path))
        time_column, price_column = pick_columns(table, time_column, price_column)
        times, _ = utc_times(table[time_column], timezone)
        values = numbers(table[price_column], price_column, allow_negative=True)
    except TableError as e:
        raise PriceError(Message("error_price_file", reason=e)) from e
    prices = pd.Series(values.to_numpy() * UNITS[unit], times).sort_index().dropna()
    if prices.index.has_duplicates:
        raise PriceError(Message("error_price_twice"))
    return prices


class EntsoePrices:
    """Day-ahead prices from ENTSO-E with the user's own token, and ECB exchange rates."""

    name = "ENTSO-E Transparency Platform, with exchange rates from the European Central Bank"

    def __init__(self, token: str | None, cache_dir: Path, currency: str = "SEK",
                 get: Callable = requests.get):
        self._token, self._cache, self._currency = token, Path(cache_dir), currency
        self._get = get

    def fetch(self, zone: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
        code = ZONES.get(zone, zone)
        if not re.fullmatch(r"10Y[A-Z0-9-]{13}", code):
            raise PriceError(Message("error_unknown_zone", zone=zone, zones=", ".join(ZONES)))
        name = f"entsoe_{code}_{self._currency}_{start:%Y%m%d%H}-{end:%Y%m%d%H}.csv"
        file = self._cache / name
        if not file.exists():
            if not self._token:
                raise PriceError(Message("error_token_missing", name=TOKEN_VARIABLE))
            prices = self._download(code, start, end)
            self._cache.mkdir(parents=True, exist_ok=True)
            handle, temporary = tempfile.mkstemp(dir=self._cache, suffix=".tmp")
            os.close(handle)
            prices.rename("price").to_csv(temporary, index_label="time_utc")
            os.replace(temporary, file)
        table = pd.read_csv(file, index_col="time_utc")
        return pd.Series(table["price"].to_numpy(), pd.to_datetime(table.index, utc=True))

    def check_token(self) -> None:
        """Ask for one day of prices. PriceError says what is wrong. Nothing is stored."""
        if not self._token:
            raise PriceError(Message("error_token_missing", name=TOKEN_VARIABLE))
        self._day_ahead(ZONES["SE3"], CHECKED_DAY, CHECKED_DAY + pd.Timedelta(days=1))

    def _day_ahead(self, code: str, first: pd.Timestamp, last: pd.Timestamp) -> pd.Series:
        """Return prices in EUR/MWh."""
        return _parse(self._request(ENTSOE_URL, {
            "documentType": "A44", "in_Domain": code, "out_Domain": code,
            "periodStart": f"{first:%Y%m%d%H%M}", "periodEnd": f"{last:%Y%m%d%H%M}",
            "securityToken": self._token}))

    def _download(self, code: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
        parts = []
        first = start
        while first < end:
            last = min(first + pd.Timedelta(days=MAX_DAYS), end)
            parts.append(self._day_ahead(code, first, last))
            first = last
        euros = pd.concat(parts)
        euros = euros[~euros.index.duplicated()].sort_index()
        euros = euros[(euros.index >= start) & (euros.index < end)]
        if euros.empty:
            raise PriceError(Message("error_no_prices"))
        return euros * self._rates(euros.index) / 1000

    def _rates(self, index: pd.DatetimeIndex) -> np.ndarray:
        if self._currency == "EUR":
            return np.ones(len(index))
        text = self._request(ECB_URL.format(currency=self._currency), {
            "startPeriod": f"{index[0] - pd.Timedelta(days=10):%Y-%m-%d}",
            "endPeriod": f"{index[-1]:%Y-%m-%d}", "format": "csvdata"})
        table = pd.read_csv(io.StringIO(text))
        rates = pd.Series(table["OBS_VALUE"].to_numpy(),
                          pd.to_datetime(table["TIME_PERIOD"], utc=True)).sort_index()
        return rates.reindex(index, method="ffill").bfill().to_numpy()

    def _request(self, url: str, params: dict) -> str:
        # The error of requests holds the address, and with it the token, so it is not passed on.
        name = "ENTSO-E" if url == ENTSOE_URL else "The European Central Bank"
        try:
            reply = self._get(url, params=params, timeout=TIMEOUT_S)
        except requests.RequestException:
            raise PriceError(Message("error_price_source", name=name)) from None
        if reply.status_code in (401, 403) and url == ENTSOE_URL:
            raise PriceError(Message("error_token"))
        if reply.status_code >= 400:
            raise PriceError(Message("error_price_refused", name=name, code=reply.status_code))
        return reply.text


def _parse(text: str) -> pd.Series:
    """Read the price document. A position that is left out repeats the one before it."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        raise PriceError(Message("error_price_answer")) from None
    for element in root.iter():
        element.tag = element.tag.split("}")[-1]
    parts = []
    for period in root.iter("Period"):
        start = pd.Timestamp(period.findtext("timeInterval/start"))
        end = pd.Timestamp(period.findtext("timeInterval/end"))
        step = pd.Timedelta(minutes=int(re.search(r"\d+", period.findtext("resolution"))[0]))
        index = pd.date_range(start, end, freq=step, inclusive="left")
        prices = pd.Series(np.nan, index)
        for point in period.iter("Point"):
            prices.iloc[int(point.findtext("position")) - 1] = float(
                point.findtext("price.amount"))
        parts.append(prices.ffill().resample("15min").ffill().reindex(
            pd.date_range(start, end, freq="15min", inclusive="left"), method="ffill"))
    if not parts:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"))
    joined = pd.concat(parts)
    # The hourly and quarter-hourly auctions can overlap. The first one listed counts.
    return joined[~joined.index.duplicated()].sort_index()
