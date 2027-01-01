"""How much a result differs between weather years (VI-17)."""

from dataclasses import dataclass

import pandas as pd

KINDS = ("range", "sigma1", "sigma2", "sigma3", "none")


@dataclass(frozen=True)
class Spread:
    """Average kWh per month with a lower and an upper value. The index is 1 to 12."""

    mean: pd.Series
    low: pd.Series
    high: pd.Series
    years: int

    @property
    def shown(self) -> bool:
        """Return whether there is any spread to draw."""
        return self.years > 1 and bool((self.high > self.low).any())


def monthly_spread(hourly_kwh: pd.Series, kind: str = "range") -> Spread:
    """Return the average months, and how much they differ between years. kind is one of KINDS."""
    index = hourly_kwh.index
    totals = hourly_kwh.groupby([index.year, index.month]).sum().unstack()
    low, high = _limits(totals, kind)
    return Spread(totals.mean(), low, high, len(totals))


def yearly_spread(hourly_kwh: pd.Series, kind: str = "range") -> tuple[float, float, float]:
    """Return the average year and its lower and upper value."""
    totals = hourly_kwh.groupby(hourly_kwh.index.year).sum().to_frame()
    low, high = _limits(totals, kind)
    return float(totals.mean().iloc[0]), float(low.iloc[0]), float(high.iloc[0])


def _limits(totals: pd.DataFrame, kind: str) -> tuple[pd.Series, pd.Series]:
    """Return the limits of each column. The rows are years."""
    if kind not in KINDS:
        raise ValueError(f"{kind} is not one of: {', '.join(KINDS)}.")
    mean = totals.mean()
    if kind == "none" or len(totals) < 2:
        return mean, mean
    if kind == "range":
        return totals.min(), totals.max()
    away = int(kind.removeprefix("sigma")) * totals.std()  # of a sample, so divided by n - 1
    return (mean - away).clip(lower=0), mean + away
