"""The whole calculation, from weather to verdict. The interface, the command line and Python
code all use analyse()."""

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import cached_property

import numpy as np
import pandas as pd

from .balance import Flows
from .economics import CashFlow
from .elevation import NEAR_CELL_M, NEAR_M, ElevationSource, Ground, ground_near
from .house import with_house
from .matching import Period, build_period, with_battery
from .prices import PriceSource
from .production import ProductionResult, simulate
from .project import Forest, Location, Obstacle, Project, ProjectError, Tree, check_project
from .rules import Rules, load_rules
from .value import YearlyValue, follow_energy, yearly_value
from .verdict import PriceYear, Scenario, Verdict, judge
from .weather import (
    Gap, HorizonData, HorizonError, HorizonSource, WeatherData, WeatherError, WeatherSource, fill_gaps)
from .words import Message

GROWTH_WEATHER_YEARS = 3
Progress = Callable[[float, str], None]  # may raise an exception to stop the calculation


@dataclass(frozen=True)
class Sources:
    """Where the data comes from. Every part can be replaced.

    long_term gives about 20 years of weather, for the production. horizon gives the hills and
    mountains. recent gives the weather of the years that are compared with prices hour by hour.
    market or price_file gives the prices of those years. ground gives the heights under forests.
    Whatever is None is left out, except that rules then come from the country of the project.
    """

    long_term: WeatherSource
    horizon: HorizonSource | None = None  # None leaves the terrain out
    recent: WeatherSource | None = None   # None: no comparison hour by hour with a recent year
    market: PriceSource | None = None
    price_file: pd.Series | None = None
    rules: Rules | None = None            # None: the built-in rules
    ground: ElevationSource | None = None  # for forests, which follow it. None: it is flat


@dataclass(frozen=True)
class Simulated:
    """Long-term production, and the data behind it.

    production holds the result. project is the one that was calculated, with the terrain that was
    found and with the places of all panels. frame holds the weather with its gaps filled, which
    are listed in gaps. warnings are texts for the user.
    """

    project: Project  # with the terrain that was used
    weather: WeatherData
    frame: pd.DataFrame
    gaps: tuple[Gap, ...]
    years: tuple[int, int]
    production: ProductionResult
    warnings: tuple[str, ...]
    terrain: HorizonData | None = None  # as downloaded. None: left out, or the user's own
    ground: Ground = Ground()  # under the forests, if there are any

    @property
    def simulated(self) -> "Simulated":
        """Return itself, so that energy can be read the same way with and without money."""
        return self


@dataclass(frozen=True)
class Analysis:
    """The whole result of a project, from sunlight to verdict.

    simulated is the production, and period the hours that were matched with prices. value is the
    worth of an average year. flow is the money of every year, solar_flow the same without the
    battery, and battery_flow what the battery adds. verdict holds the simulated futures and what
    follows from them.
    """

    simulated: Simulated
    period: Period
    rules: Rules | None
    value: YearlyValue            # an average year with new panels
    flow: CashFlow
    solar_flow: CashFlow          # the same without the battery
    battery_flow: CashFlow | None  # what the battery adds
    verdict: Verdict
    warnings: tuple[str, ...]
    price_effects: tuple[PriceYear, ...] = ()  # one for each year with market prices

    @property
    def project(self) -> Project:
        return self.simulated.project

    @cached_property
    def flows(self) -> Flows:
        """The energy in every step of the matched period. Kept, as a battery takes a second."""
        return follow_energy(self.project, self.period, self.rules)

    @cached_property
    def average_flows(self) -> Flows:
        """The same with the sun of an average year in the long record."""
        matched = self.period.frame["production_kwh"].sum() / self.period.years
        scale = float(self.simulated.production.yearly().mean() / matched)
        return follow_energy(self.project, self.period, self.rules, scale)


def no_progress(share: float, step: str) -> None:
    pass


def simulate_production(project: Project, sources: Sources, years: tuple[int, int],
                        accept_gaps: bool = False,
                        progress: Progress = no_progress) -> Simulated:
    """Return the production of a project over a long weather record.

    years are the first and the last year, both included. The terrain is only looked up if the
    project has none. Gaps of more than 3 hours in the weather raise WeatherGapError, unless
    accept_gaps is set. progress is called with a share from 0 to 1 and the name of the step, and
    may raise an exception to stop.
    """
    warnings = check_project(project)
    project = with_house(project)
    progress(0.05, "weather")
    weather = sources.long_term.fetch(project.location, *years)
    terrain = None
    if project.horizon_deg is None and sources.horizon is not None:
        terrain = terrain_of(project.location, sources.horizon, project.horizon_km)
        project = with_terrain(project, terrain)
    ground = ground_of(project, sources.ground)
    frame, gaps = fill_gaps(weather.frame, *years, accept_long=accept_gaps)
    progress(0.25, "production")
    return Simulated(project, weather, frame, gaps, years, simulate(project, frame, ground),
                     tuple(warnings), terrain, ground)


def analyse(project: Project, sources: Sources, years: tuple[int, int],
            accept_gaps: bool = False, today: dt.date | None = None,
            progress: Progress = no_progress) -> Analysis:
    """Return production, savings, cash flow and verdict of a project.

    The project needs a household and finance. years and accept_gaps are for the long weather
    record, as in simulate_production. today only decides whether the tax rules are called old.
    """
    project = replace(project, goal="verdict")  # so that everything about money is checked too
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
                          sources.price_file, done.ground, accept_gaps)
    progress(0.7, "economics")
    growth = tree_growth(project, done.frame, done.ground)
    scenario = Scenario(project, period, done.production, rules, growth)
    flow = scenario.base()
    battery_flow, solar_flow = None, flow
    if project.battery is not None:
        solar_flow = Scenario(
            with_battery(project, False), period, done.production, rules, growth).base()
        battery_flow = CashFlow(
            flow.purchase_saving - solar_flow.purchase_saving,
            flow.export_income - solar_flow.export_income, flow.costs - solar_flow.costs,
            np.zeros_like(flow.produced_kwh), flow.discount_rate)
    progress(0.85, "verdict")
    verdict = judge(scenario)
    value = yearly_value(project, period, rules, scenario.weather_years.mean())
    progress(1.0, "done")
    return Analysis(done, period, rules, value, flow, solar_flow, battery_flow, verdict,
                    tuple(warnings), scenario.price_effects())


def tree_growth(project: Project, weather: pd.DataFrame,
                ground: Ground = Ground()) -> np.ndarray | float:
    """Return the share of the production that is left in each year as the trees grow (SH-10).

    Production is calculated with the trees of today, of halfway and of the last year, over the
    last weather years, and read in between.
    """
    if not any(isinstance(o, Tree) and o.growth_m_per_year for o in project.obstacles):
        return 1.0
    last = project.finance.years
    recent = weather[weather.index.year > weather.index.year.max() - GROWTH_WEATHER_YEARS]
    ages = (0, last / 2, last)
    produced = [simulate(replace(project, obstacles=tuple(
        grown(o, age) for o in project.obstacles)), recent, ground).ac_kwh.sum() for age in ages]
    return np.interp(np.arange(1, last + 1) - 0.5, ages, np.array(produced) / produced[0])


def grown(obstacle: Obstacle, years: float) -> Obstacle:
    """Return a tree as it will be. Its trunk stays, and its crown widens as it rises."""
    if not isinstance(obstacle, Tree) or not obstacle.growth_m_per_year:
        return obstacle
    crown = obstacle.height_m - obstacle.trunk_height_m
    more = obstacle.growth_m_per_year * years
    return replace(obstacle, height_m=obstacle.height_m + more,
                   crown_diameter_m=obstacle.crown_diameter_m * (crown + more) / crown)


def terrain_of(location: Location, source: HorizonSource, reach_km: float = 60) -> HorizonData:
    """Return the hills around a place, or raise HorizonError if they cannot be had."""
    try:
        return source.fetch_horizon(location, reach_km)
    except WeatherError as e:
        raise HorizonError(Message("error_horizon", reason=e)) from e


def ground_of(project: Project, source: ElevationSource | None) -> Ground:
    """Return the ground under the forests, or flat ground if nothing depends on it."""
    if source is None or not any(isinstance(o, Forest) for o in project.obstacles):
        return Ground()
    try:
        return ground_near(source.fetch(project.location, NEAR_M, NEAR_CELL_M))
    except WeatherError as e:
        raise HorizonError(Message("error_horizon", reason=e)) from e


def with_terrain(project: Project, terrain: HorizonData) -> Project:
    """Return the project with these hills, and note that they were downloaded."""
    return replace(project, horizon_deg=terrain.heights_deg,
                   sources=project.sources | {"horizon_deg": "data service"})
