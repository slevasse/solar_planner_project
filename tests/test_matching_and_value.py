from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from conftest import clear_sky

from pvviability.analysis import Sources, analyse
from pvviability.matching import Period, build_period
from pvviability.project import (
    Battery, Finance, Household, Location, MeterData, PeakFee, Project, ProjectError, Surface,
    Tariff)
from pvviability.report import report_html
from pvviability.rules import load_rules
from pvviability.value import ValueTable, purchase_price, yearly_value
from pvviability.weather import WeatherData
from pvviability.words import text

TZ = "Europe/Stockholm"
RULES = load_rules("SE")
PROJECT = Project(
    "Test", Location(59.33, 18.07), (Surface("South", 35, 180, panel_count=20),),
    household=Household(yearly_kwh=8000, heating_kwh=3000),
    tariff=Tariff(contract="hourly", energy_price_per_kwh=1.08, zone="SE3"),
    finance=Finance(installed_cost=150_000), price_year=2025, price_years=1)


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


class Market:
    """Prices with another level for each year, by the hour until 2025."""

    name, first = "Fake", pd.Timestamp("2022-11-01", tz=TZ)

    def __init__(self):
        self.asked = []

    def fetch(self, zone, start, end):
        self.asked.append((start, end))
        index = pd.date_range(start, end, freq="h" if end.year < 2026 and start.year < 2024
                              else "15min", inclusive="left")
        level = pd.Series(index.tz_convert(TZ).year, index).map({2022: .7, 2023: .5, 2024: .3,
                                                                 2025: .4, 2026: .6})
        return level + 0.2 * np.sin(np.arange(len(index)))


STEADY = replace(PROJECT, household=Household(yearly_kwh=8000), price_years=3)


@pytest.mark.parametrize("battery", [None, Battery(), Battery(strategy="prices")])
def test_several_price_years_give_the_average_of_one_year_each(battery):
    project = replace(STEADY, battery=battery)
    together = build_period(project, None, RULES, Recent(), Market())
    apart = [build_period(replace(project, price_years=1, price_year=y), None, RULES, Recent(),
                          Market()) for y in (2023, 2024, 2025)]
    assert list(together.by_year()) == ["2023", "2024", "2025"]
    assert together.matched and together.years == pytest.approx(3, abs=0.01)
    value = yearly_value(project, together, RULES)
    each = [yearly_value(project, p, RULES) for p in apart]
    for name in ("saving", "used_kwh", "exported_kwh", "produced_kwh"):
        assert getattr(value, name)[0] == pytest.approx(
            np.mean([getattr(v, name)[0] for v in each]), rel=0.002)
    table = ValueTable(project, together, RULES, (0.8, 1.2), (0.9, 1.1))
    assert table(1.0, 1.0, 1.0).saving == pytest.approx(value.saving[0], rel=0.003)
    for name, v in zip(together.by_year(), each):
        assert table.of_year(name)(1.0, 1.0, 1.0).saving == pytest.approx(v.saving[0], rel=0.004)


def test_years_without_prices_are_left_out_and_named():
    market = Market()
    p = build_period(replace(STEADY, price_years=5), None, RULES, Recent(), market)
    assert list(p.by_year()) == ["2023", "2024", "2025"]
    assert len(market.asked) == 3  # each year is kept in a file of its own
    assert any("3 of the 5 years" in n for n in p.notes)
    own = build_period(STEADY, None, RULES, Recent(), price_file=spot())
    assert list(own.by_year()) == ["2025"] and any("1 of the 3 years" in n for n in own.notes)
    enough = build_period(STEADY, None, RULES, Recent(), Market())
    assert not any("years you asked for" in n for n in enough.notes)
    bill = build_period(STEADY, None, RULES, Recent())
    assert len(bill.frame) == 8760 and not any("years you asked for" in n for n in bill.notes)


def test_meter_data_is_repeated_on_the_same_weekday_in_the_other_years():
    hours = pd.date_range("2024-07-01", "2025-07-01", freq="h", tz=TZ, inclusive="left")
    kwh = hours.hour + 24 * hours.day_of_week  # tells the weekday and the hour
    meter = MeterData(hours[0].isoformat(), 60, tuple(map(float, kwh)))
    p = build_period(replace(STEADY, household=Household(meter=meter)), None, RULES, Recent(),
                     Market())
    names = list(p.by_year())
    assert names[-1] == "2024-07-01 – 2025-06-30"
    assert names == ["2022-07-01 – 2023-06-30", "2023-07-01 – 2024-06-30", names[-1]][-len(names):]
    assert len(names) == 2  # there are no prices for the summer of 2022
    use = p.frame.use_kwh.resample("h").sum()
    local = use.index.tz_convert(TZ)
    np.testing.assert_allclose(use, local.hour + 24 * local.day_of_week, atol=1.01)
    assert (abs(use - local.hour - 24 * local.day_of_week) > 0.01).sum() <= 2  # the clock change
    assert any("weekday" in n for n in p.notes)


def test_prices_by_the_hour_and_then_by_the_quarter():
    prices = pd.concat([spot(end="2025-09-30 21:00"), spot("15min", "2025-09-30 22:00")])
    p = build_period(PROJECT, None, RULES, Recent(), price_file=prices)
    assert p.step_hours == 0.25
    march = prices[pd.Timestamp("2025-03-01 10:00", tz="UTC")]
    assert (p.frame.spot["2025-03-01 10:00":"2025-03-01 10:45"] == march).all()


def test_the_result_with_the_prices_of_each_year():
    a = analyse(STEADY, Sources(Recent(), recent=Recent(), market=Market()), (2023, 2025))
    years = a.price_effects
    assert [y.name for y in years] == ["2023", "2024", "2025"]
    assert [y.spot for y in years] == pytest.approx([0.5, 0.3, 0.4], abs=0.01)
    assert years[0].saving > years[2].saving > years[1].saving
    assert years[0].net_present_value > years[1].net_present_value
    assert np.mean([y.saving for y in years]) == pytest.approx(
        a.flow.purchase_saving[0, 1] + a.flow.export_income[0, 1], rel=0.001)
    assert np.mean([y.net_present_value for y in years]) == pytest.approx(
        a.flow.net_present_value[0], rel=0.01)
    assert years[1].per_kwh == pytest.approx(years[1].saving / a.value.produced_kwh[0], rel=0.02)
    alone = analyse(replace(STEADY, price_years=1),
                    Sources(Recent(), recent=Recent(), market=Market()), (2023, 2025))
    assert [y.name for y in alone.price_effects] == ["2025"]
    bill = analyse(STEADY, Sources(Recent(), recent=Recent()), (2023, 2025))
    assert bill.price_effects == ()
    # The table is in the report, but not when there is nothing to compare.
    assert "2023" in report_html([a]).split(text("chart_years"))[1][:20_000]
    assert text("chart_years") not in report_html([alone]) + report_html([bill])
