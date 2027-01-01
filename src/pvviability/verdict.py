"""Uncertainty and the verdict: low and high cases, simulated outcomes and what matters most."""

from dataclasses import dataclass, replace

import numpy as np

from .economics import CashFlow, cash_flow
from .matching import Period
from .production import ProductionResult, ageing_factor
from .project import Project
from .rules import Rules
from .value import ValueTable

WORTH_IT, MARGINAL, NOT_WORTH_IT = "worth_it", "marginal", "not_worth_it"
WORTH_IT_SHARE, MARGINAL_SHARE = 0.80, 0.50
BAND = (10, 90)  # percentiles of the band around the cash flow: the middle 80%
VARIED = ("cost", "consumption", "production", "price_growth")


@dataclass(frozen=True)
class Effect:
    """Net present value when one input is at the low or the high end of its range."""

    name: str
    low: float
    high: float

    @property
    def size(self) -> float:
        return abs(self.high - self.low)


@dataclass(frozen=True)
class Verdict:
    """What the simulated futures say. kind is WORTH_IT, MARGINAL or NOT_WORTH_IT."""

    kind: str
    share_positive: float         # of the simulated outcomes
    outcomes: np.ndarray          # net present value of each
    effects: tuple[Effect, ...]   # largest first
    cases: dict[str, float]       # net present value with all inputs at their worst, base, best
    break_even_cost: float | None  # highest installed cost, battery not included
    cash_low: np.ndarray          # sum of all payments up to each year, at the ends of BAND
    cash_high: np.ndarray


@dataclass(frozen=True)
class PriceYear:
    """The result with the sun, use and prices of one year (DS-9)."""

    name: str
    spot: float     # average price without VAT, per kWh
    per_kwh: float  # what a kWh from the panels is worth, used at home or sold
    saving: float   # in the first year
    net_present_value: float


def first_year(flow: CashFlow) -> tuple[float, float]:
    """Return the worth of a kWh from the panels, and the saving, in the first year."""
    saving = float(flow.purchase_saving[0, 1] + flow.export_income[0, 1])
    return saving / float(flow.produced_kwh[0, 1]), saving


class Scenario:
    """Runs the cash flow of one design with inputs moved within their ranges."""

    def __init__(self, project: Project, period: Period, production: ProductionResult,
                 rules: Rules | None, tree_growth: np.ndarray | float = 1.0):
        self.project, self.rules, self._tree_growth = project, rules, tree_growth
        self._period = period
        matched = period.frame["production_kwh"].sum() / period.years
        if matched <= 0:
            raise ValueError("The installation produces nothing in the compared period.")
        self.weather_years = production.yearly().to_numpy() / matched
        u, last = project.uncertainty, ageing_factor(project.finance.years, project.panel)
        last *= float(np.min(tree_growth))
        self._table = ValueTable(
            project, period, rules,
            (self.weather_years.min() * (1 - u.production_pct / 100) * last,
             self.weather_years.max() * (1 + u.production_pct / 100)),
            (1 - u.consumption_pct / 100, 1 + u.consumption_pct / 100))

    def base(self) -> CashFlow:
        """Return the cash flow with every input as it was entered."""
        return self.run()

    def run(self, cost=0.0, consumption=0.0, production=0.0, price_growth=0.0,
            weather=None, project: Project | None = None,
            price_year: str | None = None) -> CashFlow:
        """Run with every input between -1 (low end), 0 (base) and 1 (high end).

        price_year is the name of one year of the period, to use only its sun, use and prices.
        """
        table = self._table if price_year is None else self._table.of_year(price_year)
        project = project or self.project
        u, f = project.uncertainty, project.finance
        weather = self.weather_years.mean() if weather is None else weather
        production = 1 + np.asarray(production) * u.production_pct / 100
        if np.ndim(weather) == 2:
            production = np.atleast_1d(production)[:, None]
        growth = np.asarray(price_growth) * u.price_growth_points
        return cash_flow(project, table, self.rules, weather * production,
                         1 + np.asarray(consumption) * u.consumption_pct / 100,
                         1 + np.asarray(cost) * u.cost_pct / 100,
                         f.purchase_growth_pct + growth, f.export_growth_pct + growth,
                         self._tree_growth)

    def price_effects(self) -> tuple[PriceYear, ...]:
        """Return what the result would be if every year had the prices of one of the years."""
        if not self._period.starts:
            return ()
        years = []
        for name, part in self._period.by_year().items():
            flow = self.run(price_year=name)
            years.append(PriceYear(name, float(part.frame["spot"].mean()), *first_year(flow),
                                   float(flow.net_present_value[0])))
        return tuple(years)

    def simulate(self) -> CashFlow:
        """Return the cash flow of many outcomes. The same seed gives the same ones."""
        u = self.project.uncertainty
        rng = np.random.default_rng(u.seed)
        draws = {name: rng.triangular(-1, 0, 1, u.outcomes) for name in VARIED}
        weather = None
        if u.weather_years:
            weather = rng.choice(self.weather_years, (u.outcomes, self.project.finance.years))
        return self.run(**draws, weather=weather)

    def break_even_cost(self) -> float | None:
        """Return the highest installed cost, without battery, that still pays for itself."""
        def value(cost):
            finance = replace(self.project.finance, installed_cost=cost)
            changed = replace(self.project, finance=finance)
            return float(self.run(project=changed).net_present_value[0])

        low, high = 0.0, self.project.finance.installed_cost
        if value(low) < 0:
            return None
        while value(high) > 0:
            low, high = high, high * 2
        while high - low > 1:
            middle = (low + high) / 2
            low, high = (middle, high) if value(middle) >= 0 else (low, middle)
        return low


def judge(scenario: Scenario) -> Verdict:
    """Simulate many futures, and return the verdict with what matters most for it."""
    flow = scenario.simulate()
    outcomes = flow.net_present_value
    cash_low, cash_high = np.percentile(np.cumsum(flow.net, axis=1), BAND, axis=0)
    share = float((outcomes > 0).mean())
    kind = (WORTH_IT if share >= WORTH_IT_SHARE else
            MARGINAL if share >= MARGINAL_SHARE else NOT_WORTH_IT)

    def value(**inputs):
        return float(scenario.run(**inputs).net_present_value[0])

    effects = [Effect(name, value(**{name: -1}), value(**{name: 1})) for name in VARIED]
    better = {e.name: 1 if e.high >= e.low else -1 for e in effects}
    cases = {"low": value(**{name: -sign for name, sign in better.items()}), "base": value(),
             "high": value(**better)}
    return Verdict(kind, share, outcomes, tuple(sorted(effects, key=lambda e: -e.size)), cases,
                   scenario.break_even_cost(), cash_low, cash_high)
