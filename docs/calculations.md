# How the calculations work

This explains the method for readers who want to check it. The reasons behind each choice are in the [logbook](../LOGBOOK.md), and the numbers in brackets refer to its decisions. **The production part has not been validated against PVGIS yet**, see the [status](../PV%20viability%20estimator%20requirements%20status.md).

## Overview

1. A long weather record gives the production in every hour of about 20 years. A run for energy only stops here.
2. A recent year, with sun, electricity use and prices from the same hours, gives the value of that production.
3. The cash flow over 25 years gives net present value, return and payback.
4. A thousand simulated futures give the verdict.

## Production

The code is in [irradiance.py](../src/pvviability/irradiance.py), [shading.py](../src/pvviability/shading.py) and [production.py](../src/pvviability/production.py).

- **Sunlight:** hourly horizontal sunlight from PVGIS, without its terrain shade. It already contains the effect of clouds.
- **On the tilted surface:** direct light by geometry, sky light with the Muneer model, and light reflected from the ground, which is assumed to reflect 20%.
- **Direct shade:** a ray is followed from six points on every panel to the sun, every hour. Each obstacle on the way lets through its own share of the light. Terrain blocks everything.
- **House:** every part of the house is a convex shape between flat planes. A ray crosses it if it enters the last plane before it leaves the first one. Panels stand 5 cm out from their roof. A part never shades its own roof faces, but it shades the panels on other parts.
- **Fit on a roof face:** a panel fits if it lies wholly inside the face, with the margin along every edge, slanted hips included, and does not touch another part of the house that cuts through the roof.
- **Terrain:** heights from Copernicus, in cells of 30 m out to 5.5 km and of 240 m out to 60 km. For each of 48 directions, seven rays go out from the ground at the site. Each finds the highest angle above the horizontal, lowered for the curve of the earth and the bending of light, and the seven are averaged. Land closer than 100 m is left out, because the heights there include the house itself and its neighbours.
- **Sky shade:** the same rays towards every part of the sky give the share of sky light that is lost.
- **Slope of the ground:** an even slope is fitted to the heights between 30 and 150 m from the house. It is used for drawing only. It changes the shade only if the user lets house parts and obstacles stand on it.
- **Reflection:** the Martin and Ruiz model.
- **Panel temperature:** the Faiman model, set from the panel's nominal operating temperature.
- **Weak light:** two constants from pvlib's "pvgis6" set.
- **Strings:** the panels of a surface are in series. The inverter picks the current that gives most power, and skips panels too weak for it. With optimisers, every panel works alone.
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
