# PV viability estimator: implementation plan for step 7

31 December 2026

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task by task. Steps use checkboxes for tracking.

**Goal:** Light that fades with the distance through a forest, market prices without a token and over several years, and the energy of every single panel.

**Architecture:** An obstacle gives an amount per ray: hit or not, and for a forest the metres of trees. The compared period becomes several years long, so everything that already averages per year keeps working. The energy per panel is added up in the loop that already calculates every panel.

**Tech stack:** as before. No new packages.

**Spec:** the [requirements specification](PV%20viability%20estimator%20requirements%20specification.md): SH-15, SH-17, DS-2, DS-8, DS-9, UX-4, UX-12, PR-10, VI-4, VI-22, VI-23. The measurements behind the plan are F31 to F34 in the [logbook](LOGBOOK.md).

## Global constraints

- The global constraints of the plans for [step 5](PV%20viability%20estimator%20step%205%20implementation%20plan.md) and [step 6](PV%20viability%20estimator%20step%206%20implementation%20plan.md) still apply: failing test first, one commit per task, decisions and findings in the logbook, both languages, no network in ordinary tests, no limit loosened.
- Old projects without forests and with a price from the bill give the same numbers as before.
- No prices are shipped with the tool, also not in tests (OS-6). Tests use made-up prices.
- The map, the 3D view and the calculation show the same shade (D170).

## Review focus

1. The sum of all panels must equal the energy of the installation, with strings, optimisers, several surfaces, a clipping inverter and panels without any shade.
2. A project file from step 6 with its own transparency for a forest must keep about the same light, and not silently change its meaning.
3. Years without prices or sun (before November 2022, the current year, a price file of 14 months) must give fewer years and say so, or a clear error. They must never give a wrong average.
4. A meter file covers one year. The other price years must not use shifted hours or weekdays, also across daylight saving.
5. When the price site is down, a new user must still reach a verdict.

## Order

| Task | Result | Size | Needs |
| --- | --- | --- | --- |
| 48 | Light fades with the distance through a forest | Medium | – |
| 49 | The same on the map and in 3D | Medium | 48 |
| 50 | Prices from elprisetjustnu.se | Medium | – |
| 51 | Several price years | Medium | 50 |
| 52 | Energy of each panel, and one scale for all surfaces | Medium | – |
| 53 | Guides, checks and independent review | Medium | all |

---

### Task 48: Light through a forest

**Covers:** SH-17, F31, F23. **Files:** `shading.py`, `project.py`, `inputs.py`, `cli.py`, `app/site.py`, `app/roof.py`, text files. **Tests:** `test_forest.py`, `test_project.py`.

```python
# project.py
Forest.light_after_10m_pct: float | tuple[float, ...] | None = None   # replaces transparency_pct
FOREST_LIGHT = {"leaf": 45, "bare": 78, "evergreen": 32}
# A file with transparency_pct for a forest is read as the light left after 40 m: p10 = p40 ** (1/4)
# shading.py
forest_depth(forest, ground, points, azimuth_deg, elevation_deg) -> np.ndarray   # metres, (points, directions)
_hits yields (near, amount, share)   # light = share[month] ** amount. amount: hit or not, or metres / 10
```

- [ ] Test: depth against plain ray marching in steps of 0.1 m, on flat, sloping and real ground, with clearings: the light differs by at most 0.02.
- [ ] Test: 10 m of trees let through 45% in leaf, 78% bare and 32% if evergreen. Two forests of 10 m side by side equal one of 20 m.
- [ ] Test: the ray over the top is untouched, and the light changes without a jump at the top.
- [ ] Test: other obstacles give exactly the same numbers as before.
- [ ] Implement, and measure with the forests of the mountain test site. Goal: a weather year still under 10 seconds.
- [ ] Test and implement: old files, the table, the form, the list of inputs and the report.

### Task 49: The same on the map and in 3D

**Covers:** SH-17, VI-3, VI-20. **Files:** `scene.py`, `scene_figure.py`, `app/site_map/__init__.py`, `app/site_map/editor.js`. **Tests:** `test_forest.py`, `test_scene.py`, `test_site_map.py`.

```python
# scene.py
SHADE_STEPS = (1.0, 0.7, 0.35, 0.1)    # the light at the edges of the drawn zones
forest_shadows(forest, ground, azimuth, elevation, light) -> list[tuple[float, Geometry]]
# A ray crosses at least d metres of a forest if it meets the part that the forest shares with
# itself moved d metres along the ray. So each darker zone is the shadow of a smaller forest.
```

- [ ] Test: at 5,000 points on the ground, the zone on the map agrees with the calculated light.
- [ ] Implement on the map and in 3D. Measure a change with the forests of the test site. Goal: under 1 second.

### Task 50: Prices from elprisetjustnu.se

**Covers:** DS-8, UX-4, UX-12, F32. **Files:** `prices.py`, `cli.py`, `app/state.py`, `app/setup.py`, `app/advanced.py`, `app/result.py`, `app/compare.py`. **Tests:** `test_rules_and_prices.py`, `test_app.py`, `test_cli.py`.

```python
class ElprisetPrices:   # a PriceSource
    first = pd.Timestamp("2022-11-01", tz="Europe/Stockholm")
    fetch(zone, start, end) -> pd.Series
# command line: --market-prices [elprisetjustnu|entsoe]
```

- [ ] Test: hours and quarters, both clock changes, SEK and EUR, a missing day, no connection, a wrong answer, an unknown zone, and that a second run needs no network.
- [ ] Implement. At most 4 files at a time, one second try for each.
- [ ] Interface: a new project in Sweden starts with these prices. A saved project with a price from the bill keeps it. The price on the bill is asked for with a fixed price contract. If prices cannot be had, the result page offers the price on the bill.

### Task 51: Several price years

**Covers:** DS-2, DS-9, F34. **Files:** `project.py`, `matching.py`, `value.py`, `analysis.py`, `figures.py`, `charts.py`, `report.py`, `app/result.py`, `app/advanced.py`. **Tests:** `test_matching_and_value.py`, `test_verdict.py`, `test_app.py`.

```python
Project.price_years: int = 3          # up to and including price_year, 1 to 10
Period.by_year() -> dict[int, Period]
Analysis.price_effects: tuple[PriceYear, ...]   # year, average spot, worth per solar kWh, saving, net present value
```

- [ ] Test: three years give the average of three runs of one year each.
- [ ] Test: with a meter file, the other years use the same weekday and local time. Fewer years than asked are named in a note.
- [ ] Implement. One period of several years, and scenarios in groups so that memory stays as before.
- [ ] Show the saving and the net present value with the prices of each year, in the result and the report.
- [ ] Measure time and memory with and without a battery. Goal: under 30 seconds.

### Task 52: Energy of each panel

**Covers:** PR-10, VI-4, VI-22, VI-23. **Files:** `production.py`, `charts.py`, `report.py`, `app/result.py`. **Tests:** `test_production.py`, `test_fit_and_strings.py`, `test_words_and_charts.py`, `test_app.py`.

```python
ProductionResult.panel_kwh: tuple[np.ndarray, ...]        # delivered per average year. The sum is the energy of the installation
ProductionResult.panel_needed_kwh: tuple[np.ndarray, ...] # what the installation would lose without the panel
charts.panel_chart(done, surface, language, most=None)
charts.shade_scale(analyses) -> float                     # one of 5, 10, 20, 30, 50 or 100%
```

- [ ] Test: the sums, and the loss without a panel against a run without it.
- [ ] Implement, with a new tab "Panels" in the result, and the same in the report.
- [ ] Test and implement: one colour scale for all surfaces, and for all designs in a report that compares them.

### Task 53: Guides, checks and independent review

- [ ] Guides, Help, status, examples, licences. All tests in both browsers. A walk through the result page at the test site.
- [ ] One independent review of the step, then one round of fixes, each with a test that failed first.
