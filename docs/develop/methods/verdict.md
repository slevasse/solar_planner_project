# Uncertainty and the verdict

**The question:** how sure is the result, and is the installation worth it?

## The idea

Nobody knows the prices of the next 25 years. So one number for the profit says too little. The tool calculates **1,000 possible futures** in place of one. In each, the inputs are a little different. Then it counts how many of them end with a profit:

| Futures with a profit | Verdict |
| --- | --- |
| At least 80% | **Worth it** |
| 50% to 80% | **Marginal** |
| Below 50% | **Not worth it** |

"Profit" means a [net present value](money.md#the-formulas) above 0.

## What differs between the futures

| Input | Range |
| --- | --- |
| Price of the installation | ±10% |
| Electricity use | ±15% |
| Production | ±5% |
| Growth of prices, for bought and for sold power | ±2 percentage points a year |
| Weather | Each of the 25 years gets the sun of a year drawn from the record |

The price of the installation includes the battery, and the maintenance follows it, because it is a share of the price. The growth of prices is one draw for both prices. So at the high end, bought power gets 4% more expensive each year and sold power 2%, in place of 2% and 0%.

Within a range, values near the middle are more likely than those at the ends. The tool draws them from a *triangle*: the chance falls evenly from the middle to 0 at both ends.

The draws always start from the same number, the *seed*. So the same project gives the same verdict every time.

### Example 1: how often is it 5% more expensive?

The range of the price is ±10%. The part of the triangle beyond +5% is a smaller triangle, half as wide and half as high, on one side only:

```python
>>> 0.5 * 0.5 / 2
0.125
>>> import numpy as np
>>> draws = np.random.default_rng(1).triangular(-1, 0, 1, 100_000)
>>> f"{(10 * draws > 5).mean():.3f}"
'0.126'
```

### Example 2: the verdict of a house

This house has a made-up sky without clouds, with the class from [the Python reference](../python.md#examples-that-you-can-try):

```python
>>> import datetime as dt
>>> import pandas as pd, pvlib
>>> from pvviability.analysis import Sources, analyse
>>> from pvviability.project import (
...     Finance, Household, Location, Project, Surface, Tariff, Uncertainty)
>>> from pvviability.weather import WeatherData
>>> class ClearSky:
...     def fetch(self, location, start_year, end_year):
...         hours = pd.date_range(f"{start_year}-01-01", f"{end_year + 1}-01-01", freq="h",
...                               tz="UTC", inclusive="left")
...         sun = pvlib.solarposition.get_solarposition(
...             hours, location.latitude, location.longitude)
...         light = 0.5 * pvlib.clearsky.haurwitz(sun.apparent_zenith).ghi
...         frame = pd.DataFrame({"ghi": light, "dhi": 0.3 * light, "temp_air": 8.0,
...                               "wind_speed": 3.0}, hours)
...         return WeatherData(frame, "Made up", "none", "2026-12-31")
>>> project = Project("Example", Location(59.33, 18.07), (Surface("Roof", 35, 180, 20),),
...                   household=Household(yearly_kwh=8000),
...                   tariff=Tariff(contract="monthly", energy_price_per_kwh=1.0),
...                   finance=Finance(installed_cost=112_000))
>>> result = analyse(project, Sources(ClearSky()), (2022, 2023), today=dt.date(2027, 1, 1))
>>> verdict = result.verdict
>>> print(f"NPV {verdict.cases['base']:,.0f} kr, {verdict.share_positive:.0%} with a profit: {verdict.kind}")
NPV 5,038 kr, 64% with a profit: marginal
```

Can this share be checked by hand? The tool also says how the NPV changes if a single input goes to the lower or the upper end of its range. This is the chart **What matters most**:

```python
>>> for effect in verdict.effects:
...     print(f"{effect.name:13} {effect.low:8,.0f} to {effect.high:8,.0f}")
price_growth   -19,125 to   37,121
cost            16,762 to   -6,686
consumption     -2,046 to   11,449
production         595 to    9,408
```

A triangle with the half width $w$ has the standard deviation $w/\sqrt 6$. Four independent draws add up as the root of the sum of their squares. The sum is close to a bell curve, so the share above 0 follows from the normal distribution:

```python
>>> from math import sqrt
>>> from statistics import NormalDist
>>> spread = sqrt(sum((effect.size / 2) ** 2 / 6 for effect in verdict.effects))
>>> print(f"spread {spread:,.0f} kr, {NormalDist().cdf(verdict.cases['base'] / spread):.0%} with a profit")
spread 12,867 kr, 65% with a profit
```

The two agree closely. The bell curve is only close, because the growth of prices works more strongly upwards than downwards.

## The other results

- **The band in the chart of the money** holds the middle 80% of the futures: a tenth lies above and a tenth below.
- **Best and worst case:** all four inputs at their good or bad end at once. That is very unlikely, and shows the limits.
- **The highest price that pays:** the tool halves the range between a price that pays and one that does not, until they are 1 kr apart.
- **With and without battery:** the battery gets its own result, as the difference between the two.
- **The prices of each year:** what the result would be if every year were like one of the years with prices. The futures do not draw among these years, because the range for the growth of prices already covers higher and lower levels.

## Many years, quickly

1,000 futures of 25 years are 25,000 years, and each has at least 8,760 hours. To calculate each of them would take far too long. So the tool first makes a table: the bills for 9 levels of production, 5 of use, and 4 of the age of the battery, all calculated exactly. Everything in between is read from the table along straight lines. The error is below 0.3% of the saving of a year.

### Example 3: straight lines in the table

```python
>>> from pvviability.rules import load_rules
>>> from pvviability.value import ValueTable, yearly_value
>>> rules = load_rules("SE")
>>> table = ValueTable(project, result.period, rules, (0.8, 1.1), (0.85, 1.15))
>>> read = float(table(0.93, 1.04, 1.0).saving[0])
>>> exact = float(yearly_value(project, result.period, rules, 0.93, 1.04).saving[0])
>>> print(f"read {read:,.1f}, exact {exact:,.1f}, {abs(read / exact - 1):.2%} apart")
read 7,351.6, exact 7,353.1, 0.02% apart
```

## What is assumed

| Assumption | Effect |
| --- | --- |
| The ranges: ±10%, ±15%, ±5%, ±2 points | **These are judgements, not measurements.** Wider ranges move every verdict towards the middle |
| 80% and 50% as limits | A choice. The share itself is always shown too |
| The inputs do not depend on each other | In reality, high prices may come with lower use |
| Prices grow by the same percentage every year | Real prices go up and down. Over 25 years, the average matters most |
| The rules for taxes stay as they are | They have changed several times in the last ten years |

## How it is checked

- `test_without_variation_every_outcome_is_the_base_case` sets all ranges to 0.
- `test_outcomes_have_not_changed` compares with stored results, so an unwanted change is noticed.
- `test_effects_are_ranked_and_point_the_right_way` checks that a higher price gives a lower profit.
- `test_value_table_is_close_to_exact_runs` measures the error of the table.
- The examples on this page are tests too.

## Where it is in the code

| What | Where |
| --- | --- |
| The futures | `Scenario.simulate` in [verdict.py](../../../src/pvviability/verdict.py) |
| **The verdict** | `judge` in [verdict.py](../../../src/pvviability/verdict.py), with the limits at the top of the file |
| The table | `ValueTable` in [value.py](../../../src/pvviability/value.py) |
| The ranges | `Uncertainty` in [project.py](../../../src/pvviability/project.py) |
| The order of all steps | `analyse` in [analysis.py](../../../src/pvviability/analysis.py) |

**If you change something here,** run `python -m pytest tests/test_verdict.py tests/test_matching_and_value.py`. If results change on purpose, write in the logbook why, and only then change the stored results in `test_outcomes_have_not_changed`.
