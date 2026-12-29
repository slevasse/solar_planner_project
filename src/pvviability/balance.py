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


def balance(production: np.ndarray, use: np.ndarray, step_hours: float,
            battery: Battery | None = None, health: np.ndarray | None = None,
            export_limit_kw: float | None = None,
            export_allowed: np.ndarray | None = None) -> Flows:
    """Follow the energy through every step, for several scenarios at once.

    production and use have shape (steps, scenarios). health is the share of the battery's
    capacity that is left in each scenario. export_allowed holds one value per step.
    """
    self_used = np.minimum(production, use)
    surplus, missing = production - self_used, use - self_used
    charged, discharged = np.zeros_like(surplus), np.zeros_like(surplus)
    level = np.zeros_like(surplus)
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
            now = now + into * one_way - out / one_way
            charged[t], discharged[t], level[t] = into, out, now
        loss = charged * (1 - one_way) + discharged * (1 / one_way - 1)

    left = surplus - charged
    exported = left if export_limit_kw is None else np.minimum(left, export_limit_kw * step_hours)
    if export_allowed is not None:
        exported = exported * np.asarray(export_allowed)[:, None]
    return Flows(self_used, charged, discharged, missing - discharged, exported, left - exported,
                 loss, level, start)
