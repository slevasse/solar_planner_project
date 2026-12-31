# Python reference

Everything the tool does can be used from Python. The functions and classes on this page are meant for that. **Everything else can change without notice**, also between small versions.

```py
from pathlib import Path
from pvviability.analysis import Sources, simulate_production
from pvviability.project import load_project
from pvviability.weather import PvgisSource

project = load_project(Path("examples/stockholm.json"))
done = simulate_production(project, Sources(PvgisSource(Path("downloads"))), (2005, 2023))
print(done.production.yearly().mean())     # kWh in an average year
```

## Examples that you can try

These examples need no internet, so the tests of the project run them too. Instead of real weather, they use a made-up sky without clouds. That is also an example of how to add [your own source of data](#sources-of-data): any class with the right method will do.

```python
>>> import pandas as pd, pvlib
>>> from pvviability.weather import WeatherData
>>> class ClearSky:
...     """Two years without clouds. Half of the light is left, for the clouds of a real year."""
...     def fetch(self, location, start_year, end_year):
...         hours = pd.date_range(f"{start_year}-01-01", f"{end_year + 1}-01-01", freq="h",
...                               tz="UTC", inclusive="left")
...         sun = pvlib.solarposition.get_solarposition(
...             hours, location.latitude, location.longitude)
...         light = 0.5 * pvlib.clearsky.haurwitz(sun.apparent_zenith).ghi
...         frame = pd.DataFrame({"ghi": light, "dhi": 0.3 * light, "temp_air": 8.0,
...                               "wind_speed": 3.0}, hours)
...         return WeatherData(frame, "Made up", "none", "2026-12-31")
```

### Production of a project

```python
>>> from pvviability.analysis import Sources, simulate_production
>>> from pvviability.project import Location, Project, Surface
>>> project = Project("Example", Location(59.33, 18.07),
...                   (Surface("South roof", tilt_deg=35, azimuth_deg=180, panel_count=20),))
>>> sources = Sources(long_term=ClearSky())
>>> done = simulate_production(project, sources, years=(2022, 2023))
>>> print(f"{done.production.yearly().mean():,.0f} kWh a year")
7,689 kWh a year
>>> print(done.production.monthly().round().astype(int).tolist())      # January to December
[245, 399, 663, 820, 967, 984, 994, 898, 716, 526, 295, 181]
```

A project cannot be changed. `dataclasses.replace` makes a new one:

```python
>>> from dataclasses import replace
>>> from pvviability.project import Tree
>>> oak = Tree("Oak", x_m=-3, y_m=-8, height_m=9, crown_diameter_m=6, trunk_height_m=2)
>>> shaded = replace(project, obstacles=(oak,))
>>> done = simulate_production(shaded, sources, (2022, 2023))
>>> print(f"The oak takes {done.production.shade_loss:.1%} of the sunlight")
The oak takes 5.8% of the sunlight
```

### A verdict

A verdict also needs the household, the contract and the costs:

```python
>>> import datetime as dt
>>> from pvviability.analysis import analyse
>>> from pvviability.project import Finance, Household, Tariff
>>> house = replace(project, household=Household(yearly_kwh=8000),
...                 tariff=Tariff(contract="monthly", energy_price_per_kwh=1.0),
...                 finance=Finance(installed_cost=130_000))
>>> result = analyse(house, sources, (2022, 2023), today=dt.date(2027, 1, 1))
>>> result.verdict.kind, round(result.verdict.share_positive, 2)
('not_worth_it', 0.17)
>>> print(f"Paid back after {result.flow.payback_years():.0f} years")
Paid back after 19 years
```

### Comparing ten directions

```python
>>> for direction in range(90, 271, 20):
...     turned = replace(project.surfaces[0], azimuth_deg=direction)
...     done = simulate_production(replace(project, surfaces=(turned,)), sources, (2022, 2023))
...     print(f"{direction}° {done.production.yearly().mean():6,.0f} kWh")
90°  5,505 kWh
110°  6,294 kWh
130°  6,957 kWh
150°  7,418 kWh
170°  7,655 kWh
190°  7,658 kWh
210°  7,425 kWh
230°  6,960 kWh
250°  6,302 kWh
270°  5,510 kWh
```

## Projects

```{eval-rst}
.. autofunction:: pvviability.project.load_project
.. autofunction:: pvviability.project.save_project
.. autofunction:: pvviability.project.check_project
.. autoexception:: pvviability.project.ProjectError
```

`Project` and the classes in it are described with all their fields on the page [Project file](../use/project-file.md). They have the same names in Python.

## Calculating

```{eval-rst}
.. autofunction:: pvviability.analysis.simulate_production
.. autoclass:: pvviability.analysis.Simulated()
.. autofunction:: pvviability.analysis.analyse
.. autoclass:: pvviability.analysis.Analysis()
.. autoclass:: pvviability.production.ProductionResult()
   :members: shade_loss, received, conversion, monthly, yearly, lifetime
.. autofunction:: pvviability.report.report_html
```

## Sources of data

`Sources` says where the data comes from. Every part can be replaced by a class of your own with the same method.

```{eval-rst}
.. autoclass:: pvviability.analysis.Sources
```

| Part | Method that it needs | Classes that come with the tool |
| --- | --- | --- |
| `long_term`, `recent` | `fetch(location, start_year, end_year)` returns `WeatherData` | `PvgisSource`, `PvgisFile`, `OpenMeteoSource` |
| `horizon` | `fetch_horizon(location, reach_km)` returns `HorizonData` | `CopernicusSource`, `PvgisSource` |
| `ground` | `fetch(location, reach_m, cell_m)` returns `Elevation` | `CopernicusSource` |
| `market` | `fetch(zone, start, end)` returns prices per kWh. It also has a `name` and a `first` moment with prices | `ElprisetPrices`, `EntsoePrices` |

```{eval-rst}
.. autoclass:: pvviability.weather.WeatherData
.. autoclass:: pvviability.weather.HorizonData
.. autoclass:: pvviability.elevation.Elevation
.. autoclass:: pvviability.weather.PvgisSource
.. autoclass:: pvviability.weather.PvgisFile
.. autoclass:: pvviability.open_meteo.OpenMeteoSource
.. autoclass:: pvviability.elevation.CopernicusSource
.. autoclass:: pvviability.prices.ElprisetPrices
.. autoclass:: pvviability.prices.EntsoePrices
.. autoexception:: pvviability.weather.WeatherError
.. autoexception:: pvviability.prices.PriceError
```

## Every module

### The calculation, the texts and the command line

<!-- table: modules -->

| Module | What it does |
| --- | --- |
| [analysis.py](../../src/pvviability/analysis.py) | The whole calculation, from weather to verdict. The interface, the command line and Python code all use analyse() |
| [balance.py](../../src/pvviability/balance.py) | Where the electricity goes in every step: household first, then battery, then export |
| [charts.py](../../src/pvviability/charts.py) | Plots of the results. Every function returns a figure and a table with the same numbers |
| [cli.py](../../src/pvviability/cli.py) | The pvviability command |
| [conclusion.py](../../src/pvviability/conclusion.py) | The verdict in plain language |
| [consumption.py](../../src/pvviability/consumption.py) | Electricity use: a typical household, a meter file, and loads that will be added |
| [economics.py](../../src/pvviability/economics.py) | Yearly cash flow against the bill without the installation, and the figures based on it |
| [elevation.py](../../src/pvviability/elevation.py) | Terrain heights from Copernicus, and the horizon that follows from them (DS-7) |
| [figures.py](../../src/pvviability/figures.py) | The key numbers of a result (VI-14) and its data sources, for the interface and the report |
| [geo.py](../../src/pvviability/geo.py) | Between the map and the site: latitude and longitude, and metres from the site origin |
| [house.py](../../src/pvviability/house.py) | The house as simple parts with roofs: their faces, the panels on them, and their shape |
| [inputs.py](../../src/pvviability/inputs.py) | Every input of a project, with its label, unit and source, for people to read |
| [irradiance.py](../../src/pvviability/irradiance.py) | Sunlight on a tilted surface, from horizontal sunlight and the position of the sun |
| [jobs.py](../../src/pvviability/jobs.py) | Long calculations in the background, with progress and a way to stop them |
| [layout.py](../../src/pvviability/layout.py) | Where every panel is, in metres from the site origin: x east, y north, z up |
| [library.py](../../src/pvviability/library.py) | Panels to choose from: a few typical ones, and the CEC list that comes with pvlib |
| [localtime.py](../../src/pvviability/localtime.py) | Local time at a location. Everything is stored in UTC and only shown in local time |
| [matching.py](../../src/pvviability/matching.py) | One table with production, use and price for the same hours |
| [open_meteo.py](../../src/pvviability/open_meteo.py) | Satellite sunlight and weather from Open-Meteo, for recent years and as a second source |
| [outlines.py](../../src/pvviability/outlines.py) | Buildings and forests from OpenStreetMap, loaded only when the user asks (UX-11, UX-13, UX-14) |
| [places.py](../../src/pvviability/places.py) | Finding the coordinates of an address. Only the text that the user searches for is sent |
| [prices.py](../../src/pvviability/prices.py) | Electricity spot prices without VAT, in the project's currency per kWh |
| [production.py](../../src/pvviability/production.py) | Electricity production: shade, reflection, weak light, temperature, losses and inverter |
| [project.py](../../src/pvviability/project.py) | Project data: site, equipment, household, prices and finance, stored as one JSON file |
| [report.py](../../src/pvviability/report.py) | A report as one HTML file, which a browser can print to PDF (VI-15) |
| [rules.py](../../src/pvviability/rules.py) | Tax and subsidy rules, kept in dated files so that a change needs no code |
| [scene.py](../../src/pvviability/scene.py) | The site as 3D shapes, with the sun's path and shadows. Independent of any plotting tool |
| [scene_figure.py](../../src/pvviability/scene_figure.py) | The 3D view of the site, drawn with Plotly |
| [shading.py](../../src/pvviability/shading.py) | Shade from obstacles, terrain and other panel rows, for points in metres |
| [spread.py](../../src/pvviability/spread.py) | How much a result differs between weather years (VI-17) |
| [standing.py](../../src/pvviability/standing.py) | Buildings, trees and house parts stand on the ground, on every side (SH-16) |
| [storage.py](../../src/pvviability/storage.py) | Where projects are kept. Local files today, and replaceable by a database later |
| [suggest.py](../../src/pvviability/suggest.py) | The direction and pitch that pay best for one surface (PR-6) |
| [tables.py](../../src/pvviability/tables.py) | Reading CSV files from users: separators, decimal commas and local times |
| [value.py](../../src/pvviability/value.py) | What the solar power is worth in a year, against the bill without it |
| [verdict.py](../../src/pvviability/verdict.py) | Uncertainty and the verdict: low and high cases, simulated outcomes and what matters most |
| [weather.py](../../src/pvviability/weather.py) | Hourly weather and the terrain horizon: common interfaces, sources, cache and gap filling |
| [words.py](../../src/pvviability/words.py) | Everything the user reads, in English and Swedish. The texts are in data/texts_*.json |

<!-- end -->

### The interface

<!-- table: modules app -->

| Module | What it does |
| --- | --- |
| [app/__init__.py](../../src/pvviability/app/__init__.py) | The interface in the browser. Started with the command: pvviability app |
| [app/advanced.py](../../src/pvviability/app/advanced.py) | Every setting, with its unit and where the value came from (IN-16) |
| [app/compare.py](../../src/pvviability/app/compare.py) | Up to four saved designs side by side (VI-13) |
| [app/folders.py](../../src/pvviability/app/folders.py) | Where projects are saved, and the computer's own window for choosing a folder (IN-22) |
| [app/help.py](../../src/pvviability/app/help.py) | Terms, method, sources and licence |
| [app/main.py](../../src/pvviability/app/main.py) | Draws the page. Streamlit runs this file again after every click |
| [app/pick_folder.py](../../src/pvviability/app/pick_folder.py) | Shows a window for choosing a folder, and prints the choice. Run as a program of its own |
| [app/pictures.py](../../src/pvviability/app/pictures.py) | Small drawings for choosing the direction and the pitch of the roof |
| [app/result.py](../../src/pvviability/app/result.py) | The result: verdict first, then the numbers and plots behind it |
| [app/roof.py](../../src/pvviability/app/roof.py) | The steps "Roof" and "Size": the map and the live 3D view, with a field for every value |
| [app/setup.py](../../src/pvviability/app/setup.py) | The guided setup: only what the tool cannot know (UX-1) |
| [app/site.py](../../src/pvviability/app/site.py) | The site in 3D, and the buildings, trees and hills that give shade |
| [app/site_map/__init__.py](../../src/pvviability/app/site_map/__init__.py) | The map on which the house, the panels and the obstacles are drawn (VI-5, UX-10) |
| [app/site_map/live.py](../../src/pvviability/app/site_map/live.py) | The live 3D view. It keeps the camera while the project changes (UX-9) |
| [app/state.py](../../src/pvviability/app/state.py) | What one browser session remembers, and the widgets that change it |

<!-- end -->
