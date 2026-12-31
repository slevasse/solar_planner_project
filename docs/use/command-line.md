# Command line

Everything that the interface calculates can also be calculated in a terminal. [Install the tool with Python](../../README.md#install-with-python) first.

```
pvviability run examples/stockholm.json
```

`pvviability --help` lists the commands, and `pvviability run --help` the options of one. A command that cannot finish writes the reason and ends with the code 1.

## `pvviability run`

Estimates the production of a project, with the losses at each step. It needs only a place and panels.

```
pvviability run examples/stockholm_shaded.json --years 2019-2023 --csv hours.csv
```

<!-- table: options run -->

| Option | What it does |
| --- | --- |
| `PROJECT.json` | The project file |
| `--cache DIR` | Folder for downloaded data |
| `--terrain TERRAIN` | Where hills and mountains come from (default: copernicus). One of: `copernicus`, `pvgis`, `none` |
| `--no-horizon` | Leave out shade from hills and mountains |
| `--years FIRST-LAST` | Weather years to use, such as 2005-2023 or 2023 (default: all) |
| `--csv OUT.csv` | Save the hourly values |
| `--accept-gaps` | Fill weather gaps over 3 hours with estimates |
| `--weather WEATHER` | Where the long weather record comes from (default: pvgis). One of: `pvgis`, `open-meteo` |
| `--weather-file FILE` | Hourly data downloaded from the PVGIS website |

<!-- end -->

## `pvviability verdict`

Estimates whether a project is worth its cost. The project needs `household`, `tariff` and `finance`, as in [examples/stockholm_verdict.json](../../examples/stockholm_verdict.json).

```
pvviability verdict examples/stockholm_verdict.json --market-prices
```

Without an option for prices, it uses the source that the project was saved with. If there is none, it spreads the price on the bill over the hours in a typical pattern, and says so.

<!-- table: options verdict -->

| Option | What it does |
| --- | --- |
| `PROJECT.json` | The project file |
| `--cache DIR` | Folder for downloaded data |
| `--terrain TERRAIN` | Where hills and mountains come from (default: copernicus). One of: `copernicus`, `pvgis`, `none` |
| `--no-horizon` | Leave out shade from hills and mountains |
| `--years FIRST-LAST` | Weather years to use, such as 2005-2023 or 2023 (default: all) |
| `--csv OUT.csv` | Save the hourly values |
| `--accept-gaps` | Fill weather gaps over 3 hours with estimates |
| `--weather WEATHER` | Where the long weather record comes from (default: pvgis). One of: `pvgis`, `open-meteo` |
| `--weather-file FILE` | Hourly data downloaded from the PVGIS website |
| `--market-prices` | Use real market prices |
| `--bill-price` | Use the price on the bill, also if the project was saved with another source of prices |
| `--price-source PRICE_SOURCE` | Where market prices come from: elprisetjustnu.se, for Sweden (default), or ENTSO-E, with your token in ENTSOE_TOKEN. One of: `elprisetjustnu`, `entsoe` |
| `--price-file FILE.csv` | Spot prices without VAT, one per hour or 15 minutes |
| `--price-unit PRICE_UNIT` | Unit of the prices in the file (default: SEK/kWh). One of: `öre/kWh`, `SEK/kWh`, `SEK/MWh` |
| `--no-recent-year` | Do not download the sunlight of a recent year from Open-Meteo |
| `--rules RULES.json` | Your own tax rules instead of the built-in ones |

<!-- end -->

## `pvviability meter`

Reads measured electricity use from a file of your grid company, and saves it in the project. The data stays on your computer. See [which files can be read](files.md#electricity-use).

```
pvviability meter my_home.json meter.csv --time-column Start --use-column kWh
```

<!-- table: options meter -->

| Option | What it does |
| --- | --- |
| `PROJECT.json` | The project file |
| `METER.csv` | Measured use, with one time and one value in kWh per row |
| `--time-column NAME` | The column with the times, if the file has more than two columns |
| `--use-column NAME` | The column with the kWh |
| `--accept-gaps` | Fill gaps over 3 hours with the average for the weekday and time |
| `--out OUT.json` | Save as another project file |

<!-- end -->

## `pvviability scene`

Saves the site in 3D as one web page, with shadows that move through a day.

```
pvviability scene examples/stockholm_shaded.json --date 2026-06-21 --out scene.html
```

<!-- table: options scene -->

| Option | What it does |
| --- | --- |
| `PROJECT.json` | The project file |
| `--cache DIR` | Folder for downloaded data |
| `--terrain TERRAIN` | Where hills and mountains come from (default: copernicus). One of: `copernicus`, `pvgis`, `none` |
| `--no-horizon` | Leave out shade from hills and mountains |
| `--date YYYY-MM-DD` | The day to show (default: 21 June) |
| `--out OUT.html` | The web page to write (default: scene.html) |

<!-- end -->

## `pvviability app`

Opens the interface in the browser. It answers only your own computer, unless you give another address. **It has no accounts:** anybody who can reach it can open the saved projects.

<!-- table: options app -->

| Option | What it does |
| --- | --- |
| `--port PORT` | Number of the port on which the interface answers (default: 8501) |
| `--address ADDRESS` | Who may connect: this computer only (default), or 0.0.0.0 for all |
| `--no-browser` | Do not open a browser window |

<!-- end -->
