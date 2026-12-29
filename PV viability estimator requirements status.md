# PV viability estimator: requirements status

29 December 2026, after Task 12. This compares the [requirements specification](PV%20viability%20estimator%20requirements%20specification.md) with what the tool does today. The task numbers refer to the [plan for steps 2 to 4](PV%20viability%20estimator%20steps%202%20to%204%20implementation%20plan.md).

## Summary

| Priority | Done | Partly | Built, not proven | Missing | Total |
| --- | --- | --- | --- | --- | --- |
| Must | 22 | 22 | 5 | 33 | 82 |
| Should | 1 | 0 | 0 | 13 | 14 |
| Could | 0 | 0 | 0 | 2 | 2 |
| Inputs table | 6 | 3 | 0 | 5 | 14 |
| Validation | 2 | 0 | 3 | 3 | 8 |
| **All** | 31 | 25 | 8 | 56 | 120 |

The tool can estimate production from the command line, including shade from terrain, buildings, trees and other panel rows. It cannot yet say whether an installation is worth its cost: household use, prices, economics, the verdict and the graphical interface are all missing. Production and terrain shading have not been checked against PVGIS, because the service is offline.

- **Done:** works and is tested, for everything the tool covers so far. New parts must keep to it.
- **Partly:** some of it works. The last column says what is missing.
- **Built, not proven:** ready, but waiting for PVGIS reference data.

## Inputs

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| IN-1 | Partly | Coordinates only. No address search or map | 21 |
| IN-2 | Done | Tilt and azimuth per surface | |
| IN-3 | Done | Panel count or kWp per surface | |
| IN-4 | Missing | Installed cost | 18 |
| IN-5 | Missing | Electricity use | 13 |
| IN-6 | Partly | Power and dimensions are used. Efficiency is stored but not used | 21 |
| IN-7 | Done | Temperature behaviour | |
| IN-8 | Done | Ageing | |
| IN-9 | Partly | Rating and efficiency. No replacement in year 15 | 18 |
| IN-10 | Done | Itemised losses | |
| IN-11 | Missing | Battery | 14 |
| IN-12 | Done | Obstacles and terrain horizon | |
| IN-13 | Missing | Price zone and tariff | 15 |
| IN-14 | Missing | Financial settings | 18 |
| IN-15 | Partly | Typed in or loaded with the project file. No built-in library | 21 |
| IN-16 | Partly | Done in the command-line report. Missing in the interface | 21 |
| IN-17 | Partly | Done for all current inputs. New inputs need their own checks | All |
| IN-18 | Partly | Save and reopen. Duplicating means copying the file | 20 |
| IN-19 | Missing | Contract type | 15 |
| IN-20 | Partly | Roof size, and a note when it is missing. No main fuse | 14 |

## Ease of use

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| UX-1 | Missing | Guided setup | 21 |
| UX-2 | Missing | Direction and roof pitch from pictures | 21 |
| UX-3 | Missing | Marking the roof on a map | 25 |
| UX-4 | Partly | No account is needed so far. No price fallback yet | 15 |
| UX-5 | Missing | Plain-language verdict | 19 |
| UX-6 | Missing | Test with five people | 24 |
| UX-7 | Missing | Accessibility | 24 |

## Data

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| DS-1 | Partly | Clouds are counted once. Cloud percentage is not shown | 16 |
| DS-2 | Missing | Matching production, prices and use on the same period | 16 |
| DS-3 | Partly | Long-term average and spread. No value per kWh | 16 |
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
| PR-8 | Missing | Main fuse warning | 14 |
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
| BA-1 | Missing | Household first, then battery, then export | 14 |
| BA-2 | Missing | Battery limits and losses | 14 |
| BA-3 | Missing | Battery ageing and replacement | 14, 18 |
| BA-4 | Missing | Export limit | 14 |
| BA-5 | Missing | Price-driven battery | 25 |
| BA-6 | Missing | Future loads | 13 |
| EC-1 | Missing | Comparison with no installation | 18 |
| EC-2 | Missing | Value of self-use and export | 15, 18 |
| EC-3 | Missing | Net present value and other measures | 18 |
| EC-4 | Missing | Maintenance, replacement, ageing, price growth | 18 |
| EC-5 | Missing | The battery's own return | 18 |
| EC-6 | Missing | Tax and subsidy rule files | 17 |
| EC-7 | Missing | Low, base and high cases | 19 |
| EC-8 | Missing | Loan financing | 25 |
| EC-9 | Missing | Monte Carlo simulation | 19 |
| EC-10 | Missing | Separate price growth | 18 |
| EC-11 | Missing | Negative export prices | 18 |
| EC-12 | Missing | Age of the rule file | 17 |
| EC-13 | Missing | Costs outside the quote | 21 |
| EC-14 | Missing | Peak-power fees | 15 |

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
| VI-11 | Missing | Sensitivity chart | 19, 22 |
| VI-12 | Missing | Heat map | 22 |
| VI-13 | Missing | Comparing designs | 23 |
| VI-14 | Partly | Yearly kWh, kWh per kWp and shading loss | 23 |
| VI-15 | Partly | CSV of production. No report file | 23 |

## Quality and openness

| ID | Status | What exists, and what is missing | Task |
| --- | --- | --- | --- |
| QU-1 | Built, not proven | Tested on Linux with Python 3.14. The Windows, macOS, 3.12 and 3.13 tests run only after a push | |
| QU-2 | Done | pvlib is used for sun position and downloads. Muneer is our own, because pvlib lacks it | |
| QU-3 | Partly | Command line and Python. No interface | 21 |
| QU-4 | Partly | Done for weather and terrain. Prices to come | 15 |
| QU-5 | Done | Reruns read the same cache | |
| QU-6 | Done | Under 1 second on the development computer | |
| QU-7 | Done | Only coordinates and years leave the computer | |
| QU-8 | Partly | Plain messages and cached data. No file import | 16 |
| QU-9 | Partly | Automatic tests exist. No PVGIS responses stored yet | 6 |
| QU-10 | Missing | Explained terms, in English and Swedish | 21 |
| QU-11 | Done | Everything is calculated locally | |
| OS-1 | Partly | Licence in place. Not published | 24 |
| OS-2 | Partly | Current dependencies are compatible. Needs an automatic check | 24 |
| OS-3 | Missing | Installer | 24 |
| OS-4 | Done | No paid service or ads | |
| OS-5 | Partly | README and one example | 24 |
| OS-6 | Done | No prices are bundled | |
| OS-7 | Partly | PVGIS is credited in the report, and time zone data in the README. New sources to be added | 15, 16, 23 |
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
| VA-6 | Missing | Energy balance | 14 |
| VA-7 | Missing | Cost per kWh | 18 |
| VA-8 | Missing | Net present value, return and payback | 18 |
