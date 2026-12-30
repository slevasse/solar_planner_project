# PV viability estimator: implementation plan for step 5

30 December 2026. Approved by the owner the same day.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans or superpowers:subagent-driven-development to implement this plan task by task. Steps use checkboxes for tracking.

**Goal:** Energy-only runs, a site editor on the map with a live 3D view, houses with complex roofs, terrain that does not depend on PVGIS, and results that show their spread.

**Architecture:** The calculation package stays separate from the interface. House parts are turned into ordinary panel surfaces before anything is calculated, so the production and money code does not change. The map editor only reports what the user did, and Python turns that into a new project. Every other view is drawn from the project.

**Tech stack:** Python 3.12+, Streamlit with a custom component (`st.components.v2`), Leaflet 1.9 (BSD), Plotly. *(Changed while building: Leaflet-Geoman and rasterio turned out not to be needed, see D138 and D143.)*

**Read first:** the [requirements specification](PV%20viability%20estimator%20requirements%20specification.md), the [requirements status](PV%20viability%20estimator%20requirements%20status.md) and D106 to D120 in the [logbook](LOGBOOK.md).

## Global constraints

- The working rules of the [plan for steps 2 to 4](PV%20viability%20estimator%20steps%202%20to%204%20implementation%20plan.md) still apply: failing test first, one commit per task, decisions in the logbook, status updated, no limit loosened.
- All calculations are local (QU-11). Times are UTC. Azimuth is clockwise from north. Positions are metres from the site origin: x east, y north, z up.
- Ordinary tests use no network. Identical data gives identical results (QU-5).
- New dependencies must be compatible with AGPL-3.0, and pass `tools/check_licences.py`.
- Every new text goes into both `texts_en.json` and `texts_sv.json`.
- Only coordinates and dates leave the computer (QU-7). JavaScript libraries are shipped with the tool, not loaded from the web.
- Old project files must open and give the same numbers as before.

**Before starting:** `.venv` has no test tools. Run `.venv/bin/python -m pip install -e ".[app,test]"`. The baseline on 30 December 2026 is 363 passed and 1 skipped.

## Review focus

The cases most likely to hurt a user that the requirements do not spell out. Each has a test in the task named.

1. An old project file, without `goal` or `house`, must give exactly the same production (Tasks 26 and 31).
2. No terrain tile can mean sea, or a failed download. The first is height 0. The second must stop with a clear message, never become flat land (Task 30).
3. A folder may be read-only or gone, or hold another project under the same file name. Nothing may be overwritten without a yes (Task 28).
4. Quick edits on the map can arrive late or twice. A change made to an older version of the drawing is ignored (Task 32).
5. Panels can end up inside a crossing roof part. They must be reported, not counted as fitting (Task 31).

## Order

| Task | Result | Size | Needs |
| --- | --- | --- | --- |
| 26 | Energy-only runs, and correct sunlight figures | Medium | – |
| 27 | Spread in the plots | Small | 26 |
| 28 | Saving to a chosen folder | Small | – |
| 29 | Help with ENTSO-E | Small | – |
| 30 | Terrain without PVGIS | Medium | – |
| 31 | House parts, roof faces and their shade | Large | – |
| 32 | Map editor | Large | 31 |
| 33 | Roof and size steps with live 3D | Medium | 32 |
| 34 | Terrain in the 3D view | Medium | 30, 33 |
| 35 | Building outlines from OpenStreetMap | Small | 32 |
| 36 | Guides, checks and acceptance | Medium | all |
| 37 | Importing 3D files | Large | after version 1 |

Task 32 is the most uncertain, so it starts with a trial that can stop it early. After Task 36, the release work of Task 24 continues.

---

### Task 26: Energy-only runs

**Covers:** UX-8, VI-16, PR-9. **Files:** `project.py`, `production.py`, `figures.py`, `charts.py`, `report.py`, `cli.py`, `app/setup.py`, `app/state.py`, `app/result.py`, `app/compare.py`, text files. **Tests:** `test_production.py`, `test_project.py`, `test_app.py`, `test_report_and_inputs.py`, `test_cli.py`.

**Interfaces**

```python
# project.py
GOALS = ("verdict", "energy")
Project(..., goal: str = "verdict")
Project.surface_area_m2(surface) -> float   # surface_kwp * 1000 / power_w * length_m * width_m

# production.py
ProductionResult(..., sunlight: tuple[pd.DataFrame, ...], area_m2: tuple[float, ...])
    # one table per surface: W/m2 per hour, columns "open" and "shaded" (mean over its panels)
ProductionResult.received() -> pd.DataFrame # kWh per hour on all panels, columns "open", "shaded"
ProductionResult.conversion -> float        # delivered / received after shade

# figures.py
energy_numbers(done: Simulated, language) -> dict[str, str]
    # received, received_m2, after_shade, production, per_kwp, conversion
# charts.py
energy_chart(done: Simulated, language) -> Chart   # per month: received after shade, delivered
# report.py: report_html also accepts Simulated, and then leaves out everything about money
```

**Steps**

- [x] Write the failing tests:
  - `test_received_uses_the_panel_area`: one unshaded surface of 20 default panels. `received()["open"].sum()` equals the sum of W/m² ÷ 1000 × 39.776 m², within 0.01%.
  - `test_received_after_shade`: an opaque building in front makes `shaded` lower than `open`. Without obstacles and terrain they are equal.
  - `test_old_file_gives_same_production`: `examples/stockholm_shaded.json`, which has no `goal`, loads as `"verdict"`, and gives the same `ac_kwh` as before this task. Store the expected yearly sum in the test.
  - `test_energy_goal_ignores_money`: with `goal="energy"`, `check_project` accepts a project whose finance has no cost and whose household has no use. An unknown goal raises `ProjectError`.
- [x] Run them, and see them fail. Then add the fields and make them pass. In `check_project`, skip `_check_money` for `"energy"`.
- [x] Rename the first loss stage. `stage_sunlight` becomes "What the sunlight could give at rated power" in both text files, and in `STAGE_LABELS` in `cli.py`.
- [x] Add `energy_numbers`, `energy_chart` and the energy version of the report. Test that the report of an energy run contains the received and delivered kWh, and neither "Net present value" nor "Verdict". The command `run` prints the received kWh and the share converted.
- [x] Interface tests, with the existing `app` fixture:
  - `test_energy_only_run`: choose "How much energy?", fill in place, roof and size only, press Calculate, and see `energy_numbers` and no verdict.
  - `test_switching_goal_keeps_values`: enter a cost, switch to energy and back, and the cost is still there.
- [x] Build it. A choice above the steps asks "What do you want to know?" with "Is it worth it?" and "How much energy?". The second hides the steps Use and Cost and the main fuse. `missing()` then checks only place, direction, pitch and size. `calculate()` runs `simulate_production` with the same sources, without prices and the recent year, so `session_state.analysis` can hold a `Simulated`.
- [x] The result page of an energy run shows, in this order: received, after shade, delivered and share converted as large numbers, `energy_chart`, the loss plot, and the shade tab.
- [x] Compare: if any chosen project is energy-only, compare only the energy numbers, and say so.
- [x] Run all tests, update logbook and status, commit.

### Task 27: Spread in the plots

**Covers:** VI-17, VI-18. **Files:** new `spread.py`, `charts.py`, `verdict.py`, `report.py`, `app/result.py`. **Tests:** new `test_spread.py`, `test_verdict.py`.

**Interfaces**

```python
# spread.py
KINDS = ("range", "sigma1", "sigma2", "sigma3", "none")
@dataclass(frozen=True)
class Spread:
    mean: pd.Series; low: pd.Series; high: pd.Series   # index 1 to 12
    years: int
def monthly_spread(hourly_kwh: pd.Series, kind: str = "range") -> Spread
def yearly_spread(hourly_kwh: pd.Series, kind: str = "range") -> tuple[float, float, float]

# charts.py
energy_chart(done, language, spread="range"); production_chart(done, language, spread="range")
outcome_chart(a: Analysis, language) -> Chart       # distribution of net present value
# verdict.py
Verdict(..., cash_low: np.ndarray, cash_high: np.ndarray)  # 10th and 90th percentile per year
```

**Steps**

- [x] Failing tests for `monthly_spread`, on three made-up years whose January sums are 10, 20 and 60 kWh:
  - `"range"` gives mean 30, low 10, high 60.
  - `"sigma1"` gives 30 ± 26.458 (sample standard deviation).
  - `"sigma3"` gives low 0, not a negative number.
  - One weather year gives `low == high == mean`, and the charts then draw no bars and say why.
- [x] Implement `spread.py` and add the bars to both charts. The table under each plot gets the columns lowest and highest. A line under the plot names the kind and the number of years, and says that the bars show weather only, not errors in the model.
- [x] Show `production_chart` on the energy tab of a verdict, above the plot of used, sold and bought power. That plot stays without bars (D113).
- [x] Failing test: `cash_low <= cash_high` in every year, both lie on the base case when all variation is off, and `outcomes` is identical to before for the same seed. Then keep the `CashFlow` that `Scenario.simulate` already calculates, and take the percentiles of its cumulative `net`.
- [x] Draw the band in `cash_chart`, and add `outcome_chart` with zero marked. Add the choice of spread beside the plots. The report uses the choice too.
- [x] Run all tests, update logbook and status, commit.

### Task 28: Saving to a chosen folder

**Covers:** IN-22. **Files:** `storage.py`, new `app/folders.py`, new `app/pick_folder.py`, `app/main.py`, `app/state.py`. **Tests:** `test_storage_jobs_places.py`, `test_app.py`.

**Interfaces**

```python
# storage.py
class FileExists(ProjectError): ...
LocalStore.save(project, filename: str | None = None, replace: bool = False) -> Path
# app/folders.py
own_computer() -> bool                    # server.address is localhost, 127.0.0.1 or ::1
pick_folder(start: Path) -> Path | None   # opens the system's window in a separate process
last_folder() -> Path; remember(folder: Path) -> None   # settings.json beside the projects folder
```

**Steps**

- [x] Failing tests:
  - Saving with the file name `house` writes `house.json` in the chosen folder.
  - Saving over a file that holds a project with another name raises `FileExists`, and `replace=True` allows it. The old file is unchanged after a refusal.
  - A folder that cannot be written to gives a `ProjectError` with a readable message.
  - `remember` and `last_folder` survive a restart. A remembered folder that is gone falls back to the standard one.
- [x] Implement them. `pick_folder.py` uses `tkinter` and prints the chosen path. It runs in its own process, because macOS allows windows only from the main thread. If there is no `tkinter` or no screen, return `None`, and the typed path is used instead.
- [x] In the sidebar, **Save** keeps saving where the project came from, and **Save as…** opens a box with folder, file name and **Choose folder**. The list of saved projects shows the current folder. All of this is hidden when `own_computer()` is false, as in the container, where the download button does the job.
- [x] Interface tests: save to a second folder, open it from there, and see that the box is missing when `server.address` is `0.0.0.0`.
- [x] Try the folder window by hand on Linux. Add Windows and Mac to the release checklist.
- [x] Run all tests, update logbook and status, commit.

### Task 29: Help with ENTSO-E

**Covers:** UX-12. **Files:** `prices.py`, `app/advanced.py`, text files. **Tests:** `test_rules_and_prices.py`, `test_app.py`.

**Interface:** `EntsoePrices.check_token() -> None` asks for one day of prices for zone SE3, without the cache or exchange rates. It raises `PriceError`, with `error_token` if the token is refused.

**Steps**

- [x] Read the official instructions in a browser first. The steps below come from search results, because the [help page](https://transparencyplatform.zendesk.com/hc/en-us/articles/12845911031188) refuses automatic reading.
  1. Register at [transparency.entsoe.eu](https://transparency.entsoe.eu/).
  2. Send an email to transparency@entsoe.eu with the subject "RESTful API access" and the registered address.
  3. Wait up to 3 working days for the answer.
  4. Log in, open My Account and generate the token.
- [x] Failing tests: `check_token` accepts a good reply, and reports a refused token and a network failure with different messages. The token never appears in a message.
- [x] Implement it. When ENTSO-E is chosen, show the steps, a button to the login page, a button to the official instructions, and **Check the token**. Say that the token is optional and what it improves. If `ENTSOE_TOKEN` is set on the computer, use it and say so, as the command line does.
- [x] Mention the option beside the price on the bill in the step Use, with a button that leads to it.
- [x] Run all tests, update logbook and status, commit.

### Task 30: Terrain without PVGIS

**Covers:** DS-7, VA-9, QU-8. **Files:** new `elevation.py`, `weather.py`, `analysis.py`, `cli.py`, `app/state.py`, `app/advanced.py`, `app/result.py`, `figures.py`, `pyproject.toml`, `uv.lock`, `validation/`. **Tests:** new `test_elevation.py`.

**Changed while building (D138):** the tiles are read by the tool itself, so rasterio is not needed.

**Interfaces**

```python
@dataclass(frozen=True)
class Elevation:
    x_m: np.ndarray; y_m: np.ndarray   # (cells,), from the site origin
    height_m: np.ndarray               # (cells,), above sea level
    cell_m: float; source: str; downloaded_at: str

class ElevationSource(Protocol):
    def fetch(self, location: Location, reach_m: float, cell_m: float) -> Elevation: ...

class CopernicusSource:                # also a HorizonSource
    def __init__(self, cache_dir: Path, read: Callable = read_tile)
    def fetch(...) -> Elevation
    def fetch_horizon(self, location) -> HorizonData

def horizon_from(near: Elevation, far: Elevation, steps: int = 48) -> tuple[float, ...]
```

Fixed values, from the trial (D114, D115): near cells 30 m out to 5.5 km, far cells 240 m out to 60 km, nothing closer than 100 m, and each height lowered by 0.87 × d² ÷ (2 × earth radius) for curvature and refraction.

**Steps**

- [x] Read the licence of GLO-30 Public at its source. Write the required credit line into the logbook, the README and `data_sources`. If it does not allow this use, stop and report.
- [x] Failing tests for `horizon_from`, without network:
  - Flat land and sea give 0 in all directions.
  - A ridge 500 m high, 5 km to the north, gives 5.69° at north within 0.5°, and 0 at south.
  - A 20 m building 50 m away changes nothing.
  - A site on a hill, with lower land around it, gives 0 and not a negative number.
- [x] Failing tests for the source, with a fake `read`: a site beside a tile border joins the tiles. A tile that does not exist (404) counts as sea. A network failure raises `HorizonError`. A second call reads the cache.
- [x] Implement with rasterio, reading only the needed window of the tiles at `https://copernicus-dem-30m.s3.amazonaws.com/`, on the matching overview level.
- [x] Replace the setting `terrain: bool` by `terrain: "copernicus" | "pvgis" | "none"`, with `copernicus` as default. Add `--terrain` to the command line, and keep `--no-horizon`. After a failure, offer the other source and going on without terrain. When the user switches from PVGIS weather to Open-Meteo, terrain now stays on.
- [x] Add the comparison with PVGIS to `validation/record_pvgis.py` and `tests/validation/`: Stockholm and Chamonix (45.9237, 6.8694), yearly production within 1%. It is skipped until PVGIS is back.
- [x] Check that the install works in the container and with all three start scripts, because rasterio adds up to 40 MB.
- [x] Run all tests, update logbook and status, commit.

### Task 31: House parts, roof faces and their shade

**Covers:** IN-21, SH-13. **Files:** `project.py`, new `house.py`, `layout.py`, `shading.py`, `production.py`, `scene.py`, `scene_figure.py`. **Tests:** new `test_house.py`, `test_shading.py`, `test_project.py`.

**Interfaces**

```python
# project.py
ROOFS = ("flat", "single", "gable", "hip")
@dataclass(frozen=True)
class RoofPart:
    name: str
    x_m: float; y_m: float             # centre
    length_m: float; width_m: float    # the ridge runs along the length
    wall_height_m: float               # up to the lowest edge of the roof
    roof: str = "gable"
    pitch_deg: float = 27.0
    rotation_deg: float = 0.0          # compass direction of the length
    z_m: float = 0.0
Project(..., house: tuple[RoofPart, ...] = ())
Surface(..., part: str | None = None, face: str | None = None,
        across_m: float = 0.0,         # panel field's middle, from the middle of the face
        up_m: float | None = None)     # from the lowest edge. None: the edge margin

# house.py
@dataclass(frozen=True)
class Face:
    name: str; corners: np.ndarray     # (n, 3), counter-clockwise from outside
    tilt_deg: float; azimuth_deg: float
faces(part) -> tuple[Face, ...]
planes(part) -> np.ndarray             # (k, 4): the solid is where normal @ p <= d
part_mesh(part) -> Mesh
with_house(project) -> Project         # fills in tilt, azimuth, x, y, z and roof size of each
                                       # surface that has a part. The rest is unchanged
panels_that_fit(project, surface) -> np.ndarray   # bool per panel
fill_face(project, surface) -> Surface            # most panels in equal rows
```

| Roof | Faces |
| --- | --- |
| flat | `top` |
| single | `slope`, falling to the right of the length direction |
| gable | `left`, `right` |
| hip | `left`, `right`, `front`, `back`. Needs length ≥ width |

Right is `rotation_deg` + 90°, and front faces `rotation_deg`.

**Steps**

- [x] Failing geometry tests. A gable part of 10 × 8 m with 3 m walls, 45° pitch and rotation 90° has faces towards 180° (`right`) and 0° (`left`), each 10 × 5.657 m, and a ridge at 7 m. A square hip roof is a pyramid. A hip roof with length < width raises `ProjectError`, as do part names used twice and a surface that names an unknown part or face.
- [x] Implement `faces`, `planes`, `part_mesh` and `with_house`. Call `with_house` first in `check_project`, `simulate` and `scene_figure`, so that everything after it sees ordinary surfaces.
- [x] Failing shade tests:
  - A flat-roofed part gives exactly the same `direct_share` and `sky_share` as a `Building` of the same size.
  - A gable part never shades panels on its own faces.
  - In an L-shaped house, the crossing part shades the nearer panels more than the farther ones.
  - 10,000 random rays against a triangle test of `part_mesh` give no differences, as was done for D28.
- [x] Implement the crossing test for `planes`. Every part is convex, so a ray crosses it when it enters the last plane before it leaves the first. Lift panel points 5 cm off their face. House parts are opaque.
- [x] Failing fit tests: on a hip end of 8 m width, panels that stick out over the hips do not fit. Panels inside a crossing part do not fit. `fill_face` never returns a field with a panel that does not fit, and on a plain gable face it finds as many as `check_fit`.
- [x] Implement them, and use `panels_that_fit` for the warning when a surface has a part. The warning gives the number of panels that do not fit.
- [x] `test_old_file_gives_same_production` from Task 26 still passes. A project with a house survives saving and loading.
- [x] Speed (QU-6): one year, 20 panels, 10 obstacles and 3 house parts stay under 30 seconds.
- [x] Add `examples/stockholm_l_house.json`. Run all tests, update logbook and status, commit.

### Task 32: Map editor

**Covers:** VI-5, UX-10. **Files:** new `geo.py`, new `app/site_map/` (`__init__.py`, `editor.js`, `editor.css`, `vendor/`), `pyproject.toml`. **Tests:** new `test_geo.py`, new `test_site_map.py`, new `tests/browser/test_editor.py`.

**Interfaces**

```python
# geo.py
to_map(location, x_m, y_m) -> tuple[float, float]       # latitude, longitude
to_site(location, latitude, longitude) -> tuple[float, float]
rectangle_from(corners) -> tuple[float, float, float, float, float]  # x, y, length, width, rotation

# app/site_map/__init__.py
def shapes(project: Project) -> list[dict]
    # id such as "house[0]", "obstacles[2]" or "surfaces[1]", kind, name, corners, whether locked
def shadows(project: Project, moment: pd.Timestamp) -> list[dict]
    # outline on the ground of every shadow, and the sun's direction
def apply_change(project: Project, change: dict) -> Project
    # change: {"revision": int, "do": "add"|"move"|"remove", "id" or "kind", "corners": [[lat, lon], ...]}
def site_map(project, revision, selected, moment, key) -> dict | None
    # returns {"change": ...} or {"selected": id}
```

`editor.js` contains no geometry. It draws what `shapes` gives, and reports corners.

**Steps**

- [x] **Trial first.** Build the smallest version: one rectangle on the map, through `st.components.v2`. Go on only if all of this holds in Chromium and Firefox:
  - Dragging and turning changes its length and width by less than 1 cm.
  - The map keeps its position and zoom, without flicker, when Streamlit runs again.
  - A change reaches Python within half a second.

  If not, write the findings in the logbook, and ask the owner before choosing another way.
- [x] Failing tests for `geo.py`: going to the map and back changes a point 200 m away by less than 1 mm, also at 68° north. `rectangle_from` finds a rectangle turned by 30° again. Three points, or points on one line, raise `ProjectError`.
- [x] Failing tests for `apply_change`: add each kind, move one, and remove one from the middle of the list, after which the `sources` of later ones still belong to the right object. Removing a house part also removes its panel surfaces. A change with an old `revision` returns the project unchanged.
- [x] Failing test for `shadows`: at noon on 21 March, the shadow of a 5 m pole-like building in Stockholm reaches as far north as its height ÷ tan(sun height), within 1%. Below the horizon there are none.
- [x] Implement them. New objects get visible starting values, marked as defaults: walls 3 m, buildings 5 m, trees 8 m high with a 5 m crown. Moving the place moves the whole drawing (D117), and the interface says so if something has been drawn.
- [x] Build the editor. Buttons: House part, Building, Tree, Shape. Click to select, drag to move, handles to resize and turn. House parts, panel fields and obstacles have different colours and patterns. Panel fields and house parts in use are drawn on top. An arrow shows which way each panel field faces. The shadows and the sun's direction are drawn for the chosen date and time. The map can be enlarged beyond the last zoom level of OpenStreetMap. Credit OpenStreetMap on the map.
- [x] *(Changed while building: plain Leaflet with our own handles, without Leaflet-Geoman, see D143.)* Ship Leaflet in `vendor/` with its licence, add them to `package-data`, and let `tools/check_licences.py` list them.
- [x] Browser test with Playwright, as an optional dependency group `browser` and a job of its own on GitHub: draw a building, drag it, reload the page state, and check the position in the project. The tests without a browser have missed such errors before (D101).
- [x] Run all tests, update logbook and status, commit.

### Task 33: Roof and size steps with live 3D

**Covers:** UX-9, and IN-21 and VI-5 in the interface. **Files:** new `app/roof.py`, `app/setup.py`, `app/site.py`, `app/advanced.py`, `app/main.py`, `scene_figure.py`, text files. **Tests:** `test_app.py`, `test_scene.py`, `tests/browser/`.

```
Step 2, Roof                                     Step 3, Size
+--------------------+--------------------+      Same map and 3D view. Below them,
| MAP                | 3D, follows edits  |      for each roof face:
| [House][Box][Tree] |        N           |        South side   [ 14 ] panels  [Fill]
|   +------+         |      /\            |        East side    [  0 ] panels  [Fill]
|   |======|   ()    |   __/  \__   ()    |      14 panels, 6.2 kWp, all fit
|   +------+         |  |________|  ||    |
+--------------------+--------------------+
| Selected: Main house                    |
| roof [gable v]  pitch [27]  walls [3.0] |
| length [10]  width [8]  direction [90]  |
+-----------------------------------------+
| No drawing? Choose direction and pitch  |
+-----------------------------------------+
```

**Interface:** `preview_figure(project, moment: pd.Timestamp, language) -> go.Figure` in `scene_figure.py`. It draws one moment without playback, and keeps the camera between changes (`uirevision`).

**Steps**

- [x] Failing tests: `preview_figure` has no frames, and is built in under 0.3 s for 3 parts, 10 obstacles and 40 panels. It also works before any panels are chosen.
- [x] Move `_roof` and `_size` from `setup.py` to `roof.py`, and build the layout above. These two steps use the full page width. On a narrow window the 3D view comes below the map.
- [x] Failing interface tests, then the code: changing the pitch in the form changes the 3D figure in the same run. **Fill** sets the number from `fill_face`. Two faces with panels give two surfaces with the right directions.
- [x] Keep the quick way without drawing: direction and pitch from pictures (UX-2). It makes a loose surface, as today.
- [x] One choice of date and time above both views sets the shadows on the map and in 3D.
- [x] Every value that can be dragged has a field, so the editor works with the keyboard alone and without dragging (WCAG 2.2, 2.5.7). Put the height from a shadow beside the height field.
- [x] The tables of obstacles move into a closed box, "All obstacles as a table". **Site and shade** keeps the 3D view of a whole day, the sun path and the terrain. Old projects with loose surfaces look and work as before.
- [x] Browser test: from drawing a gable house to seeing panels on it in 3D. Time from a change to the new picture is under 1 second.
- [x] Run all tests, update logbook and status, commit.

### Task 34: Terrain in the 3D view

**Covers:** VI-19. **Files:** `elevation.py`, `scene.py`, `scene_figure.py`, `app/roof.py`, `app/site.py`. **Tests:** `test_elevation.py`, `test_scene.py`.

**Interfaces**

```python
# elevation.py
@dataclass(frozen=True)
class Ground:                       # z = east * x + north * y, 0 at the site origin
    east: float; north: float
def slope_near(near: Elevation) -> Ground          # least squares, cells from 30 to 150 m away
# scene.py
def shadow(mesh, azimuth_deg, elevation_deg, ground: Ground = Ground(0, 0), lift_m=0.0) -> np.ndarray
def landscape_mesh(near: Elevation, reach_m: float = 5000) -> Mesh
# scene_figure.py: scene_figure and preview_figure get ground=Ground(0, 0) and landscape=None
```

**Steps**

- [x] Failing tests: `slope_near` finds a slope of 10% to the south again, also with a few cells raised by 10 m. Shadows lie on the sloping ground. On flat ground, `shadow` gives the same points as before.
- [x] Implement, with walls and trunks reaching down to the sloping ground.
- [x] Add the switch **Near the house / Landscape**. The landscape shows 5 km around at true proportions, with the house as a marker and the sun path above it. Load terrain in the background after the place is chosen. The 3D view must work without it.
- [x] Add **Set heights from the terrain**, which changes `z_m` of all house parts and obstacles, marks them as "data service", and can be undone. Nothing changes without this button (D116). Say that the data has cells of 30 m.
- [x] Look at one flat and one mountain site in a real browser.
- [x] Run all tests, update logbook and status, commit.

### Task 35: Building outlines from OpenStreetMap

**Covers:** UX-11. **Files:** new `outlines.py`, `app/roof.py`, `app/site_map/`. **Tests:** new `test_outlines.py`.

**Interface:** `buildings_near(location, cache_dir, radius_m=100, get=requests.get) -> list[Outline]`, where `Outline` holds `corners`, `height_m: float | None` and `name`. Height comes from the tag `height`, or `building:levels` × 3 m. Failures raise `PlaceError`.

**Steps**

- [x] Failing tests on a stored reply: reads outlines and heights, survives missing and odd tags such as `height=12 m`, and reports a busy server in plain words. The request holds coordinates only, and a general client name.
- [x] Implement it, with a button **Show buildings from OpenStreetMap**. The outlines appear in grey. A click offers "My house" or "A neighbour".
- [x] "My house" makes a `RoofPart` from the smallest rectangle around the outline, and says so if the outline covers under 90% of it. "A neighbour" makes a `Shape` with the exact outline. A missing height gets the default, and is marked as one.
- [x] Update the table of what leaves the computer in the user guide. Run all tests, update logbook and status, commit.

### Task 36: Guides, checks and acceptance

**Files:** `docs/`, `README.md`, status, release checklist.

- [x] Update the user guide and `calculations.md`: energy-only runs, house parts, terrain, error bars, saving, and what is sent where.
- [x] Repeat the accessibility check on every page, and use the roof step with the keyboard alone (UX-7).
- [x] Measure QU-6 and UX-9, and write the times in the status. *(Measured on the development computer, a desktop with a Ryzen 7 3700X, because no laptop was at hand.)*
- [ ] *(Waits for the owner, see the [release checklist](docs/release-checklist.md).)* Walk through the owner's six points with the owner, in a real browser. Anything they do not like is fixed before going on.
- [ ] *(Waits until the owner pushes the branch.)* All tests pass on Linux, Windows and macOS on GitHub. Then continue with Task 24, where the test with five people now covers the new steps.

### Task 37: Importing 3D files (after version 1)

**Covers:** IN-23. Not planned in detail. What is known today:

- Picking a face needs another 3D view, probably three.js (MIT), because Plotly cannot do it.
- STEP can be read in the browser with occt-import-js (LGPL 2.1, to be checked). It turns the model into triangles.
- Shade then needs a test against triangles, because imported buildings are not convex. The check in Task 31 already contains a slow version of it.
- Real files have no position or north direction, often use millimetres, and can have hundreds of thousands of triangles.

## Risks

- **The map editor may not feel smooth inside Streamlit.** The trial in Task 32 finds out before anything is built on it. *(It held in Chromium and Firefox.)*
- **People may expect to see their roof on the map.** OpenStreetMap shows outlines, not photographs, and many houses are missing. Free aerial photographs that need no account were not looked into.
- **The new terrain changes results** where hills matter. The PVGIS horizon can confirm it only when the service is back.
- **PVGIS is still offline.** This step does not depend on it, but the release does.
