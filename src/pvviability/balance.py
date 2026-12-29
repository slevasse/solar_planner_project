"""Where the electricity goes in every step: household first, then battery, then export."""

from dataclasses import dataclass

import numpy as np

from .project import Battery


@dataclass(frozen=True)
class Flows:
    """kWh per step, with shape (steps, scenarios). Battery flows are measured outside it."""

    self_used: np.ndarray    # solar power used directly
    charged: np.ndarray      # solar power into the battery
    discharged: np.ndarray   # battery power to the household
    imported: np.ndarray
    exported: np.ndarray
    curtailed: np.ndarray    # solar power that could not be used or exported
    battery_loss: np.ndarray
    level: np.ndarray        # stored energy at the end of the step
    level_start: np.ndarray  # stored energy before the first step
    from_grid: np.ndarray    # grid power into the battery, part of imported


@dataclass(frozen=True)
class Plan:
    """What a price-driven battery does in each step. See plan_battery."""

    fill_to: np.ndarray  # kWh above the reserve to reach with grid power. Zero for not charging
    hold: np.ndarray     # whether to keep the energy for a more expensive step


def balance(production: np.ndarray, use: np.ndarray, step_hours: float,
            battery: Battery | None = None, health: np.ndarray | None = None,
            export_limit_kw: float | None = None,
            export_allowed: np.ndarray | None = None, plan: Plan | None = None,
            grid_limit_kw: float | None = None) -> Flows:
    """Follow the energy through every step, for several scenarios at once.

    production and use have shape (steps, scenarios). health is the share of the battery's
    capacity that is left in each scenario. export_allowed holds one value per step.
    grid_limit_kw limits what the battery takes from the grid on top of the household's use.
    """
    self_used = np.minimum(production, use)
    surplus, missing = production - self_used, use - self_used
    charged, discharged = np.zeros_like(surplus), np.zeros_like(surplus)
    level, from_grid = np.zeros_like(surplus), np.zeros_like(surplus)
    start = np.zeros(surplus.shape[1])
    loss = np.zeros_like(surplus)
    if battery is not None:
        health = np.ones(surplus.shape[1]) if health is None else np.asarray(health, dtype=float)
        capacity = battery.usable_kwh * health
        reserve = capacity * battery.min_charge_pct / 100
        one_way = np.sqrt(battery.round_trip_efficiency_pct / 100)
        most = battery.power_kw * step_hours
        start = reserve.copy()
        now = start
        for t in range(len(surplus)):
            into = np.minimum(np.minimum(surplus[t], most), (capacity - now) / one_way)
            out = np.minimum(np.minimum(missing[t], most), (now - reserve) * one_way)
            if plan is not None:
                if plan.hold[t] or plan.fill_to[t] > 0:
                    out = np.zeros_like(out)
                if plan.fill_to[t] > 0:
                    room = np.minimum(plan.fill_to[t] * health + reserve, capacity)
                    grid = np.minimum(most - into, (room - now) / one_way - into)
                    if grid_limit_kw is not None:
                        grid = np.minimum(grid, grid_limit_kw * step_hours - missing[t])
                    from_grid[t] = np.maximum(grid, 0)
            now = now + (into + from_grid[t]) * one_way - out / one_way
            charged[t], discharged[t], level[t] = into, out, now
        loss = (charged + from_grid) * (1 - one_way) + discharged * (1 / one_way - 1)

    left = surplus - charged
    exported = left if export_limit_kw is None else np.minimum(left, export_limit_kw * step_hours)
    if export_allowed is not None:
        exported = exported * np.asarray(export_allowed)[:, None]
    return Flows(self_used, charged, discharged, missing - discharged + from_grid, exported,
                 left - exported, loss, level, start, from_grid)


def plan_battery(price: np.ndarray, production: np.ndarray, use: np.ndarray, day: np.ndarray,
                 step_hours: float, battery: Battery) -> Plan:
    """Decide when to charge from the grid and when to keep the energy for later.

    Prices for a whole day are published the afternoon before, so each day is planned with its
    own prices. Use and sunshine are not known ahead: the average use of the last seven days
    and the solar surplus of the day before stand in for them. day numbers the days from 0.
    """
    one_way = np.sqrt(battery.round_trip_efficiency_pct / 100)
    space = battery.usable_kwh * (1 - battery.min_charge_pct / 100)
    days = day[-1] + 1
    steps = np.bincount(day)
    used = np.bincount(day, use, days)
    surplus = np.bincount(day, np.maximum(production - use, 0), days)
    fill_to, hold = np.zeros(len(price)), np.zeros(len(price), dtype=bool)
    for d in range(1, days):
        now = np.flatnonzero(day == d)
        p = price[now]
        last_week = slice(max(0, d - 7), d)
        per_step = used[last_week].sum() / steps[last_week].sum()
        # How many steps the household needs to empty the battery.
        lasts = max(1, int(np.ceil(space * one_way / max(per_step, 1e-9))))
        later_higher = (p[None, :] > p[:, None] + 1e-9) & np.triu(np.ones((len(p),) * 2, bool), 1)
        hold[now] = later_higher.sum(axis=1) >= lasts
        target = max(0.0, space - surplus[d - 1] * one_way)  # leaves room for the sun
        if target <= 0:
            continue
        needed = int(np.ceil(target / (battery.power_kw * step_hours * one_way)))
        cheapest = np.argsort(p, kind="stable")[:needed]
        for t in cheapest:
            best_later = -np.sort(-p[t + 1:])[:lasts]
            if len(best_later) and best_later.mean() * one_way ** 2 > p[t]:
                fill_to[now[t]] = target
    return Plan(fill_to, hold)
