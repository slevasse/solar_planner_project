# Money

![Six numbers: the cost after deductions, net present value, payback time without and with interest, internal rate of return, and the cost of a kWh](../../images/app/money.png)

These are the numbers of the example under **Money**, one by one.

| Number | In the example | What it says |
| --- | --- | --- |
| **Paid at the start, after deductions** | SEK 81,178 | SEK 95,000 minus the tax deduction of SEK 13,822 |
| **Payback time** | 16.3 years | When the savings have covered the cost |
| **Payback time, counting interest** | 22.5 years | The same, if the money could have earned 4% elsewhere |
| **Net present value** | SEK 7,054 | What is left over after 25 years, compared with 4% interest, in today's money. **Above zero is good** |
| **Internal rate of return** | 4.8% | The interest that a savings account would need to be as good |
| **Cost per kWh produced, panels only** | SEK 1.04 | All costs, divided by all solar power, where later years count less because of the 4% interest. Compare it with what you pay for a kWh |

**If you only look at one number,** take the net present value. The payback time says nothing about what comes after it.

## The first year

The panels save SEK 6,452 in the first year:

- About 3,400 kWh are used at home. Each saves SEK 1.51: the electricity, the grid fee, the energy tax and VAT.
- About 3,700 kWh are sold, for SEK 0.37 each on average. There is no tax to pay on that, up to SEK 40,000 a year.

About SEK 950 goes to maintenance, so SEK 5,502 is left.

Since 1 January 2026, there is no tax reduction for sold power in Sweden any more. Older calculations, and some sellers, still count it.

## Year by year

![A line that starts at minus SEK 81,178, rises, falls in year 15, and crosses zero after 16.3 years](../../images/app/cash.png)

The line is the sum of all payments. It starts at the cost and rises with each year's saving. **In year 15 it falls,** because a new inverter is paid then, SEK 13,200 in today's prices.

The shaded band holds the middle 80% of the simulated futures. It gets wider with time, because prices far ahead are less certain.

## With market prices

If the calculation uses market prices, a table shows the result with the prices of each year. [Several years](../guides/prices.md#several-years) explains it.

For the method, see [Money](../../develop/methods/money.md), and [Prices and the yearly value](../../develop/methods/prices.md) for what a kWh is worth.
