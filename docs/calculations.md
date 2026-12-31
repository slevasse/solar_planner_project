# How the calculations work

This explains the method for readers who want to check it. The reasons behind each choice are in the [logbook](../LOGBOOK.md), and the numbers in brackets refer to its decisions. **The production part has not been validated against PVGIS yet**, see the [status](../PV%20viability%20estimator%20requirements%20status.md).

## Overview

1. A long weather record gives the production in every hour of about 20 years. A run for energy only stops here.
2. Recent years, with sun, electricity use and prices from the same hours, give the value of that production. With market prices, these are normally three years. Otherwise it is one.
3. The cash flow over 25 years gives net present value, return and payback.
4. A thousand simulated futures give the verdict.

## Production

The code is in [irradiance.py](../src/pvviability/irradiance.py), [shading.py](../src/pvviability/shading.py) and [production.py](../src/pvviability/production.py).

- **Sunlight:** hourly horizontal sunlight from PVGIS, without its terrain shade. It already contains the effect of clouds.
- **On the tilted surface:** direct light by geometry, sky light with the Muneer model, and light reflected from the ground, which is assumed to reflect 20%.
- **Direct shade:** a ray is followed from six points on every panel to the sun, every hour. Each obstacle on the way lets through its own share of the light. Terrain blocks everything.
- **House:** every part of the house is a convex shape between flat planes. A ray crosses it if it enters the last plane before it leaves the first one. Panels stand 5 cm out from their roof. A part never shades its own roof faces, but it shades the panels on other parts.
- **Fit on a roof face:** a panel fits if it lies wholly inside the face, with the margin along every edge, slanted hips included, and does not touch another part of the house that cuts through the roof.
- **Terrain:** heights from Copernicus, in cells of 30 m out to 5.5 km, and of 240 m out to the distance that the user chooses, normally 60 km (D188). For each of 48 directions, seven rays go out from the ground at the site. Each finds the highest angle above the horizontal, lowered for the curve of the earth and the bending of light, and the seven are averaged. Land closer than 100 m is left out, because the heights there include the house itself and its neighbours.
- **Sky shade:** the same rays towards every part of the sky give the share of sky light that is lost.
- **Ground:** an even slope, fitted to the heights between 30 and 150 m from the house, holds out to 60 m. From 150 m, the ground has its real shape, as an average over 90 m, and in between the two are blended (D195). It decides where objects stand and where forests reach to. It gives no shade itself, apart from the terrain above.
- **Where objects stand:** at the lowest ground under their outline, unless the user typed a height (D196, D198). What stands on the house, such as a chimney, moves up and down with it (D237).
- **Forest:** solid from the ground to its top, which follows the ground at a fixed height (D214). Light fades with the distance *d* that the ray goes through the trees: the share *p*^(*d* / 10 m) is left, where *p* is the light left after 10 m (D242). Without a value of your own, *p* is 45% in leaf, 78% bare and 32% for evergreens (D246). Clearings do not count, and pieces of the same forest are added up. On uneven ground, the top is tested every 2 m, or every 3% of the distance. For each compass direction, the way through the trees is calculated for heights 2% apart, and read in between (D248). The drawings show the shadow in up to four tones (D249). Forests keep 5 m away from every house part (D234). Light that crosses two forests loses the share of both, which equals one forest with the same trees. The satellite heights contain a part of the trees: at forest edges the ground rises by about 2 m in the middle case. So a forest may stand up to a few metres too high (F15).
- **Obstacles without effect:** what lies wholly behind the mountains, or below the panels, is skipped to save time. The result is the same (D185).
- **Shadows in the drawings:** the map, the 3D view and the calculation use the same objects and the same rule for the mountains, and tests compare them at thousands of points. On uneven ground, at most 4% of the points in shade differ, because shadows are drawn with straight pieces (D199). The shadows in the landscape are found by following rays over the land (D204).
- **Reflection:** the Martin and Ruiz model.
- **Panel temperature:** the Faiman model, set from the panel's nominal operating temperature.
- **Weak light:** two constants from pvlib's "pvgis6" set.
- **Strings:** the panels of a surface are in series. The inverter picks the current that gives most power, and skips panels too weak for it. With optimisers, every panel works alone.
- **Each panel:** in every hour, the working panels of a string give the same, and a panel that is skipped gives nothing. The losses after that are shared in proportion, so all panels together equal the installation (D262). What would be lost without a panel is calculated by leaving it out of the string, with the same inverter and the same shade (D263).
- **Other losses:** cables, dirt, snow and mismatch as percentages, then inverter efficiency and its power limit.
- **Ageing:** 1% in the first year and 0.4 percentage points in each later year. Growing trees are calculated for today, halfway and the last year.

## Electricity use

The code is in [consumption.py](../src/pvviability/consumption.py).

- Without a meter file, the use is one measured German house, scaled to your yearly figure (D46).
- Electric heating is spread by the outdoor temperature of the last 24 hours, below 17 °C. One fifth is spread evenly, for hot water (D47).
- A future electric car charges every day from a chosen hour. A future heat pump follows the heating.

## Battery

The code is in [balance.py](../src/pvviability/balance.py). In every step, solar power goes first to the household, then to the battery, then to the grid. The battery loses energy both ways, and shrinks with age and use until it is replaced.

With the price-driven strategy, the battery also charges from the grid in the cheapest hours of the day, if a later hour is expensive enough to cover the losses. It leaves room for as much sun as the day before had left over. It knows the prices of the same day only (D89).

## Prices

The code is in [prices.py](../src/pvviability/prices.py), [matching.py](../src/pvviability/matching.py) and [value.py](../src/pvviability/value.py).

- **Saved power** is worth the full variable price: electricity, supplier's fee, transfer fee, energy tax and VAT.
- **Sold power** is worth the spot price in that hour, without VAT.
- **Market prices** cover the last three full years, or as many as the user asks for and the source has. Each year has its own sun and use, is calculated on its own, and counts equally (D256). An average price for every hour of the year would hide most hours with a negative price (F34). The result with the prices of each year is shown next to the average. The years are not drawn at random in the simulated futures, because the range for price growth covers a higher or lower level (D257).
- **A meter file** that does not cover all these years is repeated: the use is that of the same weekday and time 52 weeks later, or a multiple of that (D259).
- Without market prices, the price on the bill is spread over the hours in a typical Swedish pattern (D53).
- Peak-power fees are charged on the average of the highest days of each month.

## Money

The code is in [economics.py](../src/pvviability/economics.py). Everything is compared with the bill without the installation.

- Year 0 holds the price minus the deduction, and any loan.
- Every later year holds savings and income from sold power, minus maintenance, replacements, loan payments and tax on sold power.
- Interest and price growth include inflation (D37).
- Tax rules come from [a dated file](../src/pvviability/data/rules_SE.json), with a source for each rule.

## Uncertainty

The code is in [verdict.py](../src/pvviability/verdict.py). Each simulated future draws the price (±10%), use (±15%), production (±5%) and yearly price growth (±2 percentage points) from triangular distributions, and one weather year for every year (D36). To save time, yearly values are read from a table of exact runs, with an error below 0.3% of the yearly saving (D63).

The verdict is "worth it" if at least 80% of the futures have a positive net present value, "marginal" from 50%, and otherwise "not worth it".

## Spread in the plots

The code is in [spread.py](../src/pvviability/spread.py). By default, the spread goes from the lowest to the highest weather year. The other choice is one, two or three standard deviations between the years. The limits for a whole year come from whole years, not from adding those of the months (D127).

## How it is checked

| Check | How | Status |
| --- | --- | --- |
| VA-1 to VA-3: sunlight, production, terrain | Against PVGIS, five sites and seven orientations | Waiting for PVGIS |
| VA-4: transparency | Known answers | Passes |
| VA-5: shadow edges | Hand-calculated shadow of a box, within 5 cm | Passes |
| Shadows on the map | Against the shade calculation, on 4000 random points | Passes |
| VA-6: energy balance | Energy in equals energy out in every step | Passes |
| VA-7: cost per kWh | Against PVGIS | Waiting for PVGIS |
| VA-9: terrain | Made-up terrain with a known answer | Passes, within 0.5° |
| VA-9: terrain | Against the PVGIS horizon, one flat and one mountain site | Waiting for PVGIS |
| VA-8: cash flow | Three cases in an independent [spreadsheet](../validation/economics_cases.xlsx) | Passes |
