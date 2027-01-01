"""Electricity production: shade, reflection, weak light, temperature, losses and inverter."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
import pvlib

from .elevation import Ground
from .house import with_house
from .irradiance import surface_irradiance
from .layout import axes, panel_corners, panel_count, panel_points
from .project import Panel, Project, Surface
from .shading import apply_shading, direct_share, sky_share

WIND_COOLING = 6.2  # u1 of the Faiman model, W s/(m3 K)

# Low-light behaviour of crystalline silicon: k1 and k2 of pvlib's "pvgis6" set.
LOW_LIGHT_K1 = -0.006756
LOW_LIGHT_K2 = -0.016444

PART_HOURS = 10_000  # for what is calculated for each panel at once


@dataclass(frozen=True)
class ProductionResult:
    """What the panels produce, and what is lost on the way.

    ac_kwh is the production in every hour, with new panels. stages_kwh holds the energy of an
    average year after each loss, in order. panel_shading and panel_kwh say for every surface and
    every panel how much light it loses to shade and how much electricity it gives.
    """

    ac_kwh: pd.Series              # per hour, UTC, without ageing
    stages_kwh: dict[str, float]   # average per year after each loss, in order
    panel_shading: tuple[np.ndarray, ...]  # share of sunlight lost, per surface and panel
    # The sunlight on each surface in W/m2 for every hour: "open" without any shade, and "shaded"
    # as the average of its panels. It depends on nothing about the panels but their place.
    sunlight: tuple[pd.DataFrame, ...]
    area_m2: tuple[float, ...]     # of the panels on each surface
    # Per surface and panel, for an average year: what it delivers, and what the installation
    # would lose without it. The first adds up to the production. The second does not, as the
    # other panels of a string or the inverter can make up for a panel that is gone.
    panel_kwh: tuple[np.ndarray, ...]
    panel_needed_kwh: tuple[np.ndarray, ...]

    @property
    def shade_loss(self) -> float:
        """Return the share of the sunlight on the panels that shade takes away."""
        return 1 - self.stages_kwh["shading"] / self.stages_kwh["sunlight"]

    def received(self) -> pd.DataFrame:
        """Return the kWh of sunlight on all panels per hour, "open" and "shaded"."""
        return sum(light * area / 1000 for light, area in zip(self.sunlight, self.area_m2))

    @property
    def conversion(self) -> float:
        """Return the share of the sunlight on the panels that is delivered as electricity."""
        received = self.received()["shaded"].sum()
        return float(self.ac_kwh.sum() / received) if received else 0.0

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


def string_power(panel_power: np.ndarray) -> np.ndarray:
    """Return the power of panels in series, from an array with shape (panels, hours).

    The same current runs through the whole string. The inverter picks the current that gives
    most power: every panel that can supply it adds the same, and weaker ones are bypassed.
    """
    strongest_first = -np.sort(-panel_power, axis=0)
    working = np.arange(1, len(panel_power) + 1)[:, None]
    return (strongest_first * working).max(axis=0)


def string_parts(panel_power: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return what each panel in a string gives, and what the string gives without that panel.

    Both have the shape (panels, hours) of panel_power.
    """
    count = len(panel_power)
    order = np.argsort(-panel_power, axis=0)
    strongest_first = np.take_along_axis(panel_power, order, axis=0)
    working = np.arange(1, count + 1)[:, None]
    totals = strongest_first * working
    best = totals.argmax(axis=0)
    current = np.take_along_axis(strongest_first, best[None], axis=0)
    given = np.where(np.arange(count)[:, None] <= best, current, 0.0)

    # Without the panel at a place in this order, the stronger ones keep their place and the
    # weaker ones move up by one.
    without = np.zeros_like(totals)
    without[1:] = np.maximum.accumulate(totals, axis=0)[:-1]
    moved = strongest_first * (working - 1)
    without[:-1] = np.maximum(without[:-1], np.maximum.accumulate(moved[::-1], axis=0)[-2::-1])
    back = np.argsort(order, axis=0)
    return np.take_along_axis(given, back, axis=0), np.take_along_axis(without, back, axis=0)


def simulate(project: Project, weather: pd.DataFrame,
             ground: Ground = Ground()) -> ProductionResult:
    """Calculate hourly production. Every surface feeds the same inverter."""
    project = with_house(project)
    stages = {name: 0.0 for name in
              ("sunlight", "shading", "reflection", "low_light", "temperature")}
    panel_shading, sunlight, powers = [], [], []
    stages["strings"] = 0.0
    for surface in project.surfaces:
        light = surface_irradiance(
            weather, project.location, surface.tilt_deg, surface.azimuth_deg)
        kwp = project.surface_kwp(surface)
        stages["sunlight"] += light.poa_global / 1000 * kwp
        panels = _light_per_panel(project, surface, light, ground)
        outputs = []
        for panel_light in panels:
            power = _panel_stages(project, surface, weather, panel_light, kwp / len(panels))
            for name, series in power.items():
                stages[name] += series
            outputs.append(power["temperature"].to_numpy())
        outputs = np.array(outputs)
        powers.append(outputs)
        stages["strings"] += pd.Series(
            outputs.sum(axis=0) if project.inverter.per_panel else string_power(outputs),
            index=weather.index)
        lost = np.array([1 - p.poa_global.sum() / light.poa_global.sum() for p in panels])
        sunlight.append(pd.DataFrame({
            "open": light.poa_global,
            "shaded": np.mean([p.poa_global.to_numpy() for p in panels], axis=0)}, weather.index))
        panel_shading.append(np.broadcast_to(lost, panel_count(project, surface)))

    stages["system"] = stages["strings"] * (
        1 - np.array(project.losses.monthly_pct)[weather.index.month - 1] / 100)
    stages["inverter"] = stages["system"] * project.inverter.efficiency_pct / 100
    stages["output"] = stages["inverter"].clip(upper=project.ac_rating_kw)

    # One value per hour, so average kW and kWh are the same number.
    years = weather.index.year.nunique()
    panel_kwh, needed_kwh = _panel_energy(project, powers, stages, years)
    return ProductionResult(
        ac_kwh=stages["output"].rename("production_kwh"),
        stages_kwh={name: float(series.sum() / years) for name, series in stages.items()},
        panel_shading=tuple(panel_shading), sunlight=tuple(sunlight),
        area_m2=tuple(project.surface_area_m2(s) for s in project.surfaces),
        panel_kwh=panel_kwh, panel_needed_kwh=needed_kwh)


def _panel_energy(project: Project, powers: list[np.ndarray], stages: dict[str, pd.Series],
                  years: int) -> tuple[tuple[np.ndarray, ...], tuple[np.ndarray, ...]]:
    """Return what each panel delivers and what would be lost without it, in kWh per year."""
    together, limited = stages["strings"].to_numpy(), stages["output"].to_numpy()
    before = stages["inverter"].to_numpy()
    kept = np.divide(before, together, out=np.zeros_like(before), where=together > 0)
    share = np.divide(limited, together, out=np.zeros_like(limited), where=together > 0)
    given_kwh, needed_kwh = [], []
    for surface, power in zip(project.surfaces, powers):
        count = panel_count(project, surface)
        found = np.zeros((2, len(power)))
        for first in range(0, len(together), PART_HOURS):  # the whole record takes much memory
            hours = slice(first, first + PART_HOURS)
            now = power[:, hours]
            if len(power) < count:  # one entry stands for all panels, which are the same
                given = less = now / count
            elif project.inverter.per_panel:
                given = less = now
            else:
                given, without = string_parts(now)
                less = given.sum(axis=0) - without
            left = np.minimum((together[hours] - less) * kept[hours], project.ac_rating_kw)
            found += given @ share[hours], (limited[hours] - left).sum(axis=1)
        for one, all_ in zip(found, (given_kwh, needed_kwh)):
            all_.append(np.array(np.broadcast_to(one / years, count)))
    return tuple(given_kwh), tuple(needed_kwh)


def _light_per_panel(project: Project, surface: Surface, light: pd.DataFrame,
                     ground: Ground) -> list:
    """Return the light on each panel, or one entry for all of them if nothing gives shade."""
    free_standing = any(s.row_spacing_m is not None for s in project.surfaces)
    if not (project.obstacles or project.house or free_standing) and project.horizon_deg is None:
        return [light]
    sun = light[["sun_azimuth", "sun_elevation"]].set_axis(["azimuth", "elevation"], axis=1)
    _, _, normal = axes(surface.tilt_deg, surface.azimuth_deg)
    return [apply_shading(light, direct_share(project, points, sun, ground).mean(axis=0),
                          sky_share(project, points, normal, ground).mean(axis=0))
            for points in panel_points(panel_corners(project, surface))]


def _panel_stages(project: Project, surface: Surface, weather: pd.DataFrame,
                  light: pd.DataFrame, kwp: float) -> dict[str, pd.Series]:
    """Return the power in kW after each loss in the panel itself."""
    panel = project.panel
    diffuse_iam = pvlib.iam.martin_ruiz_diffuse(surface.tilt_deg)
    effective = (light.poa_direct * pvlib.iam.martin_ruiz(light.aoi)
                 + light.poa_sky_diffuse * diffuse_iam["sky"]
                 + light.poa_ground_diffuse * diffuse_iam["ground"])
    cell_temp = cell_temperature(
        light.poa_global, weather.temp_air, weather.wind_speed, panel.noct_c)

    def power(cell_temp):
        return effective / 1000 * kwp * relative_efficiency(
            effective, cell_temp, panel.temp_coeff_pct_per_c)

    return {"shading": light.poa_global / 1000 * kwp, "reflection": effective / 1000 * kwp,
            "low_light": power(25), "temperature": power(cell_temp)}
