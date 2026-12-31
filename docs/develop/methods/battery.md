# The battery

**The question:** where does the solar power go in every hour, and what does a battery change?

## The idea

In every step of an hour or a quarter, solar power goes

1. to the household,
2. then into the battery,
3. then to the grid.

What the household still needs comes from the battery first, and then from the grid. No energy appears or disappears: what comes in equals what goes out, plus the loss in the battery.

## The formula

A battery gives back less than it takes. If 90% comes back, half of the loss happens on the way in and half on the way out. So each way has the efficiency

$$
\eta = \sqrt{0.90} = 0.949
$$

The level $E$ of the battery then goes from one step to the next as

$$
E_\text{next} = E + \eta \cdot \text{in} - \frac{\text{out}}{\eta}
$$

Three limits apply: the power of the battery, the space that is left, and the energy that is there.

### Example 1: six hours

A battery holds 5 kWh and can take or give 2.5 kW. The sun gives most around noon, and the household cooks in the evening:

```python
>>> from math import sqrt
>>> way, level = sqrt(0.90), 0.0
>>> sun, use = [0, 3, 4, 1, 0, 0], [0.5, 0.5, 0.5, 0.5, 2, 3]
>>> for made, needed in zip(sun, use):
...     left, missing = max(made - needed, 0), max(needed - made, 0)
...     into = min(left, 2.5, (5 - level) / way)
...     out = min(missing, 2.5, level * way)
...     level += into * way - out / way
...     print(f"in {into:.2f}, out {out:.2f}, sold {left - into:.2f}, bought {missing - out:.2f}, "
...           f"level {level:.2f}")
in 0.00, out 0.00, sold 0.00, bought 0.50, level 0.00
in 2.50, out 0.00, sold 0.00, bought 0.00, level 2.37
in 2.50, out 0.00, sold 1.00, bought 0.00, level 4.74
in 0.27, out 0.00, sold 0.23, bought 0.00, level 5.00
in 0.00, out 2.00, sold 0.00, bought 0.00, level 2.89
in 0.00, out 2.50, sold 0.00, bought 0.50, level 0.26
```

In the third hour, the power is the limit. In the fourth, the battery is full. In the last one, the power is the limit again. The tool gives the same:

```python
>>> import numpy as np
>>> from pvviability.balance import balance
>>> from pvviability.project import Battery
>>> battery = Battery(usable_kwh=5, power_kw=2.5, round_trip_efficiency_pct=90)
>>> flows = balance(np.array(sun, float)[:, None], np.array(use, float)[:, None], 1.0, battery)
>>> for name in ("exported", "imported", "level"):
...     print(name, getattr(flows, name)[:, 0].round(2) + 0.0)
exported [0.   0.   1.   0.23 0.   0.  ]
imported [0.5 0.  0.  0.  0.  0.5]
level [0.   2.37 4.74 5.   2.89 0.26]
```

## An older battery

A battery loses capacity with time and with use: normally 1% a year, and 0.004% for each time that it is filled and emptied. With 200 of these cycles a year, that is 1.8% a year, or a quarter in 14 years. After 15 years, it is replaced, and the price is part of [the cash flow](money.md).

## Charging from the grid when it is cheap

With the strategy **Follow prices**, the battery also buys. It plans every day on its own, and only uses what is known the evening before: the prices of that day, the average use of the last week, and how much solar power was left over the day before.

1. **How much?** The space that the sun of tomorrow will not need.
2. **When?** In the cheapest hours of the day, as many as it takes to charge that much.
3. **Is it worth it?** Only if the most expensive hours that follow are dear enough to pay for the loss: their average, times 0.90, must be above the price now.
4. **When to give it back?** It keeps the energy if there are still enough more expensive hours later in the day to empty it.

### Example 2: a cheap night

Electricity costs 0.60 at night, 1.00 by day, and 2.00 from 17 to 21. The household uses 1.2 kWh every hour, and there is no sun. A battery of 5 kWh lasts for 5 × 0.949 / 1.2 = 3.95 hours, so 4 steps.

```python
>>> prices = np.array([0.6] * 6 + [1.0] * 11 + [2.0] * 4 + [1.0] * 3)
>>> 2.00 * 0.90 > 0.60                       # the four most expensive hours pay for the loss
True
>>> from pvviability.balance import plan_battery
>>> days = 3
>>> price, use = np.tile(prices, days), np.full(24 * days, 1.2)
>>> plan = plan_battery(price, 0 * use, use, np.repeat(range(days), 24), 1.0, battery)
>>> flows = balance(0 * use[:, None], use[:, None], 1.0, battery, plan=plan)
>>> last = slice(-24, None)
>>> print("charges from", np.flatnonzero(flows.from_grid[last, 0]).tolist())
charges from [0, 1, 2]
>>> print("gives back at", np.flatnonzero(flows.discharged[last, 0]).tolist())
gives back at [17, 18, 19, 20]
```

It charges 5 / 0.949 = 5.27 kWh at 0.60, and gives back 5 × 0.949 = 4.74 kWh at 2.00:

```python
>>> round(5 * way * 2.00 - 5 / way * 0.60, 2)                             # saved in a day
6.32
>>> without = price[last] @ use[last]
>>> round(float(without - price[last] @ flows.imported[last, 0]), 2)
6.32
```

### Example 3: where the plan is not good

The same day, but the household uses only 0.5 kWh an hour. Then the battery would last for 10 hours, and there are only 4 expensive ones. Rule 4 says that there are not enough of them, so the battery starts to give back in the morning. In the evening, it is empty:

```python
>>> use = np.full(24 * days, 0.5)
>>> plan = plan_battery(price, 0 * use, use, np.repeat(range(days), 24), 1.0, battery)
>>> flows = balance(0 * use[:, None], use[:, None], 1.0, battery, plan=plan)
>>> print("gives back at", np.flatnonzero(flows.discharged[last, 0] > 0.01).tolist())
gives back at [6, 7, 8, 9, 10, 11, 12, 13, 14, 15]
>>> saved = price[last] @ (use[last] - flows.imported[last, 0])
>>> best = 4 * 0.5 * 2.00 + (5 * way - 4 * 0.5) * 1.00 - 5 / way * 0.60
>>> print(f"saves {saved:.2f}, and {best:.2f} would be possible")
saves 1.58, and 3.58 would be possible
```

**This is a known weakness.** A better rule would keep as much as the expensive hours need, and use the rest before. So with this strategy, the tool shows *less* than a good battery can save, mainly for a large battery in a home with low use. The normal strategy, with solar power only, is not affected.

## What is assumed

| Assumption | Effect |
| --- | --- |
| 90% comes back | Most data sheets give 90 to 95%, without the inverter |
| The efficiency is the same at every power | A battery that gives only 100 W all night loses more |
| A battery does not use power while it waits | Real ones use 10 to 50 W. Over a year that can be 100 to 400 kWh |
| It never sells to the grid, and earns nothing from services to it | Such services paid well for some years. They are left out, because nobody knows the price in ten years |
| Within a step, sun and use come evenly | With hourly steps, a little too much solar power is used at home. With quarters, less so |

## How it is checked

- **VA-6:** energy in equals energy out in every step, for thousands of random cases.
- `test_round_trip_losses` and `test_order_household_battery_export` have known answers.
- `test_price_driven_battery_never_looks_ahead` changes the prices of the days ahead and checks that the plan stays the same.
- `test_price_driven_battery_equals_the_simple_one_at_a_flat_price` checks that it does nothing if there is nothing to gain.
- The examples on this page are tests too.

## Where it is in the code

| What | Where |
| --- | --- |
| Where the energy goes in every step | `balance` in [balance.py](../../../src/pvviability/balance.py) |
| The plan for buying cheap power | `plan_battery` in [balance.py](../../../src/pvviability/balance.py) |
| Wear and replacement | `_battery_health` and `cash_flow` in [economics.py](../../../src/pvviability/economics.py) |

**If you change something here,** run `python -m pytest tests/test_balance.py tests/test_options.py tests/test_matching_and_value.py`. `balance` calculates many cases at once, one in each column. That makes it quick enough for the simulated futures.
