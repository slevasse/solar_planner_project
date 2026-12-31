"""The direction and pitch that pay best for one surface (PR-6)."""

from dataclasses import dataclass, replace

import numpy as np

from .analysis import Analysis, Progress, no_progress
from .house import can_turn
from .matching import _refine
from .production import simulate
from .project import ProjectError
from .value import yearly_value
from .words import Message

AZIMUTHS, TILTS = (90, 120, 150, 180, 210, 240, 270), (10, 25, 40, 55)
FINE_AZIMUTH, FINE_TILT = 15, 8


@dataclass(frozen=True)
class Suggestion:
    """The best direction and pitch, and what they would save."""

    azimuth_deg: float
    tilt_deg: float
    saving: float      # per year, with new panels
    saving_now: float  # with the direction and pitch of the project
    tried: dict[tuple[float, float], float]


def best_direction(a: Analysis, number: int = 0, progress: Progress = no_progress) -> Suggestion:
    """Try directions and pitches for one surface, and return the one that saves most.

    Everything else stays the same, cost included, so the highest saving also gives the best
    net present value. The value comes from the matched period.
    """
    surface = a.project.surfaces[number]
    if not can_turn(surface):
        raise ProjectError(Message("error_cannot_turn", name=surface.name))
    long_term = a.simulated.production.yearly().mean()
    matched = a.period.frame["production_kwh"].sum() / a.period.years
    step = round(a.period.step_hours * 60)
    tried = {}

    def saving(azimuth, tilt):
        key = (azimuth % 360, tilt)
        if key not in tried:
            changed = replace(surface, azimuth_deg=key[0], tilt_deg=tilt)
            surfaces = tuple(changed if i == number else s
                             for i, s in enumerate(a.project.surfaces))
            project = replace(a.project, surfaces=surfaces)
            produced = simulate(project, a.period.weather, a.simulated.ground).ac_kwh
            produced = _refine(produced.set_axis(produced.index.floor("h")).to_frame(), step)
            period = replace(a.period, frame=a.period.frame.assign(
                production_kwh=produced.iloc[:, 0].to_numpy()))
            value = yearly_value(project, period, a.rules, long_term / matched)
            tried[key] = float(value.saving[0])
        return tried[key]

    now = (surface.azimuth_deg, surface.tilt_deg)
    options = [now, *((z, t) for z in AZIMUTHS for t in TILTS)]
    total = len(options) + 8
    for i, option in enumerate(options):
        progress(i / total, "production")
        saving(*option)
    azimuth, tilt = max(tried, key=tried.get)
    around = [(azimuth + dz, float(np.clip(tilt + dt, 0, 90)))
              for dz in (-FINE_AZIMUTH, 0, FINE_AZIMUTH) for dt in (-FINE_TILT, 0, FINE_TILT)
              if dz or dt]
    for i, option in enumerate(around, start=len(options)):
        progress(i / total, "production")
        saving(*option)
    best = max(tried, key=tried.get)
    progress(1.0, "done")
    return Suggestion(*best, tried[best], saving(*now), tried)
