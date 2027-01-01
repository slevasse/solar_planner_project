# Your first result

This page goes through one calculation with an example house, so that you know how the tool works before you describe your own. The figures on this page are those that the tool gives. Yours may differ a little if you use a newer version, or other data for the sunlight.

The house is in Stockholm and has the form of an L. It has 12 panels to the south and 6 on a wing that faces west. A birch stands in the garden.

## 1. Open the example

1. [Start the tool](install.md).
2. In the menu on the left, press **Open a project file**, then **Upload**. Choose `stockholm_l_house.json` in the folder `examples`, where you unpacked the tool.
3. Under **Your home**, choose the step **Roof**. You see the house from above and in 3D. Drag the 3D view to turn it.

![The step Roof. On the left the map with the main house, the wing, a birch and the panels. On the right the same house in 3D](../images/app/roof.png)

In the picture, the background of the map is left out. In the tool, the example stands on a square in the middle of Stockholm, as it is no real house.

## 2. How much electricity does it give?

1. Under **What do you want to know?**, choose **How much energy?** The tool then asks for nothing about money.
2. Press **Calculate**. The first time can take a minute, because the tool downloads about 20 years of sunlight.

**If PVGIS does not answer,** the tool says so. PVGIS was unavailable when this was written, at the end of 2026. The tool never takes other data without asking, so you have to choose:

![The page Result, with the message that PVGIS could not be reached, and the button for using Open-Meteo instead](../images/app/result-failed.png)

- Press **Use Open-Meteo instead of PVGIS**. It has the same satellite record.
- The tool then says that some hours are missing. Press **Fill the gaps with estimates**. In this example, it is 215 of 166,536 hours.

Then you see the result:

![The page Result with six numbers, and a plot of sunlight and electricity for each month](../images/app/result-energy.png)

**The house gets about 7,090 kWh in an average year.** The black lines in the plot show how much a month can differ from year to year. May gives between 882 and 1,385 kWh.

Look at the other tabs. **Panels** names the weakest one: panel 6 on the wing gives 312 kWh a year, 79% of the average panel.

## 3. Is it worth it?

Now we add electricity use and money.

1. Go back to **Your home** and choose **Is it worth it?** There are now five steps.
2. Step **Size**: enter 20 under **Main fuse in amperes**.
3. Step **Electricity**: enter 14000 kWh a year. Mark **The home is heated with electricity, a heat pump included**. The tool suggests that 9333 kWh of it goes to heating. Leave that.
4. Choose the contract **Fixed price**. Press **Use the price on my bill instead**, and enter a price of 0.80.
5. Step **Cost**: enter 95000 as the price of the installation. Leave the rest as it is.
6. Press **Calculate**.

![The verdict Marginal, with reasons in words](../images/app/verdict.png)

**The verdict is "Marginal".** The installation costs SEK 81,200 after the tax deduction, saves about SEK 6,450 in the first year, and has paid for itself after about 16 years. In 72% of 1,000 simulated futures, it earns more than the same money would at 4% interest.

That is a typical answer: probably a good deal, but not a safe one. [The verdict](result/verdict.md) explains what is behind it.

## 4. Try something

- **What if the price were higher?** Go to **Cost** and enter 115000. Press **Calculate** again.
- **What does the birch cost?** In the step **Roof**, click the birch on the map, press **Remove it**, and calculate again.
- **Is a battery worth it?** Mark **Include a battery** in the step **Cost**, with a price of 60000. [Batteries](guides/battery.md) shows the answer.

**Next: your own house.** Press **New project** in the menu on the left. Have this ready:

- Your address.
- Roughly how steep the roof is, and how high the walls are.
- The number of panels and the price, from the quote.
- Your electricity use per year and the price per kWh, from the bill.

The guides follow the five steps: [the place and the house](guides/house.md), [the panels](guides/panels.md), [electricity](guides/electricity.md) and [cost](guides/costs.md).
