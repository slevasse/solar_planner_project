from pathlib import Path

import numpy as np
import pandas as pd
import pvlib

from pvviability.elevation import Elevation
from pvviability.project import Location

VALLEY = Location(45.51, 6.92)  # the mountain test site, in the French Alps


def clear_sky(location: Location, year: int = 2023, minute: int = 10) -> pd.DataFrame:
    """Synthetic cloudless weather for one year, in the format of WeatherData.frame."""
    index = pd.date_range(f"{year}-01-01", f"{year + 1}-01-01", freq="h", tz="UTC",
                          inclusive="left") + pd.Timedelta(minutes=minute)
    sun = pvlib.solarposition.get_solarposition(index, location.latitude, location.longitude)
    ghi = pvlib.clearsky.haurwitz(sun.apparent_zenith).ghi
    return pd.DataFrame({"ghi": ghi, "dhi": 0.2 * ghi, "temp_air": 10.0, "wind_speed": 2.0},
                        index=index)


def valley() -> tuple[Elevation, Elevation]:
    """Return the heights around VALLEY: 5.5 km in cells of 30 m, and 20 km in cells of 240 m.

    Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH
    2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.
    """
    with np.load(Path(__file__).parent / "data" / "valley.npz") as saved:
        return tuple(Elevation(saved[f"{part}_x"].astype(float), saved[f"{part}_y"].astype(float),
                               saved[f"{part}_height"] / 2, cell, "Copernicus GLO-30", "2026-12-30")
                     for part, cell in (("near", 30.0), ("far", 240.0)))
