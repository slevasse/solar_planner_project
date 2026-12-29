import numpy as np
import pandas as pd
import pytest
from conftest import clear_sky

from pvviability.irradiance import muneer_factor, surface_irradiance
from pvviability.project import Location

STOCKHOLM = Location(59.33, 18.07)
KIRUNA = Location(67.86, 20.23)


def total(tilt, azimuth, weather=None):
    weather = clear_sky(STOCKHOLM) if weather is None else weather
    return surface_irradiance(weather, STOCKHOLM, tilt, azimuth).poa_global.sum() / 1000


def test_horizontal_equals_input():
    w = clear_sky(STOCKHOLM)
    assert total(0, 180, w) == pytest.approx(w.ghi.sum() / 1000, rel=1e-3)


def test_orientation_convention():
    south, east, west, north = (total(35, a) for a in (180, 90, 270, 0))
    assert south > east > north and south > west > north
    assert east == pytest.approx(west, rel=0.01)
    assert south == pytest.approx(2116, rel=0.005)


def test_east_gets_its_sun_in_the_morning():
    out = surface_irradiance(clear_sky(STOCKHOLM), STOCKHOLM, 90, 90)
    day = out.poa_direct["2023-06-21"]
    assert day["2023-06-21 05"].item() > 300 and day["2023-06-21 15"].item() == 0


def test_timestamps_are_not_rounded():
    w = clear_sky(STOCKHOLM)
    rounded = w.set_axis(w.index.floor("h"))
    assert total(35, 90, rounded) / total(35, 90, w) > 1.04


def test_night_is_zero():
    out = surface_irradiance(clear_sky(STOCKHOLM), STOCKHOLM, 35, 180)
    assert not out.poa_global.isna().any() and (out.poa_global >= 0).all()
    assert out.poa_global.at[pd.Timestamp("2023-01-01 00:10", tz="UTC")] == 0


@pytest.mark.parametrize("location", [STOCKHOLM, KIRUNA])
@pytest.mark.parametrize("tilt, azimuth", [(1, 0), (35, 0), (90, 0), (90, 90), (90, 180)])
def test_parts_are_valid_and_add_up(location, tilt, azimuth):
    w = clear_sky(location)
    out = surface_irradiance(w, location, tilt, azimuth)
    parts = out[["poa_direct", "poa_sky_diffuse", "poa_ground_diffuse"]]
    assert out.index.equals(w.index)
    assert not out.isna().any(axis=None) and (parts >= 0).all(axis=None)
    assert out.poa_global.to_numpy() == pytest.approx(parts.sum(axis=1).to_numpy())
    assert out.poa_global.max() < 1400


def test_ground_reflection_on_a_wall():
    w = clear_sky(STOCKHOLM)
    out = surface_irradiance(w, STOCKHOLM, 90, 180, albedo=0.4)
    assert out.poa_ground_diffuse.sum() == pytest.approx(0.2 * w.ghi.sum())


def test_overcast_sky_has_no_direct_light():
    w = clear_sky(STOCKHOLM)
    out = surface_irradiance(w.assign(dhi=w.ghi), STOCKHOLM, 35, 180)
    assert (out.poa_direct == 0).all()


def test_muneer_known_answers():
    assert muneer_factor(0, 60, 30, 0, 0.5) == pytest.approx(1.0)  # flat
    assert muneer_factor(90, 120, 30, 180, 0.5) == pytest.approx(0.3560, abs=1e-4)  # sun behind
    # clear sky, sun straight at the surface: all diffuse light follows the sun
    assert muneer_factor(60, 0, 30, 0, 1.0) == pytest.approx(2.0)
    # sun 3 degrees above the horizon, straight ahead of a wall
    assert muneer_factor(90, 3, 3, 0, 0.2) == pytest.approx(2.4848, abs=1e-3)


def test_hourly_averages_use_their_centred_timestamp():
    parts = [clear_sky(KIRUNA, minute=m) for m in (5, 15, 25, 35, 45, 55)]

    def yearly(w):
        return surface_irradiance(w, KIRUNA, 35, 90).poa_global.sum()

    mean = pd.concat(parts).groupby(lambda t: t.floor("h")).mean()
    mean.index = pd.DatetimeIndex(mean.index) + pd.Timedelta("30min")
    assert yearly(mean) == pytest.approx(np.mean([yearly(w) for w in parts]), rel=0.005)
