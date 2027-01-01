"""Yearly cash flow against the bill without the installation, and the figures based on it."""

from dataclasses import dataclass

import numpy as np

from .production import ageing_factor
from .project import INVERTER_COST_PER_KW, Project
from .rules import Rules
from .value import ValueTable

RATE_LIMITS = (-0.99, 10.0)


@dataclass(frozen=True)
class CashFlow:
    """Amounts with shape (outcomes, years + 1). Year 0 is the installation."""

    purchase_saving: np.ndarray
    export_income: np.ndarray
    costs: np.ndarray            # negative: investment, maintenance, replacements and tax
    produced_kwh: np.ndarray
    discount_rate: float
    loan: np.ndarray | float = 0.0  # the loan as paid out in year 0, and the payments after it

    @property
    def net(self) -> np.ndarray:
        """Return all payments of each year together."""
        return self.purchase_saving + self.export_income + self.costs + self.loan

    @property
    def discounted(self) -> np.ndarray:
        """Return the payments in today's money."""
        return self.net * self._factors

    @property
    def _factors(self) -> np.ndarray:
        return (1 + self.discount_rate) ** -np.arange(self.net.shape[1], dtype=float)

    @property
    def net_present_value(self) -> np.ndarray:
        """Return the profit of each outcome in today's money."""
        return self.discounted.sum(axis=1)

    @property
    def cost_per_kwh(self) -> np.ndarray:
        """Return the lifetime cost over the lifetime production, both discounted."""
        return (-(self.costs * self._factors).sum(axis=1)
                / (self.produced_kwh * self._factors).sum(axis=1))

    def internal_rate_of_return(self, outcome: int = 0) -> float | None:
        """Return the discount rate that makes the net present value zero, if there is one."""
        return internal_rate_of_return(self.net[outcome])

    def payback_years(self, outcome: int = 0, discounted: bool = False) -> float | None:
        """Return when the money is back, or None if it is not within the years that count."""
        flow = self.discounted if discounted else self.net
        return payback_years(flow[outcome])


def internal_rate_of_return(flow: np.ndarray) -> float | None:
    """Return the yearly return of payments that start in year 0, or None if there is none."""
    years = np.arange(len(flow))

    def value(rate):
        return float((flow * (1 + rate) ** -years.astype(float)).sum())

    # Search from high to low rates, so a cost in the last years cannot give a false answer.
    rates = np.r_[np.linspace(RATE_LIMITS[1], 1, 40), np.linspace(1, -0.5, 301)]
    values = [value(r) for r in rates]
    for high, low, at_high, at_low in zip(rates, rates[1:], values, values[1:]):
        if at_high < 0 <= at_low:
            for _ in range(100):
                middle = (high + low) / 2
                if value(middle) < 0:
                    high = middle
                else:
                    low = middle
            return float(low)
    return None


def payback_years(flow: np.ndarray) -> float | None:
    """Return when the sum turns positive and stays so, counted within the year."""
    total = np.cumsum(flow)
    if total[-1] < 0:
        return None
    below = np.flatnonzero(total < 0)
    if not len(below):
        return 0.0
    last = below[-1]
    return float(last + -total[last] / flow[last + 1])


def subsidy(project: Project, rules: Rules | None, installed_cost, battery_cost):
    """Return the tax deduction, or the amount that the user entered."""
    f = project.finance
    if f.subsidy is not None or rules is None:
        return np.broadcast_to(float(f.subsidy or 0), np.shape(installed_cost)).copy()

    def rule(name):
        return rules.value(name, f.start_date)

    share = rule("deduction_cost_share_pct") / 100
    amount = share * (rule("solar_deduction_pct") / 100 * installed_cost
                      + rule("battery_deduction_pct") / 100 * battery_cost)
    return np.minimum(amount, rule("deduction_limit_per_person") * f.deduction_persons)


def inverter_replacement_cost(project: Project) -> float:
    """Return what a new inverter costs: as entered, or else by its power."""
    cost = project.finance.inverter_replacement_cost
    return project.ac_rating_kw * INVERTER_COST_PER_KW if cost is None else cost


def cash_flow(project: Project, table: ValueTable, rules: Rules | None, production_scale,
              use_scale=1.0, cost_scale=1.0, purchase_growth_pct=None,
              export_growth_pct=None, tree_growth=1.0) -> CashFlow:
    """Return the cash flow of one or more outcomes.

    production_scale is the production with new panels, compared with the matched period. It has
    shape (outcomes, years), or fewer dimensions. tree_growth is the share of the production
    that is left each year as trees grow. The other values have one per outcome.
    """
    f = project.finance
    years = np.arange(1, f.years + 1)
    production_scale = np.asarray(production_scale, dtype=float)
    if production_scale.ndim < 2:
        production_scale = np.atleast_1d(production_scale)[:, None]
    use_scale, cost_scale = (np.atleast_1d(v).astype(float) for v in (use_scale, cost_scale))
    growth = [np.atleast_1d(default if given is None else given).astype(float) for given, default
              in ((purchase_growth_pct, f.purchase_growth_pct),
                  (export_growth_pct, f.export_growth_pct))]
    outcomes = max(len(production_scale), *map(len, (use_scale, cost_scale, *growth)))
    shape = (outcomes, f.years)

    ageing = np.array([ageing_factor(int(n), project.panel) for n in years])
    scale = np.broadcast_to(production_scale * ageing * tree_growth, shape)
    use = np.broadcast_to(use_scale[:, None], shape)
    value = table(scale, use, _battery_health(project, table, scale, use))

    def grown(amount, percent):
        return amount * (1 + percent[:, None] / 100) ** (years - 1)

    purchase = grown(value.purchase_saving, growth[0])
    export = grown(value.export_income, growth[1])

    battery_cost = (f.battery_cost if project.battery else 0.0) * cost_scale
    installed = f.installed_cost * cost_scale
    first = installed + battery_cost + f.other_costs - subsidy(
        project, rules, installed, battery_cost)
    yearly = np.zeros(shape)
    yearly += (f.maintenance_pct / 100 * (installed + battery_cost))[:, None] + f.yearly_costs
    if f.inverter_replacement_year < f.years:
        yearly[:, f.inverter_replacement_year - 1] += inverter_replacement_cost(project)
    if project.battery is not None:
        again = f.battery_replacement_cost
        again = f.battery_cost if again is None else again
        # A replacement in the last year would never be used.
        yearly[:, project.battery.life_years - 1:f.years - 1:project.battery.life_years] += again
    yearly[:, -1] += f.removal_cost
    yearly = grown(yearly, np.array([f.cost_growth_pct]))
    if rules is not None:
        free = rules.value("export_tax_free_amount", f.start_date)
        yearly += rules.value("export_tax_pct", f.start_date) / 100 * np.maximum(export - free, 0)

    def with_year_0(rows, start=0.0):
        return np.column_stack([np.broadcast_to(start, outcomes), np.broadcast_to(rows, shape)])

    return CashFlow(with_year_0(purchase), with_year_0(export), with_year_0(-yearly, -first),
                    with_year_0(value.produced_kwh), f.discount_rate_pct / 100, loan(project))


def loan(project: Project) -> np.ndarray:
    """Return the loan as cash flow per year: paid out in year 0, then equal payments."""
    f = project.finance
    flow = np.zeros(f.years + 1)
    if f.loan_amount:
        rate = f.loan_rate_pct / 100
        payment = (f.loan_amount * rate / (1 - (1 + rate) ** -f.loan_years) if rate
                   else f.loan_amount / f.loan_years)
        flow[0] = f.loan_amount
        flow[1:f.loan_years + 1] = -payment
    return flow


def _battery_health(project: Project, table: ValueTable, scale, use) -> np.ndarray:
    """Return the capacity left in each year, falling with age and use until replacement."""
    b = project.battery
    if b is None:
        return np.ones(np.shape(scale))
    cycles = table(scale, use, 1.0).cycles
    health = np.ones(np.shape(scale))
    for year in range(1, health.shape[1]):
        if year % b.life_years == 0:
            continue  # a new battery
        health[:, year] = health[:, year - 1] - (
            b.yearly_fade_pct + b.fade_per_cycle_pct * cycles[:, year - 1]) / 100
    return np.clip(health, 0, 1)
