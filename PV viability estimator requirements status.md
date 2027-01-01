# PV viability estimator: requirements status

31 December 2026, at the end of step 7. Two steps of Task 36 wait for the owner: the walk through the requests, now also those of steps 6 and 7, and the tests on GitHub. This compares the [requirements specification](PV%20viability%20estimator%20requirements%20specification.md) with what the tool does today. Tasks up to 25 are in the [plan for steps 2 to 4](PV%20viability%20estimator%20steps%202%20to%204%20implementation%20plan.md), up to 37 in the [plan for step 5](PV%20viability%20estimator%20step%205%20implementation%20plan.md), up to 47 in the [plan for step 6](PV%20viability%20estimator%20step%206%20implementation%20plan.md), and later ones in the [plan for step 7](PV%20viability%20estimator%20step%207%20implementation%20plan.md).

## Summary

| Priority | Done | Partly | Built, not proven | Missing | Total |
| --- | --- | --- | --- | --- | --- |
| Must | 98 | 1 | 7 | 1 | 107 |
| Should | 13 | 3 | 0 | 0 | 16 |
| Could | 2 | 0 | 0 | 1 | 3 |
| Inputs table | 14 | 0 | 0 | 0 | 14 |
| Validation | 4 | 0 | 5 | 0 | 9 |
| **All** | 131 | 4 | 12 | 2 | 149 |

The tool is complete from address to verdict, in the browser and on the command line. On 30 December 2026 the owner asked for energy-only runs, a site editor on the map, terrain that does not depend on PVGIS, and a visible spread. That added 16 requirements, which are part of version 1 except IN-23. Later that day the owner asked for shade from the mountains in every view, contour lines, buildings that always reach the ground, and all buildings and forests around in one step. That added seven more, and all are done. On 31 December the owner asked for light that fades through a forest, Swedish prices without an account, several price years, and the energy of each panel. That added six, which are done too. What remains needs PVGIS, other people or other computers, and is listed in the [release checklist](docs/release-checklist.md). Production, terrain shading and cost per kWh have still not been checked against PVGIS, because the service is offline.

- **Done:** works and is tested, for everything the tool covers so far. New parts must keep to it.
- **Partly:** some of it works. The last column says what is missing.
- **Built, not proven:** ready, but waiting for PVGIS reference data, or for a test on another system.

## Inputs

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| IN-1 | Done | Address search, a click on a map, or coordinates |  |
| IN-2 | Done | Tilt and azimuth per surface | |
| IN-3 | Done | Panel count or kWp per surface | |
| IN-4 | Done | Installed cost and battery cost, entered separately |  |
| IN-5 | Done | Yearly figure with a typical profile, or a meter file with steps of an hour, 30 or 15 minutes |  |
| IN-6 | Done | Power and dimensions are used. Efficiency is shown for information, because power and size already decide it |  |
| IN-7 | Done | Temperature behaviour | |
| IN-8 | Done | Ageing | |
| IN-9 | Done | Rating, efficiency and one replacement in year 15 |  |
| IN-10 | Done | Itemised losses | |
| IN-11 | Done | Off by default, with editable values |  |
| IN-12 | Done | Obstacles and terrain horizon | |
| IN-13 | Done | Zone, supplier fee, grid fee, energy tax, VAT and export terms |  |
| IN-14 | Done | All financial settings, editable |  |
| IN-15 | Done | Typed in, loaded from a file, or picked from a library. The library is from 2019, and the interface says so |  |
| IN-16 | Done | Unit and source of every value, in the interface and the report |  |
| IN-17 | Done | Every input is checked. Messages come in both languages |  |
| IN-18 | Done | Save, open, duplicate, delete, download and upload |  |
| IN-19 | Done | Fixed, monthly or hourly. "Unknown" uses the monthly average and says so |  |
| IN-20 | Done | Both checks, and the result says which one was not done |  |
| IN-21 | Done | House parts are drawn on the map or typed. Fill places as many panels as fit | |
| IN-22 | Built, not proven | **Save as…** with a folder window or a typed path. The window has not been tried on a real screen on any system | 24 |
| IN-23 | Missing | After version 1 | 37 |

## Ease of use

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| UX-1 | Done | Five steps, and advanced settings on their own page |  |
| UX-2 | Done | Compass and pitch buttons with pictures, or degrees |  |
| UX-3 | Done | Marking the roof gives direction, width and length |  |
| UX-4 | Done | Works without accounts, from the price on the bill |  |
| UX-5 | Done | Verdict in plain words, with its uncertainty |  |
| UX-6 | Missing | Needs five real people. A script for the test is in the [release checklist](docs/release-checklist.md) | 24 |
| UX-7 | Partly | An automatic check finds one problem, inside Streamlit's date field. The step Roof works with the keyboard alone, except turning the 3D view. Screen reader not tested | 24 |
| UX-8 | Done | Chosen above the steps. Switching keeps every value |  |
| UX-9 | Done | The map and the 3D view are side by side. Ten changes took 0.15 to 0.3 seconds on the development computer, a desktop, in Chromium and Firefox | |
| UX-10 | Done | A test compares the shadows on the map with the calculation | |
| UX-11 | Done | Tried once with the real service: 14 outlines in 1 second | |
| UX-12 | Done | Link, four steps, waiting time and a check. The steps come from other projects' instructions, because the official page could not be read automatically. The check has not met a real token |  |
| UX-13 | Done | Up to 300 buildings within 50 to 500 m in one step, standing on the ground, and one button to remove them. Tried with the live service at the mountain test site: 206 buildings in 6 seconds | 43 |
| UX-14 | Done | Under Roof, "Create forests", with the same distance as for the buildings | 46 |

## Data

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| DS-1 | Done | Clouds are counted once, and the cloud percentage is shown |  |
| DS-2 | Done | Sun, use and market prices from the same hours. Mixed years are refused |  |
| DS-3 | Done | The compared period gives the value, and the long record the amount |  |
| DS-4 | Done | Stored in UTC, and shown in local time in the CSV file, the gap messages and the 3D view |  |
| DS-5 | Done | Gaps are reported, filled or refused | |
| DS-6 | Done | Cached with source, database and date | |
| DS-7 | Done | Calculated from Copernicus GLO-30 in 1 to 2 seconds, tried at four real places. PVGIS is the second source |  |
| DS-8 | Done | elprisetjustnu.se, checked for every day since November 2022 in SE3. ENTSO-E is the second source, and has never been tried with a real token | 50 |
| DS-9 | Done | Three years unless the user chooses 1 to 10. Tried with live prices | 51 |

## Production and shading

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| PR-1 | Built, not proven | Sun position, from pvlib | 6 |
| PR-2 | Built, not proven | Direct, diffuse and reflected light | 6 |
| PR-3 | Built, not proven | Reflection, temperature, inverter and losses | 6 |
| PR-4 | Done | Ageing year by year | |
| PR-5 | Partly | A loss for each month can be entered. No model of the snow itself | 25 |
| PR-6 | Done | Searches for the direction and pitch that save most |  |
| PR-7 | Done | Checked with margins and gaps, and drawn on the roof |  |
| PR-8 | Done | Warning, with advice to ask an electrician |  |
| PR-9 | Done | For each surface and hour, with and without shade |  |
| PR-10 | Done | The sum equals the installation, and the loss without a panel equals a run without it | 52 |
| SH-1 | Built, not proven | Downloaded automatically, and replaced by the user's own values. Not yet tried on a real PVGIS reply | 6 |
| SH-2 | Done | Buildings, trees and custom shapes | |
| SH-3 | Done | Transparency from 0 to 100% | |
| SH-4 | Done | Transparency by month | |
| SH-5 | Done | Direct light passes every obstacle on its way | |
| SH-6 | Done | Sky light by the share of sky covered | |
| SH-7 | Done | PVGIS sunlight is requested without its horizon | |
| SH-8 | Done | Six points per panel | |
| SH-9 | Done | String model, or optimisers | |
| SH-10 | Done | Growth per year, counted in the verdict |  |
| SH-11 | Done | Free-standing rows shade each other | |
| SH-12 | Done | Height from the length of a shadow |  |
| SH-13 | Done | Tested against a box, against 10,000 rays through the drawn shapes, and with an L-shaped house |  |
| SH-14 | Done | From 1 to 100 km, under Site and shade. Kept in the project | 39 |
| SH-15 | Done | In the project file, the calculation, the report, on the map and in 3D. The top follows the ground, and clearings stay open | 44, 45 |
| SH-16 | Done | Tested with every kind of object on 17 kinds of ground, and with 150 buildings in the valley | 41 |
| SH-17 | Done | In the calculation, on the map and in 3D. The default values are assumptions from published measurements | 48, 49 |

## Household and economics

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| BA-1 | Done | Household first, then battery, then export |  |
| BA-2 | Done | Capacity, power, minimum level and losses |  |
| BA-3 | Done | Ageing by years and cycles, and replacement |  |
| BA-4 | Done | Export limit |  |
| BA-5 | Done | Optional. Knows only the prices of the same day |  |
| BA-6 | Done | Electric car and heat pump |  |
| EC-1 | Done | Compared with the bill without the installation |  |
| EC-2 | Done | Full variable price per contract type, and the export price |  |
| EC-3 | Done | All measures |  |
| EC-4 | Done | All included |  |
| EC-5 | Done | Return of the battery on its own |  |
| EC-6 | Done | Dated rule file, or one of the user's own |  |
| EC-7 | Done | Low, base and high cases |  |
| EC-8 | Done | Amount, interest and years. Tax relief on interest is not counted |  |
| EC-9 | Done | 1,000 outcomes or more, the same every time |  |
| EC-10 | Done | Separate growth rates |  |
| EC-11 | Done | Negative prices cost money, and exports can be stopped |  |
| EC-12 | Done | Age warning works. slevasse maintains the Swedish file (D103) | 24 |
| EC-13 | Done | Asked for in the last step of the setup |  |
| EC-14 | Done | Any number of peak-power fees, entered by the user |  |

## Results

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| VI-1 | Done | Panels, house, obstacles, terrain and north |  |
| VI-2 | Done | Any date, with a slider and playback. The camera stays where the user turned it |  |
| VI-3 | Done | See-through obstacles follow the transparency of the month |  |
| VI-4 | Done | Panels coloured by yearly shading loss, seen straight on, with one scale for all surfaces and designs. The 3D view shows the light at the chosen time |  |
| VI-5 | Done | Obstacles are drawn and changed on the map, tested in Chromium and Firefox | |
| VI-6 | Done | Sun path with terrain and obstacles |  |
| VI-7 | Done | Monthly plot |  |
| VI-8 | Done | Any day or week of the compared year |  |
| VI-9 | Done | Loss plot |  |
| VI-10 | Done | Cash flow plot with the payback point |  |
| VI-11 | Done | Chart of what matters most |  |
| VI-12 | Done | Production by hour and month |  |
| VI-13 | Done | Up to four saved projects |  |
| VI-14 | Done | All key numbers in the command-line report |  |
| VI-15 | Done | CSV of every step, and a report with every input and source |  |
| VI-16 | Done | Large numbers, a plot by month, the report, the command `run` and its CSV file |  |
| VI-17 | Done | On production and sunlight by month, with the limits for the year in words |  |
| VI-18 | Done | A band around the cash flow, and a plot of the net present values |  |
| VI-19 | Done | The landscape shows 5, 10 or 20 km to each side with contour lines and heights above sea level, and the near view the real shape of the ground | 41, 42 |
| VI-20 | Done | Near the house, everything goes dark while the sun is behind the mountains. In the landscape, their shadows move over the land. Tested against the horizon at the mountain test site | 40, 42 |
| VI-21 | Done | Thin and thick lines, with heights in metres above sea level | 42 |
| VI-22 | Done | A tab with a sentence about the weakest panel, a drawing with the numbers, and a table | 52 |
| VI-23 | Done | For every design in the report | 52 |

## Quality and openness

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| QU-1 | Built, not proven | Passes on Linux with Python 3.12, 3.13 and 3.14, and on Windows with 3.12 and 3.13. Never run on macOS, because GitHub had no Mac free on 30 December 2026 | 24 |
| QU-2 | Done | pvlib is used for sun position and downloads. Muneer is our own, because pvlib lacks it | |
| QU-3 | Done | Interface, command line and Python use the same code |  |
| QU-4 | Done | Weather, terrain and prices |  |
| QU-5 | Done | Reruns read the same cache | |
| QU-6 | Done | 0.6 seconds on the development computer, a desktop, with 3 house parts as well | |
| QU-7 | Done | Only coordinates, dates and price zone leave the computer |  |
| QU-8 | Done | Plain messages, cached data, and files for weather, prices and electricity use |  |
| QU-9 | Partly | Automatic tests exist. No PVGIS responses stored yet | 6 |
| QU-10 | Done | Terms explained, in English and Swedish. A few built-in words of Streamlit stay in English |  |
| QU-11 | Done | Everything is calculated locally | |
| OS-1 | Done | Licence in place. Published on GitHub on 30 December 2026 | 24 |
| OS-2 | Done | All 50 packages are compatible, checked by a script |  |
| OS-3 | Built, not proven | Start scripts for three systems. All three pass on GitHub's computers. Not yet double-clicked on a real Windows computer or Mac | 24 |
| OS-4 | Done | No paid service or ads | |
| OS-5 | Done | The [documentation](docs/index.md): one part for users and one for programmers, with examples |  |
| OS-6 | Done | No prices are bundled | |
| OS-7 | Done | Credited in the interface, the report and the README |  |
| OS-8 | Built, not proven | Both parts are written. Tests compare the figures, steps and names in them with the tool. Nobody new to the tool has followed them yet | [Release checklist](docs/release-checklist.md) |
| OS-9 | Done | Seventeen pages of methods. Their examples are tests |  |
| OS-10 | Done | A test compares the tables with the code, and fails for a field or an option without a description |  |
| ON-1 | Done | One self-contained file per project | |
| ON-2 | Done | Common interface, with local files behind it |  |
| ON-3 | Done | No tokens in the code | |
| ON-4 | Done | Jobs with progress and cancel |  |
| ON-5 | Done | Container with the same pinned versions as the start scripts |  |
| ON-6 | Partly | The download cache can be shared. No request queue | 25 |

## Validation

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| VA-1 | Built, not proven | Tests written, no PVGIS data yet | 6 |
| VA-2 | Built, not proven | Tests written, no PVGIS data yet | 6 |
| VA-3 | Built, not proven | Tests written, no PVGIS data yet | 6 |
| VA-4 | Done | Known answers met | |
| VA-5 | Done | Shadow edges within 5 cm, also checked by brute force | |
| VA-6 | Done | Every step balances, with random data at 60 and 15 minutes |  |
| VA-7 | Built, not proven | Tests written, no PVGIS data yet | 6 |
| VA-8 | Done | Three cases in an independent spreadsheet, within 0.1% |  |
| VA-9 | Built, not proven | Passes for made-up terrain with known answers. The comparison with PVGIS waits for the service | 24 |
