# Prices and the value of a year

**The question:** how much money does the installation save in a year?

## The idea

A kWh from the roof has one of two values:

- **Used at home,** it replaces a kWh that you would have bought. It saves the full variable price: electricity, the fee of the supplier, the fee of the grid, the energy tax, and VAT on all of it.
- **Sold,** it only earns the spot price of that hour, without VAT.

The first is often two to three times as much as the second. So the tool makes two bills for the same year, one with the installation and one without. The saving is the difference.

## The formulas

What a kWh costs, if the contract follows the spot price:

$$
\text{price} = (\text{spot} + \text{energy tax}) \cdot 1.25 + \text{fee of the supplier} + \text{fee of the grid}
$$

The two fees already include VAT, as on the bill.

With a **fixed price** from the bill, the fee of the supplier and VAT are already in that price. Only the tax still needs VAT:

$$
\text{price} = \text{price on the bill} + \text{energy tax} \cdot 1.25 + \text{fee of the grid}
$$

What a kWh earns:

$$
\text{income} = \text{spot} + \text{what the buyer adds}
$$

The contract decides which price counts for what you buy:

| Contract | Price |
| --- | --- |
| **Hourly** | The spot price of that hour or quarter |
| **Monthly**, and **I do not know** | The average spot price of the month |
| **Fixed** | The price on the bill, with the second formula. Without one, the average spot price of the whole year, with the first |

Power that is sold always gets the price of its own hour, with every contract.

### Example 1: one kWh

The spot price is 0.50 kr. The supplier takes 0.08 kr and the grid 0.26 kr. The energy tax in Sweden is 0.362 kr from 1 January 2027.

```python
>>> bought = (0.50 + 0.362) * 1.25 + 0.08 + 0.26
>>> print(f"used at home {bought:.2f}, sold 0.50")
used at home 1.42, sold 0.50
```

With a fixed price of 0.80 kr on the bill:

```python
>>> round(0.80 + 0.362 * 1.25 + 0.26, 2)
1.51
```

## A year, hour by hour

On a sunny day at noon, everyone's panels produce, and the price falls. In the evening, it rises. So sun, use and price must come from **the same hours**. An average price would make solar power look better than it is.

### Example 2: the same day, 365 times

Every day, the panels give 3 kWh an hour from 10 to 16. The household uses 0.5 kWh every hour. The spot price is 0.20 kr from 10 to 16, and 0.80 kr otherwise. The contract is hourly.

By hand, for one day:

```python
>>> def price(spot):
...     return (spot + 0.362) * 1.25 + 0.08 + 0.26
>>> without = 6 * 0.5 * price(0.20) + 18 * 0.5 * price(0.80)
>>> with_panels = 18 * 0.5 * price(0.80)                    # the household buys nothing from 10 to 16
>>> sold = 6 * (3 - 0.5) * 0.20
>>> print(f"bill {without:.2f} without and {with_panels:.2f} with panels, {sold:.2f} for sold power")
bill 19.26 without and 16.13 with panels, 3.00 for sold power
>>> print(f"{365.25 * (without - with_panels + sold):.0f} kr a year")
2238 kr a year
```

The tool gets a table with all hours of a year, and the rules for Swedish taxes:

```python
>>> import numpy as np
>>> import pandas as pd
>>> from pvviability.matching import Period
>>> from pvviability.project import Finance, Household, Location, Project, Surface, Tariff
>>> from pvviability.rules import load_rules
>>> from pvviability.value import yearly_value
>>> hours = pd.date_range("2025-01-01", "2026-01-01", freq="h", tz="UTC", inclusive="left")
>>> noon = (hours.hour >= 10) & (hours.hour < 16)
>>> year = pd.DataFrame({"production_kwh": 3.0 * noon, "use_kwh": 0.5,
...                      "spot": np.where(noon, 0.20, 0.80)}, hours)
>>> period = Period(year, 1.0, "UTC", True, (), ())
>>> project = Project("Example", Location(59.33, 18.07), (Surface("Roof", 35, 180, 10),),
...                   household=Household(yearly_kwh=4380), tariff=Tariff(contract="hourly"),
...                   finance=Finance(installed_cost=100_000, start_date="2027-01-01"))
>>> value = yearly_value(project, period, load_rules("SE"))
>>> print(f"{value.saving[0]:.0f} kr a year")
2238 kr a year
```

The two prices of Example 1 come out in the same way:

```python
>>> from dataclasses import replace
>>> from pvviability.value import purchase_price
>>> one = replace(period, frame=year.assign(spot=0.50))
>>> fixed = Tariff(contract="fixed", energy_price_per_kwh=0.80)
>>> for tariff in (project.tariff, fixed):
...     print(f"{purchase_price(replace(project, tariff=tariff), one, load_rules('SE'))[0]:.2f}")
1.42
1.51
```

With the *average* price of the day, 0.65 kr, all sold power would seem to be worth three times as much as it is:

```python
>>> average = (6 * 0.20 + 18 * 0.80) / 24
>>> print(f"{365.25 * (6 * 0.5 * price(average) + 6 * 2.5 * average):.0f} kr a year")
5320 kr a year
```

## Several years of prices

One year of prices says little about the next. So with market prices, the tool takes the last three full years, or as many as the user asks for. Each year keeps its own sun, use and prices, and is calculated on its own. The value is the average of the years, and the result for each year is shown next to it.

Why not one *average year*, with an average price for every hour? Because averaging hides what matters. Say that the price at noon was below zero on 13 May of one year, and on 14 May of the next. In the average, neither day has a price below zero.

## Without market prices

Then the tool starts from the price on the bill, takes away the fee and VAT, and spreads the rest over the hours. The pattern is the average movement of Swedish prices over the months and the hours of the day, from 2023 to 2025.

### Example 3: from the bill to an hour in January

```python
>>> spot = (1.00 - 0.08) / 1.25                               # 1.00 kr on the bill
>>> round(spot, 3)
0.736
>>> from pvviability.prices import typical_prices
>>> typical = typical_prices(hours, "Europe/Stockholm", spot)
>>> local = hours.tz_convert("Europe/Stockholm")
>>> january = local.month == 1
>>> print([f"{typical[january & (local.hour == hour)].mean():.2f}" for hour in (3, 17)])
['0.63', '1.70']
```

This is an estimate, and the results say so. It has no negative prices and no extreme days.

## Fees for the highest power

Some grid companies charge for the highest hours of each month. A usual rule is the average of the three highest hours, each from its own day. Solar power seldom lowers this fee, because the highest hours are on winter evenings. A battery can.

### Example 4: a month with three peaks

A household uses 0.5 kW, but 6, 5 and 4 kW at 18:00 on three days in every month. The fee is 50 kr for each kW.

```python
>>> 12 * (6 + 5 + 4) / 3 * 50
3000.0
>>> from pvviability.project import PeakFee
>>> for date, power in ((5, 6.0), (12, 5.0), (19, 4.0)):
...     year.loc[(hours.day == date) & (hours.hour == 18), "use_kwh"] = power
>>> fee = replace(project.tariff, peak_fees=(PeakFee(price_per_kw=50),))
>>> value = yearly_value(replace(project, tariff=fee), replace(period, frame=year), load_rules("SE"))
>>> round(float(value.peak_fees_without[0]) * 365 / 365.25)
3000
```

The factor at the end is there because the tool gives all figures for an average year of 365.25 days.

## The rules

VAT, the energy tax and the limits for taxes are in one file with dates: [rules_SE.json](../../../src/pvviability/data/rules_SE.json). Each value has the day from which it applies, and its source. The date in the project decides which one is used. So a new tax needs a new line in this file, and no code.

## What is assumed

| Assumption | Effect |
| --- | --- |
| The prices of the last three years say something about the next ones | **Nobody knows this.** Growth of prices is a separate input, and [the verdict](verdict.md) tries many values |
| The installation does not change the market price | True for one house |
| Sold power gets the spot price, and nothing more | Some suppliers pay more, for a time. Enter it as an extra |
| No tax reduction for sold power | It ended in Sweden on 1 January 2026 |
| The fixed fees of the contract do not change | They are the same in both bills, so they are left out |

## How it is checked

- `test_saving_is_the_difference_between_two_bills` and `test_purchase_price_per_contract` have known answers.
- `test_peak_fee_by_hand` compares the fee with a calculation by hand.
- `test_several_price_years_give_the_average_of_one_year_each` checks the years.
- `test_negative_export_prices_cost_money_unless_export_stops` checks the hours below zero.
- The examples on this page are tests too. All prices in them are made up.

## Where it is in the code

| What | Where |
| --- | --- |
| Sun, use and prices of the same hours | `build_period` in [matching.py](../../../src/pvviability/matching.py) |
| The price of a kWh | `purchase_price` in [value.py](../../../src/pvviability/value.py) |
| **The two bills** | `yearly_value` in [value.py](../../../src/pvviability/value.py) |
| Fees for the highest power | `_PeakHours` in [value.py](../../../src/pvviability/value.py) |
| Market prices, and the typical pattern | [prices.py](../../../src/pvviability/prices.py) |
| Taxes | [rules.py](../../../src/pvviability/rules.py) and [rules_SE.json](../../../src/pvviability/data/rules_SE.json) |

**If you change something here,** run `python -m pytest tests/test_matching_and_value.py tests/test_rules_and_prices.py`. Market prices must never be stored in the repository, not in tests or examples either: the sources do not allow it.
