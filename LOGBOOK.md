# Development logbook

Every decision made while building the tool, with the reason for it. New entries go at the bottom of the list. A decision that changes later gets a new entry, and the old one is marked as replaced.

**Decided by:** *Owner* means the project owner decided or explicitly approved it. *Developer* means it was chosen during development and can still be overruled.

## Decisions

### 28 December 2026

The requirements specification and the step 1 plan were written on this date. The choices in them are explained there and are not repeated here.

### 29 December 2026: step 1, production

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D1 | Use the Muneer sky model instead of Hay-Davies | PVGIS uses Muneer. In a trial the models differed by 2.4% facing east at 35° and 3.6% on an east wall, against a pass limit of 2% | Owner |
| D2 | Write the Muneer formula in this project, with the constants from the open GRASS r.sun code | pvlib does not include it. The formula was rewritten, not copied | Developer |
| D3 | Validate against PVGIS's hourly tool for 2021–2023, plus four cases from its grid-connected tool for 2005–2023 | The spec names the grid-connected tool, but that tool has no setting for years | Owner |
| D4 | Use every weather timestamp exactly as given | PVGIS satellite values are instantaneous, and ERA5 averages are stamped at the middle of the hour. Rounding to the hour changed an east-facing result by over 5% | Owner |
| D5 | A saved project holds every value, plus a list of those the user did not enter | Later changes to the defaults cannot alter old projects, and the tool can always show where a value came from (IN-16) | Owner |
| D6 | Interpolate weather gaps of up to 3 hours. Longer ones need `--accept-gaps`, and then get the average of the same hour in other years | Follows DS-5. Interpolating sunlight over a longer gap could draw a straight line through a whole day | Owner |
| D7 | Refuse long gaps that no other year can fill | Any filled value would be invented | Developer |
| D8 | Licence "AGPL version 3 only", not "or later" | It is the literal reading of OS-1. Changing it is easiest before others contribute | Developer |
| D9 | Add `requests` as a direct dependency | The weather code uses it to recognise network errors. pvlib already installs it, and its Apache 2.0 licence is compatible | Developer |
| D10 | Reject panel temperature coefficients above 0 and nominal operating temperatures of 20 °C or less | The first does not occur in real panels, and the second makes the temperature formula divide by zero | Developer |
| D11 | Warn about north-facing surfaces only from a tilt of 10° | Direction hardly matters on a nearly flat surface | Owner |
| D12 | Send coordinates to PVGIS rounded to 4 decimals (about 10 m) | It matches the name of the cache file, so one cache file always holds one place | Developer |
| D13 | Use only the first two low-light constants of the PVGIS panel model, with the user's own temperature coefficient | It lets the user enter a figure from the datasheet. The constants left out change the result by at most about 1% in weak light | Owner |
| D14 | Commit no invented reference data. Validation tests are skipped until PVGIS has been recorded | Invented data would make the tests pass without proving anything | Developer |
| D15 | Commit straight to `main` and push nothing | The owner has not asked for a push or for branches | Developer |

### 29 December 2026: planning the rest

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D16 | Start step 2 before step 1 has been validated against PVGIS | The owner asked for the rest to begin. The risk is limited, because shading is calculated separately from the production formulas. No result may be called validated until VA-1 and VA-2 pass | Owner |
| D17 | Keep this logbook, and record every decision in it | Requested by the owner | Owner |

### 29 December 2026: step 2, shading

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D18 | Positions are in metres from a point the user chooses, with x east, y north and z up | Easy to measure with a tape, and it keeps the exact address out of the geometry | Developer |
| D19 | An obstacle's rotation is the compass direction of its length | It works like azimuth, so there is one convention to learn | Developer |
| D20 | One transparency applies to a whole obstacle, trunk included, and counts once per ray | VA-4 requires that 100% equals no obstacle. A separate solid trunk would break that | Developer |
| D21 | Trees that lose their leaves are "in leaf" from May to October | Typical for Sweden. Users elsewhere can enter twelve monthly values | Developer |
| D22 | Calculate shade exactly for every hour and point, not from a prepared table of sun positions | It is fast enough (19 years, 20 panels and 10 obstacles in about 1 second) and has no table error | Developer |
| D23 | Check six points per panel, and use their average for the panel | Meets SH-8. More points cost time and change little for shadows larger than a panel | Developer |
| D24 | Where the sun is blocked, sky light falls to Muneer's value for a surface in shade, but never rises above the unshaded value | The bright sky around the sun is blocked with it, as in r.sun. Without the limit, the formula can give more light in shade than in sun when light just grazes the panel. This may differ slightly from PVGIS, and VA-3 will show it | Developer |
| D25 | Obstacles do not reduce light reflected from the ground | It is a small share, and the spec asks only for direct and diffuse light | Developer |
| D26 | Free-standing rows block all light, and other panels on one plane block none | Panels are opaque, and panels on one plane cannot shade each other | Developer |
| D27 | *Replaced by D32.* Every panel is calculated separately, then added up. Until Task 11, this assumes that a shaded panel does not hold back the others | Needed for the shading loss per panel (VI-4). The assumption is optimistic for ordinary string inverters | Developer |
| D28 | The geometry was checked against an independent brute-force method: 14,400 random rays, no differences | The same person wrote the formulas and their tests, so a second method was needed | Developer |
| D29 | The terrain horizon is downloaded and included automatically. If that fails, the tool stops and suggests `--no-horizon` | Leaving hills out silently would overstate production | Developer |
| D30 | Use the horizon as 48 heights, one every 7.5° | From memory, this is how PVGIS supplies it. Other step sizes are converted, so nothing breaks if that is wrong | Developer |
| D31 | VA-3 uses one invented terrain profile, up to 25° high in the south, uploaded to PVGIS for every site | The real horizon at the test sites is nearly flat, which would test little | Developer |
| D32 | By default the panels of one surface form one string. Each hour the inverter picks the current that gives the most power, and bypasses panels too weak for it. `per_panel` switches this off for optimisers and microinverters | A plain string inverter is the common case, and assuming independent panels would overstate production. In the shaded example it costs 3.5% | Developer |
| D33 | Shade covering only part of a panel counts as its average over the panel | Modelling groups of cells needs details that owners do not have. It can understate the loss from narrow shadows, such as a chimney or a pole | Developer |
| D34 | Panels that do not fit give a warning, not an error | The production figure is still useful while the user changes the design | Developer |
| D35 | Keep 0.3 m free along roof edges by default | A placeholder. It must be checked against mounting guidance before release | Developer |

### 29 December 2026: answers from the owner

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D36 | Default uncertainty: installed cost ±10%, consumption ±15%, production ±5% and yearly price growth ±2 percentage points. Each is drawn independently, from a triangular distribution around its base value. Weather years come from the PVGIS record (was Q1) | The verdict depends on these ranges, so they had to be fixed. The figures are judgement, not measured, and the user can change them. Wider ranges make a clear verdict less likely | Owner |
| D37 | The 4% discount rate and the price growth include inflation. Maintenance and replacement costs grow by 2% a year (was Q2) | Mixing figures with and without inflation would distort the net present value | Owner |
| D38 | Peak-power fees become a **Must**, as the new requirement EC-14. EC-8 keeps loan financing as a **Should** (was Q3) | Leaving the fees out misstates savings where a grid company charges them. A separate number keeps one priority per requirement | Owner |

### 29 December 2026: step 2, 3D view trial

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D39 | Use Plotly for the 3D view, provisionally | The pass mark, set before measuring, was 100 ms per step for the slider and for playback. Only software rendering could be measured, which is slower than a graphics card. The example site took 97 ms and 93 ms. A large site (10 obstacles, 40 panels) took 107 ms and 102 ms, a narrow miss. It becomes final when the owner finds it smooth on a normal computer. Otherwise three.js is tried | Developer |
| D40 | Keep the shapes and shadows apart from the drawing (`scene.py` and `scene_figure.py`) | Replacing Plotly would then touch one file only | Developer |
| D41 | Show each panel as 24 cells, coloured by the direct light they get | It shows shadows moving across a panel. The production calculation keeps its six points per panel | Developer |
| D42 | Find the time zone from the coordinates with `timezonefinder` | It works offline and is MIT-licensed. Its map data comes from OpenStreetMap under the ODbL, so it is credited in the README | Developer |
| D43 | Store UTC, and add a local time column to the CSV file | Meets DS-4. Keeping UTC avoids doubt on the days when the clock changes | Developer |
| D44 | Plotly is an optional dependency, called `app` | The calculations must work without the interface | Developer |

## Waiting for the owner

| No. | Question | Proposed answer |
| --- | --- | --- |
| Q4 | Does the 3D view run smoothly on your computer? | Keep Plotly if it does (D39) |
