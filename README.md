# PV viability estimator

Estimates whether a photovoltaic (PV) installation is worth its cost. The project is at an early stage: so far it estimates yearly electricity production, including shade, but not storage or economics.

## Install

You need Python 3.12 or later.

```
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -e ".[app,test]"
```

## Estimate production

```
pvviability run examples/stockholm.json
```

The first run downloads sunlight and weather data from [PVGIS](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis_en) and keeps a copy, so later runs work offline. Only the coordinates and years are sent. All calculations run on your computer.

To see the site in 3D, with shadows moving through a day:

```
pvviability scene examples/stockholm_shaded.json --date 2026-06-21 --out scene.html
```

Options for `run`:

| Option | Effect |
| --- | --- |
| `--years 2005-2023` | Weather years to use, or a single year. The default is all of them |
| `--csv OUT.csv` | Save production for every hour, in UTC and local time, without ageing |
| `--cache DIR` | Keep downloaded weather in another folder |
| `--accept-gaps` | Fill weather gaps over 3 hours with the average of other years |
| `--no-horizon` | Leave out shade from hills and mountains |

## Run the tests

```
python -m pytest
```

## Validation against PVGIS

The production model is to be compared with PVGIS for five sites and seven orientations, with and without terrain. The reference data has not been recorded yet, because PVGIS was offline when this was written, so **the results are not validated yet** and the validation tests are skipped.

```
python validation/record_pvgis.py    # download the reference data once
python validation/compare.py         # show the differences
python -m pytest tests/validation    # check them against the limits
```

## Project file

A project is one JSON file. See [examples/stockholm.json](examples/stockholm.json).

- `location`: latitude and longitude in degrees, north and east positive.
- `surfaces`: one entry per roof or ground surface. `tilt_deg` is 0 for flat and 90 for vertical. `azimuth_deg` is clockwise from north: 90 is east, 180 is south and 270 is west. Give either `panel_count` or `kwp`.
- `obstacles` is optional. See [examples/stockholm_shaded.json](examples/stockholm_shaded.json). Each has a `kind`: `building`, `tree` or `shape`. Positions are in metres from a point you choose, with `x_m` to the east and `y_m` to the north. The same goes for a surface, whose position is the middle of its lowest edge.
- `transparency_pct` runs from 0 (blocks all light) to 100 (no effect), as one number or as twelve for January to December.
- `horizon_deg` is optional: the height of the terrain in degrees, at equal steps clockwise from north. Without it, the terrain comes from PVGIS.
- `rows` splits the panels into rows. Add `row_spacing_m` for free-standing rows on flat ground, measured from the front of one row to the front of the next.
- `roof_width_m` and `roof_length_m` are optional sizes of the roof across and up the slope. With both, the tool checks that the panels fit.
- `per_panel` under `inverter` is `true` for optimisers or microinverters. Otherwise the panels of a surface form one string, and shaded panels can hold back the rest.
- `panel`, `inverter` and `losses` are optional, and so is every value inside them. Missing values get defaults.

When the tool saves a project, it writes out every value and lists the ones you did not enter under `sources`. If you edit such a value by hand, remove its line from `sources`.

## Data sources

- Sunlight, weather and terrain: PVGIS, European Commission, Joint Research Centre.
- Time zones: OpenStreetMap contributors, through timezonefinder, under the Open Database License.

## Licence

[AGPL-3.0](LICENSE)
