"""What the solar power is worth in a year, against the bill without it."""

from copy import copy
from dataclasses import dataclass, fields
from functools import cached_property

import numpy as np
import pandas as pd
from scipy.interpolate import RegularGridInterpolator

from .balance import Flows, balance, plan_battery
from .matching import Period, vat_share
from .project import PeakFee, Project
from .rules import Rules

OLD_BATTERY = 0.6  # share of the capacity left in the most worn battery that is calculated
PRODUCTION_POINTS = 9
USE_POINTS = 5
HEALTH_POINTS = 4


@dataclass(frozen=True)
class YearlyValue:
    """Averages per year, at the prices of the matched period. One value per scenario."""

    produced_kwh: np.ndarray
    used_kwh: np.ndarray
    self_used_kwh: np.ndarray  # straight from the panels, or by way of the battery
    imported_kwh: np.ndarray
    exported_kwh: np.ndarray
    curtailed_kwh: np.ndarray
    battery_loss_kwh: np.ndarray
    cycles: np.ndarray
    cost_without: np.ndarray   # electricity bought without the installation
    cost_with: np.ndarray
    peak_fees_without: np.ndarray
    peak_fees_with: np.ndarray
    export_income: np.ndarray

    @property
    def purchase_saving(self) -> np.ndarray:
        """Return how much less is paid for bought electricity, peak-power fees included."""
        return (self.cost_without - self.cost_with) + (self.peak_fees_without
                                                       - self.peak_fees_with)

    @property
    def saving(self) -> np.ndarray:
        """Return what the installation is worth in a year, with what is sold."""
        return self.purchase_saving + self.export_income


def purchase_price(project: Project, period: Period, rules: Rules | None) -> np.ndarray:
    """Return the full variable price for each step, including VAT."""
    t, spot = project.tariff, period.frame["spot"]
    vat = vat_share(project, rules)
    tax = energy_tax(project, rules) * (1 + vat)
    if t.contract == "fixed" and t.energy_price_per_kwh is not None:
        energy = np.full(len(spot), t.energy_price_per_kwh)  # already includes the fee and VAT
        return energy + t.grid_fee_per_kwh + tax
    if t.contract == "hourly":
        basis = spot.to_numpy()
    elif t.contract == "fixed":
        basis = np.full(len(spot), spot.mean())
    else:
        local = spot.index.tz_convert(period.timezone)
        basis = spot.groupby([local.year, local.month]).transform("mean").to_numpy()
    return basis * (1 + vat) + t.supplier_fee_per_kwh + t.grid_fee_per_kwh + tax


def energy_tax(project: Project, rules: Rules | None) -> float:
    """Return the energy tax per kWh, without VAT."""
    t = project.tariff
    if t.energy_tax_per_kwh is not None:
        return t.energy_tax_per_kwh
    if rules is None:
        return 0.0
    date = project.finance.start_date
    tax = rules.value("energy_tax_per_kwh", date)
    if t.reduced_energy_tax:
        tax -= rules.value("reduced_energy_tax_deduction_per_kwh", date)
    return tax


def follow_energy(project: Project, period: Period, rules: Rules | None, production_scale=1.0,
                  use_scale=1.0, health=1.0) -> Flows:
    """Run the energy balance for one or more scenarios. A price-driven battery follows the
    same plan in all of them, made from the unscaled production and use."""
    scales = np.broadcast_arrays(*np.atleast_1d(production_scale, use_scale, health))
    production = period.frame["production_kwh"].to_numpy()[:, None] * scales[0]
    use = period.frame["use_kwh"].to_numpy()[:, None] * scales[1]
    t = project.tariff
    allowed = None
    if t.stop_export_at_negative_price:
        allowed = period.frame["spot"].to_numpy() + t.export_extra_per_kwh >= 0
    plan = None
    if project.battery is not None and project.battery.strategy == "prices":
        local = period.frame.index.tz_convert(period.timezone).tz_localize(None).normalize()
        plan = plan_battery(
            purchase_price(project, period, rules), period.frame["production_kwh"].to_numpy(),
            period.frame["use_kwh"].to_numpy(), pd.factorize(local)[0], period.step_hours,
            project.battery)
    return balance(production, use, period.step_hours, project.battery, scales[2],
                   t.export_limit_kw, allowed, plan, project.main_fuse_kw)


def yearly_value(project: Project, period: Period, rules: Rules | None, production_scale=1.0,
                 use_scale=1.0, health=1.0) -> YearlyValue:
    """Run the energy balance and price it, for one or more scenarios.

    A period with several price years is calculated year by year, and averaged.
    """
    parts = list(period.by_year().values())
    runs = [_priced(project, part, rules, production_scale, use_scale, health) for part in parts]
    return YearlyValue(*(np.average([getattr(run, f.name) for run in runs], axis=0,
                                    weights=[part.years for part in parts])
                         for f in fields(YearlyValue)))


def _priced(project: Project, period: Period, rules: Rules | None, production_scale, use_scale,
            health) -> YearlyValue:
    flows = follow_energy(project, period, rules, production_scale, use_scale, health)
    produced = flows.self_used + flows.charged + flows.exported + flows.curtailed
    use = flows.self_used + flows.discharged + flows.imported - flows.from_grid
    # Of what the battery gives, only the share that came from the panels is solar power.
    into = flows.charged.sum(axis=0) + flows.from_grid.sum(axis=0)
    solar = np.divide(flows.charged.sum(axis=0), into, out=np.ones_like(into), where=into > 0)
    price = purchase_price(project, period, rules)
    export_price = period.frame["spot"].to_numpy() + project.tariff.export_extra_per_kwh

    def per_year(steps):
        return steps.sum(axis=0) / period.years

    capacity = project.battery.usable_kwh if project.battery else 1.0
    peaks = _PeakHours(period)
    fees = project.tariff.peak_fees
    return YearlyValue(
        produced_kwh=per_year(produced), used_kwh=per_year(use),
        self_used_kwh=per_year(flows.self_used + flows.discharged * solar),
        imported_kwh=per_year(flows.imported), exported_kwh=per_year(flows.exported),
        curtailed_kwh=per_year(flows.curtailed), battery_loss_kwh=per_year(flows.battery_loss),
        cycles=per_year(flows.discharged) / capacity,
        cost_without=price @ use / period.years, cost_with=price @ flows.imported / period.years,
        peak_fees_without=peaks.yearly_fee(use, fees),
        peak_fees_with=peaks.yearly_fee(flows.imported, fees),
        export_income=export_price @ flows.exported / period.years)


class _PeakHours:
    """Finds the highest hours of every month, which some grid companies charge for."""

    def __init__(self, period: Period):
        self._period = period

    @cached_property
    def _hours(self) -> pd.DatetimeIndex:
        per_hour = round(1 / self._period.step_hours)
        return self._period.frame.index[::per_hour].tz_convert(self._period.timezone)

    def yearly_fee(self, imported: np.ndarray, fees: tuple[PeakFee, ...]) -> np.ndarray:
        total = np.zeros(imported.shape[1])
        if not fees:
            return total
        per_hour = round(1 / self._period.step_hours)
        hourly = imported.reshape(-1, per_hour, imported.shape[1]).sum(axis=1)
        for fee in fees:
            total += self._fee(hourly, fee)
        return total / self._period.years

    def _fee(self, hourly: np.ndarray, fee: PeakFee) -> np.ndarray:
        local = self._hours
        counts = (np.isin(local.month, fee.months) & (local.hour >= fee.first_hour)
                  & (local.hour < fee.last_hour))
        if fee.weekdays_only:
            counts &= local.day_of_week < 5
        if not counts.any():
            return np.zeros(hourly.shape[1])
        day = local[counts].tz_localize(None).normalize()
        starts = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
        daily = np.maximum.reduceat(hourly[counts], starts, axis=0)
        month = np.asarray(day[starts].year * 12 + day[starts].month)
        total = np.zeros(hourly.shape[1])
        for m in np.unique(month):
            highest = -np.sort(-daily[month == m], axis=0)[:fee.peaks]
            total += highest.mean(axis=0) * fee.price_per_kw
        return total


class ValueTable:
    """Yearly values for any production, use and battery wear, read between calculated points.

    One exact run per outcome would be too slow for thousands of outcomes over 25 years. The
    table is the average of one for each price year, which of_year gives on its own.
    """

    def __init__(self, project: Project, period: Period, rules: Rules | None,
                 production_range: tuple[float, float], use_range: tuple[float, float]):
        self._axes = [np.unique(np.linspace(*production_range, PRODUCTION_POINTS)),
                      np.unique(np.r_[np.linspace(*use_range, USE_POINTS), 1.0]),
                      (np.linspace(OLD_BATTERY, 1, HEALTH_POINTS) if project.battery
                       else np.ones(1))]
        grid = np.meshgrid(*self._axes, indexing="ij")
        self._used_axes = [i for i, axis in enumerate(self._axes) if len(axis) > 1]
        self._years = {}
        parts = period.by_year()
        for name, part in parts.items():
            run = yearly_value(project, part, rules, *(g.ravel() for g in grid))
            self._years[name] = np.stack([getattr(run, f.name).reshape(grid[0].shape)
                                          for f in fields(YearlyValue)], axis=-1)
        self._set(np.average(list(self._years.values()), axis=0,
                             weights=[part.years for part in parts.values()]))

    def _set(self, values: np.ndarray) -> None:
        self._read = RegularGridInterpolator(
            [self._axes[i] for i in self._used_axes],
            values[tuple(slice(None) if i in self._used_axes else 0 for i in range(3))])

    def of_year(self, name: str) -> "ValueTable":
        """Return the table with the sun, use and prices of one year of the period."""
        table = copy(self)
        table._set(self._years[name])
        return table

    def __call__(self, production_scale, use_scale, health) -> YearlyValue:
        scales = np.broadcast_arrays(production_scale, use_scale, health)
        limited = [np.clip(scale, axis[0], axis[-1]) for scale, axis in zip(scales, self._axes)]
        points = np.stack([limited[i] for i in self._used_axes], axis=-1)
        values = self._read(points)
        return YearlyValue(*np.moveaxis(values, -1, 0))
