# Money over 25 years

**The question:** is the installation a good use of the money?

## The idea

The installation costs a lot in the first year, and then saves a little every year. To compare the two, the tool lists all payments for 25 years: what comes in, and what goes out. Everything is compared with the same house *without* the installation.

Money later is worth less than money today, because today's money could earn interest. So each later payment is made smaller before they are added up.

## What is in the list

| Year | Goes out | Comes in |
| --- | --- | --- |
| 0 | The price, and other costs such as roof repairs | The tax deduction, and the loan if there is one |
| 1 to 25 | Maintenance, insurance, payments of the loan, tax on sold power | The saving on the bill, and the income from sold power |
| 15 | A new inverter, and a new battery if there is one | |
| 25 | Taking it down, if that is entered | |

From year to year, four things change:

- **The panels get older,** see [From light to electricity](electricity.md#older-panels).
- **Bought electricity gets more expensive,** by 2% a year unless you change it. Sold power stays at the same price. [The verdict](verdict.md#what-differs-between-the-futures) then tries other values for both.
- **Maintenance and new parts get more expensive,** by 2% a year.
- **Trees grow,** if that is entered.

## The formulas

With the payments $C_0, C_1, \dots, C_{25}$ and the interest $r$, the **net present value** is

$$
\text{NPV} = \sum_{n=0}^{25} \frac{C_n}{(1 + r)^n}
$$

Above 0, the installation is better than putting the money in a bank with the interest $r$.

- The **yearly return** is the interest at which the NPV is exactly 0.
- The **payback time** is when the sum of all payments, without interest, goes above 0 and stays there.
- The **cost of a kWh** is all costs divided by all production. Both are made smaller for later years.

### Example 1: a whole installation

An installation costs 150,000 kr and has 10 kWp. In a year with new panels, it saves 8,000 kr on the bill and earns 3,000 kr from sold power.

**The tax deduction** in Sweden is 15% of labour and materials. These count as 97% of a fixed price:

```python
>>> deduction = 0.15 * 0.97 * 150_000
>>> round(deduction)
21825
```

**All 25 years,** one line for each kind of payment:

```python
>>> payments = [-150_000 + deduction]
>>> for year in range(1, 26):
...     left = 1 - 0.01 - (year - 1) * 0.004                      # of the panels
...     saved = 8000 * left * 1.02 ** (year - 1)
...     sold = 3000 * left
...     costs = 0.01 * 150_000                                    # maintenance
...     if year == 15:
...         costs += 10 / 1.2 * 2000                              # a new inverter, 2,000 kr for each kW
...     payments.append(saved + sold - costs * 1.02 ** (year - 1))
>>> npv = sum(payment / 1.04 ** year for year, payment in enumerate(payments))
>>> print(f"year 1: {payments[1]:,.0f}, year 15: {payments[15]:,.0f}, NPV {npv:,.0f}")
year 1: 9,390, year 15: -11,309, NPV 20,824
```

**The same with the tool.** Normally, it reads the saving of a year from [a table](verdict.md#many-years-quickly) that it has made from the bills. Here, a small function takes the place of the table:

```python
>>> import numpy as np
>>> from pvviability.economics import cash_flow
>>> from pvviability.project import Finance, Location, Project, Surface
>>> from pvviability.rules import load_rules
>>> from pvviability.value import YearlyValue
>>> def table(production, use, health):
...     """Return a year in which everything follows the production."""
...     nothing = 0 * production
...     return YearlyValue(
...         produced_kwh=9000 * production, used_kwh=nothing, self_used_kwh=nothing,
...         imported_kwh=nothing, exported_kwh=nothing, curtailed_kwh=nothing,
...         battery_loss_kwh=nothing, cycles=nothing, cost_without=8000 * production,
...         cost_with=nothing, peak_fees_without=nothing, peak_fees_with=nothing,
...         export_income=3000 * production)
>>> project = Project("Example", Location(59.33, 18.07), (Surface("Roof", 35, 180, kwp=10),),
...                   finance=Finance(installed_cost=150_000))
>>> flow = cash_flow(project, table, load_rules("SE"), production_scale=1.0)
>>> print(f"NPV {flow.net_present_value[0]:,.0f}")
NPV 20,824
```

**The return and the payback time** come from the same list:

```python
>>> interest = flow.internal_rate_of_return()
>>> print(f"return {interest:.1%}, and with it the NPV is "
...       f"{abs(sum(p / (1 + interest) ** n for n, p in enumerate(payments))):.0f}")
return 5.5%, and with it the NPV is 0
>>> total = np.cumsum(payments)
>>> last = np.flatnonzero(total < 0)[-1]                          # the last year below 0
>>> print(f"by hand {last + -total[last] / payments[last + 1]:.1f} years, "
...       f"tool {flow.payback_years():.1f} years")
by hand 12.9 years, tool 12.9 years
```

The return of 5.5% is above the 4% that the money would earn elsewhere, so the NPV is above 0. With 6% interest elsewhere, the NPV would be below 0, and the payback time would still be 12.9 years. That is why the tool does not decide by the payback time.

### Example 2: a loan

A loan of 100,000 kr with 5% interest is paid back in 10 equal payments:

$$
\text{payment} = L \cdot \frac{r}{1 - (1 + r)^{-n}}
$$

```python
>>> round(100_000 * 0.05 / (1 - 1.05 ** -10))
12950
>>> from dataclasses import replace
>>> from pvviability.economics import loan
>>> borrowed = replace(project, finance=Finance(150_000, loan_amount=100_000, loan_rate_pct=5, loan_years=10))
>>> loan(borrowed).round()[:3].tolist()
[100000.0, -12950.0, -12950.0]
```

If the interest of the loan is higher than the 4% used for the NPV, the loan makes the result worse. If it is lower, better.

### Example 3: limits of the deduction and the tax

The deduction is at most 50,000 kr for each person in the household. For a battery it is 50%, so the limit is reached sooner:

```python
>>> min(0.97 * (0.15 * 150_000 + 0.50 * 90_000), 50_000)
50000
>>> from pvviability.economics import subsidy
>>> float(subsidy(project, load_rules("SE"), 150_000, 90_000))
50000.0
```

Income from sold power is free of tax up to 40,000 kr a year. Of what is above, 30% goes to tax. Few houses get that far.

## The direction that pays best

The button that looks for the best direction does not look for the most *electricity*, but for the most *money*. It tries 28 directions and pitches, calculates the bills for each, and then tries eight more around the best one, 15° to the side and 8° up and down. Panels towards the south-west can win with less electricity, if they give it when prices are high. Panels that lie on a roof of the house are left out, because the roof cannot be turned.

## What is assumed

| Assumption | Effect |
| --- | --- |
| 4% interest | **Matters a lot.** With 2%, the installation of the example is clearly better, and with 6% clearly worse |
| Bought electricity rises by 2% a year, sold power stays | See [the verdict](verdict.md) for other values |
| Interest and growth include inflation | Do not mix them with figures without inflation |
| One new inverter after 15 years, 2,000 kr for each kW | Many last shorter or longer |
| The deduction can be used in full | It cannot be larger than the tax that a person pays |
| After 25 years, the installation is worth nothing | Panels often work longer, so this is careful |

## How it is checked

- **VA-8:** three installations in [a spreadsheet](../../../validation/economics_cases.xlsx) that was made without the code of the tool. All years agree.
- `test_flows_without_an_answer` checks payments that never have a return.
- `test_loan_at_the_discount_rate_changes_nothing_but_timing` checks the loan.
- `test_best_direction_matches_a_full_calculation` checks the direction.
- The examples on this page are tests too.

## Where it is in the code

| What | Where |
| --- | --- |
| **The list of payments** | `cash_flow` in [economics.py](../../../src/pvviability/economics.py) |
| NPV, return, payback, cost of a kWh | `CashFlow` in [economics.py](../../../src/pvviability/economics.py) |
| The deduction and the loan | `subsidy` and `loan` in [economics.py](../../../src/pvviability/economics.py) |
| The best direction | `best_direction` in [suggest.py](../../../src/pvviability/suggest.py) |

**If you change something here,** run `python -m pytest tests/test_economics.py tests/test_options.py tests/test_verdict.py`. For a new kind of payment, also add it to the spreadsheet with [make_economics_sheet.py](../../../validation/make_economics_sheet.py). The rules of another country need a file like [rules_SE.json](../../../src/pvviability/data/rules_SE.json).
