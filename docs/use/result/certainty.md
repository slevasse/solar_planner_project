# How certain it is

A single number for the next 25 years would look more exact than it is. So the tool shows how much the result can move, in three ways.

## A thousand futures

![Columns that show how often each net present value came out. Those above zero are blue](../../images/app/outcomes.png)

Each future draws real weather years, and moves the cost, the use, the production and the growth of prices within their ranges. The blue columns pay off. In the example, they are 72% of all.

## What matters most

![Bars for the growth of electricity prices, the cost, the electricity use and the production, with their effect on the net present value](../../images/app/matters.png)

Here, one thing moves at a time to the end of its range, and the others stay.

**The growth of electricity prices matters most by far.** If they grow slowly, the net present value is SEK -14,246. If they grow fast, it is SEK 35,368. Nobody can know this, and no tool can tell you.

The other three can be made more certain:

- **The cost:** get a quote with a fixed price.
- **The electricity use:** load a [meter file](../guides/electricity.md#with-a-meter-file).
- **The production:** draw what gives shade, and check it against the real shadows.

## From worst to best case

If everything goes badly at the same time, the example loses SEK 32,813. If everything goes well, it earns SEK 58,129. Both are unlikely. They are there so that you can ask yourself whether you could live with the worst one.

## The ranges

They are under **Advanced settings**, **Uncertainty**. You can make a range smaller where you are surer than the tool, for example with a fixed price. If you set all to 0 and turn off the weather, there is only one future, and the verdict says yes or no.

## What the ranges do not hold

- **Errors in the method.** The production has not been compared with PVGIS yet.
- **Wrong drawings.** A forest that you forgot is not in any of the thousand futures.
- **New laws.** Nobody knows what will be decided.

For the method, see [Uncertainty and the verdict](../../develop/methods/verdict.md).
