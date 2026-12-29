"""Sunlight on a tilted surface, from horizontal sunlight and the position of the sun."""

import numpy as np
import pandas as pd
import pvlib

from .project import Location

# Splitting out direct light divides by a value near zero when the sun is this low.
MIN_ELEVATION_FOR_DIRECT_DEG = 2


def surface_irradiance(weather: pd.DataFrame, location: Location, tilt_deg: float,
                       azimuth_deg: float, albedo: float = 0.2) -> pd.DataFrame:
    """Return direct, sky-diffuse, ground-reflected and total light in W/m2.

    The sun position is taken at the exact timestamps of the weather data. That suits both
    instantaneous values and hourly averages stamped at the centre of the hour.
    The aoi column is the angle of incidence of direct light, in degrees. poa_sky_in_shade is
    the sky light left when something blocks the sun; it is not part of the total.
    """
    sun = pvlib.solarposition.get_solarposition(
        weather.index, location.latitude, location.longitude)
    elevation = 90 - sun.zenith
    cos_zenith = np.cos(np.radians(sun.zenith))
    dni_extra = pvlib.irradiance.get_extra_radiation(weather.index)
    aoi = pvlib.irradiance.aoi(tilt_deg, azimuth_deg, sun.zenith, sun.azimuth)

    dni = ((weather.ghi - weather.dhi) / cos_zenith).where(
        elevation > MIN_ELEVATION_FOR_DIRECT_DEG, 0).clip(0, dni_extra)
    dhi = (weather.ghi - dni * cos_zenith.clip(0)).clip(0)  # keeps the total unchanged

    out = pd.DataFrame({
        "poa_direct": dni * np.cos(np.radians(aoi)).clip(0),
        "poa_sky_diffuse": dhi * muneer_factor(
            tilt_deg, aoi, elevation, sun.azimuth - azimuth_deg, dni / dni_extra),
        "poa_ground_diffuse": weather.ghi * albedo * (1 - np.cos(np.radians(tilt_deg))) / 2,
    }, index=weather.index)
    out["poa_global"] = out.sum(axis=1)
    out["poa_sky_in_shade"] = dhi * muneer_factor(tilt_deg, 180, 0, 0, 0)
    out["aoi"] = aoi
    out["sun_azimuth"] = sun.azimuth
    out["sun_elevation"] = elevation
    return out


def muneer_factor(tilt_deg: float, aoi_deg, elevation_deg, azimuth_diff_deg, beam_fraction):
    """Return diffuse light on the surface divided by diffuse light on the horizontal.

    This is the Muneer (1990) model that PVGIS uses, with the constants found in the open
    GRASS r.sun code. azimuth_diff_deg is the sun's azimuth minus the surface's.
    beam_fraction is direct light divided by its value outside the atmosphere.
    An aoi_deg over 90 gives the factor for a surface in shade.
    """
    if tilt_deg == 0:
        return np.ones(np.shape(aoi_deg))
    tilt = np.radians(tilt_deg)
    elevation = np.radians(np.asarray(elevation_deg, dtype=float))
    cos_aoi = np.cos(np.radians(np.asarray(aoi_deg, dtype=float)))
    kb = np.asarray(beam_fraction, dtype=float)

    sky_view = (1 + np.cos(tilt)) / 2
    fg = np.sin(tilt) - tilt * np.cos(tilt) - np.pi * np.sin(tilt / 2) ** 2
    background = ((0.00263 - 0.712 * kb - 0.6883 * kb ** 2) * fg + sky_view) * (1 - kb)

    # The limit on elevation only avoids dividing by zero where the low-sun formula applies.
    high_sun = background + kb * cos_aoi / np.sin(np.maximum(elevation, 0.1))
    low_sun = background + (kb * np.sin(tilt) * np.cos(np.radians(azimuth_diff_deg))
                            / (0.1 - 0.008 * elevation))
    sunlit = np.where(elevation >= 0.1, high_sun, low_sun)
    factor = np.where(cos_aoi <= 0, sky_view + 0.252271 * fg, sunlit)
    return np.maximum(factor, 0)
