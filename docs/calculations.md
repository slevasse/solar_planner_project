# The calculation on one page

This page shows the whole way from the sun to the verdict. Each step has its own page with the formula, an example that you can follow by hand, and its place in the code. The reasons behind the choices are in the [logbook](../LOGBOOK.md).

**The production has not been compared with PVGIS yet**, see the [status](../PV%20viability%20estimator%20requirements%20status.md).

## The steps

| Step | What happens | Page |
| --- | --- | --- |
| 1 | The house, its panels, and everything that gives shade get a place, in metres from the house | [Places and directions](develop/methods/places.md), [the house](develop/methods/house.md), [the ground](develop/methods/ground.md), [map data](develop/methods/map-data.md) |
| 2 | For every hour of about 19 years of weather, the position of the sun is found | [The sun](develop/methods/sun.md) |
| 3 | The light on flat ground becomes the light on each panel | [Light on a panel](develop/methods/light.md) |
| 4 | Hills, houses, trees, forests and other panels take away a part of it | [Shade](develop/methods/shade.md), [mountains](develop/methods/mountains.md), [forests](develop/methods/forests.md) |
| 5 | The rest becomes electricity, after losses in the panels, the string and the inverter | [From light to electricity](develop/methods/electricity.md), [strings](develop/methods/strings.md) |
| 6 | The electricity goes to the household, the battery and the grid | [Electricity use](develop/methods/use.md), [the battery](develop/methods/battery.md) |
| 7 | The bill with the installation is compared with the bill without it | [Prices](develop/methods/prices.md) |
| 8 | 25 years of payments give the profit, the return and the payback time | [Money](develop/methods/money.md) |
| 9 | 1,000 possible futures show how sure that is | [The verdict](develop/methods/verdict.md) |

A run for energy only stops after step 5.

## Two records of weather

The tool calculates the production twice, with different years:

- **The long record,** normally 2005 to 2023, says how much electricity there will be in an average year, and how much the years differ.
- **The recent years,** normally the last three, say what the electricity is *worth*. For these, the sun, the use and the prices are from the same hours. On a sunny day, many panels produce and the price falls. That can only be seen if all three belong together.

The value of each kWh comes from the recent years, and the number of kWh from the long record.

## How it is checked

| Check | How | Status |
| --- | --- | --- |
| VA-1 to VA-3: light, production, shade of the terrain | Against PVGIS, five places and seven directions | **Waiting for PVGIS** |
| VA-4: objects that let light through | Known answers | Passes |
| VA-5: the edges of shadows | The shadow of a box calculated by hand, within 5 cm | Passes |
| Shadows on the map | Against the calculation, at thousands of random points | Passes |
| VA-6: balance of energy | What goes in equals what comes out in every step | Passes |
| VA-7: cost of a kWh | Against PVGIS | **Waiting for PVGIS** |
| VA-8: the list of payments | Three cases in an independent [spreadsheet](../validation/economics_cases.xlsx) | Passes |
| VA-9: terrain | Made-up terrain with a known answer, within 0.5° | Passes |
| VA-9: terrain | Against the horizon of PVGIS, one flat and one mountain place | **Waiting for PVGIS** |

All examples in the pages about the methods are run by the tests too. All assumptions are in [one list](develop/assumptions.md).
