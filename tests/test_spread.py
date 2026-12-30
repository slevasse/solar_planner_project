import numpy as np
import pandas as pd
import pytest

from pvviability.spread import KINDS, monthly_spread, yearly_spread


def years_of(*january):
    """One value on 1 January and 1 July of each year, from 2021."""
    index = [pd.Timestamp(f"{2021 + i}-{month}-01", tz="UTC")
             for i in range(len(january)) for month in ("01", "07")]
    return pd.Series(np.column_stack([january, np.full(len(january), 100.0)]).ravel(), index)


@pytest.mark.parametrize("kind, low, high", [
    ("range", 10, 60), ("sigma1", 3.542, 56.458), ("sigma2", 0, 82.915),
    ("sigma3", 0, 109.373), ("none", 30, 30)])
def test_monthly_spread(kind, low, high):
    s = monthly_spread(years_of(10.0, 20.0, 60.0), kind)
    assert s.years == 3 and s.mean[1] == pytest.approx(30)
    assert (s.low[1], s.high[1]) == pytest.approx((low, high), abs=1e-3)
    assert s.low[7] == s.high[7] == s.mean[7] == 100


def test_the_year_is_not_the_sum_of_the_months():
    """A dark January and a dark July seldom come in the same year."""
    hourly = pd.Series([10.0, 30.0, 30.0, 10.0], pd.to_datetime(
        ["2021-01-01", "2021-07-01", "2022-01-01", "2022-07-01"], utc=True))
    assert monthly_spread(hourly).low.sum() == 20
    assert yearly_spread(hourly) == pytest.approx((40, 40, 40))


def test_one_year_has_no_spread():
    for kind in KINDS:
        s = monthly_spread(years_of(10.0), kind)
        assert s.years == 1 and not s.shown
        assert (s.low == s.mean).all() and (s.high == s.mean).all()
        assert yearly_spread(years_of(10.0), kind) == (110, 110, 110)


def test_unknown_kind():
    with pytest.raises(ValueError, match="sigma9"):
        monthly_spread(years_of(1.0, 2.0), "sigma9")
