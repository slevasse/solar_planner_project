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
| D39 | *Made final by D45.* Use Plotly for the 3D view, provisionally | The pass mark, set before measuring, was 100 ms per step for the slider and for playback. Only software rendering could be measured, which is slower than a graphics card. The example site took 97 ms and 93 ms. A large site (10 obstacles, 40 panels) took 107 ms and 102 ms, a narrow miss. It becomes final when the owner finds it smooth on a normal computer. Otherwise three.js is tried | Developer |
| D40 | Keep the shapes and shadows apart from the drawing (`scene.py` and `scene_figure.py`) | Replacing Plotly would then touch one file only | Developer |
| D41 | Show each panel as 24 cells, coloured by the direct light they get | It shows shadows moving across a panel. The production calculation keeps its six points per panel | Developer |
| D42 | Find the time zone from the coordinates with `timezonefinder` | It works offline and is MIT-licensed. Its map data comes from OpenStreetMap under the ODbL, so it is credited in the README | Developer |
| D43 | Store UTC, and add a local time column to the CSV file | Meets DS-4. Keeping UTC avoids doubt on the days when the clock changes | Developer |
| D44 | Plotly is an optional dependency, called `app` | The calculations must work without the interface | Developer |

### 29 December 2026: step 3, household and economics

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D45 | Plotly is final for the 3D view (was Q4, replaces the provisional choice in D39) | The owner found it fast enough | Owner |
| D46 | The household profile is one real house: SFH11 in the WPuQ dataset (Germany, 2019, CC BY 4.0) | It is close to the median of 37 measured houses in yearly use, season and self-use. An average of all houses is smoother than any real one, and gives 45% self-use instead of 41%. No open Swedish data with one house per series was found | Developer |
| D47 | Electric heating is a separate input, spread by outdoor temperature below 17 °C, with 20% spread evenly for hot water. Homes above 10,000 kWh without it get a warning | The profile has no heating. Putting heating in the summer would overstate self-use and savings | Developer |
| D48 | Meter files are stored inside the project file | Keeps a project in one file (ON-1). The data still stays on the user's computer | Developer |
| D49 | A meter file with times that do not exist in local time is read as standard time all year | Some grid companies never change the clock in their files. Otherwise the summer would be an hour wrong | Developer |
| D50 | Prices that a household pays are entered including VAT. Spot prices and the energy tax are without VAT | It matches what is printed on bills, on the exchange and in the law | Developer |
| D51 | Do not use the open price service of the Danish grid company Energinet | Its terms exclude day-ahead prices from the open licence | Developer |
| D52 | Market prices come from ENTSO-E with the user's own token, or from a file. Exchange rates come from the European Central Bank | No prices are shipped with the tool (OS-6). Not tried on a real ENTSO-E answer, because there is no token | Developer |
| D53 | Without market prices, the price on the bill follows a typical pattern: the average movement over month and hour in Sweden, 2023 to 2025, from Ember (CC BY 4.0) | Meets UX-4. Only averaged ratios are stored, not prices. It smooths out extreme days, and is always labelled as an estimate. The right to use it should be checked again before release | Developer |
| D54 | The price comparison uses the calendar year 2025 by default, or the last 365 days of a meter file | A fixed year keeps reruns identical. The user can change `price_year` | Developer |
| D55 | Recent sunlight comes from Open-Meteo's SARAH-3 data, with each value placed in the middle of its hour | It is the same satellite record as PVGIS. Checked against the sun's position: no time shift | Developer |
| D56 | Open-Meteo can also supply the long weather record, with `--weather open-meteo`. PVGIS stays the default | It shows that sources can be replaced (QU-4), and works while PVGIS is offline | Developer |
| D57 | The Swedish deduction is 15% for solar and 50% for batteries, on 97% of the price, up to SEK 50,000 per person | 97% is Skatteverket's standard share for fixed-price contracts. The user can enter another amount | Developer |
| D58 | The energy tax is SEK 0.362 per kWh from 1 January 2027 | Set by law. The proposed 0.360 from February 2027 is noted in the rule file, but not used until Parliament decides | Developer |
| D59 | Peak-power fees are entered by the user, and are zero by default | The requirement for all grid companies to have them was withdrawn in 2026, and each company that keeps them has its own model | Developer |
| D60 | Default grid fee SEK 0.26 per kWh including VAT, from Ellevio's price list of June 2026. Default supplier fee SEK 0.08, a placeholder. Nothing extra for exported power | Fees vary, so users should enter their own. Leaving out the extra is cautious | Developer |
| D61 | The battery starts empty, only stores solar power, and loses 1% capacity a year and 0.004% per full cycle | Typical figures, to be checked against datasheets before release. Trading on price is optional in the specification (BA-5), and the report says it is not counted | Developer |
| D62 | Inverter replacement costs SEK 2,000 per kW, and a new battery costs the same as the first, without deduction | Placeholders on the cautious side. Editable | Developer |
| D63 | Yearly values are calculated exactly at grid points of production, use and battery wear, and read in between | Thousands of outcomes over 25 years would take too long otherwise. The error is below 0.3% of the yearly saving, checked by a test | Developer |
| D64 | Each simulated year draws its own weather year. Cost, use, production and price growth are drawn once per outcome | Weather varies from year to year, but the other uncertainties last. One draw of price growth moves both purchase and export prices | Developer |
| D65 | Cost per kWh counts the panels without the battery | It compares solar power with other power, and matches how PVGIS counts it | Developer |
| D66 | VA-8 uses a spreadsheet with its own formulas, calculated by LibreOffice | It shares no code with the tool | Developer |
| D67 | Rules take effect by the project's `start_date`, 1 January 2027 by default | A fixed date keeps reruns identical | Developer |

### 29 December 2026: step 4, interface

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D68 | Projects are stored through `ProjectStore`. The local version keeps one JSON file per project in a folder | Meets ON-1 and ON-2. A database can replace it without touching the rest | Developer |
| D69 | A calculation runs as a job in a thread of the same program, reports each step, and stops between steps when cancelled | Meets ON-4. A calculation takes seconds, so a separate queue would add parts without use | Developer |
| D70 | Address search uses Nominatim from OpenStreetMap, only when the user presses the button | Free and without an account (UX-4). Its rules forbid searching while the user types. The address is sent nowhere else | Developer |
| D71 | The panel library is the list from the California Energy Commission that comes with pvlib, plus typical panels | Open and works offline. The list is from 2019, and the interface says so. Newer panels are typed in or loaded from a file | Developer |
| D72 | All texts are in one file per language, `texts_en.json` and `texts_sv.json`. Warnings and errors carry the name of their text, so they can be shown in either language | A translator needs to edit one file only. A test checks that both files have the same texts and the same gaps to fill in | Developer |
| D73 | Every chart comes with a table of the same numbers. Colours keep one meaning in all charts, and were checked for colour blindness | Part of UX-7. Two colours have too little contrast against white to stand alone, and the table makes up for it | Developer |
| D74 | The 3D view shows the house as a simple block under each roof surface, as large as the roof, or as the panels if the roof size is unknown | Panels floating in the air are hard to understand. The block gives no shade on the panels, because it lies behind them | Developer |
| D75 | The interface is made with Streamlit. The map uses streamlit-folium | Suggested in the specification. Both have open licences (Apache 2.0 and MIT). Some built-in words, such as "Upload", stay in English in the Swedish version, because Streamlit cannot translate them | Developer |
| D76 | The project in the session is the only copy of its values. Every field reads from it and writes to it | All pages always agree, and a saved file holds exactly what is shown | Developer |
| D77 | The interface answers only the user's own computer, unless started with another `--address` | Projects and meter data are private, and there are no accounts to protect them | Developer |
| D78 | Light colours only | One set of colours could be checked properly. A dark version would need its own check | Developer |
| D79 | Values that the user must enter start empty, and Calculate names what is missing. "I don't know" is chosen for the contract from the start | An invented starting value could end up in a verdict unnoticed. The unknown contract is safe, because the result says how it was handled | Developer |
| D80 | In the interface, a new roof starts 3 m above the ground, and its panels in rows of 10, or as many as the roof width allows | One long row at ground level, the default of a project file, fits few houses. Both are marked as defaults | Developer |
| D81 | The price zone is guessed from the latitude, and marked as a guess | IN-13 asks for the zone from the location. The real borders are not straight, but the zone only matters with market prices | Developer |
| D82 | After a failed download, the user can choose another source, or go on without that data. The tool never does so by itself, and the result says what was left out | Silent replacements would hide a weaker result. While PVGIS is offline, Open-Meteo is offered without hills, because the hills come from PVGIS too | Developer |
| D83 | The report is one HTML file that works offline. A browser prints it to PDF | Meets VI-15 without a PDF library | Developer |
| D84 | The ENTSO-E token is kept in memory only, and never written to a file | Meets ON-3 | Developer |
| D85 | The result says that the production figures are not yet checked against PVGIS. This stays until VA-1 to VA-3 pass | The user should know before relying on it | Developer |
| D86 | Heights can be worked out from the length of a shadow (part of SH-12) | It needs only a tape measure, and the sun's position is already known | Developer |

### 29 December 2026: optional items (Task 25)

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D87 | A loan is a separate row in the cash flow: paid out at the start, then equal yearly payments (EC-8). The cost per kWh leaves it out | A loan at the discount rate then changes only the timing, not the value, which a test checks. Payback counts the owner's own money, and the result says so. Tax relief on interest is not counted | Developer |
| D88 | Snow losses can be given for each month. The default stays 2% all year (part of PR-5) | A model of when snow covers the panels needs snow data that PVGIS does not have, and could not be checked. The flat figure overstates winter production and understates summer production a little | Developer |
| D89 | The price-driven battery plans one day at a time. It knows that day's prices, the average use of the last seven days, and the solar surplus of the day before (BA-5) | Prices are published the afternoon before. A test changes the days ahead and checks that the plan stays the same. It is off by default, because it needs a battery and contract that support it | Developer |
| D90 | Growing trees are calculated for today, halfway and the last year, and read in between (SH-10). The crown widens as it rises | One full calculation per year would take about a minute, for little gain. Only the verdict counts the growth, not the `run` command | Developer |
| D91 | The search for the best direction compares yearly savings, first in coarse and then in fine steps (PR-6) | All costs stay the same, so the highest saving also gives the best net present value. It takes about six seconds | Developer |
| D92 | Marking the roof on a map gives direction, width and length. The first two corners must be the gutter (UX-3) | The shape alone cannot tell which way a roof slopes | Developer |
| D93 | *Replaced by D107.* Obstacles are placed in a table beside the 3D view, not by dragging (VI-5 stays open) | Plotly cannot move objects with the mouse. It would need another 3D library | Developer |
| D94 | No request queue (part of ON-6 stays open). The download cache can be shared through `PVVIABILITY_CACHE` | A queue only matters for a hosted version, which is a separate project | Developer |

### 29 December 2026: release material (Task 24)

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D95 | Start scripts instead of a packaged installer. They download uv 0.14.0 from its maker, which fetches Python and the pinned versions | Meets OS-3 without building, signing and hosting three installers. Unsigned files give a warning on Windows and Mac, which the user guide explains. Tried on Linux only | Developer |
| D96 | Exact versions are pinned in `uv.lock`, for the start scripts and the container alike | Meets ON-5. A new version of a dependency cannot break an installed tool | Developer |
| D97 | A script checks the licences of all dependencies, also after every push. Two were judged by hand: streamlit-folium (MIT, but not stated in its package) and the time zone map (ODbL data, used unchanged and credited) | Meets OS-2 | Developer |
| D98 | Help texts get a darker colour than Streamlit's own | The standard colour is too pale for WCAG 2.2 AA. An automatic check now finds one problem, in Streamlit's date field, which cannot be fixed here | Developer |
| D99 | VA-7 uses the production figure from PVGIS in both calculations | Its limit is 1%, but VA-2 allows production to differ by 3%. This way VA-7 tests only the cost calculation | Developer |
| D100 | The guides are in English only. The interface is in English and Swedish | The specification asks for both languages for terms in the tool, not for the guides | Developer |

### 29 December 2026: last pass in a real browser

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D101 | Downloads get their language and project when the page is drawn, not when the button is pressed | Streamlit makes the file outside the session, so the report, the hours and the project file never arrived in a real browser. The tests without a browser had not shown it. A test now forbids the pattern | Developer |
| D102 | The tool itself checks for unfinished rows in the obstacle tables. No column is marked as required in Streamlit | Streamlit drops a row that lacks a required value without saying so. The result then lacked the shade of that tree or building. Now the message names the row and what is missing. Blank rows are skipped | Developer |

### 30 December 2026: publishing

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D103 | slevasse maintains the Swedish rule file (answers Q5) | EC-12 asks for a named person | Owner |
| D104 | Commits carry GitHub's no-reply address. The 26 commits made before the first push were rewritten, so their IDs changed | The repository is public, and GitHub refused a push that would show a private address. Nothing had been published, so nobody was affected | Owner |
| D105 | The Windows start script clears `PSModulePath` before it runs the uv installer | The script failed on GitHub's Windows computer. Windows PowerShell inherited the module path of PowerShell 7, and then could not run `Get-ExecutionPolicy`, which the installer needs. With this change the script passes there | Developer |

### 30 December 2026: planning step 5

The owner asked for changes after trying the tool. They are in the specification as 16 new requirements and a changed VI-5, and planned as Tasks 26 to 37. The owner approved the plan the same day.

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D106 | Everything except importing 3D files (IN-23) comes before the first release. The test with five people (UX-6) waits until it is done | The roof step changes, so testing earlier would mean testing twice | Owner |
| D107 | Roofs and obstacles are drawn on the map, with the Plotly 3D view beside it following each change. Replaces D93, and D45 stays | Less new code than one editor in 3D. Importing 3D files later will need another 3D view, because Plotly cannot pick faces | Owner |
| D108 | Complex roofs are put together from rectangular parts with a flat, single-slope, gable or hip roof | Quick to use, and slopes always meet. Roofs that do not fit this can still be entered as loose surfaces | Owner |
| D109 | Error bars show the lowest and highest weather year by default, and 1, 2 or 3 standard deviations on request, cut off at zero | In the Stockholm example, December is 121 kWh on average and 46 to 199 kWh in 19 real years. Three standard deviations give -4 to 245 kWh | Owner |
| D110 | VI-5 becomes a **Must** and covers the map instead of the 3D view | The owner found the tables hard to use, and D107 puts the editing on the map | Developer |
| D111 | Energy-only is a setting of the project, and keeps values that were entered for a verdict | A saved project then opens the way it was used, and switching loses nothing | Developer |
| D112 | Sunlight received is counted on the full panel area. The loss plot keeps starting at rated power, but gets a correct name | Today "Sunlight on the panels" is 10,810 kWh in the Stockholm example, while 48,863 kWh really reaches them. The production figures are not affected | Developer |
| D113 | Error bars go on a new plot of the long weather record, not on the plot of used, sold and bought power | That plot follows a single year hour by hour, so it has no spread of its own | Developer |
| D114 | Terrain comes from Copernicus GLO-30, and the horizon is calculated here. PVGIS becomes the second source. Adds rasterio (BSD) as a dependency | Works without an account and without PVGIS. In a trial, a horizon out to 60 km took about 3 seconds, and cells of 240 m instead of 90 m beyond 5.5 km changed the average by 0.07°. Lantmäteriet's 1 m data has to be ordered with an account, and covers Sweden only | Developer |
| D115 | Terrain closer than 100 m is left out of the horizon | The data includes buildings. In central Stockholm it otherwise gives a false hill of 6.8° instead of 3.3°. Nearby buildings and trees are drawn by the user | Developer |
| D116 | The ground near the house is drawn as an even slope fitted to the terrain. Heights of objects follow it only when the user presses a button | Cells of 30 m cannot show a garden, and include roofs and trees. Silent changes in height would change the shade | Developer |
| D117 | The site origin is the chosen place on the map. If the place is moved, the whole drawing moves with it | One fixed link between map and drawing. Before, the origin was any point the user had in mind (D18) | Developer |
| D118 | Saving elsewhere uses the computer's own folder window, or a typed path. It is switched off when the tool answers other computers | A visitor must not be able to browse or write to the disk of the computer that runs the tool | Developer |
| D119 | Building outlines come from OpenStreetMap, only when the user presses a button | Coordinates leave the computer only on request, and the service is free and shared | Developer |
| D120 | Nothing is built for solar thermal yet, except that sunlight per surface becomes a result of its own (PR-9) | The owner wants PV to work first | Owner |
| D121 | The map also shows which way panels face, the direction of the sun, and the shadows at a chosen time (UX-10). The 3D view beside it shows the same moment | The owner wants the map to prove that shade will be applied correctly, not only to show outlines | Owner |
| D122 | Step 5 is built on the branch `step-5`, with one commit per task and one independent review at the end | The owner chose one review for the whole step. `main` stays as published until the owner has seen the result | Owner |

### 30 December 2026: step 5, energy-only runs

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D123 | Asking for a verdict on an energy-only project, on the command line, gives a verdict if the values for it are there | The command says clearly what is wanted | Developer |
| D124 | If one of the compared projects is energy-only, only energy is compared, and the page says so | A verdict cannot be put beside a project without costs | Developer |
| D125 | The CSV file of `run` gets two more columns at the end: sunlight on the panels before and after shade | They belong to the result (PR-9). Programs that read the first three columns are not affected | Developer |

### 30 December 2026: step 5, visible spread

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D126 | The choice of spread belongs to the browser session, not to the project | It changes how a result is shown, not the result, so the result must not be marked as old | Developer |
| D127 | The limits of a year come from whole years, not from adding the limits of the months | The darkest January and the darkest July seldom come in the same year, so adding them would exaggerate | Developer |

### 30 December 2026: step 5, saving

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D128 | Saving over any existing file asks first, unless the project came from that file | The plan asked only about files with another project. A new project under the default name silently replaced the old one of that name | Developer |
| D129 | Renaming a project and saving it makes a new file | It worked this way before, and people may count on it to keep the old version | Developer |
| D130 | The chosen folder is used for saving, opening and comparing | One current folder is easier to follow than one for each | Developer |

### 30 December 2026: step 5, help with ENTSO-E

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D131 | The four steps come from search results that agree with each other. The page says that the official instructions go first | ENTSO-E's help page refuses automatic reading. Someone must compare the steps with it before release | Developer |
| D132 | A token stored on the computer as `ENTSOE_TOKEN` is used in the interface too, unless another is typed | The command line works this way, and the token does not have to be pasted each time. It is still never written to a file (D84) | Developer |

### 30 December 2026: step 5, terrain without PVGIS

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D133 | The licence of Copernicus WorldDEM-30 allows everyone to use, adapt and share the data, free and without a time limit. The required credit line is in the README, the interface and the report | Read in full at its source on 30 December 2026. Produced using copernicus worlddem-30 © dlr e.v. 2010-2014 and © airbus defence and space gmbh 2014-2018 provided under copernicus by the european union and esa; all rights reserved. The README also carries the required sentence about liability | Developer |
| D134 | The horizon is the average of seven rays for each of 48 directions, not the highest point within the direction | The highest point makes narrow peaks fill 7.5°. At Chamonix it gave an average of 19.9° instead of 19.0°, so it overstated the shade | Developer |
| D135 | A missing tile counts as sea, except the tile with the site itself. Then the tool stops with a message | The free data has no tiles for some land, such as Armenia. A house is never in the sea, so a silent flat horizon would be wrong there | Developer |
| D136 | The terrain setting has three choices: Copernicus, PVGIS or none. After a failure, the tool offers the other source as well as going on without | Neither service is always up. The two can also be compared this way | Developer |
| D137 | Failures with the terrain are now translated in full | The Swedish interface showed them in English | Developer |
| D138 | The tool reads the elevation files with about 60 lines of its own code, instead of the package rasterio that D114 chose | A trial of the container showed that rasterio needs a system library that small Linux systems lack, and its files do not install on macOS 13, nor on Intel Macs with macOS 14. The tool would not have started there at all. All tiles have one simple layout. On four real tiles, the cells are identical to those from GDAL. It also saves a download of 40 MB | Developer |

### 30 December 2026: step 5, house parts

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D139 | Panels on a house part stand 5 cm out from the roof | The rays then start outside the roof, and the drawing shows the panels clearly on top | Developer |
| D140 | Panels on a sloping face always lie on the roof. Free-standing rows are only possible on a flat roof, where they keep their own pitch and direction and are centred | Racks on a sloping roof are rare, and one simple rule is easier to understand | Developer |
| D141 | Values that follow from the house are marked "from the house" as their source. The direction suggestion skips such surfaces | The user cannot change them one by one. Suggesting that the house should be turned helps nobody | Developer |
| D142 | Filling a face keeps to full rows of equal length, and tries eight starting heights within a row | Matches how the panels are drawn and counted. On faces cut by another part, a hand-made layout may hold more | Developer |

### 30 December 2026: step 5, map editor

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D143 | The map editor uses Leaflet 1.9.4 with about 400 lines of our own code, instead of the add-on Leaflet-Geoman that the plan named | The add-on works in degrees on the screen, so rectangles would change size a little each time. Its tools also do not fit inside a Streamlit component. In the trial, in Chromium and Firefox, sizes stayed exact, a change arrived after 0.1 seconds, and the map kept its place | Developer |
| D144 | The map in the browser only reports corners. Python decides what a change means, and ignores one that was made on an older drawing | The project in the session stays the only copy, and the meaning can be tested without a browser | Developer |
| D145 | A shape whose outline crosses itself is refused on the map, but still accepted from a file | The 3D view cannot fill it. Old files must keep loading | Developer |
| D146 | The shadows on the map show the ground only, as if it were flat at the height of the house. With the sun under 3°, they are drawn as at 3° | Shadows would otherwise reach across the whole map. A test compares them with the calculation on 4000 random points: they are the same for buildings, shapes and house parts. A drawn tree crown has corners, so a few points along its edge differ | Developer |
| D147 | The browser tests run in their own job on GitHub, in Chromium and Firefox, and are skipped where no such browser is installed | Most people who run the tests have no need for a second browser | Developer |

### 30 December 2026: step 5, live 3D beside the map

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D148 | The live 3D view is a small component of our own that uses the Plotly script inside the installed `plotly` package | Streamlit makes its own chart anew after every change, so the view jumped back each time. Now the camera stays where the user turned it. The script is sent once per visit, and nothing new has to be shipped | Developer |
| D149 | In the step Size, the numbers of panels come first, and the fields of the selected object after them | The panels are what this step is about | Developer |
| D150 | The first panels on a drawn house replace the empty surface of a new project. Panels that the user has moved stay there when the number changes, unless Fill is pressed | Otherwise a surface without panels would block the calculation, and a number would undo the user's work | Developer |
| D151 | The choice between pictures and drawing disappears once a house is drawn | Direction and pitch then come from the house, and two ways at once would contradict each other | Developer |
| D152 | Racks on a flat roof start with a pitch of 15°, 2.5 m between rows, and the side of the house nearest to south (or north, on the southern half of the globe) | Common values, marked as defaults and easy to change | Developer |
| D153 | Impossible values in the fields of a drawn object are refused, and the old ones stay | The map and the 3D view can then always be drawn | Developer |
| D154 | A project file without electricity use or cost gets empty ones when it is opened in the interface, and the day view in 3D no longer needs them | The interface stopped with an error on such files, among them two of the shipped examples | Developer |

### 30 December 2026: step 5, terrain in 3D

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D155 | The slope near the house comes from the heights between 30 and 150 m away. Heights far off the slope count for little | The heights include roofs and trees. In a test with a seventh of the cells 10 m too high, the slope is still right within half a percent | Developer |
| D156 | Shadows on the map also follow the slope. This replaces what D146 says about flat ground | The map and the 3D view must show the same | Developer |
| D157 | The landscape is a view of its own under Site and shade, and not in the steps Roof and Size | There the user works within metres of the house, where the slope is what can be seen | Developer |
| D158 | The heights for the drawing always come from Copernicus, also when the horizon comes from PVGIS. With terrain switched off, nothing is loaded and the ground is flat | PVGIS gives only a horizon, no heights | Developer |
| D159 | Heights that were set from the terrain can be put back as long as the project is open. Those that the user has changed since then stay | The button may change many objects at once | Developer |

### 30 December 2026: step 5, building outlines

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D160 | Outlines come from the public Overpass server, are kept on the computer, and are asked for once per place | The server is free and shared | Developer |
| D161 | A height in OpenStreetMap counts up to the ridge, and a number of floors up to where the roof begins, at 3 m per floor | This is how OpenStreetMap defines the two. Without either, a house gets walls of 3 m and a neighbour 5 m, marked as defaults | Developer |
| D162 | The outlines are not saved in the project. Only what the user says is "My house" or "A neighbour" is | The project file should hold only what matters for the result | Developer |
| D163 | With a drawn house but no panels, the tool asks only for the number of panels | Direction and pitch come from the house | Developer |

### 30 December 2026: step 5, guides and checks

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D164 | The 3D view is announced as a group with a name, and not as an image | It holds buttons, which an image may not. The accessibility check found this | Developer |
| D165 | The Help page credits Copernicus, Overpass and Leaflet | D133 promised the credit line for the terrain in the interface, but it only appeared with a result | Developer |
| D166 | The speeds were measured on a desktop, and are accepted for an ordinary laptop | They are far below the limits: 0.6 of 30 seconds, and 0.3 of 1 second | Developer |
| D167 | The keyboard walk through the step Roof is a test in a real browser | Otherwise a later change could break it unseen | Developer |

### 30 December 2026: step 5, the drawing stays here

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D168 | Plotly's button "Share chart…" is switched off in every 3D view, also in the file from the command line | It uploads the whole drawing to Plotly's cloud. It asks first, but only coordinates and dates may leave the computer (QU-7) | Developer |

### 30 December 2026: step 5, after the independent review

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D169 | Long shadows in 3D are cut off at the edge of the view by Plotly, and are no longer squeezed into it | Squeezing bent them, so at a low sun they pointed up to 20° wrong. The map and the calculation were right | Developer |
| D170 | The map and the 3D view show only shadows that the calculation counts. A roof that is not drawn as a house part, and panels that lie on a roof or on the ground, cast none. Free-standing rows on a drawn flat roof now do | The owner uses these views to check the shading. Counting the shade of roofs that are not drawn would have changed old results. This replaces the part about houses in older decisions on the 3D view | Developer |
| D171 | One test compares the map, the 3D view and the calculation on the same 6000 points, with every kind of object and a low sun | The older test left out surfaces and looked only at the map, so it missed both faults above | Developer |
| D172 | Panels of their own that end up inside a drawn house give a warning, and can be removed with one press in the step Size | They were counted, but got almost no light, so the verdict was wrong without a word. They are not removed by themselves, because the user entered them | Developer |
| D173 | An event from the map tells how many objects the user saw. If there are fewer now, it is ignored, unless it adds something. A click waits until the last change is answered | After a removal the numbers move up, so a quick click or drag could hit the next object, or push the removal out. This adds to the revision number | Developer |
| D174 | Saving writes to exactly the file that was opened, through a temporary file with a random name | Two files whose names differ only in a space, or a file ending in .tmp, could be lost | Developer |
| D175 | Only the standard folder is created when saving. A chosen folder that is gone gives a message, and an empty folder name is refused | The folder may be on a memory stick, and the project would land somewhere else unnoticed | Developer |
| D176 | Impossible values for panels on a house are refused like those of house parts, and racks need a pitch | An empty pitch stopped the step Size with an error that could not be repaired there | Developer |
| D177 | Names cannot load pictures from the web | Streamlit reads its texts as Markdown, so a project file from someone else could make the browser contact another site (QU-7) | Developer |
| D178 | Each side of a house part keeps one group of panels. A side that is split by a wing is drawn as two parts | This works today and keeps the choice simple. It is explained in the user guide | Developer |

### 30 December 2026: findings after step 5

These were reported to the owner at the end of step 5. Findings that were fixed are D169 to D178. The ones below are still open.

| No. | Finding | What it means for the user | What happens with it |
| --- | --- | --- | --- |
| F1 | Undoing **Set heights from the terrain** misses objects that were added between two presses | Their old height does not come back | Fixed in Task 41 |
| F2 | Damaged or hand-edited project files can still stop the step Roof, or the list of projects, with an error | An error text instead of an explanation | Open |
| F3 | Very large roofs are slow. 100 × 100 m sends 23 MB for each change. 400 × 400 m, typed by mistake, takes 8 seconds and 2.8 GB of memory | The page seems to hang | Open |
| F4 | Outlines from OpenStreetMap without an area give an error, or a house 0 m wide | Rare. The user has to draw the house | Fixed in Task 43 |
| F5 | Outlines of buildings that consist of several pieces are skipped without a message | A few large buildings are missing | Fixed in Task 43 |
| F6 | Missing terrain just across a border counts as sea | Hills there are not seen | Open |
| F7 | The height of the ground at the house may include the house or trees, because the cells are 30 m wide | Hills look slightly lower | Open |
| F8 | If two browser tabs save the same project, the last one wins | Changes in the first tab are lost | Open |

### 30 December 2026: findings at the mountain test site

The owner gave a place in the French Alps, near 45.51, 6.92, to test the horizon and steep ground. Measured there, with the real data:

| No. | Finding | Measured | What happens with it |
| --- | --- | --- | --- |
| F9 | The question to OpenStreetMap asks for a short form that never holds the pieces of a building. So F5 concerns every such building, not only unusual ones | None of the 212 buildings at this site is stored that way | Fixed in Task 43 |
| F10 | Shadows are drawn while the sun is behind the mountains. The calculation is right: it gives no direct light then. The views only know the horizon after a calculation, and even then draw the shadows of objects | On 21 June the sun rises at 6:00, but clears the mountains at 8:45. It is behind them again from 18:15, three hours before sunset | Fixed in Task 40 |
| F11 | The horizon already reaches 60 km. Only the picture of the landscape stops at 5 km | Here, the land beyond 5 km changes the horizon by at most 0.35°, and the land beyond 20 km by nothing | The distance is a setting since Task 39 |
| F12 | Buildings float, for two reasons. The height is taken at one corner of the outline, and the drawing lengthens the walls only where the ground lies below the ground at the house | 4.7 m of air under one corner of a building | Fixed in Task 41 |
| F13 | The even slope that the ground is drawn with fits only near the house | At 100 m it is up to 12 m off, at 300 m up to 79 m, and at 500 m up to 284 m | Fixed in Task 41 |
| F14 | Many buildings make the calculation slow, also when they change nothing | One weather year takes 0.7 seconds with none, 5 with 84, and 9 with 212. The result was the same for all three, because the mountains stand higher | Fixed in Task 38 |
| F15 | The satellite heights contain only a part of the trees | At 555 forest edges here, the ground rises by 1.7 m in the middle case, and at 106 edges in a Swedish forest by 2.1 m, with a wide spread. So a forest may stand up to a few metres too high | Accepted, and explained in the guide |
| F16 | Plotly leaves out thin triangles, so roofs and shadows of buildings with many corners had holes | Seen on 4 of 5 buildings at this site | Fixed in Task 41 |
| F17 | On real ground, 206 buildings and 15 forests made the views slow | The map took 4.2 seconds to prepare, and the day view 7.5 seconds and 20 MB. Now 0.5 seconds, and about 4 seconds and 14.5 MB. One time of the day in 3D takes 0.25 seconds, and one weather year about 5 seconds, against 0.8 for the house alone | Fixed in Task 46, except that the day view is still large |
| F18 | On a slow computer, quick changes on the map were lost | With an answer after 0.6 seconds, 12 quick steps with the arrow keys moved a house 8 m instead of 12. After moving three buildings in a row, the middle one jumped back. Already so in step 5 | Fixed in Task 47 |
| F19 | The map in the step Roof was built anew when the terrain arrived, about 2 seconds after opening | The line about the hours of sun, new in step 6, pushed it aside. A chosen tool, corners drawn so far and the zoom were lost | Fixed in Task 47 |
| F20 | A house drawn after the forests were created stood inside the trees | In the order that the page itself leads to, half of the roof lay in the forest, and the yearly energy fell from 638 to 302 kWh. Found by the independent review | Fixed in Task 47 |
| F21 | "Create all buildings" could cover the user's own house | OpenStreetMap often has one outline for a whole row of houses. The energy fell from 1792 to 16 kWh. Found by the independent review | Fixed in Task 47 |
| F22 | On real ground, a part of the shadows in 3D lay under the drawn ground | 10% of the shaded points with buildings out to 120 m, and 53% out to 450 m, up to 1.15 m deep. The calculation and the map were right. Found by the independent review | Fixed in Task 47: under 1% |
| F23 | A forest that is created in two steps with different distances counts as two where the pieces meet | 476 instead of 510 kWh a year in one example, 7% less. Remove the created forests before choosing a larger distance. Found by the independent review | Fixed in Task 48: where two pieces meet, the metres add up. Only where they overlap, trees count twice |
| F24 | Pressing "Apply" under the table of obstacles marks all values as the user's own | Guessed heights then look known, and objects no longer follow the terrain when they are moved. Older than this step. Found by the independent review | Open |
| F25 | After the place is changed, objects keep the ground heights of the old place | Until "Set heights from the terrain" is pressed. Found by the independent review | Open |
| F26 | A building of unknown height that grew on steep ground does not shrink again on flat ground | 10.3 m instead of 6.6 m after moving it there and back. Found by the independent review | Open |
| F27 | In polar night, the page says that the sun does not rise above the mountains, also on flat land | 21 December at 69.65° N. Only the words are wrong. Found by the independent review | Open |
| F28 | Underground buildings, and those marked as "no building", are created like others | Their tags are not looked at. Found by the independent review | Open |
| F29 | The note that forests got 20 m does not say how many | D227 promised a number for the unknown kind of tree, which it gives, but not for the height. Found by the independent review | Open |
| F30 | The size of an answer from OpenStreetMap has no limit | A large forest comes whole before it is cut. Not measured. Found by the independent review | Open |

### 31 December 2026: light through forests, and other sources of prices

| No. | Finding | Why it matters | Status |
| --- | --- | --- | --- |
| F31 | The fixed share of light through a forest (D215) gives too much shade behind thin strips of trees, and probably where the sun only just passes through the treetops | Example on flat ground at 59° N: trees 20 m high, 15 m south of a panel 6 m up, sun from a clear sky, sky light left out. With the fixed share, 66% of the direct sunlight is left whether the forest is 10 or 300 m deep. With light lost by distance, 86% is left for 10 m and 78% for 100 m or more. This assumes that 45% is left after 10 m in leaf and 78% when bare, chosen to match D215 at 40 m. Half or one and a half times that loss moves the result by about 5 points. Not compared with measurements | Fixed in Tasks 48 and 49. The loss for each metre is still an assumption |
| F32 | elprisetjustnu.se gives spot prices without an account or token | Without VAT, in SEK and EUR, for SE1 to SE4. The site promises prices from 1 November 2022, by the quarter since 1 October 2025. All 365 days of 2025 for SE3 came in 1.1 seconds, with no hour missing. The site allows any use and sets no limit, but promises no uptime. Its prices come from ENTSO-E, so OS-6 still applies: do not ship them with the tool | Used from Task 50 on |
| F33 | Svenska kraftnät has spot prices in its new data service, without a token and under CC BY 4.0, but they stop on 1 July 2026 | From 2020, in EUR only. For SE3, 214 hours of 2025 are missing. In the 8546 hours of 2025 that both have, 99.3% agree with elprisetjustnu.se within 0.02 EUR/MWh. The service says that it is working on the problem | Open: not suitable as the main source now |
| F34 | One price year is a fragile basis for the value of solar power | Average price weighted by the sun on a south roof in Stockholm, in 2023, 2024 and 2025: SE3 51, 29 and 34 öre per kWh, SE1 41, 23 and 14, SE4 66, 40 and 43. The tool uses only 2025. An average price for every hour of the year gives nearly the same value (39 instead of 38 öre in SE3), but leaves only 1.8% of the solar energy in hours with a negative price instead of 9.5%, and makes the daily price swings 14% smaller | Fixed in Task 51 |
| F35 | elprisetjustnu.se gives one step a wrong end on the day that the clock is set back | Four quarters of 2025 came twice when the ends were used. All starts from 1 November 2022 to 30 December 2026 are right, checked for SE3 | Fixed in Task 50: only the starts are used |
| F36 | A price site that never answers keeps the user waiting for about 4 minutes, and Cancel does not help | Simulated by the reviewer. Each try waits 60 seconds | Open, small |
| F37 | The error for a price file that is too short does not say that an earlier last year would work | Seen with a file from January 2024 to February 2025 | Open, small |
| F38 | A price file with a hole in an earlier year stops the calculation instead of using fewer years | The error is clear and names the day | Open, small |
| F39 | A project without a price zone can be calculated with market prices, and then fails with a clear error | The zone follows from the place, so it is empty only outside Sweden or if the user removes it | Open, small |
| F40 | The page Compare offers no way around when prices cannot be had | It shows the error | Open, small |
| F41 | The 3D view under "Site and shade" went back to its first camera position when the time or the date changed (reported by the owner) | Streamlit's own chart got a new identity for every day. Plotly also stores the camera only in the layout of its first drawing, and only when the mouse is let go inside the picture, so any later drawing lost it | Fixed (D274, D275) |
| F42 | Terrain that arrived while a picture was being drawn was not used until the next click. The picture stayed flat, and the landscape could not be chosen | The page looked only for terrain that was still loading after the drawing. Found because a new browser test failed once in Firefox | Fixed (D276) |
| F43 | The browser tests failed on GitHub in Firefox, and passed in Chromium | GitHub's computers have no graphics card. Firefox without a window then has no WebGL, so nothing is drawn in 3D. Repeated in a container with Ubuntu 24.04. The tool itself is not affected | Fixed (D277) |
| F44 | In the view **Landscape**, a ridge narrower than one step of the net (2% of the distance shown) looks lower, and its shadow shorter. A made-up ridge one point wide, 200 m high, threw a shadow of 600 m in place of 1,134 m | The land is read at points between those of the net, which cuts off a sharp top. Found because an example in the documentation did not agree with the calculation by hand. The heights are averages over 90 m, so real ridges are wider. The energy is not affected: it uses the horizon | Left as it is, and described on the page about hills and mountains |
| F45 | With the strategy that follows prices, a battery can be empty before the most expensive hours. On a made-up day with a cheap night and four expensive hours in the evening, a home that uses 0.5 kWh an hour saves 1.58 with the plan, and 3.58 would be possible | `plan_battery` keeps energy only if there are enough more expensive hours to empty the *whole* battery. Found by working out an example for the documentation by hand. The strategy is off by default, and it shows too little saving, never too much | **Open.** Described on the page about the battery. A better plan changes results, so the owner decides |
| F46 | One test would have failed from 1 January 2027, and 12 others as soon as the default price year is moved to 2026 | They used fixed years where the tool uses today's date or the default. Found by trying the yearly update in a copy, and by running the tests as if it were 2027 and 2028 | Fixed. The tests now pass on both dates, and with either year |
| F47 | A new kind of obstacle could be calculated and saved while the map and the list of inputs stopped with an error, and no test noticed | Found by adding a round tower in a copy | Fixed with a test that names the place that was forgotten. The tool itself was not affected |
| F48 | When the inverter is replaced shortly before the payback time, the label with the payback time lay across the line in "When does it pay for itself?" | Seen in a picture for the documentation | Fixed. From the middle of the plot on, the label stands above the line, where there is room |
| F49 | In the example with the mountain house, the barn was sunk into the slope and the house stood on air | Seen in a picture for the documentation. The file had no heights, and the ground falls by nearly 40% there | Fixed in the example, with the heights that **Set heights from the terrain** gives. The tool was right |
| F50 | On Windows, the folder for downloads contained the folder with the projects, and the guide said that downloads can be deleted at any time. Whoever did so would have deleted all saved projects | Found by the independent review of the documentation. Read in the code, not tried on Windows | Fixed with D301 |
| F51 | The documentation had two wrong statements about the calculation: that panels which do not fit are refused (the tool only warns, and still counts them), and one formula for the price with a fixed contract that adds VAT and the fee twice | Found by the independent review, by running the code | Fixed. The formula now has its own example, which is tested |
| F52 | The guide said that the weakest panel of the example is worth SEK 280 a year. It is SEK 175, because most of what it gives is sold. The test used the same wrong average, so it agreed | Found by the independent review | Fixed. The test now calculates the house with and without the panel |
| F53 | `python -m pytest` failed for everybody who had followed "Your first change", because the test of that page could not make the change a second time | Found by the independent review, which followed the page | Fixed with D302 |
| F54 | The browser test `test_the_camera_stays_when_the_date_moves[near]` failed once in Chromium | One failure in the final run. It passed 31 times after that, 4 of them under the same load, and in Firefox. The details of the failure were lost, so the cause is not known. The code of the 3D view has not changed since the camera was corrected | Open. If it fails again, keep the output |
| F55 | `test_every_module_is_in_the_list` failed on Windows, in the first run on GitHub after `documentation` was pushed | The test wrote the path of a module with the separator of the computer, and the page has `/`. The tool itself is not affected. GitHub shows the output only after signing in, so the cause was found by running the new tests here with paths written as on Windows: this one failed, and no other | Fixed in the test. The next run on Windows has to confirm it |

### 30 December 2026: planning step 6

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D179 | While the sun is behind the mountains, everything at the house is in shade, and the landscape shows the shadows of the mountains with a time slider | Both show where the light goes, at two scales | Owner |
| D180 | The landscape shows 5, 10 or 20 km. The distance for the horizon is a setting of its own, from 1 to 100 km, and starts at 60 km as before | A larger picture shows less detail, but the horizon needs both near and far land | Owner for the landscape, developer for the limits |
| D181 | When all buildings are created, the one at the centre stays an outline until the user says that it is the house or a neighbour | As an obstacle it would shade the user's own panels | Owner |
| D182 | The exact place of the mountain test site stays out of the repository. Documents and tests use 45.51, 6.92 | The repository is public, and a push cannot be taken back | Owner |
| D183 | Add shapely (BSD-3-Clause) for cutting and joining outlines | Forests in OpenStreetMap come in pieces, with clearings, and reach for kilometres. Own code for this would be long and easy to get wrong | Developer |
| D184 | Step 6 is built on its own branch on top of step 5, in one session, with an independent review at the end | The same way of working as the owner chose for step 5 | Developer |

### 30 December 2026: step 6, many buildings

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D185 | An obstacle that lies wholly behind the mountains, or below the panels, is left out of the shade calculation, with a margin of 2° | It changes nothing there. Tests compare the result with the plain calculation, and every number is the same. With 212 buildings at the mountain site, a weather year takes 2.2 seconds instead of 9.3, and 19 years take 9. On flat land with the same buildings it is 5.3 and 26 seconds | Developer |
| D186 | With more than 30 objects, those that look the same are drawn as one in 3D, and names on the map show only on hover or when selected. Shadows of equal strength are always drawn as one | 200 separate drawings make the browser slow, and 200 names hide the map. Pointing at an object still shows its name | Developer |
| D187 | The map opens at the house and what lies within 60 m of it | With buildings out to 500 m, the house would be a dot | Developer |

### 30 December 2026: step 6, horizon

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D188 | The distance for the horizon belongs to the project, like the heights that the user writes. 60 km is the default, so old projects give the same numbers | The result depends on it, and a rerun must give the same result (QU-5) | Developer |
| D189 | The far heights are kept on the computer: one file out to 60 km for all distances up to that, and one out to 100 km for the others | They were only used once before. Now the landscape needs them too, and a new distance needs no new download | Developer |
| D190 | The views load the horizon together with the ground, before the first calculation. If it comes from PVGIS and PVGIS does not answer, the page says that mountains are missing, and the ground is still drawn | The views knew the horizon only after a calculation (F10), and flat land must not be mistaken for the truth | Developer |
| D191 | The page says how high the mountains stand, and how much the outer half of the distance adds | So the user can see whether a longer distance matters. At the test site, the land beyond 30 km adds nothing | Developer |
| D192 | The tests use a stored cut of the Copernicus heights around 45.51, 6.92: 5.5 km in cells of 30 m, and 20 km in cells of 240 m | The licence allows it with the credit line, which stands beside the code that reads it. The place has 38% slope and mountains up to 36° all around | Developer |

### 30 December 2026: step 6, sun behind the mountains

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D193 | While the sun is behind the mountains, the ground and the panels in 3D and the map are drawn in shade, and nothing throws a shadow of its own. The map and the page say why | The calculation gives no direct light then. All use one rule, so they cannot disagree (D170) | Developer |
| D194 | The page tells from when to when the sun reaches the house on the chosen day, over the mountains. Buildings and trees do not count there | It is the first thing to know at a mountain site, and otherwise takes trying out many times. Each panel has its own hours of shade from buildings, so one line could not tell them | Developer |

### 30 December 2026: step 6, real ground

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D195 | The ground is an even slope out to 60 m, and has its real shape from 150 m, as an average over 90 m. In between, the two are blended. It is known out to 1.5 km | Cells of 30 m cannot show a garden, but farther out the slope was up to 284 m wrong (F13). This replaces D116 for the ground beyond the garden | Developer |
| D196 | Everything stands at the lowest ground under its whole outline. House parts that touch share one level. What stands on the house, such as a chimney, stays there | Nothing can float, and heights in OpenStreetMap count from there too. A wing on its own level would tear the roof apart | Developer |
| D197 | If the height of a building is only a default, it grows until it rises 3 m above the highest ground under it. The walls of a house rise 2 m | On steep ground, a building of 5 m would otherwise vanish in the slope. The value stays marked as a default | Developer |
| D198 | New objects stand on the ground from the start, and a height from the terrain follows when an object is moved. Heights that the user typed never change by themselves | The owner asked that buildings always reach the ground. A new object has no older height that could change unnoticed. This replaces the rest of D116 | Developer |
| D199 | On uneven ground, each point of a shadow follows its own ray to the ground. The map and the 3D view then differ from the calculation in at most 4% of the shaded points, checked with 40,000 points in the valley | A shadow bends over hills, and the map and the 3D view draw it with straight pieces | Developer |
| D200 | The drawn walls reach the ground also where the user typed a height that leaves a gap. The shadow follows the calculation, which counts from the typed height | The drawing should look right, but must not show shade that is not counted (D170) | Developer |
| D201 | On a large site, the 3D view starts near the house | With buildings 500 m away, the house would be a dot | Developer |

### 30 December 2026: the landscape in step 6 (Task 42)

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D202 | The landscape is one surface of 101 × 101 points for 5, 10 or 20 km to each side. The points stand 100, 200 or 400 m apart. Heights are metres above sea level | The owner asked for heights above sea level and chose the three distances. The same number of points keeps every choice equally fast | Developer |
| D203 | Contour lines have an even step between 5 and 500 m, chosen so that there are at most 30. Every fourth or fifth line is thicker and has its height written on it in up to eight directions from the house | More lines run together on steep land. Below 5 m, the satellite heights are not exact enough | Developer |
| D204 | The shadows of the mountains are found by following rays over the land, not from the horizon of the house. At the house, both agree for every quarter of an hour of three days, except when the sun is within 1.5° of the ridge | The horizon only holds at the house. Mountains outside the picture count too, out to the distance that the user chose for the horizon | Developer |
| D205 | The curve of the earth is counted from the house. Far from it, the sun stands up to 0.2° differently, which is not counted | At 20 km this moves a shadow by a few metres at noon, much less than one cell | Developer |
| D206 | One day of the landscape is about 1.1 MB, and it is drawn in 0.3 s. Only the colours of the land and the place of the sun change during playback | The limit was 4 MB | Developer |

### 30 December 2026: all buildings within a distance (Task 43)

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D207 | One distance, 50 to 500 m, holds for showing the buildings and for creating them. The start value is 100 m, as before | Two distances side by side would be hard to tell apart | Developer |
| D208 | At most 300 buildings are created in one step, the nearest first, and the page says how many were left out | The views stay fast with 200 and usable with 300. The farthest give the least shade | Developer |
| D209 | An outline is skipped if more than half of it lies on what is drawn already | Pressing the button twice, or with a larger distance, then only adds what is missing | Developer |
| D210 | Instead of an undo that ends with the next change, a button removes everything that was created, also after other changes | The plan said undo until something else changes. But the next step is to say which building is the own house, and after that nobody wants to remove 200 buildings by hand | Developer |
| D211 | Without a drawn house, the building at the centre, or the nearest within 20 m, is not created. It stays an outline that is already selected, with the question what it is | The owner chose this. Panels on a roof that also counts as an obstacle would lie in its shade | Developer |
| D212 | Creating waits up to a minute for the terrain, if it is still loading | Otherwise the buildings would stand on flat ground, which is what the owner complained about | Developer |
| D213 | An outline that crosses itself becomes its largest part, and one under 1 m² is left out | Both gave an error or a house 0 m wide (F4) | Developer |

### 30 December 2026: forests in the calculation (Task 44)

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D214 | A forest is solid from the ground to its top, which follows the ground at the height that the user gives. Light under the crowns is not counted | From the side, a forest is dark down to the ground because of its edge and undergrowth. The user can draw single trees where that matters | Developer |
| D215 | Light through a forest: as through two crowns in a row, so 4% in leaf, 36% bare and 1% for evergreens. Light that crosses the same forest twice loses its share once | No measured value fits every forest. One crown would be too light, and counting every tree on the way would give nearly nothing. The user can change it | Developer |
| D216 | The top is tested where the outline is crossed, and on uneven ground also every 5 m or 2% of the distance | The highest point as seen from the panels is nearly always at the edge. Tests compare with steps of half a metre: at most 0.35° apart | Developer |
| D217 | With more than 360 directions, a forest is seen in whole degrees | A weather record has tens of thousands of directions of the sun. Half a degree is 4 m at 500 m, less than the outline is known | Developer |
| D218 | The ground is only loaded for the calculation if there is a forest, always from Copernicus, and never if the terrain is left out | Projects without forests give the same numbers as before and need no more downloads. PVGIS has no ground heights | Developer |
| D219 | The report and the command line write out at most 12 corners, and otherwise how many there are | A forest can have hundreds. The project file holds them all | Developer |

### 30 December 2026: forests on the map and in 3D (Task 45)

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D220 | On uneven ground, a forest is drawn in pieces of 30 m, or up to about 400 pieces for a large one, whose corners follow the ground | The ground itself is known in cells of 30 m. Smaller pieces would slow the views down without showing more | Developer |
| D221 | The map shows the shadow of a forest as one shape, with a hole where light falls into a clearing. The shade on the map, in 3D and in the calculation is compared at 20,000 points, on flat and on real ground | The owner wants to check the shading on the map (D171), so it must be the same everywhere | Developer |
| D222 | Forests lie below everything else on the map, and a forest with more than 80 corners can only be moved as a whole there | A house in a clearing must stay easy to click, and hundreds of handles would hide the map | Developer |

### 30 December 2026: forests from OpenStreetMap (Task 46)

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D223 | Forests are cut off at the chosen distance | Many forests are kilometres long. The land beyond the distance is not asked for, and it would make every view slow | Developer |
| D224 | The question to OpenStreetMap also asks which forests the place itself lies in | A house in a clearing of a large forest has no edge of it nearby, so a question about nearby edges would find nothing | Developer |
| D225 | A forest keeps 5 m away from every part of the house, and 15 m from the place itself if no house is drawn | OpenStreetMap often draws a forest straight over a small house. Without this, the panels would stand inside the trees | Developer |
| D226 | What is already drawn as a forest is not created again, and pieces under 100 m² are left out. Corners within 2 m of a straight line are dropped. At most 100 forests in one step | Pressing the button twice adds nothing, and the outlines in OpenStreetMap are not known to 2 m anyway | Developer |
| D227 | A forest of unknown kind counts as one that drops its leaves, and gets 20 m if no height is known. The page says how many are guessed | Most forests here have neither. In winter this lets in more light than evergreens would, so the page asks the user to check | Developer |
| D228 | Buildings and forests each have their own button to remove what was created | Someone may want to keep the buildings and draw the forest by hand | Developer |
| D229 | On the map, all shadows are computed in one go. In 3D, the shadow of what stands more than 150 m away follows the ground in larger pieces | Eight times faster with 200 buildings (F17). The comparison of map, 3D and calculation still holds | Developer |

### 30 December 2026: guides and checks (Task 47)

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D230 | A new example, a mountain house beside a forest, at the rounded coordinates of the test site | It shows a forest with a clearing, the distance for the horizon and a run for energy only. A test opens every example on every page | Developer |
| D231 | The walk through the owner's points was done at the exact place on the development computer, in Chromium and Firefox. Only the rounded place is published | The owner chose rounded coordinates. The outcome was the same in both browsers: 206 buildings and 15 forests in under 2 seconds each with outlines already on the computer, and no errors | Developer |
| D232 | Changes made on the map before the last one is answered wait in a queue, and are drawn at once. Several moves of the same object in a row count as one. Opening another site empties the queue | There was room for one change only, and the next step counted from an old place (F18). This replaces the last sentence of D173 for changes. A click that only selects still waits | Developer |
| D233 | Browser tests that fail under load are looked into, and not only repeated | Three such failures looked like an overloaded computer, and two causes were faults in the tool (F18, F19) | Developer |

### 30 December 2026: after the independent review of step 6

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D234 | Around every drawn house part, 5 m are kept free of forest in the calculation, the map and the 3D view, whatever was drawn first. The forest in the project itself stays as it was | The order of the steps must not decide the result (F20). If the house moves, the forest closes again behind it. This adds to D225 | Developer |
| D235 | A building from OpenStreetMap that overlaps the user's house by more than 1 m is not created, and the page says so | Cutting the house out would need a guess about the height of the rest, right beside the panels (F21). This adds to D209 | Developer |
| D236 | What was created is remembered as it was then, until another project is opened. It is not created again after it was moved or removed by hand, and the button removes moved objects too. In a project that was opened again, moved buildings are recognised by their exact outline | The help text promises that nothing is created twice | Developer |
| D237 | What stands on a house part moves up and down with it. What stands on a roof without a drawn house keeps its height | Otherwise a chimney hung in the air or fell to the ground when heights were set. This corrects D196 | Developer |
| D238 | Panels inside a building or forest give a warning beside the map, in the result and on the command line | No sun reaches them, which is nearly always a mistake in the drawing. It catches what the other rules do not | Developer |
| D239 | While a removal on the map waits for its answer, other changes are ignored, except additions | The numbers of the objects change with the answer, so a change could hit the wrong one. This adds to D232 | Developer |
| D240 | In 3D, shadows are raised where the drawn ground would hide them. Their place does not change | The ground is drawn with flat pieces (F22) | Developer |
| D241 | With the terrain left out, the pages say that the ground is flat and mountains are missing. A forest whose clearings leave no trees is refused | The views must never look like a place without mountains, and an empty forest broke the page | Developer |

### 31 December 2026: step 7, decisions of the owner

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D242 | Light fades with the distance through a forest, with one setting: the light left after 10 m. This replaces D215 | The owner proposed it, and measurements support it (F31) | Owner |
| D243 | Prices of several real years, hour by hour, and not an average price for every hour of the year | An average hides negative prices and swings (F34) | Owner |
| D244 | A new Swedish project starts with market prices from elprisetjustnu.se. The price on the bill remains as the way out | It needs no setup, and is closer to the real value | Owner |
| D245 | Each panel shows its own energy beside the total, and all surfaces share one colour scale | The owner wants to see which panels add little, and to compare surfaces | Owner |

### 31 December 2026: light through forests (Tasks 48 and 49)

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D246 | After 10 m of forest, 45% of the light is left in leaf, 78% when bare and 32% if evergreen. After 40 m, that equals the fixed shares of before (D215) | No measured value fits every forest. The user can change it for each forest. In the example of the mountain house, the forest now takes 17% of the energy instead of 21% | Developer |
| D247 | A file from before with an own value for a forest is read as the light left after 40 m, and changed to 10 m | The field has a new name, so the meaning cannot change silently | Developer |
| D248 | For each compass direction, the way through the trees is calculated for heights 2% apart, and read in between | A weather record has too many suns for one calculation each. Compared with steps of 0.1 m along the ray, the light differs by less than 0.02. A weather year with 212 buildings and 6 forests takes 1.4 seconds | Developer |
| D249 | On the map and in 3D, the shadow of a forest has four zones that end at 100, 70, 35 and 10% of the light. Far forests and the view of a whole day have two | A smooth change would be slower and harder to compare. At 97% of 5,000 points, the drawn light is within 0.2 of the calculated light | Developer |
| D250 | In the drawing, a ray that leaves a forest and enters it again counts as two short ones. The calculation adds them up | Only the tone behind a clearing is a little too light. The edge of the shadow is right | Developer |

### 31 December 2026: prices from elprisetjustnu.se (Task 50)

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D251 | Up to 4 files are asked for at a time, and a failed one is asked for again after a second. A period is kept only when it is complete. A day without prices stops the calculation and is named | The site has one file for each day. All of 2025 for SE3 took 1.4 seconds, with 35,040 quarters and no gap. Filling a missing day would hide an error | Developer |
| D252 | A project that was saved with a price from the bill starts with that price, and all other projects in Sweden with market prices. What the user chooses holds until the tool is closed | Old projects must not change their result by themselves. The choice of data sources belongs to the session, as before | Developer |
| D253 | With a contract at a fixed price, the price on the bill is asked for also with market prices | The price in the contract is what the household pays. Market prices still decide what sold power is worth | Developer |
| D254 | If prices or the recent sunlight cannot be had, the result page offers the price on the bill, and asks for it if it is missing | A new user must reach a verdict also when a site is down (UX-4) | Developer |
| D255 | On the command line, `--market-prices` now means elprisetjustnu.se, and `--price-source entsoe` the old source | It works without a token. Nobody can have relied on the old meaning, because it was never tried with a token | Developer |

### 31 December 2026: several price years (Task 51)

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D256 | The result is the average of the last 3 full years, each matched hour by hour with its own sun. The user can choose 1 to 10. A price from the bill still uses one year | One year says little about the next (F34). An average price for each hour of the year would hide the negative hours at noon and the daily swings that a battery lives on | Owner |
| D257 | The result shows the saving and the net present value with the prices of each year. The years are not drawn at random in the simulated outcomes | The range for the growth of prices already covers a higher or lower level. Drawing the level as well would count it twice. With live prices for the Stockholm example, the net present value goes from −115,000 with 2024 to −78,600 SEK with 2023, inside the range that the growth of prices gives | Developer |
| D258 | Years without prices are left out, and the result says how many there are. The last year must have prices | A period with a hole would favour some seasons. A year that is missing silently would be misleading | Developer |
| D259 | A meter file that covers only one year is repeated in the other years with the use of the same weekday and time 52 weeks later. Where the file has the year, its own values are used | Use follows the weekday and the clock. The day moves by at most 13 days in 10 years | Developer |
| D260 | Each price year is calculated on its own, and the tables are averaged | Memory stays as before (0.85 GB with a battery). A calculation with a battery takes 4 seconds instead of 2, without the downloads | Developer |
| D261 | A price holds for up to an hour, and the shortest step in the series decides | Prices went from hours to quarters on 1 October 2025. A file with both was refused before | Developer |

### 31 December 2026: energy of each panel and one colour scale (Task 52)

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D262 | The energy of a panel is what it delivers after all losses, for an average year with new panels. All panels together equal the installation | The owner wants to compare a panel with the total. In a string, the working panels give the same, and a bypassed one gives nothing in that hour | Developer |
| D263 | Next to it stands what the installation would lose without the panel | That is the number that decides whether a panel is worth it. It differs when a weak panel holds back its string, or when the inverter cuts off the top | Developer |
| D264 | The drawing of the energy starts its colours at 0 and has the number on each panel when there is room | A scale from the weakest to the strongest panel would make a small difference look large | Developer |
| D265 | The scale for shade ends at 5, 10, 20, 30, 50 or 100%, whichever the most shaded panel of all surfaces needs. The report uses one scale for all designs in it | With fixed steps, most results have the same scale, also when they are opened one after the other | Developer |
| D266 | The weakest panel is named in one sentence. When all panels are within 2% of each other, the sentence says that | The answer to the question comes first, and the numbers after it | Developer |
| D267 | The energy of each panel is calculated in every run | It adds 0.2 seconds for 20 panels and 0.8 seconds for 80 panels over 19 years, and no memory | Developer |

### 31 December 2026: the independent review of step 7

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D268 | The project file keeps the source of its prices. Opening a project uses that source, and the command line does so too. This replaces the rule in D252 that the choice belongs to the session. Files from before still follow D252 | Found by the review: a project with a fixed contract was calculated with market prices, and after saving and opening with the price on the bill. The verdict changed from marginal to worth it without a word | Developer |
| D269 | Projects with different price sources are compared with one, market prices first, and the page names it | Otherwise a comparison would show the difference between the prices and not between the designs | Developer |
| D270 | Whatever goes wrong with the sunlight of the compared years, the price on the bill is offered. Choosing market prices turns that sunlight on again | Only a lost connection had a way around. A refusal, such as too many requests, had none | Developer |
| D271 | In the compared years, a hole of more than 48 hours stops the calculation, and the page offers the last full year. Shorter ones are filled on request from the days around, and a note says so | The button to fill gaps did nothing there. A year that is not over must not get sun from other years, because its prices belong to its own sun | Developer |
| D272 | A price file that is chosen but not loaded counts as missing | The page said that the prices came from the file, while the result used the bill | Developer |
| D273 | A forest with a value of its own from an older file gives a warning with the old and the new value, until the user enters one | The light can differ much from before in forests that are much thinner or deeper than 40 m. The change is meant, but must be seen | Developer |

### 31 December 2026: the camera stays under "Site and shade"

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D274 | "Site and shade" uses the same live view as the step Roof, now also with the frames of the time slider | Streamlit's own chart loses the camera even with a fixed identity and Plotly's own setting for it. This was tried first. The view loses Streamlit's button for full screen | Developer |
| D275 | Once the user has turned the view, the camera is read from the picture just before each drawing. It stays when the time, the date or the distance of the landscape changes, and during playback. It starts anew for another project, and when switching between the house and the landscape | The house and the landscape have different scales, so one camera does not suit both. Until the user turns the view, it follows what is drawn | Developer |
| D276 | The page is drawn again if other terrain is there after the drawing than before it | The same check covers "Site and shade" and the step Roof | Developer |
| D277 | On GitHub, Firefox runs in a window on a virtual screen | It then draws with software. Leaving out the 3D tests there would hide real faults | Developer |

### 31 December 2026: planning the documentation

| No. | Decision | Why | Decided by |
| --- | --- | --- | --- |
| D278 | The documentation is in English only for now | Every later change to a guide would otherwise be made twice | Owner |
| D279 | A website built with Sphinx, Furo and MyST from Markdown in the repository | Tried together with Zensical on the present guides. Zensical broke a list and loads fonts from Google. The [plan](PV%20viability%20estimator%20documentation%20plan.md) has the comparison | Developer, approved by the owner |
| D280 | The documentation has two parts: one for users, and one that explains how the tool works, enough for a newcomer to start contributing and for a programmer to keep it up to date | Others must be able to carry on with the tool | Owner |
| D281 | Every method of calculation is explained with examples, such as how shadows are made | The method must be possible to understand and to check | Owner |
| D282 | Every example of a method is Python on the page, which calculates the answer step by step and compares it with the tool. The tests run it | An example that is only text becomes wrong when the method changes, and nobody notices | Developer, approved by the owner |
| D283 | MathJax 3.2.2, which draws the formulas, is stored in `docs/_static/` | The site loads nothing from other servers. Version 4 fetches its letters from one | Developer |
| D284 | The drawings of methods are made by `docs/drawings.py` with the functions of the tool, and kept in the repository. A test compares them | They always show what the tool does, and can also be read on GitHub | Developer |
| D285 | The tables of the reference are filled in by `docs/generate.py` between two marks in each page, and kept in the repository. A test compares them. This replaces the plan to make them while the site is built | They can then also be read on GitHub, and it works as for the drawings | Developer |
| D286 | The limits in the table of the project file are found by trying values far too low and too high on `check_project` | The words are then the same as in the error that the user reads. A field without a description, or a limit that depends on another field, fails a test by name | Developer |
| D287 | The level of the page about shadows is right, so the other pages about methods follow it | The owner read the page and said to continue | Owner |
| D288 | Where the hand calculation and the tool differ, the page says why. The three differences so far are the end of a landscape shadow (up to two steps of the net), the way through a forest (2 cm, read from a table) and the mixed ground (4 cm, straight lines within the net) | Each was examined first. None is a fault that changes a result | Developer |
| D289 | The list of all assumptions takes its values from the code, and names the origin and the effect of each. A new number that a project starts with must be added, or a test fails | A list that is written by hand is wrong after the first change. Values that are only placeholders say so | Developer |
| D290 | The example in "Your first change" is an exercise, and not added to the tool. A test follows the page step by step in copies, and counts which tests fail after each step | A page about changing the code gets old faster than any other. If the example were in the tool, nobody could follow it any more | Developer |
| D291 | The files are divided into eight parts, and a part only uses those below it. A test compares this with the real imports. The only exception is that `check_project` asks the house whether the panels fit | It was true already, but written down nowhere. Without a test, it would not stay true | Developer |
| D292 | The lists of steps under "Common changes" were followed in copies of the project for an input, a tax rule, an obstacle, a country and a language. The others come from reading the code | A list that was never followed leaves out what its author finds obvious. This is how F46 and F47 were found | Developer |
| D293 | About 90 functions and classes got a description of one line. Those whose name says everything did not | A newcomer reads them in the editor. Repeating the name helps nobody | Developer |
| D294 | The guides follow one example house, whose sunlight and terrain are stored with the documentation (1.1 MB). A test compares every amount in the guides with the tool | A reader can repeat everything and get the same figures. With the services, the figures could not be tested. Open-Meteo and Copernicus allow storing their data with credit | Developer |
| D295 | The example uses the price on the bill, and not market prices | Market prices may not be shipped (OS-6). The table with several price years is the only picture with prices, and they are made up. The page says so | Developer |
| D296 | A test follows "Your first result" in the interface, with the names and values on the page. Another checks that everything in bold in the guides is a name in the interface | A renamed button is the most common way for a guide to become wrong. Writing the test showed that the guide had forgotten to choose the price on the bill | Developer |
| D297 | A script takes the pictures from the real interface. They are not compared by a test | Every computer draws a little differently, so a comparison would fail for no reason. The script and a line in the calendar make renewing them easy | Developer |
| D298 | The pictures show the map without its background. This differs from the plan | The example stands on a square in the middle of Stockholm, where a house looks strange. The script then needs no internet at all | Developer |
| D299 | **Help and sources** links to the pages on GitHub, not to the website | The website exists only after the owner has switched it on. The link on GitHub works as soon as the documentation is merged. The release checklist says when to change it | Developer |
| D300 | The README and `CONTRIBUTING.md` are now short, and lead to the documentation. `docs/user-guide.md` stays as a page that leads to the new ones | The same text in two places does not stay the same. Old links still lead somewhere | Developer |

### 31 December 2026: after the independent review of the documentation

The reviewer followed "Your first change" in a copy, compared the formulas with the code, and found 3 critical, 10 important and 13 minor points. All are corrected in one pass. Nothing changes a result of the tool.

| No. | Decision | Why | Who |
| --- | --- | --- | --- |
| D301 | On Windows, downloads go to `%LOCALAPPDATA%\pvviability\downloads`, beside the projects and not around them | A warning in the guide would depend on everybody reading it. Old downloads stay where they are and are fetched once more, which is no loss because there is no release yet | Developer |
| D302 | The test of "Your first change" is skipped when the change has already been made | The page can only be followed once in the same copy. The page says so too | Developer |
| D303 | Numbers in formulas and tables that are written by hand are compared with the tax rules and the defaults in the code. In the tables of the guides, each figure must stand in its own line and column | The reviewer changed seven of them, and no test noticed. With the new tests, the same changes are noticed. **The rest of the text in formulas is still only checked by reading** | Developer |
| D304 | The list of assumptions also has the values that are 0, such as the growth of the price of sold power, and the walls and the roof that a house starts with | An assumption of 0 is an assumption too. This one matters when half of the power is sold | Developer |
| D305 | The guide says which choices of data are not saved with a project (weather, years, gaps, terrain, own files) | Somebody else who opens the project would otherwise expect the same result. Saving them is a possible later change | Developer |
| D306 | "The light does not change within an hour" replaces "everything within an hour is an average" | Whether the record of PVGIS holds averages or moments could not be checked. The new sentence is right for both | Developer |

## Waiting for the owner

- **The battery that follows prices (F45):** shall it get a better plan? This changes the results for projects that use this strategy.
- **The section "Run webapp from python" in the README** is now committed as the owner wrote it. Its sentence "The rest of this page is about the command line" no longer fits.
- **The documentation site** needs one setting on GitHub after `documentation` is merged: Pages, with the source "GitHub Actions".
