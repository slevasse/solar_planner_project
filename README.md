# PV viability estimator

Is solar worth it for your house? This tool calculates how much electricity the panels would give, with the shade of trees, buildings and mountains, and whether they are worth what they cost. It runs on your own computer, is free, and explains how it reaches its answer. Tax rules and market prices are included for Sweden.

![The page Result with the verdict Marginal: in 72% of 1,000 simulated futures, the example installation earns back more than it costs](docs/images/app/verdict.png)

**The production figures have not been compared with PVGIS yet,** the tool of the European Commission, because it has been unavailable. The result is an estimate, not financial advice.

## Start

Download the project as a zip file, unpack it, and open the file for your computer in the `start` folder: `start-windows.bat`, `start-mac.command` or `start-linux.sh`. You do not need Python. The first start downloads what the tool needs. Then follow **[Your first result](docs/use/first-result.md)**.

[Install and start](docs/use/install.md) has more, such as how to run it in a container.

## Documentation

- **[Using the tool](docs/use/index.md):** guides, how to understand the result, common problems, the project file and the command line.
- **[How the tool works](docs/develop/index.md):** every method with an example, how the code is built, and how to change it.
- **[Contributing](CONTRIBUTING.md):** the rules for changes.

For those who follow the project: the [requirements](PV%20viability%20estimator%20requirements%20specification.md), [their status](PV%20viability%20estimator%20requirements%20status.md), the [logbook of decisions](LOGBOOK.md) and the [release checklist](docs/release-checklist.md).

## Install with Python

You need Python 3.12 or later.

```
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -e ".[app]"
pvviability app                                     # opens the interface in the browser
pvviability verdict examples/stockholm_verdict.json # the same calculation in the terminal
```

The [command line](docs/use/command-line.md) has more commands.

## Run webapp from python

You need Python 3.12 or later. The rest of this page is about the command line.

```
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pvviability app                  # opens the interface in the browser
```

Saved projects and downloads go into your user folder. Set `PVVIABILITY_DATA` and `PVVIABILITY_CACHE` to keep them elsewhere.

## Data sources

- Sunlight and weather: PVGIS, European Commission, Joint Research Centre. It is also the second source for terrain.
- Terrain: calculated by this tool from [Copernicus GLO-30](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM), "produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved". The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30.
- Recent sunlight and weather: [Open-Meteo.com](https://open-meteo.com/), CC BY 4.0, with sunlight from EUMETSAT CM SAF SARAH-3 and weather from the Copernicus Climate Change Service.
- Typical household: house SFH11 in [WPuQ](https://zenodo.org/records/5642902) by Schlemminger and others, CC BY 4.0, scaled.
- Typical price pattern: averaged ratios derived from [Ember](https://ember-energy.org/data/european-wholesale-electricity-price-data/), CC BY 4.0, based on ENTSO-E.
- Market prices: [elprisetjustnu.se](https://www.elprisetjustnu.se/), or with your own token the ENTSO-E Transparency Platform, with exchange rates from the European Central Bank.
- Tax rules: Swedish law and Skatteverket, with the source of each rule in the rule file.
- Address search, maps and building outlines: OpenStreetMap contributors, through Nominatim and Overpass, under the Open Database License. The map is drawn with [Leaflet](https://leafletjs.com/), BSD-2-Clause, which is part of this tool.
- Panel library: California Energy Commission list of 2019, through pvlib and NREL SAM.
- Time zones: OpenStreetMap contributors, through timezonefinder, under the Open Database License.

## Licence

[AGPL-3.0](LICENSE)
