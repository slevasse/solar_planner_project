# Keeping it up to date

Some parts of the tool become wrong with time, although nobody has changed them. This page says what they are, when to look, and what happens if nobody does.

## The calendar

| When | What | How | If it is forgotten |
| --- | --- | --- | --- |
| **December, and when a law changes** | Tax rules | [A tax rule](common-changes.md#a-tax-rule) | Users are warned a year after `last_checked`. Until then, **the verdict can be wrong without a sign** |
| **February** | The year of prices | [The year of prices](#the-year-of-prices) | Nothing breaks, but new projects are compared with older and older prices |
| **February** | Fees, prices and usual panels | Go through the [assumptions](assumptions.md), first those with "placeholder" and those with a large effect | The start values become unusual. Users who enter their own numbers do not notice |
| **Every three months** | The services on the internet | [The services](#the-services-on-the-internet) | The first user finds out |
| **Every three months** | Packages | [Packages](#packages) | Known security holes stay, and a later update becomes hard |
| **October** | A new version of Python | Add it in [tests.yml](../../.github/workflows/tests.yml). Later, change the version in the start scripts and the [Dockerfile](../../Dockerfile) | Newcomers with a new Python cannot install it |
| **When PVGIS has new years or a new version** | The long record of weather | [PVGIS](#pvgis) | The tool goes on with the old one, as long as it is offered |
| **When a page of the interface changes** | Its guide in this documentation, and the pictures | Read it once more with the tool open. Run `python docs/screenshots.py`, and look at every picture | Users look for buttons that have another name |

## The year of prices

By default, the last three years with prices are compared hour by hour. The last of them is `price_year` in the class `Project` in [project.py](../../src/pvviability/project.py).

1. Wait until February. The satellite record is some weeks behind, and a year that is not complete is refused.
2. Change the number.
3. Run `python docs/generate.py` and the tests.
4. Renew the example of the guides. `python docs/example.py FOLDER` downloads its sunlight again, with FOLDER for what is kept meanwhile. `tests/test_guides.py` then names every figure in the guides that has changed. Write the new ones, and run `python docs/screenshots.py`.
5. Calculate an example and look at the table with one row for each year. A year that is very different from the others deserves a sentence in the logbook.

Saved projects keep the year they were made with, so their results stay the same.

The pattern of prices for people without market prices comes from three fixed years. `tools/build_price_pattern.py` makes it anew from open data.

## The services on the internet

The tests never use them, so nothing tells you when one changes. Run this with an empty folder for downloads:

```
PVVIABILITY_CACHE=$(mktemp -d) pvviability verdict examples/stockholm_verdict.json --weather open-meteo --accept-gaps
```

It should end within a minute with a verdict, and with the names of its sources. Then open the app, search for an address, press **Create all buildings** and calculate with market prices.

| Service | What for | Where in the code | If it disappears |
| --- | --- | --- | --- |
| PVGIS | Weather of about 19 years, hills | [weather.py](../../src/pvviability/weather.py) | Open-Meteo has the same satellite record. The user can choose it |
| Open-Meteo | Recent weather | [open_meteo.py](../../src/pvviability/open_meteo.py) | Verdicts still work with typical prices, but not with market prices |
| Copernicus, on Amazon | Heights | [elevation.py](../../src/pvviability/elevation.py) | Hills from PVGIS, and flat ground |
| elprisetjustnu.se | Swedish prices | [prices.py](../../src/pvviability/prices.py) | ENTSO-E with a token, a file, or the price on the bill |
| ENTSO-E and the ECB | Prices, and what a euro costs | [prices.py](../../src/pvviability/prices.py) | The others in the line above |
| OpenStreetMap, with Overpass and Nominatim | Map, buildings, forests, addresses | [outlines.py](../../src/pvviability/outlines.py), [places.py](../../src/pvviability/places.py) | Everything can be typed in and drawn by hand |

These are free services that others pay for. Never call one in a loop or while the user types, and read its rules before you change how it is used.

## PVGIS

`PVGIS_YEARS` and `PVGIS_URL` in [weather.py](../../src/pvviability/weather.py) hold the years and the version. After a change:

1. Give the files in the cache another name, as they are named after the version.
2. Run `python validation/record_pvgis.py` and `python validation/compare.py`.
3. Look for "2005" and "2023" in the text files and in this documentation.

## Packages

The start scripts and the container install exactly the versions in `uv.lock`. Everybody else gets the newest that `pyproject.toml` allows.

1. `uv lock --upgrade`
2. Run all tests, with the browser tests. Look at the map and the 3D view yourself.
3. `python tools/check_licences.py`

Take care with these:

- **pvlib** is held below the next version in `pyproject.toml`, because its models are part of the result. After raising it, compare the production of the examples before and after.
- **Streamlit** and **Plotly**: the map and the 3D view use parts that change more often than the rest.
- **Leaflet** is in `src/pvviability/app/site_map/vendor/` and **MathJax** in `docs/_static/mathjax/`. No tool updates them. The version of Leaflet is noted in [check_licences.py](../../tools/check_licences.py).
- **uv** itself has its version in the three start scripts and the Dockerfile.

## Making a release

1. Go through the [release checklist](../release-checklist.md). For the first release, some points need other people and other computers.
2. Check that the tax rules are right **today**.
3. Set `version` in `pyproject.toml`. If results change for the same project, raise at least the second number, and say in the notes which results change and why.
4. Run `uv lock`, all tests and the browser tests, and wait for the green mark on GitHub.
5. Merge into `main`. This also publishes the documentation.
6. Make a tag and a release on GitHub, with notes for users first and for programmers after that:

   ```
   git tag -a v0.2.0 -m "version 0.2.0"
   git push origin v0.2.0
   ```

7. Start it once with each start script, from the ZIP file of the release and on a computer without Python.

## Where decisions are written down

| Document | What for |
| --- | --- |
| [Requirements](../../PV%20viability%20estimator%20requirements%20specification.md) | What the tool has to do. Each has a number, such as SH-16, which you also find in the code |
| [Status](../../PV%20viability%20estimator%20requirements%20status.md) | Which of them are done, and how it was checked |
| [Logbook](../../LOGBOOK.md) | Every decision (D) and finding (F), with its reason. **Look here before you change something that seems strange.** It was probably tried |
| Implementation plans | How each step was built. History, not instructions |
