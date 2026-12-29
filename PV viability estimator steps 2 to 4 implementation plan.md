# PV viability estimator: implementation plan for steps 2 to 4

29 December 2026

**Goal:** Finish version 1: shading, household and economics, and the verdict in a graphical interface that needs no technical knowledge.

**Read first:** the [requirements specification](PV%20viability%20estimator%20requirements%20specification.md), the [requirements status](PV%20viability%20estimator%20requirements%20status.md), the [step 1 plan](PV%20viability%20estimator%20step%201%20implementation%20plan.md) and the [logbook](LOGBOOK.md).

Tasks 1 to 6 are in the step 1 plan. Numbering continues here. Step 2 is planned in detail. Steps 3 and 4 fix the order, the interfaces and the tests that matter, and each task gets its detail just before it starts.

## Working rules

- The global constraints of step 1 still apply: local calculations, UTC, azimuth clockwise from north, no network in ordinary tests, and identical results from identical data.
- Write the failing test first. Commit after each task, with every decision added to the logbook.
- Update the requirements status when a task is finished.
- If a validation limit fails, stop and report. Do not loosen it.
- New dependencies must be compatible with AGPL-3.0.
- Legal, tax and tariff facts are looked up at their official source when the task starts, and stored with the source and date.

## Progress

- [ ] Task 6: waiting for PVGIS
- [x] Tasks 7 to 11: finished on 29 December 2026. The VA-3 result waits for PVGIS
- [x] Task 12: finished on 29 December 2026. Plotly is chosen, see D39 and D45 in the logbook
- [x] Tasks 13 to 19: finished on 29 December 2026. VA-7 waits for PVGIS
- [x] Tasks 20 to 23: finished on 29 December 2026
- [ ] Task 24: everything that can be prepared is done. The rest needs PVGIS, five test persons, a Windows computer and a Mac, and the owner's go-ahead. See the [release checklist](docs/release-checklist.md)
- [x] Task 25: finished on 29 December 2026, except placing obstacles in the 3D view (VI-5), a snow model (PR-5) and a request queue (ON-6). See D88, D93 and D94 in the logbook

## Order and milestones

| Step | Tasks | Result when finished |
| --- | --- | --- |
| 1 | 6 | Production proven against PVGIS. Waits for the service |
| 2: shading | 7–12 | Production including hills, buildings and trees, passing VA-3 to VA-5 |
| 3: household and economics | 13–18 | Yearly savings and net present value, passing VA-6 to VA-8 |
| 4: finish | 19–24 | Verdict, interface, report and public release, passing UX-6 |
| Optional | 25 | **Should** and **Could** items left over |

Task 6 is finished as soon as PVGIS is back, whatever else is in progress. Its result comes before any release.

## Step 2: shading

### Task 7: Obstacles and panel positions

**Covers:** IN-6, IN-12, SH-2, SH-3, SH-4. **Files:** `project.py`, new `layout.py`, tests.

Positions are in metres from a site origin that the user chooses: x east, y north, z up. Rotation is the compass direction of the length, clockwise from north.

```python
Surface(..., x_m=0.0, y_m=0.0, z_m=0.0,   # middle of the lowest edge of the panel field
        rows=1, landscape=False, gap_m=0.02,
        row_spacing_m: float | None = None)  # None: one plane. A number: free-standing rows
Building(name, x_m, y_m, length_m, width_m, height_m, z_m=0.0, rotation_deg=0.0,
         transparency_pct=0.0)
Tree(name, x_m, y_m, height_m, crown_diameter_m, trunk_height_m, trunk_diameter_m=0.3,
     z_m=0.0, evergreen=False, transparency_pct=None)
Shape(name, outline, height_m, x_m=0.0, y_m=0.0, z_m=0.0, rotation_deg=0.0,
      transparency_pct=0.0)               # outline: corner points seen from above
Project(..., obstacles=(), horizon_deg=None)  # horizon: heights at equal steps from north
monthly_transparency(obstacle) -> tuple[float, ...]        # 12 values, 0 to 1
panel_corners(project, surface) -> np.ndarray              # (panels, 4, 3) in metres
panel_points(corners) -> np.ndarray                        # (panels, points, 3)
```

`transparency_pct` is one number or twelve. A tree without one gets the defaults of the spec: 10% for evergreens, and 20% in leaf or 60% bare for deciduous trees.

**Tests:** saving and loading every kind, errors that name the field, defaults by month, panel positions for a south roof and an east roof worked out by hand, and free-standing rows at the right distance.

### Task 8: Shade from the sun and from the sky

**Covers:** SH-3 to SH-6, SH-8, VA-4, VA-5. **Files:** new `shading.py`, `irradiance.py`, tests.

```python
crosses(obstacle, points, directions) -> np.ndarray        # bool (points, directions)
direct_share(project, points, sun) -> np.ndarray           # (points, hours), 0 to 1
sky_share(project, points, normal) -> np.ndarray           # (points, 12 months), 0 to 1
apply_shading(light, direct_share, sky_share) -> pd.DataFrame
```

- Direct light is multiplied by the transparency of every obstacle the ray crosses, and is zero below the horizon line.
- Sky light is sampled over the sky dome, weighted by the angle to the panel.
- Where direct light is blocked, sky light uses Muneer's factor for a shaded surface, as r.sun does.

**Tests:** VA-4 (100% equals no obstacle, 0% equals opaque, 50% halves direct light, two at 50% leave 25%), VA-5 (shadow edge of a box within 5 cm of a hand calculation at several sun positions), a uniform horizon against its exact formula, and a tree, a rotated building and an L-shaped outline.

### Task 9: Production with shading

**Covers:** SH-8, SH-11, QU-6, and the data behind VI-4 and VI-9. **Files:** `production.py`, `shading.py`, `cli.py`, example, tests.

Calculate each panel on its own, then add them up. A new stage `shading` follows `sunlight`. The result holds the yearly shading loss of every panel. Free-standing rows shade each other as opaque obstacles.

**Tests:** an obstacle to the north changes little, one to the south costs more in winter than in summer, a fully transparent obstacle changes nothing, closer rows lose more, and one year with 20 panels and 10 obstacles takes under 30 seconds.

### Task 10: Terrain horizon

**Covers:** SH-1, QU-4, VA-3. **Files:** `weather.py`, `cli.py`, `validation/`, tests.

Add `HorizonSource` beside `WeatherSource`. PVGIS supplies the horizon, and it is cached like the weather. A horizon in the project file replaces the downloaded one. `--no-horizon` leaves terrain out. The recorder adds one opaque horizon profile, uploaded to PVGIS for every site, and VA-3 compares the shading loss.

**Needs PVGIS online** for the VA-3 result only.

### Task 11: Roof fit and strings

**Covers:** PR-7, IN-20 (roof part), SH-9. **Files:** `project.py`, `layout.py`, `production.py`, `cli.py`, tests.

- `Surface` gets `roof_length_m`, `roof_width_m` and `edge_margin_m`. `check_fit` says whether the panels fit, how many would, or that the check was not done.
- `Inverter` gets `per_panel`. When off, the panels of one surface form one string. In each hour the string runs at the current that gives the most power, and weaker panels are bypassed. When on, every panel works alone.

### Task 12: 3D view trial and local time

**Covers:** the trial the spec asks for before Plotly is adopted, DS-4, and the base for VI-1 to VI-3. **Files:** new `scene.py`, trial page, tests.

Draw the scene of Task 9 in Plotly with obstacles, panels and shadows, and play one day in 15-minute steps. Record in the logbook whether it runs smoothly. If not, compare a small three.js view before going on.

## Step 3: household and economics

### Task 13: Electricity use

**Covers:** IN-5, BA-6. **File:** `consumption.py`. An hourly household profile scaled to the yearly figure, or a CSV file whose columns the user maps. Handles daylight-saving days, 15-minute data and decimal commas. Extra loads for an electric car and a heat pump. The source and licence of the household profile are settled first.

### Task 14: Battery and energy balance

**Covers:** IN-11, IN-20 (fuse part), BA-1 to BA-4, PR-8, VA-6. **File:** `balance.py`. Household, then battery, then export, with limits, losses and ageing. Every step balances within 0.01%. The simulation accepts hourly and 15-minute steps.

### Task 15: Prices and tariffs

**Covers:** IN-13, IN-19, EC-2, EC-14, UX-4, QU-4. **Files:** `prices.py`, `tariffs/`. A common price interface with three sources: ENTSO-E with the user's own token, a price file, and a typical hourly pattern around the price on the bill, labelled as an estimate. Fixed, monthly and hourly contracts.

### Task 16: Matching the period

**Covers:** DS-1 to DS-3, QU-8. **File:** `matching.py`. Recent sunlight from Open-Meteo, file import for every online source, and one table with production, use and price for the same hours. The matched period gives the value per kWh, and PVGIS gives the long-term production.

### Task 17: Tax and subsidy rules

**Covers:** EC-6, EC-12. **Files:** `rules.py`, `rules/sweden.json`. Rules with a start date, an end date, a source and a date of last check. A warning after 12 months.

### Task 18: Economics

**Covers:** IN-4, IN-9, IN-14, EC-1 to EC-5, EC-10, EC-11, BA-3, VA-7, VA-8. **File:** `economics.py`. Yearly cash flow against the bill without the installation, net present value, internal rate of return, payback and cost per kWh. The battery's own return comes from running with and without it. VA-8 uses a spreadsheet with three worked cases that shares no code with the tool.

## Step 4: finish

### Task 19: Cases, Monte Carlo and verdict

**Covers:** EC-7, EC-9, UX-5, VI-11 (data). **File:** `verdict.py`. The ranges are in EC-7 and D36. At least 1,000 outcomes with a fixed random seed, so reruns are identical. Without variation it equals the base case.

### Task 20: Project storage and jobs

**Covers:** IN-18, ON-2, ON-4. **Files:** `storage.py`, `jobs.py`. An interface for saving projects, with local files as the first version. Long calculations report progress and can be cancelled.

### Task 21: Interface and guided setup

**Covers:** IN-1, IN-15, IN-16, UX-1, UX-2, EC-13, QU-3, QU-10. **Folder:** `app/`. Guided setup, advanced settings, address search, panel library, and explained terms in English and Swedish.

### Task 22: Scene and plots

**Covers:** VI-1, VI-2, VI-4, VI-6 to VI-12. The scene must also show the house under the panels, which now float.

### Task 23: Report and comparison

**Covers:** VI-13 to VI-15, OS-7. HTML report first, with every input and source.

### Task 24: Release

**Covers:** OS-1 to OS-3, OS-5, ON-5, UX-6, UX-7. Installers for three systems, container, guides, licence check, accessibility check and the test with five people. **Needs step 1 and VA-3 validated.**

### Task 25: Optional items

PR-5, PR-6, SH-10, SH-12, UX-3, BA-5, VI-5, ON-6 and loan financing (EC-8), in the order the owner prefers.

## Risks

- **PVGIS stays offline.** Nothing can be validated or released without it. Coding can continue to Task 23.
- **Plotly may be too slow for moving shadows.** Task 12 finds out before the interface is built on it.
- **Prices may not be free to show.** The typical pattern and file import keep the tool usable without them.
- **Swedish rules and tariffs change.** They are kept in dated files, not in the code.
- **Shading adds uncertainty that validation cannot remove.** PVGIS can check terrain only. Trees and buildings rest on geometry tests and on the user's measurements.
