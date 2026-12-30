# PV viability estimator: implementation plan for step 6

30 December 2026

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task by task. Steps use checkboxes for tracking.

**Goal:** Views that agree with the mountains, ground with its real shape, buildings that always reach it, and all buildings and forests around the house in one step.

**Architecture:** `Ground` stops being only an even slope and also holds the real heights farther out. Everything that stands on it, throws shade on it or is drawn on it asks the same object. A forest is a new kind of obstacle. The horizon and the ground are loaded together in the background, so the views know them before the first calculation.

**Tech stack:** as before, plus shapely 2 (BSD-3-Clause, 3 MB, ready-made for Windows, macOS and Linux) for cutting and joining outlines.

**Spec:** the [requirements specification](PV%20viability%20estimator%20requirements%20specification.md): SH-14 to SH-16, VI-19 to VI-21, UX-13 and UX-14. The measurements behind the plan are F1 to F15 in the [logbook](LOGBOOK.md).

## Global constraints

- The global constraints of the [plan for step 5](PV%20viability%20estimator%20step%205%20implementation%20plan.md) still apply: failing test first, one commit per task, decisions and findings in the logbook, status updated, no limit loosened, both languages, no network in ordinary tests, only coordinates and dates leave the computer.
- Old project files open and give the same numbers as before.
- The map, the 3D view and the calculation show the same shade (D170). `test_map_3d_view_and_calculation_show_the_same_shade` is extended, never weakened.
- With 200 buildings: a change is visible within 1 second (UX-9), and one weather year takes under 30 seconds (QU-6).
- Test site: a valley in the French Alps, near 45.51, 6.92. The exact place that the owner gave stays out of the repository. The tests use a stored cut of the terrain heights at the rounded place, with the credit line of Copernicus.

## Review focus

1. A house inside a forest, or in a clearing: the forest must not cover the roof (Task 46).
2. Pressing "create" twice, or after buildings were moved or removed by hand, must not double or bring back anything unasked (Task 43).
3. Terrain that is still loading, failed or switched off: the views must say so, and never look like a place without mountains (Tasks 39 and 40).
4. A chimney or another object on a roof must not be moved to the ground (Task 41).
5. In a dense city, 500 m holds more buildings than the tool can handle. The nearest are taken, and the user is told how many were left out (Task 43).

## Order

| Task | Result | Size | Needs |
| --- | --- | --- | --- |
| 38 | Fast with 200 buildings | Medium | – |
| 39 | Horizon distance, and a horizon before the calculation | Small | – |
| 40 | No sunlight from behind the mountains | Small | 39 |
| 41 | Real ground, and buildings that reach it | Large | 38 |
| 42 | Landscape with contour lines and mountain shadows | Medium | 39, 41 |
| 43 | All buildings within a distance | Medium | 38, 41 |
| 44 | Forests in the project and the calculation | Medium | 41 |
| 45 | Forests on the map and in 3D | Medium | 44 |
| 46 | Forests from OpenStreetMap | Medium | 43, 45 |
| 47 | Guides, checks and independent review | Medium | all |

---

### Task 38: Fast with 200 buildings

**Covers:** UX-13, QU-6, UX-9, F14. **Files:** `shading.py`, `scene_figure.py`, `app/site_map/editor.js`. **Tests:** `test_shading.py`, `test_preview.py`, `test_scene.py`.

**Interfaces**

```python
# shading.py
_hits(project, points, directions)  # yields (columns, hit, transparency): only the directions it can block
hidden_by_terrain(project, obstacle, points) -> bool   # the whole object lies behind the horizon
# scene_figure.py
_merged(meshes, names, colour, opacity) -> go.Mesh3d   # one trace, with the name of each object on hover
```

- [ ] Test: with 5 random obstacles of every kind, with and without horizon, `direct_share` and `sky_share` return exactly the same numbers as a copy of today's code kept in the test.
- [ ] Test: an obstacle that lies at least one sky step (2°) below the horizon in all its directions is skipped. One that rises above it anywhere is not.
- [ ] Implement. An obstacle is also skipped if its top is not above the lowest point.
- [ ] Test: with more than 30 obstacles, the 3D view has one trace for each colour and transparency, and hovering still names each object. Shadows of equal strength are one trace.
- [ ] Map: with more than 30 objects, names show only on hover, on focus and for the selected object. The first view fits the house and what lies within 60 m of it.
- [ ] Measure with the 212 buildings of the test site, and record it in the logbook. Goal: under 2 seconds for a weather year, and under 0.5 seconds for a change.

### Task 39: Horizon distance

**Covers:** SH-14, VI-20, F11. **Files:** `project.py`, `elevation.py`, `weather.py`, `analysis.py`, `cli.py`, `app/state.py`, `app/site.py`, text files. **Tests:** `test_elevation.py`, `test_project.py`, `test_app.py`, `test_cli.py`.

**Interfaces**

```python
# project.py
Project(..., horizon_km: float = 60.0)                  # 1 to 100, with a source
# elevation.py
CopernicusSource.fetch_horizon(location, reach_km=60.0) -> HorizonData
CopernicusSource.fetch_far(location, reach_km) -> Elevation     # cells of 240 m, now kept
horizon_from(near, far, steps, reach_m=FAR_M)
# app/state.py
Land.job gives Terrain(near, far, ground, horizon_deg)
horizon() -> tuple[float, ...] | None   # the user's own, or the loaded one, or None
```

- [ ] Test: with 60 km, the numbers equal today's for the made-up terrain and the test site. A made-up mountain at 8 km counts with 10 km and not with 5 km.
- [ ] Test: the distance changes the name of the cached horizon, and the cache of an older version is still read for 60 km.
- [ ] Implement. PVGIS has no such setting. The field is then shown as not in use.
- [ ] Interface, under Site and shade, "Hills and mountains": the distance, and one line that says how high the horizon is and where: "Highest in the southwest, 33°. The land beyond 5 km adds at most 0.1°."
- [ ] The sun chart and all views use `horizon()`, also before the first calculation. If the terrain is still loading or failed, the page says that mountains are missing from the picture.

### Task 40: No sunlight from behind the mountains

**Covers:** VI-20, UX-10, F10. **Files:** `scene.py`, `scene_figure.py`, `app/site_map/__init__.py`, `editor.js`, `app/roof.py`, `app/site.py`. **Tests:** `test_scene.py`, `test_site_map.py`, `test_preview.py`, browser test.

**Interfaces**

```python
# shading.py
behind_terrain(project, sun: pd.DataFrame) -> np.ndarray   # bool per moment: sun up, but below the horizon
```

- [ ] Test: at the test site on 21 June, the sun is behind the terrain at 7:00 and 20:00, and not at 12:00. This follows the same rule as `direct_share`.
- [ ] Test: then the map gets no shadows and `"hidden": True`, the ground in 3D has the colour of shade, the panels are dark, and no object throws a shadow. This holds in the preview and in every step of the day view.
- [ ] Implement. The corner of the map and the line under the time say "The sun is behind the mountains".
- [ ] Under the time: "On this day the sun reaches the house from 8:45 to 18:15."

### Task 41: Real ground, and buildings that reach it

**Covers:** SH-16, VI-19, F1, F12, F13. **Files:** `elevation.py`, `scene.py`, `scene_figure.py`, `app/site_map/__init__.py`, `app/roof.py`. **Tests:** `test_elevation.py`, `test_scene.py`, `test_site_map.py`.

**Interfaces**

```python
# elevation.py
Ground(east=0.0, north=0.0, heights: Heights | None = None)
Ground.at(x_m, y_m); Ground.flat -> bool
ground_near(near: Elevation) -> Ground      # even slope to 60 m, real heights from 150 m, blended between
Ground.lowest(corners), Ground.highest(corners)      # under a whole outline, not only at its corners
stand(item, ground, source_of_height) -> item        # z at the lowest ground, see below
# scene.py
shadow(mesh, azimuth, elevation, ground, lift)       # every point follows its ray to the real ground
split(mesh, longest_m) -> Mesh                       # smaller triangles, where the ground is uneven
```

- [ ] Test: with an even slope, `at` and `shadow` return today's numbers.
- [ ] Test: on made-up hills with a known form, `at` is within 0.5 m beyond 150 m, and has no steps.
- [ ] Test, for every kind of object, six slopes and eight directions: after `set_heights`, no point of the base is above the ground. This includes L-shaped outlines and a hollow under the middle.
- [ ] `stand`: the base is the lowest ground under the outline. If the height is only a default, the object rises at least 3 m above the highest ground under it (walls of a house 2 m), so it is never buried. Objects whose centre lies on a part of the house keep their height.
- [ ] Objects whose height came from the terrain follow it when they are moved or resized. Heights that the user typed stay (D116).
- [ ] The drawing lengthens every base down to the ground, also where the user typed a height that leaves a gap.
- [ ] Undo keeps what was added between two presses (F1).
- [ ] The ground in 3D is a net of heights. Extend the test of D171 with uneven ground: the map, the 3D view and the calculation agree on 6000 points, except within 1 m of an edge.
- [ ] Look at the test site in a browser.

### Task 42: Landscape with contour lines and mountain shadows

**Covers:** VI-19, VI-20, VI-21. **Files:** `scene.py`, `scene_figure.py`, `app/site.py`. **Tests:** `test_scene.py`, `test_preview.py`.

**Interfaces**

```python
# scene.py
landscape(near, far, reach_m) -> Land3D          # x, y (regular), height above sea level, 101 x 101 points
land_in_sun(land, azimuth, elevation) -> np.ndarray[bool]     # by following rays over the land, earth's curve included
contour_step(low, high) -> tuple[float, float]   # metres between lines, and between labelled lines
```

- [ ] Test: a single made-up peak throws a shadow of the right length and direction, within one cell. Mountains outside the picture throw shade into it.
- [ ] Test: at the house, `land_in_sun` agrees with the horizon for every quarter of an hour of three days at the test site, except within 1.5° of the horizon.
- [ ] Test: 2,000 m of difference gives lines every 100 m with labels every 500 m, and 40 m gives lines every 5 m with labels every 10 m or 20 m. Labels are metres above sea level.
- [ ] Implement with a Plotly surface, whose contour lines are built in. Labels are texts where the labelled lines cross eight directions from the house. Hovering shows the height. The house is labelled with its height.
- [ ] The same slider and playback as in the near view, with the land in shade drawn darker. At most 4 MB for a day.
- [ ] A choice of 5, 10 or 20 km, with one point per 100, 200 or 400 m.

### Task 43: All buildings within a distance

**Covers:** UX-13, F4, F5, F9. **Files:** `outlines.py`, `app/roof.py`, `pyproject.toml`, text files. **Tests:** `test_outlines.py`, `test_app.py`.

**Interfaces**

```python
# outlines.py
MOST_BUILDINGS = 300
buildings_near(location, cache_dir, radius_m=100)             # full form, pieces joined with shapely
Created(project, added: int, skipped: int, left_out: int)
create_buildings(project, outlines, ground, name) -> Created   # nearest first
```

- [ ] Test: a building stored in pieces with a courtyard gives its outer outline. An outline without an area is left out.
- [ ] Test: an outline is skipped if more than half of it lies on a house part or an existing obstacle. Creating twice adds nothing.
- [ ] Test: new buildings stand on the ground (`stand`), with "data service" as source for what OpenStreetMap knows and "default" for the rest.
- [ ] Interface beside the map: distance (50 to 500 m, in steps of 50), "Create all buildings", and a message such as "84 buildings created. 71 have no known height and got 5 m." Then "Undo", until something else is changed.
- [ ] Test: without a drawn house, the building at the centre, or the nearest within 20 m, is not created. It stays an outline and is selected, with "My house" and "A neighbour" beside it.
- [ ] Add shapely to `pyproject.toml`, the pinned versions and the licence check.

### Task 44: Forests in the project and the calculation

**Covers:** SH-15, SH-4, SH-5, SH-6. **Files:** `project.py`, `shading.py`, `production.py`, `analysis.py`, `cli.py`, `report.py`. **Tests:** `test_obstacles.py`, `test_shading.py`, `test_shaded_production.py`, `test_project.py`.

**Interfaces**

```python
# project.py
Forest(name, outline, height_m=20.0, holes=(), x_m=0.0, y_m=0.0, evergreen=False, transparency_pct=None)
    # stored as kind "forest". None: 4% in leaf and 36% bare, or 1% for evergreens
# shading.py
forest_height(forest, ground, points, azimuth_deg) -> np.ndarray   # degrees, shape (points, azimuths)
direct_share(project, points, sun, ground=Ground()); sky_share(..., ground=Ground())
# production.py, analysis.py
simulate(project, weather, ground=Ground()); Simulated(..., ground: Ground)
```

- [ ] Test: on flat ground, a forest with a rectangular outline gives the same shade as a building of the same size and transparency, except within 0.5° of its edges.
- [ ] Test: on a slope, the top follows the ground. A forest above the house shades more than the same forest below it.
- [ ] Test: seen from a clearing, the sky overhead is open. Light that crosses a forest twice loses its share once.
- [ ] Implement `forest_height`: for each point and each degree of direction, the highest angle of the top, at the edges of the outline exactly and inside at steps of 5 m or 5% of the distance.
- [ ] A project with a forest loads the ground from Copernicus, also if the horizon comes from PVGIS. Without a forest nothing is loaded and old numbers stay. If the terrain is left out, the ground is flat.
- [ ] Forests are listed in the report and on the command line.

### Task 45: Forests on the map and in 3D

**Covers:** SH-15, VI-3, VI-5, UX-10. **Files:** `scene.py`, `scene_figure.py`, `app/site_map/__init__.py`, `editor.js`, `app/roof.py`, `app/site.py`, text files. **Tests:** `test_scene.py`, `test_site_map.py`, `test_editor.py`, `test_app.py`.

- [ ] Test: `obstacle_mesh(forest, ground)` has a top at the height of the trees above the ground, and open clearings.
- [ ] Test: the shadow of a forest on the map and in 3D equals the calculation, with the test of D171.
- [ ] The map: a tool "Forest", drawn like a free shape, with its own pattern. Corners can be moved, and clearings move with the forest.
- [ ] The table and the fields under Site and shade and in the step Roof show forests like other obstacles, transparency included.

### Task 46: Forests from OpenStreetMap

**Covers:** UX-14. **Files:** `outlines.py`, `app/roof.py`, text files. **Tests:** `test_outlines.py`, `test_app.py`.

**Interfaces**

```python
# outlines.py
Wood(rings, holes, evergreen: bool, height_m: float | None, name: str)
forests_near(location, cache_dir, radius_m) -> list[Wood]        # natural=wood and landuse=forest
create_forests(project, woods, radius_m, name) -> Created
```

- [ ] Test: pieces are joined, clearings kept, and everything cut off at the distance. Corners closer than 2 m to a straight line are left out, and so are forests under 100 m².
- [ ] Test: a clearing of 5 m is cut around every part of the house, and of 15 m around the site if no house is drawn.
- [ ] Test: creating twice adds nothing.
- [ ] Interface: "Create forests" beside "Create all buildings", with the same distance, message and undo.
- [ ] Look at the test site with the real service, once.

### Task 47: Guides, checks and review

- [ ] User guide, calculations page (ground, horizon distance, forests, F15), README, Help page, CONTRIBUTING, release checklist, an example with a forest.
- [ ] Browser tests in Chromium and Firefox, the accessibility check, licence check, and the speeds with 200 buildings.
- [ ] Walk through the owner's points at the test site in a browser.
- [ ] One independent review of the whole step, one round of fixes, and the full test suite.

## Answers from the owner

30 December 2026:

1. **Mountain shadows:** at the house and in the landscape, with a time slider.
2. **Landscape:** the user chooses 5, 10 or 20 km.
3. **Own house:** the building at the centre stays an outline until the user says what it is.
4. **Coordinates of the test site:** rounded in everything that is published.
