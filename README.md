# PV viability estimator

Estimates whether a photovoltaic (PV) installation is worth its cost. The project is at an early stage: so far it can read and check a project file. The production estimate comes next.

## Install

You need Python 3.12 or later.

```
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -e ".[test]"
```

## Run the tests

```
python -m pytest
```

## Project file

A project is one JSON file. See [examples/stockholm.json](examples/stockholm.json).

- `location`: latitude and longitude in degrees, north and east positive.
- `surfaces`: one entry per roof or ground surface. `tilt_deg` is 0 for flat and 90 for vertical. `azimuth_deg` is clockwise from north: 90 is east, 180 is south and 270 is west. Give either `panel_count` or `kwp`.
- `panel`, `inverter` and `losses` are optional, and so is every value inside them. Missing values get defaults.

When the tool saves a project, it writes out every value and lists the ones you did not enter under `sources`. If you edit such a value by hand, remove its line from `sources`.

## Licence

[AGPL-3.0](LICENSE)
