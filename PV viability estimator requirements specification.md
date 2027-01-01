# PV viability estimator: requirements specification

Dec 28, 2026 · @swann · step 5 added Dec 30, 2026

## Purpose and scope

The tool tells a property owner whether a specific photovoltaic (PV) installation is worth its cost. It simulates production, shading, consumption, storage and electricity prices at the installation’s location.

**In scope**

- Grid-connected, fixed-tilt installations, with one or more roof or ground surfaces
- Optional battery storage
- Comparison of several designs, including “do nothing”
- Energy-only runs, which show sunlight and electricity without prices or costs

**Out of scope for version 1**

- Off-grid systems and solar trackers
- Structural, wind-load and electrical-safety design
- Live monitoring or control of an installed system, and running a public online service
- Forecasting future electricity prices beyond user-set scenarios
- Solar thermal systems. PR-9 keeps the sunlight apart from the conversion, so they can be added later
- Importing 3D files of a building (IN-23)

**Users and operation**

- The tool is for anyone considering solar, with no technical background needed. Swedish tariffs and tax rules are built in. Elsewhere in Europe, the user enters them.
- Version 1 runs on a single PC with a browser-based interface. It must be possible to put it online later without rewriting the calculations. The tool is open source and free for everyone.

Requirements marked **Must** are needed for version 1. **Should** means important but deferrable, and **Could** means optional.

## Inputs and defaults

The user must supply the location, orientation, system size, cost and electricity use. An energy-only run (UX-8) needs only the first three. Everything else has an editable default. The default values below are proposed typical figures, to be confirmed against current datasheets before release.

| ID | Input | Must be entered? | Default |
| --- | --- | --- | --- |
| IN-1 | Location: address, map point or coordinates | Yes | None |
| IN-2 | Orientation per surface: tilt, and azimuth clockwise from north (180° = south) | Yes | None |
| IN-3 | Size per surface: number of panels or total kWp | Yes | None |
| IN-4 | Installed cost including VAT, with battery cost entered separately | Yes, for a verdict | None |
| IN-5 | Electricity use: annual kWh, or an hourly or 15-minute meter file | Yes, for a verdict | Household load profile scaled to the annual figure |
| IN-6 | Panel power, dimensions and efficiency | No | 440 W, 1.76 × 1.13 m, 22% |
| IN-7 | Panel temperature behaviour | No | −0.30%/°C power coefficient, 45 °C nominal operating temperature |
| IN-8 | Panel ageing | No | 1% in year 1, then 0.4% per year |
| IN-9 | Inverter | No | AC rating = kWp ÷ 1.2, 97% efficiency, one replacement in year 15 |
| IN-10 | Other system losses (cables, dirt, snow, mismatch) | No | 8%, itemised and editable |
| IN-11 | Battery | No | None. When enabled: 10 kWh usable, 5 kW, 90% round-trip efficiency, 15-year life |
| IN-12 | Obstacles | No | Terrain horizon only |
| IN-13 | Price zone and tariff: supplier fee, grid fee, energy tax, VAT, export terms | No | Zone from location, with an editable tariff template |
| IN-14 | Financial settings | No | 25 years, 4% discount rate, yearly price growth of 2% for purchases and 0% for exports, yearly maintenance at 1% of cost. All of these include inflation, and maintenance and replacement costs grow by 2% a year |

- **IN-15 (Must):** Panel specifications can be typed in, loaded from a file or picked from a built-in library.
- **IN-16 (Must):** Every input shows its unit and whether its value came from the user, a default or a data service.
- **IN-17 (Must):** Impossible values are rejected with an explanation. Unusual values, such as a north-facing surface, give a warning.
- **IN-18 (Must):** A project can be saved, reopened and duplicated to compare designs.
- **IN-19 (Must):** The user chooses an electricity contract type: fixed price, monthly average price, or hourly or 15-minute price. “I don’t know” uses the monthly average and says so.
- **IN-20 (Must):** The user can enter roof dimensions and main fuse size. If either is missing, the result states which check was not done.
- **IN-21 (Must):** A house can be built from rectangular parts that may overlap, each with a wall height and a flat, single-slope, gable or hip roof. Panels can be placed on any roof face. Only panels that lie wholly on a visible part of the face, inside its margins, are accepted as fitting.
- **IN-22 (Must):** The user can choose the folder and file name when saving a project. The tool remembers the folder. This works only when the tool runs on the user’s own computer. Otherwise the project is downloaded through the browser.
- **IN-23 (Could, after version 1):** Import a 3D file of a building, such as STEP, place it on the map, and pick the faces that get panels.

## Ease of use

A person with no solar knowledge must be able to reach a first verdict without help.

- **UX-1 (Must):** A guided setup asks only for the inputs marked “Yes” above and the contract type (IN-19). Everything else sits under advanced settings.
- **UX-2 (Must):** Orientation can be set by choosing a compass direction and a roof pitch from pictures, as well as by typing degrees.
- **UX-3 (Should):** The user can mark the roof on a map to get its direction and area.
- **UX-4 (Must):** The tool works without accounts or data tokens. A new project in Sweden starts with market prices, which need neither. If they are unavailable, or the user prefers it, the user enters the price from an electricity bill, and the tool applies a typical hourly pattern labelled as an estimate.
- **UX-5 (Must):** The verdict is written in plain language, shows its uncertainty and states that it is an estimate, not financial advice.
- **UX-6 (Must):** In a test with five people new to solar, at least four reach a verdict within 15 minutes.
- **UX-7 (Should):** The interface meets the WCAG 2.2 AA accessibility standard.
- **UX-8 (Must):** The user can choose an energy-only run, which asks for place, roof and size, and nothing about electricity use, prices or cost. Switching between the two keeps everything already entered.
- **UX-9 (Must):** While the user works on the roof, the panels or the obstacles, the 3D view is on the same page and shows every change within 1 second on an ordinary laptop, excluding downloads.
- **UX-10 (Must):** The map shows the outline of every house part, panel field and obstacle at its true position, size and direction. An arrow shows which way each panel field faces. For a chosen date and time, the map also shows the direction of the sun and every shadow on the ground, so the user can check that shade falls where it should.
- **UX-11 (Should):** The user can start from building outlines in OpenStreetMap, where they exist.
- **UX-13 (Must):** The user can create all buildings that OpenStreetMap knows within a chosen distance of the site, up to 500 m, in one step. Buildings that are already drawn are not created twice, and the step can be undone. The user’s own house is never made an obstacle: until it is drawn, the building at the centre stays an outline. With 200 buildings, the limits in UX-9 and QU-6 still hold.
- **UX-14 (Must):** The user can create the forests within a chosen distance in the same way.
- **UX-12 (Must):** Where market prices from ENTSO-E are chosen, the tool links to the ENTSO-E website, explains step by step how to get a token and how long it takes, and can check that a token works.

## Data sources

The tool downloads data and runs every calculation locally. PVGIS, the EU tool, supplies historical sunlight and weather, Copernicus supplies terrain heights, and elprisetjustnu.se or ENTSO-E supplies prices. PVGIS production estimates are used only for validation, never in the user’s results. File import must be available as a fallback for every online source.

| Data | Source | What the design must handle |
| --- | --- | --- |
| Long-term sun, temperature and wind | [PVGIS 5.3](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/using-pvgis-5/api-non-interactive-service_en) | Covers [2005–2023](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/getting-started-pvgis/pvgis-user-manual_en). Calls must come from Python, because browser calls are rejected |
| Recent sun and cloud | [Open-Meteo](https://open-meteo.com/en/docs/satellite-radiation-api) | [Free for non-commercial use](https://open-meteo.com/en/terms) without ads or subscriptions, under 10,000 calls a day. Must be credited |
| Terrain heights | [Copernicus DEM GLO-30](https://registry.opendata.aws/copernicus-dem/) | Needs no account. Cells of 30 m that include buildings and forest, so the nearest cells cannot be used for shade. The licence and credit line must be confirmed before use |
| Terrain horizon | Calculated from the terrain heights, with the PVGIS horizon tool as second source | Covers hills and mountains, not trees or buildings near the house |
| Outlines of buildings and forests | [OpenStreetMap](https://www.openstreetmap.org/copyright), through Overpass | Only when the user asks. Many are missing, and few have a height. Forests can be many kilometres wide and have clearings |
| Day-ahead prices in Sweden | [elprisetjustnu.se](https://www.elprisetjustnu.se/elpris-api) | No account. From 1 November 2022, without VAT, in SEK and EUR. Any use is allowed, but there is no promise that the site is up. Its prices come from ENTSO-E, so OS-6 applies |
| Day-ahead prices | [ENTSO-E](https://transparencyplatform.zendesk.com/hc/en-us/articles/12845911031188) | Needs a personal token, granted within 3 working days. Republishing prices may need permission (see OS-6). Prices are [15-minute since 1 October 2025](https://www.smard.de/en/15-minute-wholesale-prices-available-218078), hourly before |
| Electricity use | Meter file from the grid company | Formats vary, so columns must be mappable |

- **DS-1 (Must):** Cloud cover is counted once. Satellite sunlight data already includes clouds, so cloud percentage is shown for information and never deducted again.
- **DS-2 (Must):** Production, prices and consumption are matched on the same calendar period. Sunny hours tend to push prices down, so mixing years would distort the income estimate.
- **DS-3 (Must):** The matched period gives the value per kWh. The PVGIS record gives the long-term average production and its year-to-year spread.
- **DS-4 (Must):** Times are stored in UTC and shown in local time, including on daylight-saving changeover days.
- **DS-5 (Must):** Gaps are reported. Short gaps are interpolated, and gaps over 3 hours need the user’s approval.
- **DS-6 (Must):** Downloads are cached with their source, version and date, so a saved project can be rerun offline.
- **DS-7 (Must):** Terrain does not depend on PVGIS. The horizon is calculated on the user’s computer from open elevation data that needs no account. PVGIS remains as a second source, and the user’s own values replace both.
- **DS-8 (Must):** Swedish market prices can be had without an account. They come from elprisetjustnu.se, are downloaded by the user’s own computer, and are never shipped with the tool (OS-6). ENTSO-E and the user’s own file remain as other sources.
- **DS-9 (Must):** Market prices cover several full years, each matched hour by hour with the sun of the same year, and the results are averaged. The default is 3 years, and the user can choose 1 to 10. The result shows what each year’s prices would give. If fewer years have prices, the result says so.

## Simulation requirements

The simulation runs in steps of one hour or less, and uses 15-minute steps where the data supports it.

### Production

- **PR-1 (Must):** Calculate sun position from location and time.
- **PR-2 (Must):** Convert sunlight to each surface’s tilt and azimuth, keeping direct, diffuse and ground-reflected light separate.
- **PR-3 (Must):** Model losses from reflection at low angles, cell temperature, inverter efficiency, inverter clipping and the itemised system losses.
- **PR-4 (Must):** Apply panel ageing year by year.
- **PR-5 (Should):** Model snow cover by month, with a user override.
- **PR-6 (Could):** Suggest the tilt and azimuth with the best financial result.
- **PR-7 (Must):** Check that the panels fit on each surface, including edge margins and spacing, and show the layout.
- **PR-8 (Must):** Warn when the inverter’s output is too high for the main fuse, and advise the user to confirm with an electrician or the grid company.
- **PR-9 (Must):** Give the sunlight on each surface, in W/m² for every hour and with and without shade, as a result of its own, before anything about panels is applied.
- **PR-10 (Must):** Give the electricity that each panel delivers in an average year, so that all panels together equal the installation, and what the installation would lose without that panel.

### Obstacles and shading

- **SH-1 (Must):** Load the terrain horizon automatically, and let the user edit it.
- **SH-2 (Must):** Let the user add buildings (boxes), trees (trunk and crown) and custom shapes, each with position, size and rotation.
- **SH-3 (Must):** Give each obstacle a transparency from 0% (blocks all light) to 100% (no effect).
- **SH-4 (Must):** Allow transparency to vary by month, for trees that lose their leaves.
- **SH-5 (Must):** Reduce direct light by the transparency of every obstacle the sunray crosses. Two obstacles at 50% let 25% through.
- **SH-6 (Must):** Reduce diffuse light by the share of sky each obstacle covers, adjusted for its transparency.
- **SH-7 (Must):** Request PVGIS sunlight without its built-in horizon, so terrain shading is not applied twice.
- **SH-8 (Must):** Calculate shading at several points per panel, not once for the whole system.
- **SH-9 (Should):** Model how one shaded panel limits its string, with a setting for optimisers or microinverters.
- **SH-10 (Could):** Let trees grow over the analysis period.
- **SH-11 (Must):** Include the shade that panel rows cast on each other, for tilted rows on flat roofs or the ground.
- **SH-12 (Should):** Help the user measure obstacles, by estimating height from a photo or shadow length, or by importing map height data.
- **SH-13 (Must):** The parts of a house shade the panels on its other parts.
- **SH-14 (Must):** The user can set how far from the site the terrain counts for the horizon, from 1 to 100 km. The default is 60 km, and the project keeps the choice.
- **SH-15 (Must):** A forest is one object with an outline, clearings, a height above the ground and a setting for its light (SH-17). Its top follows the terrain.
- **SH-16 (Must):** A building or a part of the house reaches down to the ground on every side, also on a slope, in the drawings and in the calculation. Its height counts from the lowest ground under it, as in OpenStreetMap.
- **SH-17 (Must):** Light fades with the distance that it travels through a forest. The setting is the light left after 10 m, by month if wanted. The calculation, the map and the 3D view use the same rule.

Proposed transparency defaults are 0% for terrain and buildings, 10% for evergreens, and 20% in leaf and 60% bare for deciduous trees. A forest counts as two such trees in a row, so 1%, 4% and 36%.

### Consumption and battery

- **BA-1 (Must):** In each step, use solar power for the household first, then the battery, then export.
- **BA-2 (Must):** Respect the battery’s capacity, power limits, minimum charge level and losses.
- **BA-3 (Must):** Reduce battery capacity with age and use, and include its replacement cost.
- **BA-4 (Must):** Respect a grid export limit if one is set.
- **BA-5 (Should):** Offer a price-driven battery strategy that also charges from the grid. Decisions may only use prices already published at that time.
- **BA-6 (Should):** Let the user add a future load, such as an electric car or heat pump.

### Economics

- **EC-1 (Must):** Compare every design with the electricity bill for the same period without the installation.
- **EC-2 (Must):** Value self-used electricity at the full variable purchase price for the chosen contract type, and exported electricity at the export price.
- **EC-3 (Must):** Report net present value, internal rate of return, simple and discounted payback, and cost per kWh produced.
- **EC-4 (Must):** Include maintenance, inverter and battery replacement, ageing and price growth.
- **EC-5 (Must):** Show the battery’s own return separately, by comparing the design with and without it.
- **EC-6 (Must):** Keep subsidies and taxes in dated, editable rule files, so a rule change needs no code change.
- **EC-7 (Must):** Run low, base and high cases for price, production, cost and consumption. The default ranges are installed cost ±10%, consumption ±15%, production ±5% and yearly price growth ±2 percentage points, all editable.
- **EC-8 (Should):** Support loan financing.
- **EC-9 (Must):** Run a Monte Carlo simulation of at least 1,000 outcomes, varying the EC-7 inputs within their low and high values and using different weather years. Each input is drawn independently, from a triangular distribution around its base value. Report the share with a positive net present value. With all variation switched off, it must match the base case.
- **EC-10 (Must):** Use separate growth rates for purchase and export prices, because more solar on the grid tends to lower midday prices.
- **EC-11 (Must):** Count negative export prices as a cost, and offer a setting that stops exports during those hours.
- **EC-12 (Must):** Show when the tax rule file was last checked, and warn when that was over 12 months ago. The project names a maintainer for each country’s file.
- **EC-13 (Should):** Prompt for costs outside the quote: roof repairs before installation, insurance changes and removal at end of life.
- **EC-14 (Must):** Include fees based on peak power where the grid company charges them.

**Swedish rules to ship as the first rule file**

- The green technology deduction is [15% for solar and 50% for batteries](https://www.skatteverket.se/foretag/skatterochavdrag/gronteknik), on labour and materials, up to SEK 50,000 per person per year.
- Exported electricity earns [no tax reduction after 2025](https://www.skatteverket.se/privat/fastigheterbostad/mikroproduktionavfornybarel.4.12815e4f14a62bc048f41a7.html). Older calculators may still include it.
- Income from exports counts as capital income, with a SEK 40,000 standard deduction per home per year.

## Visualization and results

The first result shown is a verdict with its main reasons, followed by the numbers and plots behind it. An energy-only run shows VI-16 first and has no verdict.

### Verdict

| Verdict | Rule |
| --- | --- |
| Worth it | Net present value is above zero in at least 80% of simulated outcomes |
| Marginal | Net present value is above zero in 50% to under 80% of outcomes |
| Not worth it | Net present value is above zero in under 50% of outcomes |

The outcomes come from the simulation in EC-9. The verdict must show the percentage, and list the three inputs that affect it most, and the highest installation cost at which the project still breaks even.

### Scene view

- **VI-1 (Must):** Show a 3D view of the panels, buildings, trees and terrain horizon, with north marked.
- **VI-2 (Must):** Show the sun’s position and shadows for a chosen date and time, with a slider and playback.
- **VI-3 (Must):** Draw obstacles with a see-through appearance that matches their transparency.
- **VI-4 (Must):** Colour each panel by yearly shading loss, with one colour scale for all surfaces and for all designs that are shown together.
- **VI-19 (Must):** Draw the ground from terrain heights, and let the user zoom out to the surrounding landscape. Further from the house than the garden, the ground has its real shape and not an even slope.
- **VI-20 (Must):** While the sun is behind the terrain, no view shows sunlight or shadows of objects at the house, and the page says why. This also holds before the first calculation.
- **VI-21 (Must):** The landscape has contour lines, labelled in metres above sea level. It shows 5, 10 or 20 km around the house, with the shadows of the mountains for a chosen time.
- **VI-22 (Must):** Show the yearly electricity of every panel on a drawing of each surface and in a table, next to its share of the total and the average panel, so that panels that add little stand out.
- **VI-23 (Should):** The same drawing and table are in the report.
- **VI-5 (Must):** Let the user add, move, turn and resize house parts and obstacles directly on the map, with the 3D view following. Everything that can be dragged can also be typed.

### Plots

- **VI-6 (Must):** Sun path across the year with the horizon and obstacles overlaid.
- **VI-7 (Must):** Monthly production, self-use, export and import.
- **VI-8 (Must):** Any chosen day or week: production, consumption, battery level and price.
- **VI-9 (Must):** Loss breakdown from available sunlight to delivered electricity.
- **VI-10 (Must):** Cumulative cash flow by year, with the payback point marked.
- **VI-11 (Must):** Sensitivity chart ranking which inputs change the result most.
- **VI-12 (Should):** Heat map of production or shading by hour and month.
- **VI-13 (Should):** Side-by-side comparison of up to four designs.
- **VI-17 (Must):** Show the spread between weather years as error bars on monthly and yearly production, and on the sunlight received. The default is the lowest and highest year. The user can switch to 1, 2 or 3 standard deviations, cut off at zero. The plot says what the bars mean and how many years they cover.
- **VI-18 (Should):** Show the spread of the simulated outcomes (EC-9): the middle 80% as a band around the cash flow, and the distribution of the net present value.

### Key numbers and export

- **VI-14 (Must):** Report yearly kWh, kWh per kWp, shading loss, self-use share, share of consumption covered, yearly savings, and the EC-3 measures.
- **VI-15 (Must):** Export time series as CSV, and a report as PDF or HTML that lists every input and data source.
- **VI-16 (Must):** Report the sunlight that reaches the panels before and after shade, in kWh and in kWh/m², next to the electricity delivered and the share converted, by month and by year. Sunlight is counted on the full panel area, not at the panels’ rated power.

## Architecture and quality

The calculation code is a standalone Python package, separate from the interface, so it can be tested and scripted on its own.

```mermaid
flowchart LR
    site["Site and sunlight<br/>panels, weather, obstacles"] --> prod["Shading and production<br/>kWh per time step"]
    home["Household<br/>consumption, battery"] --> bal["Energy balance<br/>self-use, storage, export"]
    money["Money<br/>cost, prices, tax rules"] --> eco["Economics<br/>yearly cash flow, cases"]
    prod --> bal --> eco
    prod --> scene["3D scene, loss plots<br/>checked against PVGIS"]
    bal --> energy["Energy plots<br/>day, month and year"]
    eco --> verdict["Verdict<br/>worth it, marginal or not"]
```

- **QU-1 (Must):** Run on Python 3.12 or later, on Windows, macOS and Linux.
- **QU-2 (Must):** Use [pvlib](https://pvlib-python.readthedocs.io/en/latest/reference/generated/pvlib.iotools.get_pvgis_hourly.html) for sun position, sunlight conversion and PVGIS downloads, rather than rewriting them.
- **QU-3 (Must):** Offer the same calculations through the interface, the command line and Python code.
- **QU-4 (Must):** Hide each data source behind a common interface, so one can be replaced without touching the simulation.
- **QU-5 (Must):** Give identical results when the same project is rerun with the same cached data.
- **QU-6 (Must):** Simulate one year of hourly data with 20 panels and 10 obstacles in under 30 seconds on an ordinary laptop, excluding downloads.
- **QU-7 (Must):** Keep meter data on the user’s computer. Send an address only to the address lookup, and only coordinates, dates and system settings to other data services.
- **QU-8 (Must):** Explain a failed download in plain language and offer cached data or file import.
- **QU-9 (Must):** Run unit tests and the validation suite automatically, using stored PVGIS responses.
- **QU-10 (Must):** Explain technical terms in the interface, in English and Swedish.
- **QU-11 (Must):** Calculate shading, production, battery use and economics in the tool’s own code and local libraries, never through an online calculation service.

Suggested libraries are pandas and NumPy for data, Plotly for plots and Streamlit for the interface. A short trial should confirm that Plotly’s 3D view can handle VI-2 before it is adopted.

## Validation

The reference tool is [PVGIS](https://joint-research-centre.ec.europa.eu/pvgis-online-tool_en), the Photovoltaic Geographical Information System from the European Commission’s Joint Research Centre. It can check production and terrain shading, but not transparency, self-use or household savings. Those need separate tests.

| ID | What is checked | Compared with | Proposed pass limit |
| --- | --- | --- | --- |
| VA-1 | Sunlight on the tilted surface | PVGIS hourly data | Yearly total within 2% |
| VA-2 | Electricity production | PVGIS grid-connected tool | Year within 3%, each month within 5% |
| VA-3 | Opaque horizon shading | PVGIS with the same horizon uploaded | Shading loss within 1 percentage point |
| VA-4 | Transparency | Known answers: 100% equals no obstacle, 0% equals opaque, 50% halves direct light | Within 0.1% |
| VA-5 | Obstacle shadows | Hand-calculated shadow of a box at set sun positions | Shadow edge within 5 cm |
| VA-6 | Energy balance with battery | Energy in equals use, export, losses and stored energy | Within 0.01% in every step |
| VA-7 | Cost per kWh | PVGIS electricity cost, with matching settings | Within 1% |
| VA-8 | Net present value, return and payback | Independent spreadsheet with three worked cases | Within 0.1% |
| VA-9 | Terrain horizon | Artificial terrain with a known answer, and the PVGIS horizon at one flat site and at the mountain test site | Within 0.5° for the known answers. Yearly production within 1% of that with the PVGIS horizon |

For winter months that supply under 3% of yearly production, VA-2 uses an absolute limit of 0.5% of the yearly total.

### Test sites

Run VA-1 to VA-3 for Malmö, Stockholm, Kiruna, Munich and Seville. At each site, test tilts of 0°, 35° and 90°, facing east, south and west.

Horizon, steep ground, buildings and forests are tested at a mountain site in the French Alps, near 45.51, 6.92.

### Matching the settings

- **Orientation:** PVGIS counts azimuth from south (west = 90°). The tool counts from north, so values must be converted.
- **Losses:** The [PVGIS default of 14%](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/getting-started-pvgis/pvgis-user-manual_en) already includes inverter loss, snow and ageing. Turn those off in the tool and use the same single figure.
- **Maintenance:** PVGIS assumes 2% of system cost per year, so VA-7 must do the same.
- **Version:** Record the PVGIS version, sunlight database, years and panel type with every result.

### Limits of this validation

- When both tools use PVGIS sunlight, agreement proves the calculations, not the weather data. Comparing with metered output from a real installation is a **Should**.
- The PVGIS battery tool covers off-grid systems with a fixed performance ratio of 0.67. It is not a valid reference for a grid-connected battery.

## Open source and online readiness

### Open source

- **OS-1 (Must):** Publish the code under AGPL-3.0, so anyone who hosts a modified version must share their changes.
- **OS-2 (Must):** Use only dependencies whose licences are compatible with AGPL-3.0.
- **OS-3 (Must):** Install on a normal PC without requiring Python knowledge.
- **OS-4 (Must):** Need no paid service, and contain no ads or subscriptions.
- **OS-5 (Must):** Include a user guide, a contributor guide, an explanation of the calculations and example projects.
- **OS-6 (Must):** Do not bundle day-ahead prices with the tool unless their owner allows it. [One licence review](https://speakerdeck.com/voltstack/can-you-republish-european-power-prices) reports that they are not on ENTSO-E’s free re-use list. This needs checking against ENTSO-E’s own terms.
- **OS-7 (Must):** Credit every data source in the interface and in reports.
- **OS-8 (Must):** The documentation has one part for users, and one part that explains how the tool works, enough for a newcomer to start contributing and for a programmer to keep the tool up to date.
- **OS-9 (Must):** Every method of calculation is explained with its idea, formula, assumptions and an example with numbers. Tests compare the examples with the tool.
- **OS-10 (Must):** The reference for the project file, the command line and Python is generated from the code.

### Ready to go online later

- **ON-1 (Must):** Keep each project in one self-contained file, and share no state between projects or sessions.
- **ON-2 (Must):** Put project storage behind a common interface, so local files can later be replaced by a database.
- **ON-3 (Must):** Keep tokens and settings outside the code.
- **ON-4 (Must):** Run long calculations as jobs that report progress and can be cancelled.
- **ON-5 (Should):** Provide a container image that runs the same version as the PC installation.
- **ON-6 (Should):** Allow a shared download cache and a request queue. All users of a hosted version would count against the same data-service limits.

Before an online launch, two things must be settled: the right to use market prices publicly, and data protection. Meter data and addresses are personal data under GDPR, so the online version should store nothing by default.

## Delivery order

1. **Production:** location, panels, sunlight and losses, passing VA-1 and VA-2.
2. **Shading:** horizon, obstacles, transparency and the 3D view, passing VA-3 to VA-5.
3. **Household and economics:** consumption, prices, battery and tax rules, passing VA-6 to VA-8.
4. **Finish:** Monte Carlo simulation, verdict, sensitivity, design comparison, report, guided setup, installer and public release, passing UX-6. An online version would be a separate project after this.
5. **Site editor and energy-only runs:** everything added on 30 December 2026, except IN-23. It comes before the public release and before UX-6 is tested, because it changes the steps that the test persons go through.

6. **Mountains, buildings and forests:** what the owner asked for on 30 December 2026 after trying step 5 (SH-14 to SH-16, VI-20, VI-21, UX-13 and UX-14). It also comes before the public release.

## Open questions

Each question lists the assumption used in this draft.

- [ ] Is Sweden the only market that needs built-in tax and tariff rules? Assumed: yes, for version 1.
- [ ] Do ENTSO-E’s terms, or the power exchanges, allow a free public tool to show day-ahead prices? Assumed: not without permission.
- [ ] Which meter file formats must work from day one? Assumed: CSV with columns the user can map.
- [ ] Are the validation limits strict enough for your purpose? Assumed: yes, to be revisited after the first PVGIS comparison.
