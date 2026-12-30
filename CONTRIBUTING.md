# Contributing

## Set up

You need Python 3.12 or later.

```
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -e ".[app,test]"
python -m pytest
pvviability app
```

The map and the live 3D view are also tested in a real browser. These tests are skipped without the extra `browser`:

```
python -m pip install -e ".[browser]"
python -m playwright install chromium
python -m pytest tests/browser   # PVVIABILITY_BROWSER=firefox uses another browser
```

## Rules

- Every requirement has a number in the [specification](PV%20viability%20estimator%20requirements%20specification.md). The [status document](PV%20viability%20estimator%20requirements%20status.md) says what is done.
- Record every decision in the [logbook](LOGBOOK.md), with its reason.
- Never loosen a validation limit to make a test pass.
- Add a test with every change. Tests must not use the internet.
- New dependencies need a licence that is compatible with AGPL-3.0. Check with `python tools/check_licences.py`, and update the pinned versions with `uv lock`.
- By contributing, you agree to license your work under AGPL-3.0.

## Where things are

| Part | Files in `src/pvviability` |
| --- | --- |
| Project file and its checks | `project.py`, `storage.py` |
| Sunlight, shade and production | `weather.py`, `open_meteo.py`, `irradiance.py`, `layout.py`, `shading.py`, `production.py` |
| House parts, terrain and ground | `house.py`, `elevation.py`, `standing.py`, `geo.py` |
| Buildings and forests from OpenStreetMap | `outlines.py` |
| Use, battery and prices | `consumption.py`, `balance.py`, `prices.py`, `matching.py`, `value.py` |
| Money and verdict | `rules.py`, `economics.py`, `verdict.py` |
| All of it together | `analysis.py` |
| Texts, plots and report | `words.py`, `charts.py`, `scene.py`, `scene_figure.py`, `report.py` |
| Command line and interface | `cli.py`, `app/` |
| Map editor and live 3D view | `app/site_map/`, with its scripts for the browser |

## Common changes

- **Tax rules:** add an entry with a start date and a source to `data/rules_SE.json`, and set `last_checked`. Keep old entries, because projects can use earlier dates. The tool warns when the file has not been checked for a year.
- **Texts:** edit `data/texts_en.json` and `data/texts_sv.json`. A test checks that they match.
- **A new language:** add a file with the same keys, and its name to `LANGUAGES` in `words.py`.
- **A new country:** add a `rules_XX.json` file, and the country to `COUNTRIES` in `project.py`.
- **A new kind of obstacle:** add a class to `project.py`, its shade to `shading.py`, its form to `scene.py` and its drawing to `app/site_map/`. The test `compare_shade` in `tests/test_site_map.py` checks that the map, the 3D view and the calculation agree.
- **A new data source:** write a class with the same methods as `WeatherSource`, `HorizonSource` or `PriceSource`.
