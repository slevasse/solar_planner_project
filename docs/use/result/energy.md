# Energy and shade

The example gives 7,090 kWh in an average year. This page explains where that number comes from, tab by tab.

## Energy: when it comes

![Bars for each month: power used at home, sold and bought](../../images/app/months.png)

In June, the house uses 380 kWh of its solar power, sells 730 and buys 249. In December, the panels give only 59 kWh, and the house buys 1,583. **Solar power comes in summer, and heating is needed in winter.** That is why only 24% of the electricity use is covered, although the panels give half as much as the house uses.

**Per installed kWp** makes houses comparable. The example gives 895 kWh for each kWp. Without shade and straight to the south, it would be more.

Under **One day or week** you see every hour:

![A week in June: solar production, electricity use, and the price of electricity](../../images/app/week.png)

The house uses little during the day, so most of the sun is sold. If you can move the washing machine or the car to noon, you use more of it yourself.

The black lines in the plot of the production for each month go from the lowest to the highest of 19 years. You can choose another kind of spread above the plot, such as one standard deviation. **They show the weather only,** and not errors in the calculation.

## Panels: which one gives what

![A table with the main roof and the wing, and a drawing of the panels with the kWh of each](../../images/app/panels.png)

The first sentence names the weakest panel. Here it is panel 6 on the wing, with 312 kWh a year, 79% of the average.

**Is a weak panel worth having?** Look at **Lost without it** in the table under the drawing. Panel 6 adds 308 kWh, but less than a quarter of it is used at home. The house already has enough power when this panel works, so most of it is sold. That is worth about SEK 175 a year. Compare it with what the panel costs. The second panel on a roof is cheaper than the first, because the installer is there anyway.

**To find out for your house,** take the panel away in a copy of the project, and look at both under **Compare**.

## Losses: from sunlight to electricity

![Bars that start with what the sunlight could give, subtract each loss, and end with the electricity delivered](../../images/app/losses.png)

The first bar is what the panels would give if they always worked as in the laboratory: 9,018 kWh. Then every loss is subtracted:

| Loss | In the example | Can you do something? |
| --- | --- | --- |
| **Shade** | 347 kWh | Move panels, or cut a tree |
| **Reflection** | 304 kWh | No |
| **Weak light** | 147 kWh | No |
| **Panel temperature** | 21 kWh | No. Cool weather makes up for hot days in Sweden |
| **Shaded panels hold back others** | 255 kWh | Optimisers, or another way to connect the panels. Compare their price with what 255 kWh are worth |
| **Cables, dirt, snow and mismatch** | 636 kWh | Hardly. These are usual values, and not measured at your house |
| **Inverter losses** | 219 kWh | Hardly |
| **Inverter power limit** | 0 kWh | A larger inverter, if this is large |

## Sun and shade: how much light is lost

![The panels on the main roof, coloured by how much sunlight each loses to shade](../../images/app/shade.png)

This is the tab **Sun and shade**. The lower panels lose more here, because things on the ground reach them first. All drawings have the same colour scale, so you can compare them.

If the shade is not where you expect it, check the drawing of the house and the trees. [Check the drawing with the shadows](../guides/house.md#check-the-drawing-with-the-shadows) says how.

For the methods, see [Shade on the panels](../../develop/methods/shade.md) and [From light to electricity](../../develop/methods/electricity.md).
