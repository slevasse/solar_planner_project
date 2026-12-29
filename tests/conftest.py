import pandas as pd
import pvlib

from pvviability.project import Location


def clear_sky(location: Location, year: int = 2023, minute: int = 10) -> pd.DataFrame:
    """Synthetic cloudless weather for one year, in the format of WeatherData.frame."""
    index = pd.date_range(f"{year}-01-01", f"{year + 1}-01-01", freq="h", tz="UTC",
                          inclusive="left") + pd.Timedelta(minutes=minute)
    sun = pvlib.solarposition.get_solarposition(index, location.latitude, location.longitude)
    ghi = pvlib.clearsky.haurwitz(sun.apparent_zenith).ghi
    return pd.DataFrame({"ghi": ghi, "dhi": 0.2 * ghi, "temp_air": 10.0, "wind_speed": 2.0},
                        index=index)
