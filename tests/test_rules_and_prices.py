import datetime as dt
import json

import numpy as np
import pandas as pd
import pytest
import requests

from pvviability.prices import EntsoePrices, PriceError, read_prices, typical_prices
from pvviability.rules import RuleError, load_rules

TZ = "Europe/Stockholm"


def test_rules_follow_the_date():
    rules = load_rules("SE")
    assert rules.value("energy_tax_per_kwh", "2026-06-01") == 0.360
    assert rules.value("energy_tax_per_kwh", "2027-01-01") == 0.362
    assert rules.value("solar_deduction_pct", "2027-01-01") == 15
    with pytest.raises(RuleError, match="solar_deduction_pct"):
        rules.value("solar_deduction_pct", "2020-01-01")


def test_every_rule_has_a_source():
    for name, entries in load_rules("SE").rules.items():
        assert all(e["source"] and e["from"] for e in entries), name


def test_old_rules_give_a_warning():
    rules = load_rules("SE")
    checked = dt.date.fromisoformat(rules.last_checked)
    assert rules.age_warning(checked + dt.timedelta(days=360)) is None
    assert "12 months" in rules.age_warning(checked + dt.timedelta(days=370))


def test_an_edited_rule_file_needs_no_code(tmp_path):
    f = tmp_path / "rules.json"
    f.write_text(json.dumps({"country": "X", "currency": "SEK", "last_checked": "2027-01-01",
                             "maintainer": "m", "rules": {"vat_pct": [
                                 {"from": "2020-01-01", "value": 20, "source": "s"}]}}))
    assert load_rules("SE", f).value("vat_pct", "2027-01-01") == 20
    f.write_text("{}")
    with pytest.raises(RuleError, match="rules.json"):
        load_rules("SE", f)


def test_typical_prices_have_the_right_average():
    index = pd.date_range("2025-01-01", periods=8760, freq="h", tz="UTC")
    prices = typical_prices(index, TZ, 0.8)
    assert prices.mean() == pytest.approx(0.8)
    local = prices.tz_convert(TZ)
    summer = local[local.index.month == 7]
    by_hour = summer.groupby(summer.index.hour).mean()
    assert by_hour[13] < by_hour[20]  # solar power lowers the price in the middle of the day


def test_price_file(tmp_path):
    f = tmp_path / "p.csv"
    index = pd.date_range("2025-01-01", periods=48, freq="h")
    f.write_text("Tid;SE3 (öre/kWh)\n" + "\n".join(
        f"{t:%Y-%m-%d %H:%M};{str(v).replace('.', ',')}"
        for t, v in zip(index, np.arange(48) - 2.5)), encoding="utf-8")
    prices = read_prices(f, TZ, unit="öre/kWh")
    assert prices.iloc[0] == pytest.approx(-0.025)  # negative prices are allowed
    assert prices.index[0] == pd.Timestamp("2024-12-31 23:00", tz="UTC")
    with pytest.raises(PriceError, match="unit"):
        read_prices(f, TZ, unit="EUR")


XML = """<?xml version="1.0" encoding="utf-8"?>
<Publication_MarketDocument xmlns="urn:iec62325.351:tc57wg16:451-3:publicationdocument:7:3">
 <TimeSeries><currency_Unit.name>EUR</currency_Unit.name><Period>
  <timeInterval><start>2025-09-29T22:00Z</start><end>2025-09-30T02:00Z</end></timeInterval>
  <resolution>PT60M</resolution>
  <Point><position>1</position><price.amount>50</price.amount></Point>
  <Point><position>2</position><price.amount>-10</price.amount></Point>
  <Point><position>4</position><price.amount>30</price.amount></Point>
 </Period></TimeSeries>
 <TimeSeries><Period>
  <timeInterval><start>2025-09-30T02:00Z</start><end>2025-09-30T03:00Z</end></timeInterval>
  <resolution>PT15M</resolution>
  <Point><position>1</position><price.amount>10</price.amount></Point>
  <Point><position>2</position><price.amount>20</price.amount></Point>
  <Point><position>3</position><price.amount>30</price.amount></Point>
 </Period></TimeSeries>
</Publication_MarketDocument>"""
RATES = "KEY,TIME_PERIOD,OBS_VALUE\nx,2025-09-26,11\nx,2025-09-30,12\n"


class Reply:
    def __init__(self, text, status=200):
        self.text, self.status_code = text, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError("https://x?securityToken=SECRET", response=self)


def fake_get(calls):
    def get(url, params, timeout):
        calls.append(params)
        return Reply(RATES if "ecb" in url else XML)
    return get


def test_entsoe_prices(tmp_path):
    calls = []
    source = EntsoePrices("SECRET", tmp_path, get=fake_get(calls))
    start = pd.Timestamp("2025-09-29 22:00", tz="UTC")
    end = pd.Timestamp("2025-09-30 03:00", tz="UTC")
    prices = source.fetch("SE3", start, end)
    # A position that is left out repeats the one before it. EUR per MWh to SEK per kWh.
    assert prices[start] == pytest.approx(50 * 11 / 1000)
    assert prices[pd.Timestamp("2025-09-30 00:00", tz="UTC")] == pytest.approx(-10 * 12 / 1000)
    assert prices[pd.Timestamp("2025-09-30 02:45", tz="UTC")] == pytest.approx(30 * 12 / 1000)
    assert len(prices) == 20 and calls[0]["in_Domain"] == "10Y1001A1001A46L"

    count = len(calls)
    pd.testing.assert_series_equal(source.fetch("SE3", start, end), prices, check_freq=False)
    assert len(calls) == count  # from the cache
    assert not any("SECRET" in f.read_text(errors="ignore") for f in tmp_path.iterdir())


def test_entsoe_errors_are_plain_and_hide_the_token(tmp_path):
    start = pd.Timestamp("2025-01-01", tz="UTC")
    end = start + pd.Timedelta(days=1)

    def refuse(url, params, timeout):
        return Reply("", 401)

    with pytest.raises(PriceError, match="token") as e:
        EntsoePrices("SECRET", tmp_path, get=refuse).fetch("SE3", start, end)
    assert "SECRET" not in str(e.value)
    with pytest.raises(PriceError, match="SE9"):
        EntsoePrices("SECRET", tmp_path, get=refuse).fetch("SE9", start, end)
    with pytest.raises(PriceError, match="file"):  # says what to do instead
        EntsoePrices(None, tmp_path, get=refuse).fetch("SE3", start, end)


def test_checking_a_token(tmp_path):
    calls = []
    EntsoePrices("SECRET", tmp_path, get=fake_get(calls)).check_token()
    assert len(calls) == 1 and calls[0]["securityToken"] == "SECRET"  # no exchange rates
    assert calls[0]["in_Domain"] == "10Y1001A1001A46L" and not list(tmp_path.iterdir())


def test_a_token_that_cannot_be_checked(tmp_path):
    def answers(reply):
        def get(url, params, timeout):
            if isinstance(reply, Exception):
                raise reply
            return reply
        return get

    said = {}
    for name, token, reply in (
            ("missing", "", Reply(XML)), ("refused", "SECRET", Reply("", 401)),
            ("offline", "SECRET", requests.ConnectionError("https://x?securityToken=SECRET")),
            ("busy", "SECRET", Reply("", 503))):
        with pytest.raises(PriceError) as e:
            EntsoePrices(token, tmp_path, get=answers(reply)).check_token()
        said[name] = str(e.value)
        assert "SECRET" not in said[name]
    assert len(set(said.values())) == 4
