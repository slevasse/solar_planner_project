# PV viability estimator

Estimates whether a photovoltaic (PV) installation is worth its cost: production with shade, use at home, battery, savings, Swedish tax rules and uncertainty, ending in a verdict. **The production figures have not been validated yet**, see below.

## Start

Download the project as a zip file, unpack it, and open the file for your computer in the `start` folder: `start-windows.bat`, `start-mac.command` or `start-linux.sh`. You do not need Python. The first start downloads what the tool needs. The [user guide](docs/user-guide.md) explains the rest.

In a container: `docker build -t pvviability .`, then `docker run -p 127.0.0.1:8501:8501 -v pvviability:/data pvviability`, and open http://localhost:8501. The tool has no accounts, so do not open it to a network that you do not trust.

## Documents

- [User guide](docs/user-guide.md)
- [How the calculations work](docs/calculations.md)
- [Contributing](CONTRIBUTING.md)
- [Requirements](PV%20viability%20estimator%20requirements%20specification.md), [their status](PV%20viability%20estimator%20requirements%20status.md) and the [logbook of decisions](LOGBOOK.md)
- [Release checklist](docs/release-checklist.md)

## Install with Python

You need Python 3.12 or later. The rest of this page is about the command line.

```
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -e ".[app]"
pvviability app                  # opens the interface in the browser
```

Saved projects and downloads go into your user folder. Set `PVVIABILITY_DATA` and `PVVIABILITY_CACHE` to keep them elsewhere.

## Estimate production

```
pvviability run examples/stockholm.json
```

The first run downloads sunlight and weather data from [PVGIS](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis_en) and keeps a copy, so later runs work offline. Only the coordinates and years are sent. All calculations run on your computer.

## Get a verdict

```
pvviability verdict examples/stockholm_verdict.json
```

This needs `household`, `tariff` and `finance` in the project file, as in [the example](examples/stockholm_verdict.json). Besides PVGIS, it downloads the sunlight of a recent year from [Open-Meteo](https://open-meteo.com/). Without market prices, it spreads the price on your bill over the hours in a typical pattern, and says so.

| Option | Effect |
| --- | --- |
| `--price-file FILE.csv` | Use your own spot prices, without VAT. Add `--price-unit` if they are not in SEK/kWh |
| `--market-prices` | Use Swedish market prices from [elprisetjustnu.se](https://www.elprisetjustnu.se/), without an account. Add `--price-source entsoe` for ENTSO-E, with your own token in the environment variable `ENTSOE_TOKEN` |
| `--bill-price` | Use the price on your bill, also if the project was saved with another source of prices |
| `--no-recent-year` | Do not contact Open-Meteo |
| `--rules RULES.json` | Use your own tax rules instead of [the built-in ones](src/pvviability/data/rules_SE.json) |

The options for `run` below work here too. To use measured electricity use, read a CSV file from your grid company into the project. The data stays on your computer:

```
pvviability meter my_home.json meter.csv --time-column Start --use-column kWh
```

## See the site

To see the site in 3D, with shadows moving through a day:

```
pvviability scene examples/stockholm_shaded.json --date 2026-06-21 --out scene.html
```

## Options for `run`

| Option | Effect |
| --- | --- |
| `--years 2005-2023` | Weather years to use, or a single year. The default is all of them |
| `--csv OUT.csv` | Save production for every hour, in UTC and local time, without ageing |
| `--weather open-meteo` | Take the long weather record from Open-Meteo instead of PVGIS |
| `--weather-file FILE` | Use hourly data downloaded from the PVGIS website, with slope 0 and radiation components |
| `--cache DIR` | Keep downloaded weather in another folder |
| `--accept-gaps` | Fill weather gaps over 3 hours with estimates, from other years or the days around |
| `--terrain pvgis` | Take the terrain from PVGIS instead of Copernicus. `none` leaves it out |
| `--no-horizon` | Leave out shade from hills and mountains, like `--terrain none` |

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
- `house` is optional: the parts of the house, each with a centre, a length, a width, a `wall_height_m` and a `roof` that is `flat`, `single`, `gable` or `hip`. See [examples/stockholm_l_house.json](examples/stockholm_l_house.json). Parts may overlap, and they shade each other's panels. `rotation_deg` is the compass direction of the length, along the ridge.
- A surface with `part` and `face` lies on that roof and gets its pitch, direction and place from it. The faces are `top` on a flat roof, `slope` on a single slope, `left` and `right` on a gable roof, and `left`, `right`, `front` and `back` on a hipped roof, as seen along the length. `across_m` and `up_m` move the panels on the face.
- `obstacles` is optional. See [examples/stockholm_shaded.json](examples/stockholm_shaded.json). Each has a `kind`: `building`, `tree`, `shape` or `forest`. Positions are in metres from `location`, with `x_m` to the east and `y_m` to the north. The same goes for a surface, whose position is the middle of its lowest edge.
- A `forest` has an `outline`, as corners from `x_m` and `y_m`, and a `height_m` above the ground, which its top follows. `holes` are its clearings, and `evergreen` is `true` or `false`. See [examples/mountain_forest.json](examples/mountain_forest.json).
- `transparency_pct` runs from 0 (blocks all light) to 100 (no effect), as one number or as twelve for January to December. A forest has `light_after_10m_pct` instead: the light left after every 10 m of trees. Files with the old field for a forest are converted.
- `price_year` is the last year of market prices, and `price_years` how many years to use, from 1 to 10. The normal values are 2025 and 3. `price_source` says where prices come from: `elprisetjustnu`, `entsoe`, `file` or `bill`. The interface saves it, and the command line uses it unless an option says otherwise.
- `growth_m_per_year` makes a tree grow. Only the verdict counts it.
- `horizon_deg` is optional: the height of the terrain in degrees, at equal steps clockwise from north. Without it, the terrain is calculated from Copernicus heights, out to `horizon_km` (1 to 100, normally 60).
- `rows` splits the panels into rows. Add `row_spacing_m` for free-standing rows on flat ground, measured from the front of one row to the front of the next.
- `roof_width_m` and `roof_length_m` are optional sizes of the roof across and up the slope. With both, the tool checks that the panels fit.
- `per_panel` under `inverter` is `true` for optimisers or microinverters. Otherwise the panels of a surface form one string, and shaded panels can hold back the rest.
- `household`: `yearly_kwh`, and in `heating_kwh` how much of it goes to electric heating. `ev_kwh` and `heat_pump_kwh` add future loads. `main_fuse_a` checks the main fuse.
- `battery` is optional. `{}` gives a 10 kWh battery. With `"strategy": "prices"`, it also charges from the grid when power is cheap.
- `tariff`: `contract` is `fixed`, `monthly`, `hourly` or `unknown`. `energy_price_per_kwh` is the supplier's price on the bill, including VAT. `grid_fee_per_kwh` and `supplier_fee_per_kwh` include VAT too. `peak_fees` is a list, each with a `price_per_kw` per month.
- `finance`: `installed_cost` without the battery, `battery_cost`, and optional settings such as `discount_rate_pct`. `loan_amount`, `loan_rate_pct` and `loan_years` add a loan.
- `country` is `SE`, or `other` if you enter `energy_tax_per_kwh`, `vat_pct` and `subsidy` yourself.
- `panel`, `inverter` and `losses` are optional, and so is every value inside them. Missing values get defaults.

When the tool saves a project, it writes out every value and lists the ones you did not enter under `sources`. If you edit such a value by hand, remove its line from `sources`.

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
