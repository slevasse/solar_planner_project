# Prices and contracts

The step **Electricity** also asks what you pay.

## Your contract

| Choice | Meaning |
| --- | --- |
| **Fixed price** | The same price for every kWh |
| **Variable price, monthly average** | The price changes every month, and is the same for every hour in it |
| **Price per hour or 15 minutes** | You pay the price of the exchange at that time |
| **I don't know** | The tool uses the monthly average |

This decides what you pay for power. **What you sell** is paid by the hour or quarter in Sweden, whatever your contract is. When the sun shines, everybody sells, and the price is low. The tool counts this.

## Market prices, or the price on your bill

**In Sweden, a new project uses real market prices** of the last three years. They come from elprisetjustnu.se, without an account. The step shows your price zone, SE1 to SE4. Check it, because the tool guesses it from the place. Your electricity bill says which one it is.

If you prefer the price on your bill, press **Use the price on my bill instead**. Enter the supplier's price per kWh with VAT, without the grid fee and the energy tax, which come on top. The tool then spreads that price over the hours like in a typical year. This is less exact, because the real hours are not known.

Two other sources are under **Advanced settings**, **Data sources**: ENTSO-E, for which you need your own free token, and a file with prices of your own. The page there explains both.

The project remembers which source you chose, but a price file has to be loaded again each time.

## Several years

Prices differ much from year to year. So the tool calculates every year with its own sunlight and prices, and takes the average. **Money** in the result has a table with one line for each year:

![A table with the spot price, the worth of a solar kWh, the saving and the net present value for 2023, 2024, 2025 and their average](../../images/app/price-years.png)

The prices in this picture are made up. **If your years differ as much as here, your result depends much on what electricity will cost.**

Under **Advanced settings**, **General**, you can choose another last year, and from 1 to 10 years. elprisetjustnu.se has prices from November 2022, so 2023 is its first full year. A year that is not over yet cannot be used.

## Fees and taxes

The step asks for the grid company's transfer fee, which you save for every kWh that you do not buy. It is on the bill from the grid company. The energy tax and VAT are built in for Sweden.

More is under **Advanced settings**, **Contract and fees**:

- **Peak-power fees.** Some grid companies charge for your highest hours each month. Solar panels lower them little, because the highest hours are often on winter evenings.
- **Lower energy tax (northern Sweden).** Mark this if it applies where you live.
- **Limit for power sent to the grid.** Some grid companies only accept a certain power.
- **Stop selling when the price is negative.** Some inverters can do this.

**Next:** [Costs, loans and tax deduction](costs.md).
