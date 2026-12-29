import numpy as np
import pandas as pd
import pytest

from pvviability.consumption import (
    added_loads, meter_series, read_meter, typical_use)
from pvviability.project import Household
from pvviability.tables import TableError

TZ = "Europe/Stockholm"


def year(y=2025):
    return pd.date_range(f"{y}-01-01", f"{y + 1}-01-01", freq="h", tz=TZ,
                         inclusive="left").tz_convert("UTC")


def cold_winter(index):
    return pd.Series(np.where(index.month.isin([4, 5, 6, 7, 8, 9]), 20.0, 0.0), index)


def test_typical_use_adds_up_and_follows_the_day():
    index = year()
    use = typical_use(Household(yearly_kwh=5000), index, TZ, cold_winter(index))
    assert use.sum() == pytest.approx(5000, rel=0.005)
    assert use.min() > 0
    by_hour = use.groupby(use.index.tz_convert(TZ).hour).mean()
    assert by_hour[19] > 2 * by_hour[3]


def test_weekdays_match_the_measured_weekdays():
    # The same weekday of the same week must give the same day in every year.
    a = typical_use(Household(yearly_kwh=1000), year(2025), TZ, cold_winter(year(2025)))
    b = typical_use(Household(yearly_kwh=1000), year(2019), TZ, cold_winter(year(2019)))
    a, b = a.tz_convert(TZ), b.tz_convert(TZ)
    # 4 June 2025 and 5 June 2019 are both Wednesdays.
    np.testing.assert_allclose(a["2025-06-04"].to_numpy(), b["2019-06-05"].to_numpy())


def test_heating_falls_in_the_cold_months():
    index = year()
    plain = typical_use(Household(yearly_kwh=5000), index, TZ, cold_winter(index))
    heated = typical_use(Household(yearly_kwh=15000, heating_kwh=10000), index, TZ,
                         cold_winter(index))
    assert heated.sum() == pytest.approx(15000, rel=0.005)
    extra = (heated - plain).groupby(index.month).sum()
    assert extra[1] > 5 * extra[7] > 0  # hot water is needed in summer too


def test_electric_car_charges_at_night():
    index = year()
    extra = added_loads(Household(yearly_kwh=1, ev_kwh=3650, ev_power_kw=4), index, TZ,
                        cold_winter(index))
    assert extra.sum() == pytest.approx(3650)
    day = extra.tz_convert(TZ)["2025-06-04"]
    # 10 kWh at 4 kW from 22:00: 4 kWh, 4 kWh, and the last 2 kWh after midnight.
    assert day.iloc[22] == pytest.approx(4) and day.iloc[23] == pytest.approx(4)
    assert day.iloc[0] == pytest.approx(2) and day.iloc[1] == 0


def write(path, times, values, header="Time;Use", sep=";", comma=True):
    text = [str(v).replace(".", ",") if comma else str(v) for v in values]
    path.write_text(header + "\n" + "\n".join(
        f"{t}{sep}{v}" for t, v in zip(times, text)) + "\n", encoding="utf-8")
    return path


def local_times(freq="h", y=2025):
    index = pd.date_range(f"{y}-01-01", f"{y + 1}-01-01", freq=freq, tz=TZ, inclusive="left")
    return [t.strftime("%Y-%m-%d %H:%M") for t in index]


def test_meter_file_in_local_time_with_decimal_commas(tmp_path):
    times = local_times()
    f = write(tmp_path / "m.csv", times, np.arange(len(times)) / 1000)
    meter, notes = read_meter(f, TZ)
    series = meter_series(meter)
    assert (len(series), meter.step_minutes, notes) == (8760, 60, ())
    np.testing.assert_allclose(series, np.arange(8760) / 1000, atol=1e-4)
    assert series.index[0] == pd.Timestamp("2024-12-31 23:00", tz="UTC")


def test_quarter_hours_and_named_columns(tmp_path):
    times = local_times("15min")
    f = tmp_path / "m.csv"
    f.write_text("Id,Start,Kvalitet,Energi (kWh)\n" + "\n".join(
        f"7,{t},ok,0.25" for t in times), encoding="utf-8")
    meter, _ = read_meter(f, TZ, time_column="Start", use_column="Energi (kWh)")
    assert (meter.step_minutes, len(meter.kwh)) == (15, 35040)
    with pytest.raises(TableError, match="Kvalitet"):  # the message lists the columns
        read_meter(f, TZ)


def test_file_in_standard_time_all_year(tmp_path):
    # 02:00 on 30 March 2025 does not exist in local time, so this file never changes the clock.
    index = pd.date_range("2025-01-01", periods=8760, freq="h")
    f = write(tmp_path / "m.csv", index.strftime("%Y-%m-%d %H:%M"), np.arange(8760))
    meter, notes = read_meter(f, TZ)
    series = meter_series(meter)
    assert series[pd.Timestamp("2025-07-01 11:00", tz="UTC")] == 181 * 24 + 12
    assert "standard time" in notes[0]


def test_timestamps_with_an_offset(tmp_path):
    index = pd.date_range("2025-01-01", periods=8760, freq="h", tz="UTC")
    f = write(tmp_path / "m.csv", [t.isoformat() for t in index], np.arange(8760))
    assert meter_series(read_meter(f, TZ)[0]).index[0] == index[0]


def test_gaps_in_a_meter_file(tmp_path):
    times, values = local_times(), np.arange(8760) % 24 / 10
    short = write(tmp_path / "s.csv", times[:100] + times[102:], [*values[:100], *values[102:]])
    meter, notes = read_meter(short, TZ)
    assert len(meter.kwh) == 8760 and "2 missing hours" in notes[0]
    long = write(tmp_path / "l.csv", times[:100] + times[110:], [*values[:100], *values[110:]])
    with pytest.raises(TableError, match="10 hours"):
        read_meter(long, TZ)
    meter, _ = read_meter(long, TZ, accept_gaps=True)
    assert len(meter.kwh) == 8760 and not np.isnan(meter.kwh).any()


@pytest.mark.parametrize("text, message", [
    ("", "empty"),
    ("Time;Use\nhello;1\nthere;2\n", "date"),
    ("Time;Use\n2025-01-01 00:00;x\n2025-01-01 01:00;y\n", "number"),
    ("Time;Use\n2025-01-01 00:00;1\n2025-01-01 01:00;-2\n", "negative"),
    ("Time;Use\n2025-01-01 00:00;1\n2025-02-01 00:00;2\n2025-03-01 00:00;2\n", "hour"),
])
def test_unusable_files_are_explained(tmp_path, text, message):
    f = tmp_path / "bad.csv"
    f.write_text(text, encoding="utf-8")
    with pytest.raises(TableError, match=message):
        read_meter(f, TZ)


def test_meter_data_can_stand_in_for_another_year(tmp_path):
    f = write(tmp_path / "m.csv", local_times(), np.full(8760, 0.5))
    meter, _ = read_meter(f, TZ)
    use = typical_use(Household(meter=meter), year(2020), TZ, cold_winter(year(2020)))
    assert len(use) == 8784 and use.sum() == pytest.approx(4392)
