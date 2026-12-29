# PV viability estimator: requirements status

29 December 2026, after Task 19. This compares the [requirements specification](PV%20viability%20estimator%20requirements%20specification.md) with what the tool does today. The task numbers refer to the [plan for steps 2 to 4](PV%20viability%20estimator%20steps%202%20to%204%20implementation%20plan.md).

## Summary

| Priority | Done | Partly | Built, not proven | Missing | Total |
| --- | --- | --- | --- | --- | --- |
| Must | 46 | 19 | 5 | 12 | 82 |
| Should | 2 | 0 | 0 | 12 | 14 |
| Could | 0 | 0 | 0 | 2 | 2 |
| Inputs table | 12 | 2 | 0 | 0 | 14 |
| Validation | 4 | 0 | 4 | 0 | 8 |
| **All** | 64 | 21 | 9 | 26 | 120 |

The command line now goes all the way from a site to a verdict: production, household use, battery, savings, taxes and uncertainty. The graphical interface, the plots and the report file are missing. Production, terrain shading and cost per kWh have not been checked against PVGIS, because the service is offline.

- **Done:** works and is tested, for everything the tool covers so far. New parts must keep to it.
- **Partly:** some of it works. The last column says what is missing.
- **Built, not proven:** ready, but waiting for PVGIS reference data.

## Inputs

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| IN-1 | Partly | Coordinates only. No address search or map | 21 |
| IN-2 | Done | Tilt and azimuth per surface | |
| IN-3 | Done | Panel count or kWp per surface | |
| IN-4 | Done | Installed cost and battery cost, entered separately |  |
| IN-5 | Done | Yearly figure with a typical profile, or a meter file with steps of an hour, 30 or 15 minutes |  |
| IN-6 | Partly | Power and dimensions are used. Efficiency is stored but not used | 21 |
| IN-7 | Done | Temperature behaviour | |
| IN-8 | Done | Ageing | |
| IN-9 | Done | Rating, efficiency and one replacement in year 15 |  |
| IN-10 | Done | Itemised losses | |
| IN-11 | Done | Off by default, with editable values |  |
| IN-12 | Done | Obstacles and terrain horizon | |
| IN-13 | Done | Zone, supplier fee, grid fee, energy tax, VAT and export terms |  |
| IN-14 | Done | All financial settings, editable |  |
| IN-15 | Partly | Typed in or loaded with the project file. No built-in library | 21 |
| IN-16 | Partly | Done in the command-line report. Missing in the interface | 21 |
| IN-17 | Partly | Done for all current inputs. New inputs need their own checks | All |
| IN-18 | Partly | Save and reopen. Duplicating means copying the file | 20 |
| IN-19 | Done | Fixed, monthly or hourly. "Unknown" uses the monthly average and says so |  |
| IN-20 | Partly | Roof size and main fuse are checked. The report does not yet say that the fuse was not checked | 23 |

## Ease of use

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| UX-1 | Missing | Guided setup | 21 |
| UX-2 | Missing | Direction and roof pitch from pictures | 21 |
| UX-3 | Missing | Marking the roof on a map | 25 |
| UX-4 | Done | Works without accounts, from the price on the bill |  |
| UX-5 | Done | Verdict in plain words, with its uncertainty |  |
| UX-6 | Missing | Test with five people | 24 |
| UX-7 | Missing | Accessibility | 24 |

## Data

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| DS-1 | Partly | Clouds are counted once. Cloud percentage is stored but not shown | 22 |
| DS-2 | Done | Sun, use and market prices from the same hours. Mixed years are refused |  |
| DS-3 | Done | The compared period gives the value, and the long record the amount |  |
| DS-4 | Done | Stored in UTC, and shown in local time in the CSV file, the gap messages and the 3D view |  |
| DS-5 | Done | Gaps are reported, filled or refused | |
| DS-6 | Done | Cached with source, database and date | |

## Production and shading

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| PR-1 | Built, not proven | Sun position, from pvlib | 6 |
| PR-2 | Built, not proven | Direct, diffuse and reflected light | 6 |
| PR-3 | Built, not proven | Reflection, temperature, inverter and losses | 6 |
| PR-4 | Done | Ageing year by year | |
| PR-5 | Missing | Snow by month. One yearly figure today | 25 |
| PR-6 | Missing | Suggested tilt and azimuth | 25 |
| PR-7 | Partly | Checked with margins and gaps. The layout is described in text, not drawn | 22 |
| PR-8 | Done | Warning, with advice to ask an electrician |  |
| SH-1 | Built, not proven | Downloaded automatically, and replaced by the user's own values. Not yet tried on a real PVGIS reply | 6 |
| SH-2 | Done | Buildings, trees and custom shapes | |
| SH-3 | Done | Transparency from 0 to 100% | |
| SH-4 | Done | Transparency by month | |
| SH-5 | Done | Direct light passes every obstacle on its way | |
| SH-6 | Done | Sky light by the share of sky covered | |
| SH-7 | Done | PVGIS sunlight is requested without its horizon | |
| SH-8 | Done | Six points per panel | |
| SH-9 | Done | String model, or optimisers | |
| SH-10 | Missing | Growing trees | 25 |
| SH-11 | Done | Free-standing rows shade each other | |
| SH-12 | Missing | Help with measuring obstacles | 25 |

## Household and economics

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| BA-1 | Done | Household first, then battery, then export |  |
| BA-2 | Done | Capacity, power, minimum level and losses |  |
| BA-3 | Done | Ageing by years and cycles, and replacement |  |
| BA-4 | Done | Export limit |  |
| BA-5 | Missing | Price-driven battery | 25 |
| BA-6 | Done | Electric car and heat pump |  |
| EC-1 | Done | Compared with the bill without the installation |  |
| EC-2 | Done | Full variable price per contract type, and the export price |  |
| EC-3 | Done | All measures |  |
| EC-4 | Done | All included |  |
| EC-5 | Done | Return of the battery on its own |  |
| EC-6 | Done | Dated rule file, or one of the user's own |  |
| EC-7 | Done | Low, base and high cases |  |
| EC-8 | Missing | Loan financing | 25 |
| EC-9 | Done | 1,000 outcomes or more, the same every time |  |
| EC-10 | Done | Separate growth rates |  |
| EC-11 | Done | Negative prices cost money, and exports can be stopped |  |
| EC-12 | Partly | Age warning works. No maintainer named yet, see Q5 in the logbook | 24 |
| EC-13 | Missing | Costs outside the quote | 21 |
| EC-14 | Done | Any number of peak-power fees, entered by the user |  |

## Results

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| VI-1 | Partly | 3D view as a web page, with panels, obstacles, terrain and north. Not yet in an interface, and the user's own house is not drawn | 22 |
| VI-2 | Partly | Slider and playback for one day per page. Date chosen on the command line | 22 |
| VI-3 | Done | See-through obstacles follow the transparency of the month |  |
| VI-4 | Missing | Panels coloured by shading loss | 22 |
| VI-5 | Missing | Placing obstacles in the scene | 25 |
| VI-6 | Missing | Sun path plot | 22 |
| VI-7 | Missing | Monthly plot. Monthly production is a text table today | 22 |
| VI-8 | Missing | Day and week plot | 22 |
| VI-9 | Partly | Loss table as text. No plot | 22 |
| VI-10 | Missing | Cash flow plot | 22 |
| VI-11 | Partly | The ranking is calculated and listed. No chart | 22 |
| VI-12 | Missing | Heat map | 22 |
| VI-13 | Missing | Comparing designs | 23 |
| VI-14 | Done | All key numbers in the command-line report |  |
| VI-15 | Partly | CSV of all time series. No report file | 23 |

## Quality and openness

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| QU-1 | Built, not proven | Tested on Linux with Python 3.14. The Windows, macOS, 3.12 and 3.13 tests run only after a push | |
| QU-2 | Done | pvlib is used for sun position and downloads. Muneer is our own, because pvlib lacks it | |
| QU-3 | Partly | Command line and Python. No interface | 21 |
| QU-4 | Done | Weather, terrain and prices |  |
| QU-5 | Done | Reruns read the same cache | |
| QU-6 | Done | Under 1 second on the development computer | |
| QU-7 | Done | Only coordinates, dates and price zone leave the computer |  |
| QU-8 | Done | Plain messages, cached data, and files for weather, prices and electricity use |  |
| QU-9 | Partly | Automatic tests exist. No PVGIS responses stored yet | 6 |
| QU-10 | Missing | Explained terms, in English and Swedish | 21 |
| QU-11 | Done | Everything is calculated locally | |
| OS-1 | Partly | Licence in place. Not published | 24 |
| OS-2 | Partly | Current dependencies are compatible. Needs an automatic check | 24 |
| OS-3 | Missing | Installer | 24 |
| OS-4 | Done | No paid service or ads | |
| OS-5 | Partly | README and one example | 24 |
| OS-6 | Done | No prices are bundled | |
| OS-7 | Partly | Every source is credited in the command-line report. Missing in the interface | 21, 23 |
| ON-1 | Done | One self-contained file per project | |
| ON-2 | Missing | Common interface for storage | 20 |
| ON-3 | Done | No tokens in the code | |
| ON-4 | Missing | Jobs with progress and cancel | 20 |
| ON-5 | Missing | Container image | 24 |
| ON-6 | Missing | Shared cache and request queue | 25 |

## Validation

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| VA-1 | Built, not proven | Tests written, no PVGIS data yet | 6 |
| VA-2 | Built, not proven | Tests written, no PVGIS data yet | 6 |
| VA-3 | Built, not proven | Tests written, no PVGIS data yet | 6 |
| VA-4 | Done | Known answers met | |
| VA-5 | Done | Shadow edges within 5 cm, also checked by brute force | |
| VA-6 | Done | Every step balances, with random data at 60 and 15 minutes |  |
| VA-7 | Built, not proven | Cost per kWh calculated. Comparison waits for PVGIS | 6 |
| VA-8 | Done | Three cases in an independent spreadsheet, within 0.1% |  |
