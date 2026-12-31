# The parts and the data

One package, `pvviability`, holds the calculation, the command and the interface. The calculation knows nothing about the other two. Everything that the interface can calculate, a Python program can calculate as well.

## The parts

A part only uses the parts below it. A file can also use others in its own part.

![Eight boxes on top of each other. From the top: use, output, all together, value, electricity, house and site, data from outside, and basis. An arrow says that each uses those below it.](../images/methods/parts-of-the-tool.svg)

<!-- table: parts -->

| Part | What it holds | Files |
| --- | --- | --- |
| **Use** | the command and the interface | [cli.py](../../src/pvviability/cli.py), [app/](../../src/pvviability/app/) |
| **Output** | numbers, words, plots and the report | [conclusion.py](../../src/pvviability/conclusion.py), [figures.py](../../src/pvviability/figures.py), [charts.py](../../src/pvviability/charts.py), [scene_figure.py](../../src/pvviability/scene_figure.py), [inputs.py](../../src/pvviability/inputs.py), [report.py](../../src/pvviability/report.py), [suggest.py](../../src/pvviability/suggest.py) |
| **All together** | the whole calculation, in one function | [analysis.py](../../src/pvviability/analysis.py) |
| **Value** | what the electricity is worth, the money over the years, and the verdict | [matching.py](../../src/pvviability/matching.py), [value.py](../../src/pvviability/value.py), [economics.py](../../src/pvviability/economics.py), [verdict.py](../../src/pvviability/verdict.py) |
| **Electricity** | what the panels produce, what the household uses, and the battery | [production.py](../../src/pvviability/production.py), [consumption.py](../../src/pvviability/consumption.py), [balance.py](../../src/pvviability/balance.py) |
| **House and site** | where everything is, and how much sun reaches it | [layout.py](../../src/pvviability/layout.py), [house.py](../../src/pvviability/house.py), [standing.py](../../src/pvviability/standing.py), [outlines.py](../../src/pvviability/outlines.py), [irradiance.py](../../src/pvviability/irradiance.py), [shading.py](../../src/pvviability/shading.py), [scene.py](../../src/pvviability/scene.py) |
| **Data from outside** | weather, terrain, prices and addresses, each kept on disk | [weather.py](../../src/pvviability/weather.py), [open_meteo.py](../../src/pvviability/open_meteo.py), [elevation.py](../../src/pvviability/elevation.py), [prices.py](../../src/pvviability/prices.py), [places.py](../../src/pvviability/places.py) |
| **Basis** | the project, the texts, files on disk, time and places | [project.py](../../src/pvviability/project.py), [words.py](../../src/pvviability/words.py), [storage.py](../../src/pvviability/storage.py), [library.py](../../src/pvviability/library.py), [rules.py](../../src/pvviability/rules.py), [tables.py](../../src/pvviability/tables.py), [localtime.py](../../src/pvviability/localtime.py), [geo.py](../../src/pvviability/geo.py), [jobs.py](../../src/pvviability/jobs.py), [spread.py](../../src/pvviability/spread.py) |

<!-- end -->

A test reads the imports of every file and compares them with this list. So if you add a file, add it to `PARTS` in [generate.py](../generate.py). If the test says that a file is below another one that it uses, the new code probably belongs in the higher file.

There is one exception. `check_project()` in `project.py` asks the house and the panels whether they fit, although these are higher up. It imports them only when it runs.

The [Python reference](python.md#every-module) says in one line what each file does.

## What happens after Calculate

![A chain of seven boxes. Project becomes WeatherData, ProductionResult, Period, CashFlow, Verdict and Analysis, with the function that does each step. Weather and terrain come in from outside at the second box, recent weather and prices at the fourth. A calculation for energy only stops at the third.](../images/methods/from-calculate-to-the-result.svg)

The whole chain is one function, `analyse()` in [analysis.py](../../src/pvviability/analysis.py). It is about 50 lines long, and the best place to start reading. The interface, the command `pvviability verdict` and Python programs all call it.

1. **Check and place.** `check_project()` stops with a `ProjectError` if something is missing or impossible. `with_house()` gives surfaces on the drawn house their direction, pitch and place.
2. **Fetch.** `Sources` holds one object for each kind of data. The calculation only calls their `fetch` methods, so it does not know where data comes from.
3. **Production.** `simulate()` gives the electricity of every hour in the long record.
4. **Match.** `build_period()` calculates the production again for the recent years, and puts it next to the use and the price of the same hours.
5. **Money.** A `Scenario` knows how to work out the payments of 25 years for any change of price, use or production. `base()` is the one without any change.
6. **Verdict.** `judge()` asks the same `Scenario` for 1,000 futures.
7. **Result.** `Analysis` keeps all of it. The pages, the plots and the report only read from it.

With the goal "energy only", the interface calls `simulate_production()`, which is steps 1 to 3.

### Try it yourself

This runs the chain by hand, with made-up weather, and shows what each step hands to the next. It needs no internet.

```python
>>> import pandas as pd, pvlib
>>> from pvviability.house import with_house
>>> from pvviability.matching import build_period
>>> from pvviability.production import simulate
>>> from pvviability.project import *
>>> from pvviability.rules import load_rules
>>> from pvviability.verdict import Scenario, judge
>>> project = with_house(Project(
...     "Example", Location(59.33, 18.07), (Surface("Roof", 35, 180, panel_count=20),),
...     household=Household(yearly_kwh=8000), finance=Finance(installed_cost=130_000),
...     tariff=Tariff(contract="monthly", energy_price_per_kwh=1.0)))
>>> check_project(project)      # no warnings
[]
```

The weather is a table with one row for each hour, in UTC. Every source gives the same four columns:

```python
>>> hours = pd.date_range("2021-01-01", "2024-01-01", freq="h", tz="UTC", inclusive="left")
>>> sun = pvlib.solarposition.get_solarposition(hours, 59.33, 18.07)
>>> light = 0.5 * pvlib.clearsky.haurwitz(sun.apparent_zenith).ghi
>>> weather = pd.DataFrame({"ghi": light, "dhi": 0.3 * light, "temp_air": 8.0,
...                         "wind_speed": 3.0}, hours)
>>> print(weather.loc["2022-06-21 10:00":"2022-06-21 12:00"].round(1))
                             ghi    dhi  temp_air  wind_speed
2022-06-21 10:00:00+00:00  407.6  122.3       8.0         3.0
2022-06-21 11:00:00+00:00  413.3  124.0       8.0         3.0
2022-06-21 12:00:00+00:00  401.6  120.5       8.0         3.0
```

`simulate()` turns it into electricity. The hours stay the same:

```python
>>> production = simulate(project, weather)
>>> print(production.ac_kwh.loc["2022-06-21 10:00":"2022-06-21 12:00"].round(2))
2022-06-21 10:00:00+00:00    3.80
2022-06-21 11:00:00+00:00    3.87
2022-06-21 12:00:00+00:00    3.72
Freq: h, Name: production_kwh, dtype: float64
```

`build_period()` adds the use and the price. Without a source of market prices, it makes typical ones from the price on the bill:

```python
>>> rules = load_rules("SE")
>>> period = build_period(project, weather, rules, None, None, None)
>>> print(period.frame.loc["2022-06-21 10:00":"2022-06-21 12:00"].round(2))
                           production_kwh  use_kwh  spot
2022-06-21 10:00:00+00:00            3.80      0.5  0.35
2022-06-21 11:00:00+00:00            3.87      0.5  0.30
2022-06-21 12:00:00+00:00            3.72      0.5  0.29
```

And the money. The first number is what the installation costs after the tax deduction. The others are what it gives back in the first two years:

```python
>>> scenario = Scenario(project, period, production, rules)
>>> print(scenario.base().net[0, :3].round())
[-111085.    6302.    6354.]
>>> judge(scenario).kind
'not_worth_it'
```

### Without blocking the page

A calculation takes from a few seconds to a few minutes. In the interface, `calculate()` in [state.py](../../src/pvviability/app/state.py) therefore starts a `Job` from [jobs.py](../../src/pvviability/jobs.py), which runs it in a thread. The page asks the job twice a second how far it is. `analyse()` calls `progress(share, step)` between its steps, and if the user has clicked **Cancel**, that call raises `Cancelled` and ends the calculation there.

## The rules that the code follows

- **A project cannot be changed.** `Project` and everything in it are frozen dataclasses. `with_value(project, "surfaces[0].tilt_deg", 30)` and `dataclasses.replace` give a new one. So a calculation in the background is never surprised by a change on the page, and the interface can compare two projects with `==` to see that a result is outdated.
- **Every value has a source.** `project.sources` says for each value who gave it: `user`, `default`, `house`, `data service` or `converted`. The interface shows it, and automatic changes never replace a value from the user.
- **Time is UTC** in all tables. Local time is only used for what depends on the clock, such as when people cook, and for showing.
- **Distances are metres from the site origin**: x to the east, y to the north, z up. See [Places and directions](methods/places.md).
- **Units are in the names:** `_kwh`, `_kw`, `_m`, `_deg`, `_pct`. A name with `_pct` holds 14 for 14%, while a share holds 0.14.
- **What the user can meet in the interface is a `Message`** with a key, not a sentence, because it is shown in two languages. The texts are in `data/texts_en.json` and `data/texts_sv.json`.
- **Only what a service needs is sent to it:** the place, the text of an address search, or the price zone and the dates. Never the name of the project, the use or the costs.

## What is stored on the computer

**Projects** are one JSON file each. `LocalStore` in [storage.py](../../src/pvviability/storage.py) writes to a temporary file and renames it, so an interrupted save never leaves half a project. Another way to store them, such as a database, only needs the methods of `ProjectStore`.

**Downloads** are kept, so that a second calculation is fast and works without internet:

| File in the cache folder | What it holds |
| --- | --- |
| `pvgis-5.3_…_2005-2023.csv.gz` and `.json` | Hourly weather, and where it came from |
| `open-meteo_…_2023-2025.csv.gz` and `.json` | The same from Open-Meteo |
| `copernicus-30_…_….npz` | Heights around the house |
| `copernicus-30_…_horizon.json`, `pvgis-5.3_…_horizon.json` | The hills in every direction |
| `elpriset_SE3_SEK_….csv`, `entsoe_…csv` | Spot prices |
| `openstreetmap-….json` | Outlines of buildings and forests |

The dots stand for the place and what was asked for. The folder is in the list of [environment variables](../use/settings.md).

**These files are never renewed.** If the same is asked for again, the old file is used, however old it is. That has two sides for you:

- To download something again, delete its file.
- Most of them do not hold the download itself, but what the tool worked out from it: heights in cells, the hills, outlines, prices for each kWh. **If you change how that is done, change the name of the file too.** Otherwise, everybody who has the old file keeps the old result, and you will wonder why your change does nothing.

## Old project files

A project file from an earlier version has to work, and to mean the same. There is no version number in it. Instead, three rules apply:

- **A new field needs a default** that gives the same result as before. The old file does not have the field, so it gets the default.
- **A field that is not known is an error,** as it may be a typing mistake that would otherwise change the result without anybody noticing.
- **A field with another meaning gets another name,** and `load_project()` in [project.py](../../src/pvviability/project.py) turns the old one into the new one.

There is one example of the third. Forests used to have `transparency_pct`, one share of light for any way through the trees. Now they have `light_after_10m_pct`. `_renew_forests()` reads the old field, works out the new one, and gives it the source `converted`, so that the user can see it. `test_forest.py` loads such a file.

**If you remove or rename a field,** add a function like that, and a test with a file as the old version wrote it.
