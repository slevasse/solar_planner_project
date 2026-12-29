import numpy as np
import pandas as pd
import pytest
import requests

from pvviability.project import Location
from pvviability.weather import (
    Gap, PvgisSource, WeatherError, WeatherGapError, fill_gaps)

STOCKHOLM = Location(59.33, 18.07)


def weather(first, last):
    index = pd.date_range(f"{first}-01-01 00:10", f"{last}-12-31 23:10", freq="h", tz="UTC")
    n = np.arange(len(index), dtype=float)
    return pd.DataFrame({"ghi": n % 24, "dhi": n % 24 / 2, "temp_air": n / 100,
                         "wind_speed": 2.0}, index=index)


@pytest.fixture
def fake_get():
    def get(**kw):
        get.calls.append(kw)
        w = weather(kw["start"], kw["end"])
        data = pd.DataFrame({
            "poa_direct": w.ghi - w.dhi, "poa_sky_diffuse": w.dhi, "poa_ground_diffuse": 0.0,
            "solar_elevation": 0.0, "temp_air": w.temp_air, "wind_speed": w.wind_speed,
            "Int": 0})
        return data, {"inputs": {"meteo_data": {"radiation_db": "PVGIS-SARAH3"}}}
    get.calls = []
    return get


def raising(error):
    def get(**kw):
        raise error
    return get


failing_get = raising(requests.ConnectionError())
refusing_get = raising(requests.HTTPError("Location over the sea"))


def test_request_settings(tmp_path, fake_get):
    PvgisSource(tmp_path, fake_get).fetch(STOCKHOLM, 2021, 2023)
    kw = fake_get.calls[0]
    assert kw["usehorizon"] is False and kw["surface_tilt"] == 0
    assert kw["components"] is True and kw["url"].endswith("/api/v5_3/")


def test_columns_and_timestamps_kept(tmp_path, fake_get):
    data = PvgisSource(tmp_path, fake_get).fetch(STOCKHOLM, 2021, 2023)
    f = data.frame
    assert list(f.columns) == ["ghi", "dhi", "temp_air", "wind_speed"]
    assert str(f.index.tz) == "UTC" and set(f.index.minute) == {10}
    pd.testing.assert_frame_equal(f, weather(2021, 2023), check_freq=False,
                                  check_index_type=False, check_names=False)
    assert (data.source, data.database) == ("PVGIS 5.3", "PVGIS-SARAH3")


def test_cache_works_offline(tmp_path, fake_get):
    first = PvgisSource(tmp_path, fake_get).fetch(STOCKHOLM, 2021, 2023)
    second = PvgisSource(tmp_path, failing_get).fetch(STOCKHOLM, 2021, 2023)
    pd.testing.assert_frame_equal(first.frame, second.frame, check_exact=True)
    assert second.downloaded_at == first.downloaded_at


def test_cache_is_separate_per_place_and_period(tmp_path, fake_get):
    source = PvgisSource(tmp_path, fake_get)
    source.fetch(STOCKHOLM, 2021, 2023)
    source.fetch(STOCKHOLM, 2022, 2023)
    source.fetch(Location(55.61, 13.0), 2021, 2023)
    assert len(fake_get.calls) == 3


def test_damaged_cache_is_downloaded_again(tmp_path, fake_get):
    source = PvgisSource(tmp_path, fake_get)
    first = source.fetch(STOCKHOLM, 2021, 2023)
    for f in tmp_path.glob("*.csv.gz"):
        f.write_bytes(f.read_bytes()[:1000])
    pd.testing.assert_frame_equal(source.fetch(STOCKHOLM, 2021, 2023).frame, first.frame)
    assert len(fake_get.calls) == 2


@pytest.mark.parametrize("error", [
    requests.ConnectionError(), requests.Timeout(), ValueError("not JSON"), KeyError("outputs"),
    requests.HTTPError("503 Server Error", response=requests.Response())])
def test_offline_without_cache(tmp_path, error):
    with pytest.raises(WeatherError, match="PVGIS could not be reached"):
        PvgisSource(tmp_path, raising(error)).fetch(STOCKHOLM, 2021, 2023)
    assert list(tmp_path.iterdir()) == []


def test_offline_message_offers_cached_years(tmp_path, fake_get):
    PvgisSource(tmp_path, fake_get).fetch(STOCKHOLM, 2021, 2022)
    with pytest.raises(WeatherError, match="2021-2022"):
        PvgisSource(tmp_path, failing_get).fetch(STOCKHOLM, 2021, 2023)


@pytest.mark.parametrize("years", [(2020, 2024), (2004, 2010), (2023, 2021)])
def test_years_outside_range(tmp_path, fake_get, years):
    with pytest.raises(WeatherError, match="2005.*2023"):
        PvgisSource(tmp_path, fake_get).fetch(STOCKHOLM, *years)


def test_pvgis_refusal_is_passed_on(tmp_path):
    with pytest.raises(WeatherError, match="Location over the sea"):
        PvgisSource(tmp_path, refusing_get).fetch(Location(58.0, 20.0), 2021, 2023)


def fake_horizon(latitude, longitude, **kw):
    fake_horizon.calls.append(kw)
    azimuth = np.arange(0, 360, 7.5)
    return pd.Series(np.where(azimuth == 180, 12.0, 1.5), index=azimuth), {}


def test_horizon_is_downloaded_once(tmp_path):
    fake_horizon.calls = []
    first = PvgisSource(tmp_path, get_horizon=fake_horizon).fetch_horizon(STOCKHOLM)
    assert len(first.heights_deg) == 48
    assert first.heights_deg[24] == 12.0 and first.heights_deg[0] == 1.5
    assert first.source == "PVGIS 5.3"
    assert fake_horizon.calls[0]["url"].endswith("/api/v5_3/")
    assert PvgisSource(tmp_path, get_horizon=failing_get).fetch_horizon(STOCKHOLM) == first


@pytest.mark.parametrize("get, message", [
    (failing_get, "PVGIS could not be reached"), (refusing_get, "Location over the sea")])
def test_horizon_failures_are_explained(tmp_path, get, message):
    with pytest.raises(WeatherError, match=message):
        PvgisSource(tmp_path, get_horizon=get).fetch_horizon(STOCKHOLM)


def test_complete_data_has_no_gaps():
    w = weather(2022, 2023)
    filled, gaps = fill_gaps(w, 2022, 2023)
    pd.testing.assert_frame_equal(filled, w, check_freq=False)
    assert gaps == ()


def test_short_gap_is_interpolated_and_reported():
    w = weather(2022, 2023)
    filled, gaps = fill_gaps(w.drop(w.index[100:103]), 2022, 2023)
    assert filled.index.equals(w.index) and not filled.isna().any().any()
    assert gaps == (Gap(w.index[100], 3),)
    assert filled.temp_air.iloc[101] == pytest.approx(1.01)


def test_empty_values_are_gaps():
    w = weather(2022, 2023)
    w.iloc[100:102, 0] = np.nan
    filled, gaps = fill_gaps(w, 2022, 2023)
    assert gaps == (Gap(w.index[100], 2),)
    assert filled.ghi.iloc[100:102].tolist() == pytest.approx([4, 5])


def test_long_gap_needs_approval():
    w = weather(2022, 2023)
    broken = w.drop(w.index[100:104])
    with pytest.raises(WeatherGapError, match="4 hours") as error:
        fill_gaps(broken, 2022, 2023)
    assert error.value.gaps == (Gap(w.index[100], 4),)
    filled, gaps = fill_gaps(broken, 2022, 2023, accept_long=True)
    assert filled.index.equals(w.index) and gaps[0].hours == 4
    assert filled.temp_air.iloc[100] == w.temp_air.iloc[8760 + 100]  # same hour in 2023


def test_long_gap_without_other_years_is_refused():
    w = weather(2023, 2023)
    with pytest.raises(WeatherError, match="no other year"):
        fill_gaps(w.drop(w.index[100:104]), 2023, 2023, accept_long=True)


def test_missing_end_of_year_is_a_gap():
    w = weather(2022, 2023)
    with pytest.raises(WeatherGapError):
        fill_gaps(w.iloc[:-24], 2022, 2023)


def test_no_data_at_all():
    with pytest.raises(WeatherError, match="no weather data"):
        fill_gaps(weather(2022, 2022), 2023, 2023)
