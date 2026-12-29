"""Electricity production: reflection, low light, temperature, losses, inverter and ageing."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
import pvlib

from .irradiance import surface_irradiance
from .project import Panel, Project

WIND_COOLING = 6.2  # u1 of the Faiman model, W s/(m3 K)

# Low-light behaviour of crystalline silicon: k1 and k2 of pvlib's "pvgis6" set.
LOW_LIGHT_K1 = -0.006756
LOW_LIGHT_K2 = -0.016444


@dataclass(frozen=True)
class ProductionResult:
    ac_kwh: pd.Series              # per hour, UTC, without ageing
    stages_kwh: dict[str, float]   # average per year after each loss, in order

    def monthly(self) -> pd.Series:
        """Return average kWh per calendar month, with index 1 to 12."""
        index = self.ac_kwh.index
        per_month = self.ac_kwh.groupby([index.year, index.month]).sum()
        return per_month.groupby(level=1).mean()

    def yearly(self) -> pd.Series:
        """Return kWh for each calendar year in the weather data."""
        return self.ac_kwh.groupby(self.ac_kwh.index.year).sum()

    def lifetime(self, panel: Panel, years: int = 25) -> pd.Series:
        """Return expected kWh for each year after installation, with ageing."""
        average = self.yearly().mean()
        return pd.Series({n: average * ageing_factor(n, panel) for n in range(1, years + 1)})


def cell_temperature(poa_global, temp_air, wind_speed, noct_c: float):
    """Return the cell temperature in degrees C.

    This is the Faiman model, set so that it gives noct_c under the NOCT test conditions:
    800 W/m2, 20 degrees C and 1 m/s of wind.
    """
    u0 = 800 / (noct_c - 20) - WIND_COOLING
    return pvlib.temperature.faiman(poa_global, temp_air, wind_speed, u0=u0, u1=WIND_COOLING)


def relative_efficiency(effective_irradiance, cell_temp, temp_coeff_pct_per_c: float):
    """Return efficiency relative to 1000 W/m2 and 25 degrees C."""
    g = np.asarray(effective_irradiance, dtype=float) / 1000
    log_g = np.log(np.where(g > 0, g, 1))
    low_light = 1 + LOW_LIGHT_K1 * log_g + LOW_LIGHT_K2 * log_g ** 2
    temperature = 1 + temp_coeff_pct_per_c / 100 * (np.asarray(cell_temp, dtype=float) - 25)
    return np.where(g > 0, low_light.clip(0) * temperature.clip(0), 0)


def ageing_factor(year: int, panel: Panel) -> float:
    """Return the share of the original output left in a year. Year 1 is the first year."""
    loss_pct = panel.first_year_loss_pct + (year - 1) * panel.yearly_loss_pct
    return max(0.0, 1 - loss_pct / 100)


def simulate(project: Project, weather: pd.DataFrame) -> ProductionResult:
    """Calculate hourly production. Every surface feeds the same inverter."""
    panel = project.panel
    stages = {name: 0.0 for name in ("sunlight", "reflection", "low_light", "temperature")}
    for surface in project.surfaces:
        kwp = project.surface_kwp(surface)
        light = surface_irradiance(
            weather, project.location, surface.tilt_deg, surface.azimuth_deg)
        diffuse_iam = pvlib.iam.martin_ruiz_diffuse(surface.tilt_deg)
        effective = (light.poa_direct * pvlib.iam.martin_ruiz(light.aoi)
                     + light.poa_sky_diffuse * diffuse_iam["sky"]
                     + light.poa_ground_diffuse * diffuse_iam["ground"])
        cell_temp = cell_temperature(
            light.poa_global, weather.temp_air, weather.wind_speed, panel.noct_c)

        def power(cell_temp):
            return effective / 1000 * kwp * relative_efficiency(
                effective, cell_temp, panel.temp_coeff_pct_per_c)

        stages["sunlight"] += light.poa_global / 1000 * kwp
        stages["reflection"] += effective / 1000 * kwp
        stages["low_light"] += power(25)
        stages["temperature"] += power(cell_temp)

    stages["system"] = stages["temperature"] * (1 - project.losses.total_pct / 100)
    stages["inverter"] = stages["system"] * project.inverter.efficiency_pct / 100
    stages["output"] = stages["inverter"].clip(upper=project.ac_rating_kw)

    # One value per hour, so average kW and kWh are the same number.
    years = weather.index.year.nunique()
    return ProductionResult(
        ac_kwh=stages["output"].rename("production_kwh"),
        stages_kwh={name: float(series.sum() / years) for name, series in stages.items()})
