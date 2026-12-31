# Files that can be read and written

## Files that you can load

Tables are text files (CSV) with a line of names above the columns. The columns are separated by semicolons, tabs or commas. Numbers may have a decimal comma or a decimal point. Lines with a title above the table are skipped.

### Electricity use

One row for every hour, half hour or quarter, with a time and a value in kWh:

```
Start;kWh
2025-01-01 00:00;0,42
2025-01-01 01:00;0,38
2025-01-01 02:00;0,37
```

- **Time:** the start of the step. Times such as `2025-01-01 00:00 - 01:00` work too. Without an offset such as `+01:00`, they are local time. If the file has values in the hour that is skipped in spring, it ignores summer time, and is read as standard time. A note says so.
- **Gaps** of up to 3 hours are filled from the values on both sides. For longer ones, the tool asks first. Then it uses the average for the same weekday and time.
- **At least a year** is needed for a verdict.

### Spot prices

The same form, with one price for every hour or quarter, without VAT. Negative prices are allowed. The unit is öre/kWh, SEK/kWh or SEK/MWh, which you choose when you load the file.

### Sunlight from PVGIS

If the tool cannot reach PVGIS, you can download the data on [its website](https://re.jrc.ec.europa.eu/pvg_tools/en/) yourself. Choose hourly data, slope 0 and **Radiation components**, all years, and the format CSV. Load it under **Advanced settings**, **Long weather record**. The command line also reads the JSON format, with `--weather-file`.

### Panels

**Advanced settings**, **Panel** reads and saves a panel as a small JSON file, with the names from the [project file](project-file.md#panel):

```json
{"power_w": 440, "length_m": 1.76, "width_m": 1.13, "temp_coeff_pct_per_c": -0.3}
```

### Tax rules

`--rules` reads your own rules instead of the built-in ones. Copy [rules_SE.json](../../src/pvviability/data/rules_SE.json) and change it. Every value has a date from which it applies, and a source.

### Projects

See [Project file](project-file.md).

## Files that you can save

| File | From | What is in it |
| --- | --- | --- |
| Project | **Save**, **Download the project file**, `pvviability meter` | Everything you entered. It contains your coordinates and your electricity use |
| Report | **Download the report** | One web page with the result, every input and every source. Your browser can print it or save it as PDF |
| Hours of the compared period | **Download all hours as CSV**, `verdict --csv` | Production, use, bought, sold, battery level and spot price for every step, which is an hour, or a quarter if the prices are per quarter |
| Hours of the long record | `run --csv`, and **Download all hours as CSV** if you only ask how much energy | Production and sunlight on the panels for about 20 years |
| 3D view | `pvviability scene` | One web page, which works without internet |

The tables have the time twice: in UTC, which has no gaps or doubles, and in local time.
