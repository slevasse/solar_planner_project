# PV viability estimator: step 1 implementation plan

Dec 28, 2026 · @swann

**For agentic workers:** REQUIRED SUB-SKILL: use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task by task. Steps use checkboxes for tracking.

**Goal:** A command-line tool that estimates the yearly electricity production of a PV installation from its location, orientation and panels, checked against PVGIS.

**Architecture:** A Python package downloads horizontal sunlight and weather once, caches it, then calculates everything locally. Each module has one job: project input, weather, tilted sunlight, production, command line. PVGIS production figures appear only in the validation tests.

**Tech stack:** Python 3.12+, pvlib 0.16, pandas, NumPy, pytest.

**Spec:** [PV viability estimator: requirements specification](https://claude.ai/artifact/13F422oKdrCcD7fsRrRB9Z)

## Scope of this step

Covered: IN-2, IN-3, IN-6 to IN-10, IN-16, IN-17, PR-1 to PR-4, DS-4 to DS-6, SH-7, QU-1, QU-2, QU-4, QU-5, QU-8, QU-9, QU-11, OS-1, ON-1, ON-3, VA-1 and VA-2.

Location is entered as coordinates only. Address lookup, terrain horizon, obstacles, electricity use, prices, battery, roof fit, the fuse check and the graphical interface belong to later steps.

## Global constraints

- Python 3.12 or later, on Windows, macOS and Linux.
- Licence AGPL-3.0. Every dependency must be compatible with it.
- All calculations run locally. No online calculation service is used for user results.
- Times are stored in UTC.
- Azimuth is clockwise from north everywhere: 0° north, 90° east, 180° south, 270° west.
- PVGIS is called at `https://re.jrc.ec.europa.eu/api/v5_3/` with `usehorizon=False`.
- The same project and cached data give identical results.
- Ordinary tests never use the network.

## Review focus

Five conditions most likely to catch a real user, each pinned by a test in the task named:

1. **PVGIS is offline.** Cached data is used, or the user gets a plain-language message (Task 2).
2. **PVGIS timestamps are not on the hour.** Rounding a 10-minute offset changed a trial east-facing result by over 5% (Tasks 2 and 3).
3. **Orientation is mixed up,** such as entering 0° for south. The tool warns about north-facing surfaces (Task 1).
4. **The sun never rises,** as in Kiruna in December. Production is zero, not blank or an error (Task 4).
5. **The location or years have no data.** The message says what is available (Task 2).

## Files

| File | Responsibility |
| --- | --- |
| `pyproject.toml`, `LICENSE`, `README.md` | Package setup, AGPL-3.0 text, how to install and run |
| `src/pvviability/project.py` | Project data, defaults, JSON load and save, input checks |
| `src/pvviability/weather.py` | Weather interface, PVGIS download, cache |
| `src/pvviability/irradiance.py` | Sunlight on a tilted surface |
| `src/pvviability/production.py` | Temperature, efficiency, losses, inverter, ageing |
| `src/pvviability/cli.py` | The `pvviability` command |
| `examples/stockholm.json` | Example project |
| `tests/conftest.py`, `tests/test_*.py` | Unit tests with synthetic weather |
| `validation/record_pvgis.py` | Downloads the PVGIS reference data once |
| `validation/compare.py` | Runs the tool with PVGIS’s settings and prints the differences |
| `validation/data/` | Stored PVGIS responses |
| `tests/validation/test_pvgis.py` | VA-1 and VA-2 |
| `.github/workflows/tests.yml` | Runs all tests on three operating systems |

## Task 1: Project file and input checks

**Files:** create `pyproject.toml`, `LICENSE`, `README.md`, `src/pvviability/__init__.py`, `src/pvviability/project.py`, `examples/stockholm.json`, `tests/test_project.py`, `.github/workflows/tests.yml`.

**Produces:** frozen dataclasses, each field shown with its default.

```python
Location(latitude: float, longitude: float)
Surface(name: str, tilt_deg: float, azimuth_deg: float,
        panel_count: int | None = None, kwp: float | None = None)
Panel(power_w=440.0, length_m=1.76, width_m=1.13, efficiency_pct=22.0,
      temp_coeff_pct_per_c=-0.30, noct_c=45.0,
      first_year_loss_pct=1.0, yearly_loss_pct=0.4)
Inverter(ac_rating_kw: float | None = None, efficiency_pct=97.0)
Losses(cables_pct=2.0, dirt_pct=2.0, snow_pct=2.0, mismatch_pct=2.0)
Project(name: str, location: Location, surfaces: tuple[Surface, ...],
        panel=Panel(), inverter=Inverter(), losses=Losses(),
        sources: dict[str, str] = {})  # e.g. {"panel.power_w": "default"}; ignored by ==

class ProjectError(ValueError)
Losses.total_pct -> float            # property: sum of the items
Project.surface_kwp(s: Surface) -> float
Project.total_kwp -> float           # property
Project.ac_rating_kw -> float        # property: given value, or total_kwp / 1.2
Project.source_of(field: str) -> str # "user", "default" or "data service"
load_project(path: Path) -> Project
save_project(project: Project, path: Path) -> None
check_project(project: Project) -> list[str]   # warnings; raises ProjectError
```

- [x] **Step 1: Set up the package.** Use a `src` layout, dependencies `pvlib>=0.16,<0.17`, `pandas` and `numpy`, a `test` extra with `pytest`, and `requires-python = ">=3.12"`.
- [x] **Step 2: Write the failing tests** in `tests/test_project.py`. `make(**surface)` is a local helper returning a one-surface Stockholm project (59.33, 18.07) with tilt 35, azimuth 180 and 20 panels unless overridden.

```python
def test_defaults():
    p = make()
    assert p.total_kwp == pytest.approx(8.8)
    assert p.ac_rating_kw == pytest.approx(8.8 / 1.2)
    assert p.losses.total_pct == 8.0

def test_round_trip(tmp_path):
    save_project(make(), tmp_path / "p.json")
    assert load_project(tmp_path / "p.json") == make()

@pytest.mark.parametrize("bad", [
    {"tilt_deg": 91}, {"tilt_deg": -1}, {"azimuth_deg": 360},
    {"panel_count": 0}, {"panel_count": None}, {"kwp": 5.0}])
def test_impossible_values_rejected(bad):
    with pytest.raises(ProjectError, match=next(iter(bad))):
        check_project(make(**bad))

def test_north_facing_warns():
    assert any("north" in w for w in check_project(make(azimuth_deg=0)))
    assert check_project(make()) == []

def test_unknown_key_is_named(tmp_path):
    f = tmp_path / "p.json"
    save_project(make(), f)
    f.write_text(f.read_text().replace('"tilt_deg"', '"tillt_deg"'))
    with pytest.raises(ProjectError, match="tillt_deg"):
        load_project(f)

def test_value_sources_survive_saving(tmp_path):
    f = tmp_path / "p.json"
    f.write_text(json.dumps({
        "name": "Test", "location": {"latitude": 59.33, "longitude": 18.07},
        "surfaces": [{"name": "Roof", "tilt_deg": 35, "azimuth_deg": 180, "panel_count": 20}],
        "panel": {"power_w": 440.0}}))
    save_project(load_project(f), f)
    p = load_project(f)
    assert p.source_of("panel.power_w") == "user"       # typed in, though equal to the default
    assert p.source_of("panel.noct_c") == "default"
    assert p.source_of("location.latitude") == "user"
```

- [x] **Step 3: Run** `pytest tests/test_project.py -v`. Expected: FAIL, module not found.
- [x] **Step 4: Implement `project.py`.** Exactly one of `panel_count` and `kwp` must be set. Error messages name the field. Also reject latitude outside ±90, longitude outside ±180 and an empty surface list. Warn when tilt is 10° or more and azimuth is below 45° or above 315°. Leave omitted optional fields at their defaults when loading.

  Record where values came from (IN-16). The saved file holds every value, so later changes to the defaults do not alter old projects, plus a `sources` object that lists each field not entered by the user. When loading, an omitted optional field becomes `default`, and a field that is present and not listed is `user`. For a project built in Python without `sources`, an optional field equal to its default counts as `default`. Code that changes a value must update its source.
- [x] **Step 5: Run** the same command. Expected: PASS.
- [x] **Step 6: Add the example and automatic tests.** The workflow runs `pytest` on Windows, macOS and Linux with Python 3.12 and 3.13.
- [x] **Step 7: Commit** with `git commit -m "add project file and input checks"`.

## Task 2: Weather download and cache

**Files:** create `src/pvviability/weather.py`, `tests/test_weather.py`.

**Consumes:** `Location` from Task 1.

**Produces:**

```python
@dataclass(frozen=True)
class WeatherData:
    frame: pd.DataFrame   # UTC index; columns ghi, dhi (W/m2), temp_air (C), wind_speed (m/s)
    source: str           # "PVGIS 5.3"
    database: str         # e.g. "PVGIS-SARAH3"
    downloaded_at: str    # ISO date-time, UTC

class WeatherError(RuntimeError)

@dataclass(frozen=True)
class Gap:
    start: pd.Timestamp   # first missing hour, UTC
    hours: int

class WeatherGapError(WeatherError):   # has .gaps, the gaps that need approval
fill_gaps(frame: pd.DataFrame, start_year: int, end_year: int,
          accept_long: bool = False) -> tuple[pd.DataFrame, tuple[Gap, ...]]

class WeatherSource(Protocol):
    def fetch(self, location: Location, start_year: int, end_year: int) -> WeatherData: ...
class PvgisSource:
    def __init__(self, cache_dir: Path, get=pvlib.iotools.get_pvgis_hourly): ...
```

- [x] **Step 1: Write the failing tests.** `fake_get` returns the `(data, metadata)` pair that pvlib 0.16 returns, with columns `poa_direct`, `poa_sky_diffuse`, `poa_ground_diffuse`, `temp_air` and `wind_speed`, and an index at 10 minutes past each hour. It records its keyword arguments in `fake_get.calls`.

```python
def test_request_settings(tmp_path):
    PvgisSource(tmp_path, fake_get).fetch(STOCKHOLM, 2021, 2023)
    kw = fake_get.calls[0]
    assert kw["usehorizon"] is False and kw["surface_tilt"] == 0
    assert kw["components"] is True and kw["url"].endswith("/api/v5_3/")

def test_columns_and_timestamps_kept(tmp_path):
    f = PvgisSource(tmp_path, fake_get).fetch(STOCKHOLM, 2021, 2023).frame
    assert list(f.columns) == ["ghi", "dhi", "temp_air", "wind_speed"]
    assert str(f.index.tz) == "UTC" and set(f.index.minute) == {10}

def test_cache_works_offline(tmp_path):
    first = PvgisSource(tmp_path, fake_get).fetch(STOCKHOLM, 2021, 2023)
    second = PvgisSource(tmp_path, failing_get).fetch(STOCKHOLM, 2021, 2023)
    pd.testing.assert_frame_equal(first.frame, second.frame, check_freq=False)
    assert second.downloaded_at == first.downloaded_at

def test_offline_without_cache(tmp_path):
    with pytest.raises(WeatherError, match="PVGIS could not be reached"):
        PvgisSource(tmp_path, failing_get).fetch(STOCKHOLM, 2021, 2023)

def test_years_outside_range(tmp_path):
    with pytest.raises(WeatherError, match="2005.*2023"):
        PvgisSource(tmp_path, fake_get).fetch(STOCKHOLM, 2020, 2024)

def test_pvgis_refusal_is_passed_on(tmp_path):
    with pytest.raises(WeatherError, match="Location over the sea"):
        PvgisSource(tmp_path, refusing_get).fetch(Location(58.0, 20.0), 2021, 2023)

def test_short_gap_is_interpolated_and_reported():
    w = weather(2022, 2023)
    filled, gaps = fill_gaps(w.drop(w.index[100:103]), 2022, 2023)
    assert filled.index.equals(w.index) and not filled.isna().any().any()
    assert gaps == (Gap(w.index[100], 3),)

def test_long_gap_needs_approval():
    w = weather(2022, 2023)
    broken = w.drop(w.index[100:104])
    with pytest.raises(WeatherGapError, match="4 hours"):
        fill_gaps(broken, 2022, 2023)
    filled, gaps = fill_gaps(broken, 2022, 2023, accept_long=True)
    assert filled.index.equals(w.index) and gaps[0].hours == 4

def test_missing_end_of_year_is_a_gap():
    w = weather(2022, 2023)
    with pytest.raises(WeatherGapError):
        fill_gaps(w.iloc[:-24], 2022, 2023)
```

`weather(first, last)` is a local helper that returns complete hourly frames at 10 minutes past the hour.

`failing_get` raises `requests.ConnectionError`. `refusing_get` raises `requests.HTTPError("Location over the sea")`.

- [x] **Step 2: Run** `pytest tests/test_weather.py -v`. Expected: FAIL, module not found.
- [x] **Step 3: Implement `weather.py`.** `ghi` is the sum of the direct and sky-diffuse columns, and `dhi` is the sky-diffuse column. Cache each request as compressed CSV plus a JSON file holding the other `WeatherData` fields. The file name uses coordinates rounded to 4 decimals and the years. Write to a temporary file and rename it, so an interrupted download leaves no broken cache. Treat a redirect or non-JSON reply as “could not be reached”.

  `fill_gaps` (DS-5) works on the frame from any weather source, and the cache keeps the data as downloaded. A gap is a missing hour or an empty value, counted against every hour of the requested years at the minute offset of the data. Gaps of up to 3 hours are interpolated linearly. Longer gaps raise `WeatherGapError` unless `accept_long` is set. They are then filled with the average for the same date and hour in the other years, and refused if no other year has it.
- [x] **Step 4: Run** the same command. Expected: PASS.
- [x] **Step 5: Commit** with `git commit -m "add PVGIS weather download and cache"`.

## Task 3: Sunlight on a tilted surface

**Files:** create `src/pvviability/irradiance.py`, `tests/conftest.py`, `tests/test_irradiance.py`.

**Consumes:** `Location`, and the weather frame columns from Task 2.

**Produces:**

```python
surface_irradiance(weather: pd.DataFrame, location: Location, tilt_deg: float,
                   azimuth_deg: float, albedo: float = 0.2) -> pd.DataFrame
# same index; columns poa_direct, poa_sky_diffuse, poa_ground_diffuse,
# poa_global (W/m2), aoi (degrees)

muneer_factor(tilt_deg: float, aoi_deg, elevation_deg, azimuth_diff_deg, beam_fraction)
# diffuse light on the surface divided by diffuse light on the horizontal

# tests/conftest.py
clear_sky(location: Location, year: int = 2023, minute: int = 10) -> pd.DataFrame
```

`clear_sky` returns synthetic weather. `ghi` comes from pvlib’s `haurwitz` clear-sky model, `dhi` is 20% of `ghi`, temperature is 10 °C and wind is 2 m/s.

- [x] **Step 1: Write the failing tests.** `total(tilt, azimuth, weather=None)` is a local helper giving the yearly `poa_global` sum in kWh/m² for Stockholm.

```python
def test_horizontal_equals_input():
    w = clear_sky(STOCKHOLM)
    assert total(0, 180, w) == pytest.approx(w.ghi.sum() / 1000, rel=1e-3)

def test_orientation_convention():
    south, east, west, north = (total(35, a) for a in (180, 90, 270, 0))
    assert south > east > north and south > west > north
    assert east == pytest.approx(west, rel=0.01)
    assert south == pytest.approx(2116, rel=0.005)

def test_timestamps_are_not_rounded():
    w = clear_sky(STOCKHOLM)
    rounded = w.set_axis(w.index.floor("h"))
    assert total(35, 90, rounded) / total(35, 90, w) > 1.04

def test_night_is_zero():
    out = surface_irradiance(clear_sky(STOCKHOLM), STOCKHOLM, 35, 180)
    assert not out.poa_global.isna().any() and (out.poa_global >= 0).all()
    assert out.poa_global.at[pd.Timestamp("2023-01-01 00:10", tz="UTC")] == 0

def test_muneer_known_answers():
    assert muneer_factor(0, 60, 30, 0, 0.5) == pytest.approx(1.0)       # flat
    assert muneer_factor(90, 120, 30, 180, 0.5) == pytest.approx(0.3560, abs=1e-4)  # sun behind
    # clear sky, sun straight at the surface: almost all diffuse light follows the sun
    assert muneer_factor(60, 0, 30, 0, 1.0) == pytest.approx(2.0)

def test_hourly_averages_use_their_centred_timestamp():
    kiruna = Location(67.86, 20.23)
    parts = [clear_sky(kiruna, minute=m) for m in (5, 15, 25, 35, 45, 55)]
    def yearly(w): return surface_irradiance(w, kiruna, 35, 90).poa_global.sum()
    mean = pd.concat(parts).groupby(lambda t: t.floor("h")).mean()
    mean.index = pd.DatetimeIndex(mean.index) + pd.Timedelta("30min")
    assert yearly(mean) == pytest.approx(np.mean([yearly(w) for w in parts]), rel=0.005)
```

- [x] **Step 2: Run** `pytest tests/test_irradiance.py -v`. Expected: FAIL, module not found.
- [x] **Step 3: Implement `surface_irradiance`** with pvlib’s `get_solarposition` (true `zenith`, not `apparent_zenith`) at the exact timestamps. Near sunrise and sunset, splitting out direct light is unstable, so use this rule:

```python
dni = ((ghi - dhi) / cos_zenith).where(elevation > 2, 0).clip(0, dni_extra)
dhi_used = (ghi - dni * cos_zenith.clip(0)).clip(0)   # keeps the total unchanged
```

  Direct light is `dni * cos(aoi)`, never negative. Ground-reflected light is `ghi * albedo * (1 - cos(tilt)) / 2`. Sky-diffuse light is `dhi_used * muneer_factor(...)`. [PVGIS uses the Muneer (1990) model](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/getting-started-pvgis/pvgis-data-sources-calculation-methods_en) and pvlib 0.16 does not include it, so it is written here. The formula follows the published [r.sun source](https://raw.githubusercontent.com/OSGeo/grass/main/raster/r.sun/rsunlib.c). Angles are in radians:

```python
kb  = dni / dni_extra                       # beam_fraction
sky = (1 + cos(tilt)) / 2
fg  = sin(tilt) - tilt * cos(tilt) - pi * sin(tilt / 2)**2
fx  = (0.00263 - 0.712 * kb - 0.6883 * kb**2) * fg + sky

tilt == 0:         1
cos(aoi) <= 0:     sky + 0.252271 * fg      # sun behind the surface
elevation >= 0.1:  fx * (1 - kb) + kb * cos(aoi) / sin(elevation)
elevation < 0.1:   fx * (1 - kb) + kb * sin(tilt) * cos(azimuth_diff) / (0.1 - 0.008 * elevation)
```

  Never return a negative factor. PVGIS satellite values are instantaneous at their timestamp. ERA5 values are hourly averages stamped at half past, the centre of the hour. Using the timestamp as given is therefore right for both.

- [x] **Step 4: Run** the same command. Expected: PASS.
- [x] **Step 5: Commit** with `git commit -m "add sunlight on tilted surfaces"`.

## Task 4: Production and losses

**Files:** create `src/pvviability/production.py`, `tests/test_production.py`.

**Consumes:** `Project`, `Panel` from Task 1. `surface_irradiance` and `clear_sky` from Task 3.

**Produces:**

```python
cell_temperature(poa_global, temp_air, wind_speed, noct_c: float)      # degrees C
relative_efficiency(effective_irradiance, cell_temp, temp_coeff_pct_per_c: float)
ageing_factor(year: int, panel: Panel) -> float                       # year 1 = first year

@dataclass(frozen=True)
class ProductionResult:
    ac_kwh: pd.Series                # per hour, UTC, without ageing
    stages_kwh: dict[str, float]     # average per year; keys in the order of Step 3
    def monthly(self) -> pd.Series   # average kWh, index 1-12
    def yearly(self) -> pd.Series    # kWh per calendar year
    def lifetime(self, panel: Panel, years: int = 25) -> pd.Series  # index 1..years

simulate(project: Project, weather: pd.DataFrame) -> ProductionResult
```

- [x] **Step 1: Write the failing tests.** `run(location=STOCKHOLM, **changes)` is a local helper that simulates the Task 1 test project with `clear_sky`.

```python
def test_cell_temperature_matches_noct():
    assert cell_temperature(800, 20, 1, 45) == pytest.approx(45)

def test_relative_efficiency():
    got = relative_efficiency(np.array([0, 100, 200, 1000, 1000.]),
                              np.array([25, 25, 25, 25, 50.]), -0.30)
    assert got == pytest.approx([0, 0.9284, 0.9683, 1.0, 0.925], abs=1e-3)

def test_yearly_total():
    assert run().ac_kwh.sum() == pytest.approx(15836, rel=0.005)

def test_stages_only_fall_and_end_at_output():
    r = run()
    s = r.stages_kwh
    assert s["system"] == pytest.approx(s["temperature"] * 0.92)
    assert s["output"] <= s["inverter"] <= s["system"]
    assert s["output"] == pytest.approx(r.ac_kwh.sum())

def test_inverter_limits_power():
    assert run(ac_rating_kw=4.0).ac_kwh.max() == pytest.approx(4.0)

def test_two_surfaces_share_one_inverter():
    r = run(surfaces=(EAST_10_PANELS, WEST_10_PANELS), ac_rating_kw=3.0)
    assert r.ac_kwh.max() <= 3.0

def test_polar_night():
    ac = run(location=Location(67.86, 20.23)).ac_kwh
    assert not ac.isna().any() and (ac >= 0).all()
    assert ac["2023-12-15":"2023-12-25"].sum() == 0

def test_ageing():
    assert ageing_factor(1, Panel()) == pytest.approx(0.99)
    assert ageing_factor(25, Panel()) == pytest.approx(0.894)
```

- [x] **Step 2: Run** `pytest tests/test_production.py -v`. Expected: FAIL, module not found.
- [x] **Step 3: Implement `production.py`** in this order. The stage names are fixed.

| Stage | Calculation |
| --- | --- |
| `sunlight` | `poa_global / 1000 × kWp` |
| `reflection` | Direct light × `iam.martin_ruiz(aoi)`, diffuse light × `iam.martin_ruiz_diffuse(tilt)` |
| `low_light` | × `relative_efficiency` at 25 °C |
| `temperature` | × `relative_efficiency` at cell temperature (replaces the 25 °C value) |
| `system` | × (1 − `losses.total_pct` / 100) |
| `inverter` | Sum of all surfaces × inverter efficiency |
| `output` | Limited to `ac_rating_kw` |

The two model formulas are:

```python
# Cell temperature: pvlib faiman with u1 = 6.2 and u0 set so that NOCT is met
u0 = 800 / (noct_c - 20) - 6.2

# Relative efficiency: g = irradiance / 1000, zero when g <= 0, never negative
(1 - 0.006756 * ln(g) - 0.016444 * ln(g)**2) * (1 + temp_coeff / 100 * (cell_temp - 25))
```

The low-light constants are pvlib’s `pvgis6` values for crystalline silicon. Ageing in year *n* is `1 − first_year_loss − (n − 1) × yearly_loss`. Production can rise slightly at the `temperature` stage in cold weather, which is correct.

- [x] **Step 4: Run** the same command. Expected: PASS.
- [x] **Step 5: Commit** with `git commit -m "add production model"`.

## Task 5: Command line

**Files:** create `src/pvviability/cli.py`, `tests/test_cli.py`. Modify `pyproject.toml` (command `pvviability`) and `README.md`.

**Consumes:** `load_project`, `check_project`, `PvgisSource`, `fill_gaps`, `simulate`.

**Produces:**

```python
main(argv: list[str] | None = None, source: WeatherSource | None = None) -> int
# pvviability run PROJECT.json [--years 2005-2023] [--csv OUT.csv] [--cache DIR] [--accept-gaps]
```

- [x] **Step 1: Write the failing tests.** `FakeSource` returns `clear_sky` data for 2023, `GappySource` returns the same with 5 hours missing, and `OfflineSource` raises `WeatherError("PVGIS could not be reached")`.

```python
def test_report(capsys):
    assert main(["run", "examples/stockholm.json", "--years", "2023"], source=FakeSource()) == 0
    out = capsys.readouterr().out
    for text in ("kWh per year", "kWh per kWp", "January", "December",
                 "reflection", "PVGIS", "estimate", "No shading included",
                 "440.0 W (default)", "No gaps"):
        assert text in out

def test_csv(tmp_path):
    f = tmp_path / "o.csv"
    main(["run", "examples/stockholm.json", "--years", "2023", "--csv", str(f)],
         source=FakeSource())
    assert f.read_text().splitlines()[0] == "time_utc,production_kwh"
    assert len(f.read_text().splitlines()) == 8761

def test_errors_are_plain(capsys, tmp_path):
    assert main(["run", str(tmp_path / "none.json")], source=FakeSource()) == 1
    assert main(["run", "examples/stockholm.json"], source=OfflineSource()) == 1
    err = capsys.readouterr().err
    assert "PVGIS could not be reached" in err and "Traceback" not in err

def test_long_gap_is_explained(capsys):
    args = ["run", "examples/stockholm.json", "--years", "2023"]
    assert main(args, source=GappySource()) == 1
    err = capsys.readouterr().err
    assert "5 hours" in err and "--accept-gaps" in err
```

- [x] **Step 2: Run** `pytest tests/test_cli.py -v`. Expected: FAIL, module not found.
- [x] **Step 3: Implement `cli.py`** with `argparse`. The report shows the average yearly output, its year-to-year standard deviation, kWh per kWp, the monthly table, the loss stages, first- and 25th-year output, any warnings, every input with its unit and source, the weather gaps found and how they were filled, and the data source with database and years. `--years` takes one year or a range. The default cache is a `pvviability` folder inside the user’s standard cache folder.
- [x] **Step 4: Run** the same command. Expected: PASS.
- [x] **Step 5: Commit** with `git commit -m "add command line"`.

## Task 6: Validation against PVGIS

**Files:** create `validation/record_pvgis.py`, `validation/compare.py`, `validation/data/`, `tests/validation/test_pvgis.py`. Modify `README.md`.

**Consumes:** `surface_irradiance` and `simulate`.

**Needs PVGIS online.** On 28 December 2026 its API redirected to a [service notice](https://joint-research-centre.ec.europa.eu/temporary-unavailability-services_en) saying “until 3 January (inclusive)”. Tasks 1 to 5 do not depend on it.

**Status, 29 December 2026:** Steps 1 and 3 are written and tried against a simulated PVGIS. Steps 2 and 4 to 6 wait for the service. Until the data is recorded, the validation tests are skipped.

| Site | Latitude | Longitude |
| --- | --- | --- |
| Malmö | 55.61 | 13.00 |
| Stockholm | 59.33 | 18.07 |
| Kiruna | 67.86 | 20.23 |
| Munich | 48.14 | 11.58 |
| Seville | 37.39 | −5.98 |

- [x] **Step 1: Write `record_pvgis.py`.** For each site and 2021–2023, store the horizontal hourly data and PVGIS’s own monthly results for seven orientations: flat, then 35° and 90° facing east, south and west. These come from the hourly tool (`seriescalc`), because the grid-connected tool (`PVcalc`) has no setting for years. Request the results with `pvcalculation=True`, `peakpower=1`, `loss=14`, `pvtechchoice="crystSi2025"` and `usehorizon=False`. Store the PVGIS version, database and settings beside each result.

  Also store four results from the grid-connected tool that the spec names for VA-2: Stockholm and Seville, each at 35° south and 90° east, with the same settings. Store 2005–2023 horizontal hourly data for these two sites, on the assumption that `PVcalc` averages the whole period of the database. Confirm this from the years in its reply.
- [ ] **Step 2: Run** `python validation/record_pvgis.py`. Expected: 7 hourly files (5 for 2021–2023, 2 for 2005–2023), 35 hourly-tool results and 4 grid-connected results. Check which database Kiruna used and that its timestamps match Task 3. Commit them.
- [x] **Step 3: Write the tests,** run for all 35 combinations, with settings matched to PVGIS: temperature coefficient −0.3015%/°C, NOCT 44.17 °C, one 14% loss, no ageing, 100% inverter efficiency and no power limit.

```python
def test_va1_sunlight(case):
    assert case.tool_poa_year == pytest.approx(case.pvgis_poa_year, rel=0.02)

def test_va2_production(case):
    year = case.pvgis_kwh_year
    assert case.tool_kwh_year == pytest.approx(year, rel=0.03)
    for tool, ref in zip(case.tool_kwh_month, case.pvgis_kwh_month):
        limit = 0.005 * year if ref < 0.03 * year else 0.05 * ref
        assert abs(tool - ref) <= limit
```

  Run `test_va2_production` for the 4 grid-connected cases as well, using the 2005–2023 weather.

- [ ] **Step 4: Run** `pytest tests/validation -v`. Expected: PASS for all 35 orientations and the 4 grid-connected cases.
- [ ] **Step 5: If any case fails, stop and report** a table of differences by site and orientation, from `python validation/compare.py`. Do not loosen a limit or add a correction factor without the owner’s decision.
- [ ] **Step 6: Add the results table to `README.md` and commit** with `git commit -m "validate production against PVGIS"`.

### Known risks

- **Sky model details.** The Muneer formula in Task 3 comes from the open r.sun code. PVGIS names the same model, but its own code may differ in detail. In a trial, Muneer gave 2.4% more than Hay-Davies facing east at 35° and 3.6% more on an east wall, so the choice matters for the 2% limit.
- **Kiruna’s data source.** Kiruna is probably outside satellite coverage and would then use ERA5. PVGIS does not document this for the site.
- **Colour of light.** PVGIS adjusts for the light spectrum and this step does not. A steady difference in VA-2 when VA-1 passes would point here.
- **Panel type.** The plan assumes that PVGIS’s `crystSi2025` option uses the same constants as pvlib’s `pvgis6` set. The first recording should confirm it.
