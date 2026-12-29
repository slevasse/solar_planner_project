import numpy as np
import pandas as pd
import pytest
import requests

from pvviability.open_meteo import OpenMeteoSource
from pvviability.project import Location
from pvviability.weather import PvgisFile, WeatherError

STOCKHOLM = Location(59.33, 18.07)


class Reply:
    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data

    def raise_for_status(self):
        pass


def fake_get(url, params, timeout):
    fake_get.calls.append(params)
    index = pd.date_range(params["start_date"], pd.Timestamp(params["end_date"])
                          + pd.Timedelta(hours=23), freq="h")
    values = np.arange(len(index), dtype=float).tolist()
    return Reply({"hourly": {"time": [t.isoformat() for t in index]}
                  | {name: values for name in params["hourly"].split(",")}})


@pytest.fixture(autouse=True)
def no_calls():
    fake_get.calls = []


def test_values_belong_to_the_hour_before(tmp_path):
    data = OpenMeteoSource(tmp_path, fake_get).fetch(STOCKHOLM, 2025, 2025)
    f = data.frame
    assert list(f.columns) == ["ghi", "dhi", "temp_air", "wind_speed", "cloud_pct"]
    assert len(f) == 8760 and set(f.index.minute) == {30}
    # The value stamped 01:00 is the average from 00:00 to 01:00.
    assert f.ghi[pd.Timestamp("2025-01-01 00:30", tz="UTC")] == 1
    assert "Open-Meteo" in data.source


def test_cache_and_long_periods(tmp_path):
    source = OpenMeteoSource(tmp_path, fake_get)
    f = source.fetch(STOCKHOLM, 2005, 2023).frame
    assert len(f) == 24 * 6939 and not f.index.has_duplicates
    calls = len(fake_get.calls)
    pd.testing.assert_frame_equal(source.fetch(STOCKHOLM, 2005, 2023).frame, f)
    assert len(fake_get.calls) == calls


def test_errors_are_plain(tmp_path):
    def offline(*args, **kw):
        raise requests.ConnectionError

    def refuse(*args, **kw):
        return Reply({"error": True, "reason": "Daily limit exceeded"})

    with pytest.raises(WeatherError, match="could not be reached"):
        OpenMeteoSource(tmp_path, offline).fetch(STOCKHOLM, 2025, 2025)
    with pytest.raises(WeatherError, match="Daily limit"):
        OpenMeteoSource(tmp_path, refuse).fetch(STOCKHOLM, 2025, 2025)
    assert not list(tmp_path.iterdir())


CSV = """Latitude (decimal degrees):\t59.330
Longitude (decimal degrees):\t18.070
Elevation (m):\t12
Radiation database:\tPVGIS-SARAH3

{slope}
time,{columns},H_sun,T2m,WS10m,Int
20230101:0010,0.0,0.0,0.0,0.0,1.5,3.0,0.0
20230101:0110,10.0,20.0,0.0,5.0,1.0,3.5,0.0

G(i): Global irradiance
"""


def test_pvgis_file(tmp_path):
    f = tmp_path / "Timeseries.csv"
    good = CSV.format(slope="Slope: 0 deg.", columns="Gb(i),Gd(i),Gr(i)")
    f.write_text(good)
    data = PvgisFile(f).fetch(STOCKHOLM, 2023, 2023)
    assert data.frame.ghi.tolist() == [0, 30] and data.database == "PVGIS-SARAH3"
    with pytest.raises(WeatherError, match="another place"):
        PvgisFile(f).fetch(Location(55, 13), 2023, 2023)
    f.write_text(good.replace("Slope: 0", "Slope: 35"))
    with pytest.raises(WeatherError, match="slope 0"):
        PvgisFile(f).fetch(STOCKHOLM, 2023, 2023)
    f.write_text("hello")
    with pytest.raises(WeatherError, match="not an hourly data file"):
        PvgisFile(f).fetch(STOCKHOLM, 2023, 2023)
