"""The whole calculation, from weather to verdict. The interface, the command line and Python
code all use analyse()."""

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from .economics import CashFlow
from .matching import Period, build_period, with_battery
from .prices import PriceSource
from .production import ProductionResult, simulate
from .project import Project, ProjectError, check_project
from .rules import Rules, load_rules
from .value import YearlyValue, yearly_value
from .verdict import Scenario, Verdict, judge
from .weather import Gap, HorizonSource, WeatherData, WeatherError, WeatherSource, fill_gaps

Progress = Callable[[float, str], None]  # may raise an exception to stop the calculation


@dataclass(frozen=True)
class Sources:
    """Where the data comes from. Every part can be replaced."""

    long_term: WeatherSource
    horizon: HorizonSource | None = None  # None leaves the terrain out
    recent: WeatherSource | None = None   # None: no comparison hour by hour with a recent year
    market: PriceSource | None = None
    price_file: pd.Series | None = None
    rules: Rules | None = None            # None: the built-in rules


@dataclass(frozen=True)
class Simulated:
    """Long-term production, and the data behind it."""

    project: Project  # with the terrain that was used
    weather: WeatherData
    frame: pd.DataFrame
    gaps: tuple[Gap, ...]
    years: tuple[int, int]
    production: ProductionResult
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class Analysis:
    simulated: Simulated
    period: Period
    rules: Rules | None
    value: YearlyValue            # an average year with new panels
    flow: CashFlow
    solar_flow: CashFlow          # the same without the battery
    battery_flow: CashFlow | None  # what the battery adds
    verdict: Verdict
    warnings: tuple[str, ...]

    @property
    def project(self) -> Project:
        return self.simulated.project


def no_progress(share: float, step: str) -> None:
    pass


def simulate_production(project: Project, sources: Sources, years: tuple[int, int],
                        accept_gaps: bool = False,
                        progress: Progress = no_progress) -> Simulated:
    """Return the production over the long weather record."""
    warnings = check_project(project)
    progress(0.05, "weather")
    weather = sources.long_term.fetch(project.location, *years)
    if project.horizon_deg is None and sources.horizon is not None:
        project = with_terrain(project, sources.horizon)
    frame, gaps = fill_gaps(weather.frame, *years, accept_long=accept_gaps)
    progress(0.25, "production")
    return Simulated(project, weather, frame, gaps, years, simulate(project, frame),
                     tuple(warnings))


def analyse(project: Project, sources: Sources, years: tuple[int, int],
            accept_gaps: bool = False, today: dt.date | None = None,
            progress: Progress = no_progress) -> Analysis:
    """Return production, savings, cash flow and verdict."""
    for name in ("household", "finance"):
        if getattr(project, name) is None:
            raise ProjectError(f"{name} is missing from the project, so its value cannot be "
                               "calculated.")
    done = simulate_production(project, sources, years, accept_gaps, progress)
    project = done.project
    rules = sources.rules
    if rules is None and project.country != "other":
        rules = load_rules(project.country)
    warnings = list(done.warnings)
    if rules is not None and (old := rules.age_warning(today or dt.date.today())):
        warnings.append(old)

    progress(0.55, "matching")
    period = build_period(project, done.frame, rules, sources.recent, sources.market,
                          sources.price_file)
    progress(0.7, "economics")
    scenario = Scenario(project, period, done.production, rules)
    flow = scenario.base()
    battery_flow, solar_flow = None, flow
    if project.battery is not None:
        solar_flow = Scenario(with_battery(project, False), period, done.production, rules).base()
        battery_flow = CashFlow(
            flow.purchase_saving - solar_flow.purchase_saving,
            flow.export_income - solar_flow.export_income, flow.costs - solar_flow.costs,
            np.zeros_like(flow.produced_kwh), flow.discount_rate)
    progress(0.85, "verdict")
    verdict = judge(scenario)
    value = yearly_value(project, period, rules, scenario.weather_years.mean())
    progress(1.0, "done")
    return Analysis(done, period, rules, value, flow, solar_flow, battery_flow, verdict,
                    tuple(warnings))


def with_terrain(project: Project, source: HorizonSource) -> Project:
    try:
        horizon = source.fetch_horizon(project.location)
    except WeatherError as e:
        raise WeatherError(f"The terrain horizon is missing. {e}\n"
                           "Add --no-horizon to leave hills and mountains out.") from e
    return replace(project, horizon_deg=horizon.heights_deg,
                   sources=project.sources | {"horizon_deg": "data service"})
