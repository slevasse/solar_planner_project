# Batteries

A battery stores solar power for the evening, so that you sell less and buy less. In the step **Cost**, mark **Include a battery**, and enter its usable size and its price.

## Is it worth it?

Look at the battery alone, and not at the whole installation. The result says what the battery adds: **The battery's own net present value**, under **Money**. If it is below zero, the battery makes the result worse.

This is the house from [Your first result](../first-result.md), with a battery of 10 kWh for SEK 60,000:

| | Without | With |
| --- | --- | --- |
| Solar power used at home | 48% | 69% |
| Saved in the first year | SEK 6,452 | SEK 7,978 |
| Paid at the start, after deductions | SEK 81,178 | SEK 112,078 |
| Net present value | SEK 7,054 | SEK -49,682 |
| Verdict | Marginal | Not worth it |

The battery saves about SEK 1,500 more each year. But it costs about SEK 31,000 after the deduction, and the tool counts with a new one after 15 years. So it lowers the result by SEK 56,736. **Using more of your own power does not mean that it pays.**

It can be different for you: with a price that varies much from hour to hour, with [peak-power fees](prices.md#fees-and-taxes), or if the battery is cheaper.

## Charge from the grid

A battery can also be filled when power is cheap, and used when it is expensive. This needs a contract with prices per hour. Choose it under **Advanced settings**, **Battery**: **Also charge from the grid when power is cheap**.

:::{admonition} How sure is this?
With this choice, the tool uses the battery less well than possible, so the battery is worth somewhat more than it says. It is empty too early on some evenings. This is a known weakness.
:::

## What is not counted

- **Income from grid services.** Some companies pay for the right to use your battery to balance the grid. This income changes quickly, so the tool leaves it out. If you have an offer, compare it with what the battery lacks.
- **Power during an outage.** The tool gives it no value in money.

How a battery wears out is under **Advanced settings**, **Battery**: its life, and how much of its size it loses. [Battery](../../develop/methods/battery.md) explains the method.
