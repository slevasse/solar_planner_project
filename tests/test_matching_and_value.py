from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from conftest import clear_sky

from pvviability.matching import Period, build_period
from pvviability.project import (
    Battery, Finance, Household, Location, MeterData, PeakFee, Project, ProjectError, Surface,
    Tariff)
from pvviability.rules import load_rules
from pvviability.value import ValueTable, purchase_price, yearly_value
from pvviability.weather import WeatherData

TZ = "Europe/Stockholm"
RULES = load_rules("SE")
PROJECT = Project(
    "Test", Location(59.33, 18.07), (Surface("South", 35, 180, panel_count=20),),
    household=Household(yearly_kwh=8000, heating_kwh=3000),
    tariff=Tariff(contract="hourly", energy_price_per_kwh=1.08, zone="SE3"),
    finance=Finance(installed_cost=150_000))


class Recent:
    def fetch(self, location, first, last):
        frame = pd.concat([clear_sky(location, y, 30) for y in range(first, last + 1)])
        return WeatherData(frame, "Fake", "db", "2026-12-29T00:00:00+00:00")


def spot(freq="h", start="2024-12-31", end="2026-01-02"):
    index = pd.date_range(start, end, freq=freq, tz="UTC")
    return pd.Series(np.sin(np.arange(len(index))) + 0.5, index)


def period(production, use, prices, step=1.0, start="2025-01-01"):
    index = pd.date_range(start, periods=len(use), freq=pd.Timedelta(hours=step), tz=TZ)
    frame = pd.DataFrame({"production_kwh": production, "use_kwh": use, "spot": prices},
                         index.tz_convert("UTC"), dtype=float)
    return Period(frame, step, TZ, True, (), ())


def test_matched_period_uses_the_same_hours():
    prices = spot()
    p = build_period(PROJECT, None, RULES, Recent(), price_file=prices)
    assert p.matched and len(p.frame) == 8760 and p.step_hours == 1
    assert p.frame.index[0] == pd.Timestamp("2025-01-01", tz=TZ)
    pd.testing.assert_series_equal(p.frame.spot, prices.loc[p.frame.index], check_names=False,
                                   check_freq=False)
    noon = p.frame.tz_convert(TZ).production_kwh["2025-06-21"].idxmax()
    assert noon.hour in (12, 13)  # solar noon is about 12:50 summer time


def test_quarter_hour_prices_give_quarter_hour_steps():
    p = build_period(PROJECT, None, RULES, Recent(), price_file=spot("15min"))
    hourly = build_period(PROJECT, None, RULES, Recent(), price_file=spot())
    assert p.step_hours == 0.25 and len(p.frame) == 4 * 8760
    for column in ("production_kwh", "use_kwh"):
        assert p.frame[column].sum() == pytest.approx(hourly.frame[column].sum())


def test_missing_prices_are_refused():
    prices = spot()
    with pytest.raises(ProjectError, match="2025-03-01"):
        build_period(PROJECT, None, RULES, Recent(),
                     price_file=prices.drop(prices.loc["2025-03-01"].index))


def test_market_prices_without_matching_sun_are_refused():
    with pytest.raises(ProjectError, match="same period"):
        build_period(PROJECT, clear_sky(PROJECT.location), RULES, None, price_file=spot())


def test_meter_data_sets_the_period():
    meter = MeterData("2024-06-30T22:00:00+00:00", 60, (0.5,) * 8784)
    p = build_period(replace(PROJECT, household=Household(meter=meter)), None, RULES, Recent())
    assert not p.matched  # prices are an estimate
    assert len(p.frame) == 8760 and p.frame.use_kwh.sum() == pytest.approx(4380)
    assert p.frame.index[-1] == pd.Timestamp("2025-07-01 21:00", tz="UTC")
    short = MeterData("2024-06-30T22:00:00+00:00", 60, (0.5,) * 2000)
    with pytest.raises(ProjectError, match="whole year"):
        build_period(replace(PROJECT, household=Household(meter=short)), None, RULES, Recent())


def test_estimate_works_offline():
    p = build_period(PROJECT, clear_sky(PROJECT.location), RULES)
    assert not p.matched and any("estimate" in n for n in p.notes)
    assert p.frame.spot.mean() == pytest.approx((1.08 - 0.08) / 1.25)


def test_purchase_price_per_contract():
    n = 24 * 59
    prices = np.r_[np.full(24 * 31, 0.4), np.full(24 * 28, 0.8)]
    p = period(np.zeros(n), np.ones(n), prices)
    fixed_part = 0.08 + 0.26 + 0.362 * 1.25

    def price(**changes):
        project = replace(PROJECT, tariff=replace(PROJECT.tariff, **changes))
        return purchase_price(project, p, RULES)

    assert price(contract="hourly")[0] == pytest.approx(0.4 * 1.25 + fixed_part)
    monthly = price(contract="monthly")
    assert monthly[[0, -1]] == pytest.approx([0.5 + fixed_part, 1.0 + fixed_part])
    np.testing.assert_allclose(price(contract="unknown"), monthly)
    assert price(contract="fixed")[0] == pytest.approx(1.08 + 0.26 + 0.362 * 1.25)
    assert price(reduced_energy_tax=True)[0] == pytest.approx(
        0.5 + fixed_part - 0.096 * 1.25)
    assert price(energy_tax_per_kwh=0.1, vat_pct=20)[0] == pytest.approx(
        0.4 * 1.2 + 0.08 + 0.26 + 0.12)


def test_saving_is_the_difference_between_two_bills():
    p = build_period(PROJECT, clear_sky(PROJECT.location), RULES)
    v = yearly_value(PROJECT, p, RULES)
    self_used = p.frame[["production_kwh", "use_kwh"]].min(axis=1)
    price = purchase_price(PROJECT, p, RULES)
    exported = p.frame.production_kwh - self_used
    assert v.purchase_saving[0] == pytest.approx((self_used * price).sum() / p.years)
    assert v.export_income[0] == pytest.approx((exported * p.frame.spot).sum() / p.years)
    assert v.cost_without[0] == pytest.approx((p.frame.use_kwh * price).sum() / p.years)


def test_negative_export_prices_cost_money_unless_export_stops():
    n = 8760
    p = period(np.full(n, 2.0), np.ones(n), np.where(np.arange(n) % 2, 1.0, -0.5))
    v = yearly_value(PROJECT, p, RULES)
    per_year = n / 2 / p.years
    assert v.export_income[0] == pytest.approx((1.0 - 0.5) * per_year)
    stopping = replace(PROJECT, tariff=replace(
        PROJECT.tariff, stop_export_at_negative_price=True))
    v = yearly_value(stopping, p, RULES)
    assert v.export_income[0] == pytest.approx(per_year)
    assert v.curtailed_kwh[0] == pytest.approx(per_year)


@pytest.mark.parametrize("step", [1.0, 0.25])
def test_peak_fee_by_hand(step):
    # January only. The three highest days use 5, 4 and 3 kW in one hour.
    per_hour = round(1 / step)
    use = np.ones(24 * 31)
    use[[24 * 7 + 18, 24 * 7 + 19, 24 * 8 + 18, 24 * 9 + 18]] = 5, 4.9, 4, 3  # 8 to 10 January
    use[24 * 11 + 18] = 9  # a Sunday
    use[24 * 9 + 3] = 8    # at night
    steps = np.repeat(use * step, per_hour)
    p = period(np.zeros(len(steps)), steps, np.zeros(len(steps)), step)
    fee = PeakFee(50.0, peaks=3, months=(1, 2), first_hour=7, last_hour=20, weekdays_only=True)
    project = replace(PROJECT, tariff=replace(PROJECT.tariff, peak_fees=(fee,)))
    v = yearly_value(project, p, RULES)
    assert v.peak_fees_without[0] * p.years == pytest.approx(50 * (5 + 4 + 3) / 3)


def test_value_table_is_close_to_exact_runs():
    fee = PeakFee(50.0, months=(11, 12, 1, 2, 3))
    project = replace(PROJECT, battery=Battery(), tariff=replace(
        PROJECT.tariff, peak_fees=(fee,)))
    p = build_period(project, clear_sky(project.location), RULES)
    table = ValueTable(project, p, RULES, (0.7, 1.2), (0.85, 1.15))
    rng = np.random.default_rng(1)
    scales = rng.uniform([0.7, 0.85, 0.6], [1.2, 1.15, 1.0], (20, 3)).T
    exact, read = yearly_value(project, p, RULES, *scales), table(*scales)
    np.testing.assert_allclose(read.saving, exact.saving, rtol=0.003)
    np.testing.assert_allclose(read.self_used_kwh, exact.self_used_kwh, rtol=0.003)
