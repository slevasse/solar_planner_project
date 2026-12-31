# Project file

A project is one text file in the format JSON. The interface writes it, and you can also write or change it by hand. This is the smallest one that works, [examples/stockholm.json](../../examples/stockholm.json):

```json
{
  "name": "Stockholm example",
  "location": {"latitude": 59.33, "longitude": 18.07},
  "surfaces": [
    {"name": "South roof", "tilt_deg": 35, "azimuth_deg": 180, "panel_count": 20}
  ]
}
```

Everything that is left out gets its normal value. A name that the tool does not know is an error, so a typing mistake cannot go unnoticed.

**How to read the tables:**

- **Required** fields must be in the file.
- **Empty** is written as `null`, or the field is left out.
- *Currency* stands for the currency of the project, normally SEK.
- The limits are those that the tool checks. Unusual values that are still possible give a warning.

**Positions** are in metres from the location: `x_m` to the east, `y_m` to the north and `z_m` up. **Directions** are in degrees, clockwise from north. **Amounts** include VAT, unless the table says something else.

## The project

<!-- table: fields Project -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `name` | Shown in the interface and the report |  | **required** |  |
| `location` | See [Place](#place) |  | **required** |  |
| `surfaces` | See [Surfaces with panels](#surfaces-with-panels). At least one |  | **required** |  |
| `panel` | See [Panel](#panel) |  |  |  |
| `inverter` | See [Inverter](#inverter) |  |  |  |
| `losses` | See [Losses](#losses) |  |  |  |
| `obstacles` | See [What gives shade](#what-gives-shade) |  | none |  |
| `house` | See [House](#house) |  | none |  |
| `horizon_deg` | Hills and mountains. Heights of the terrain in degrees, at equal steps clockwise from north. When empty, they are calculated from satellite heights | ° | empty | each at least 0 and below 90 |
| `horizon_km` | Distance for hills and mountains. How far away the land can hide the sun | km | 60 | at least 1 and at most 100 |
| `goal` | `verdict` for everything, or `energy` to leave out money |  | `verdict` | `verdict`, `energy` |
| `country` | Country for tax rules. `other` means that you enter the taxes yourself |  | `SE` | `SE`, `other` |
| `price_year` | Last year whose sun, use and prices are compared. Without market prices, only this year is compared. With a meter file, the last measured year counts instead |  | 2025 | whole, at least 1983 and at most 2100 |
| `price_years` | Number of years with market prices. Up to and including the last one |  | 3 | whole, at least 1 and at most 10 |
| `price_source` | Where prices come from. Empty when nothing was chosen |  | empty | `elprisetjustnu`, `entsoe`, `file`, `bill` |
| `household` | See [Household](#household). Needed for a verdict |  | empty |  |
| `battery` | See [Battery](#battery). Empty means no battery, and `{}` one with the normal values |  | empty |  |
| `tariff` | See [Contract and fees](#contract-and-fees) |  |  |  |
| `finance` | See [Money](#money). Needed for a verdict |  | empty |  |
| `uncertainty` | See [Uncertainty](#uncertainty) |  |  |  |
| `sources` | Where values came from, see [Sources](#sources) |  |  |  |

<!-- end -->

## Place

<!-- table: fields Location -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `latitude` | Latitude. North is positive |  | **required** | at least -90 and at most 90 |
| `longitude` | Longitude. East is positive |  | **required** | at least -180 and at most 180 |

<!-- end -->

## Surfaces with panels

One entry for every group of panels on a roof or on the ground.

<!-- table: fields Surface -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `name` | Any text |  | **required** |  |
| `tilt_deg` | Pitch. 0 is flat, and 90 is a wall. `null` for a surface on a house part | ° | **required** | at least 0 and at most 90 |
| `azimuth_deg` | Direction, clockwise from north. 90 is east, 180 is south, 270 is west. `null` for a surface on a house part | ° | **required** | at least 0 and below 360 |
| `panel_count` | Number of panels. Give either this or `kwp` |  | empty | whole, at least 1 |
| `kwp` | Size in kWp, instead of a number of panels. Give either this or `panel_count` | kWp | empty | above 0 |
| `x_m` | Position to the east. Of the middle of the lowest edge of the panels | m | 0 |  |
| `y_m` | Position to the north. The same | m | 0 |  |
| `z_m` | Height of the lowest edge above the ground | m | 0 |  |
| `rows` | Rows of panels |  | 1 | whole, from 1 to the number of panels |
| `landscape` | Panels lie on their long side |  | `false` | `true` or `false` |
| `gap_m` | Gap between panels | m | 0.02 | at least 0 |
| `row_spacing_m` | Distance between free-standing rows. From the front of one row to the front of the next. When empty, all rows lie on one plane | m | empty | above 0, and at least the depth of a panel seen from above |
| `roof_width_m` | Roof width. Together with the length, it lets the tool check that the panels fit. When empty, nothing is checked | m | empty | above 0 |
| `roof_length_m` | Roof length up the slope. Along the ground for free-standing rows. When empty, nothing is checked | m | empty | above 0 |
| `edge_margin_m` | Free space along the roof edges | m | 0.3 | at least 0 |
| `part` | House part. The `name` of a house part. The surface then gets its pitch, direction and place from it. When empty, you give them yourself |  | empty |  |
| `face` | Roof face. Which side of the roof, as seen along its length. Needed with `part` |  | empty | `top`, `slope`, `left`, `right`, `front`, `back` |
| `across_m` | Panels moved to the right on the face. From the middle of the roof face | m | 0 |  |
| `up_m` | Lowest panel edge, up from the edge of the roof. When empty, it is the free space along the edges, or the middle of a flat roof | m | empty |  |

<!-- end -->

A surface with `part` and `face` lies on the roof of a house part. These are the faces, as seen along the length of the part:

| `roof` | Faces |
| --- | --- |
| `flat` | `top` |
| `single` | `slope` |
| `gable` | `left`, `right` |
| `hip` | `left`, `right`, `front`, `back` |

## House

One entry in `house` for every part of the house. The parts may overlap, and they shade each other's panels. See [examples/stockholm_l_house.json](../../examples/stockholm_l_house.json).

<!-- table: fields RoofPart -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `name` | Must differ from those of the other parts |  | **required** |  |
| `x_m` | East. Of the centre | m | **required** |  |
| `y_m` | North. Of the centre | m | **required** |  |
| `length_m` | Length, along the ridge. For a `hip` roof, at least the width | m | **required** | above 0 |
| `width_m` | Width | m | **required** | above 0 |
| `wall_height_m` | Wall height, up to the lowest roof edge | m | **required** | at least 0 |
| `roof` | Roof |  | `gable` | `flat`, `single`, `gable`, `hip` |
| `pitch_deg` | Pitch. Not used for a `flat` roof | ° | 27 | above 0 and at most 80 |
| `rotation_deg` | Direction of its length. Clockwise from north. A `single` slope falls to the right of it | ° | 0 |  |
| `z_m` | Height of the ground it stands on | m | 0 |  |

<!-- end -->

## What gives shade

Every entry in `obstacles` has a `kind`, which decides its other fields. See [examples/stockholm_shaded.json](../../examples/stockholm_shaded.json), and for a forest [examples/mountain_forest.json](../../examples/mountain_forest.json).

### `"kind": "building"`

<!-- table: fields Building -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `name` | Any text |  | **required** |  |
| `x_m` | East | m | **required** |  |
| `y_m` | North | m | **required** |  |
| `length_m` | Length | m | **required** | above 0 |
| `width_m` | Width | m | **required** | above 0 |
| `height_m` | Height | m | **required** | above 0 |
| `z_m` | Height of its base | m | 0 |  |
| `rotation_deg` | Direction of its length | ° | 0 |  |
| `transparency_pct` | Light let through. 0 blocks all light, and 100 none. One number, or twelve for January to December | % | 0 | at least 0 and at most 100 |

<!-- end -->

### `"kind": "tree"`

<!-- table: fields Tree -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `name` | Any text |  | **required** |  |
| `x_m` | East | m | **required** |  |
| `y_m` | North | m | **required** |  |
| `height_m` | Height. The whole tree, crown included | m | **required** | above 0 |
| `crown_diameter_m` | Crown width | m | **required** | above 0 |
| `trunk_height_m` | Trunk height | m | **required** | at least 0, and below `height_m` |
| `trunk_diameter_m` | Trunk width | m | 0.3 | above 0 |
| `z_m` | Height of its base | m | 0 |  |
| `evergreen` | Evergreen |  | `false` | `true` or `false` |
| `transparency_pct` | Light let through. One number, or twelve for the months. When empty: 20 with leaves from May to October, 60 without, and 10 if evergreen | % | empty | at least 0 and at most 100 |
| `growth_m_per_year` | Growth per year. In height. The crown grows with it. Only the verdict counts it | m per year | 0 | at least 0 and at most 5 |

<!-- end -->

### `"kind": "shape"`

An upright form of any outline.

<!-- table: fields Shape -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `name` | Any text |  | **required** |  |
| `outline` | Corners. `[x, y]` for each corner, in metres from `x_m` and `y_m` |  | **required** |  |
| `height_m` | Height | m | **required** | above 0 |
| `x_m` | East | m | 0 |  |
| `y_m` | North | m | 0 |  |
| `z_m` | Height of its base | m | 0 |  |
| `rotation_deg` | Direction of its length | ° | 0 |  |
| `transparency_pct` | Light let through. As for a building | % | 0 | at least 0 and at most 100 |

<!-- end -->

### `"kind": "forest"`

<!-- table: fields Forest -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `name` | Any text |  | **required** |  |
| `outline` | Corners. `[x, y]` for each corner, in metres from `x_m` and `y_m` |  | **required** |  |
| `height_m` | Height. Above the ground, which the top of the forest follows | m | 20 | above 0 |
| `holes` | Clearings. A list of outlines, from the same point |  | none |  |
| `x_m` | East | m | 0 |  |
| `y_m` | North | m | 0 |  |
| `evergreen` | Evergreen |  | `false` | `true` or `false` |
| `light_after_10m_pct` | Light left after 10 m. One number, or twelve for the months. When empty: 45 with leaves, 78 without, and 32 if evergreen | % | empty | at least 0 and at most 100 |

<!-- end -->

## Panel

<!-- table: fields Panel -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `power_w` | Power | W | 440 | above 0 |
| `length_m` | Length | m | 1.76 | above 0 |
| `width_m` | Width | m | 1.13 | above 0 |
| `efficiency_pct` | Efficiency (for information). It changes no result, as the size and the power already say it | % | 22 | above 0 and at most 100 |
| `temp_coeff_pct_per_c` | Power change with temperature. From the datasheet, for the power at its maximum (Pmax) | %/°C | -0.3 | at least -2 and at most 0 |
| `noct_c` | Nominal operating temperature. NOCT in the datasheet | °C | 45 | above 20 and at most 100 |
| `first_year_loss_pct` | Ageing in the first year | % | 1 | at least 0 and at most 100 |
| `yearly_loss_pct` | Ageing in later years, per year. Percentage points of the first power | % | 0.4 | at least 0 and at most 100 |

<!-- end -->

## Inverter

<!-- table: fields Inverter -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `ac_rating_kw` | Inverter power. When empty, the total power of the panels divided by 1.2 | kW | empty | above 0 |
| `efficiency_pct` | Inverter efficiency | % | 97 | above 0 and at most 100 |
| `per_panel` | Optimisers or an inverter on every panel. Then shaded panels do not hold back the others |  | `false` | `true` or `false` |

<!-- end -->

## Losses

Each is a share of the power that is left.

<!-- table: fields Losses -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `cables_pct` | Cables | % | 2 | at least 0 and at most 100 |
| `dirt_pct` | Dirt | % | 2 | at least 0 and at most 100 |
| `snow_pct` | Snow. One number, or twelve for January to December | % | 2 | at least 0 and at most 100 |
| `mismatch_pct` | Differences between panels | % | 2 | at least 0 and at most 100 |

<!-- end -->

## Household

<!-- table: fields Household -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `yearly_kwh` | Electricity use per year. Give either this or `meter` | kWh | empty | above 0 |
| `heating_kwh` | Of which heating. The part of `yearly_kwh` that goes to electric heating and hot water | kWh | 0 | at least 0, and at most `yearly_kwh` |
| `meter` | Meter file. Measured use, instead of `yearly_kwh`. See [Meter file](#meter-file) |  | empty |  |
| `ev_kwh` | Added: electric car, per year | kWh | 0 | at least 0 |
| `ev_start_hour` | Hour when the car starts charging. Local time |  | 22 | whole, at least 0 and at most 23 |
| `ev_power_kw` | Charging power | kW | 11 | above 0 |
| `heat_pump_kwh` | Added: heat pump, per year | kWh | 0 | at least 0 |
| `main_fuse_a` | Main fuse. Three phases, 400 V. When empty, it is not checked | A | empty | above 0 |

<!-- end -->

### Meter file

`meter` holds the measured use itself, not the name of a file. The interface fills it in, and so does [`pvviability meter`](command-line.md#pvviability-meter).

<!-- table: fields MeterData -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `start_utc` | Date and time at which the first step starts, such as `2025-01-01T00:00:00+00:00` |  | **required** |  |
| `step_minutes` | Length of a step. `pvviability meter` reads files with 15, 30 or 60 minutes |  | **required** |  |
| `kwh` | The use in every step, without gaps | kWh | **required** |  |

<!-- end -->

## Battery

<!-- table: fields Battery -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `usable_kwh` | Usable size | kWh | 10 | above 0 |
| `power_kw` | Charging and discharging power | kW | 5 | above 0 |
| `round_trip_efficiency_pct` | Energy that comes back out | % | 90 | above 0 and at most 100 |
| `min_charge_pct` | Kept in reserve. Share of the usable size | % | 0 | at least 0 and below 100 |
| `life_years` | Life in years. After these years, it is replaced |  | 15 | whole, at least 1 |
| `yearly_fade_pct` | Size lost per year | % | 1 | at least 0 and at most 100 |
| `fade_per_cycle_pct` | Size lost per full charge. On top of the loss per year | % | 0.004 | at least 0 and at most 100 |
| `strategy` | How the battery is used. `solar` stores solar power only. `prices` also charges from the grid when power is cheap |  | `solar` | `solar`, `prices` |

<!-- end -->

## Contract and fees

<!-- table: fields Tariff -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `contract` | Contract. The price can be `fixed`, follow the average of the month (`monthly`) or every hour (`hourly`). `unknown` counts as `monthly` |  | `unknown` | `fixed`, `monthly`, `hourly`, `unknown` |
| `energy_price_per_kwh` | Electricity price on the bill, with VAT. Including the supplier's fee, but not the grid fee and the energy tax. Needed without market prices, so it may be empty only with them | currency/kWh | empty | at least 0 |
| `supplier_fee_per_kwh` | Supplier's fee in that price, with VAT | currency/kWh | 0.08 | at least 0 |
| `grid_fee_per_kwh` | Grid company's transfer fee, with VAT | currency/kWh | 0.26 | at least 0 |
| `energy_tax_per_kwh` | Energy tax, without VAT. When empty, from the tax rules of the country | currency/kWh | empty | at least 0 |
| `vat_pct` | VAT. When empty, from the tax rules of the country | % | empty | at least 0 |
| `reduced_energy_tax` | Lower energy tax (northern Sweden). For homes in the municipalities that the law lists |  | `false` | `true` or `false` |
| `zone` | Price zone (SE1 to SE4). Such as `SE3`. Needed for market prices, and otherwise empty |  | empty |  |
| `export_extra_per_kwh` | Paid on top of the spot price for sold power. Negative for a fee | currency/kWh | 0 |  |
| `export_limit_kw` | Limit for power sent to the grid. When empty, there is no limit | kW | empty | at least 0 |
| `stop_export_at_negative_price` | Stop selling when the price is negative |  | `false` | `true` or `false` |
| `peak_fees` | Peak-power fees. A list. See [Peak-power fees](#peak-power-fees) |  | none |  |

<!-- end -->

### Peak-power fees

Some grid companies charge for the highest use in every month.

<!-- table: fields PeakFee -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `price_per_kw` | Price per kW and month, with VAT | currency/kW | **required** | at least 0 |
| `peaks` | Number of days averaged. The highest hour of each of these days counts |  | 3 | whole, at least 1 and at most 28 |
| `months` | Months. Those in which the fee is charged, from 1 to 12 |  | all |  |
| `first_hour` | From hour. Local time, from the start of this hour |  | 0 | whole, at least 0 and at most 23 |
| `last_hour` | To hour. Up to the start of this hour |  | 24 | whole, after `first_hour`, and at most 24 |
| `weekdays_only` | Weekdays only |  | `false` | `true` or `false` |

<!-- end -->

## Money

<!-- table: fields Finance -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `installed_cost` | Installation, without the battery. With VAT, before deductions | currency | **required** | above 0 |
| `battery_cost` | Battery. With VAT, before deductions | currency | 0 | at least 0 |
| `other_costs` | Costs outside the quote. Such as roof repairs. No deduction is made for them | currency | 0 | at least 0 |
| `subsidy` | Subsidy, instead of the tax rules. When empty, the tax deduction is calculated by the rules | currency | empty | at least 0 |
| `deduction_persons` | People who share the deduction |  | 1 | whole, at least 0 and at most 10 |
| `years` | Years to count |  | 25 | whole, at least 1 and at most 60 |
| `discount_rate_pct` | Interest you could earn elsewhere, inflation included | % | 4 | at least -50 and at most 50 |
| `purchase_growth_pct` | Growth of the price you pay, per year | % | 2 | at least -50 and at most 50 |
| `export_growth_pct` | Growth of the price you are paid, per year | % | 0 | at least -50 and at most 50 |
| `cost_growth_pct` | Growth of maintenance and replacement costs, per year | % | 2 | at least -50 and at most 50 |
| `maintenance_pct` | Maintenance per year, share of the cost. Of the price of the installation, battery included | % | 1 | at least 0 |
| `yearly_costs` | Other yearly costs, such as insurance | currency | 0 | at least 0 |
| `inverter_replacement_year` | Year when the inverter is replaced |  | 15 | whole, at least 1 |
| `inverter_replacement_cost` | Price of a new inverter. When empty, 2,000 per kW of inverter power | currency | empty | at least 0 |
| `battery_replacement_cost` | Price of a new battery. When empty, the same as `battery_cost` | currency | empty | at least 0 |
| `removal_cost` | Taking everything down at the end. In the money of today | currency | 0 | at least 0 |
| `loan_amount` | Loan | currency | 0 | at least 0 |
| `loan_rate_pct` | Interest on the loan | % | 5 | at least 0 and at most 50 |
| `loan_years` | Years to pay back the loan |  | 10 | whole, from 1 to `years` |
| `currency` | Currency. Three letters. The Swedish tax rules are in SEK |  | `SEK` |  |
| `start_date` | Date that decides which tax rules apply. Written as `2027-01-01` |  | `2027-01-01` |  |

<!-- end -->

## Uncertainty

How far the real values may lie from the ones you entered. The [verdict](../user-guide.md#read-the-result) comes from futures drawn within these ranges.

<!-- table: fields Uncertainty -->

| Field | What it is | Unit | Normal value | Allowed |
| --- | --- | --- | --- | --- |
| `cost_pct` | Installation cost, plus or minus | % | 10 | at least 0 and below 100 |
| `consumption_pct` | Electricity use, plus or minus | % | 15 | at least 0 and below 100 |
| `production_pct` | Production, plus or minus | % | 5 | at least 0 and below 100 |
| `price_growth_points` | Price growth, plus or minus percentage points | % | 2 | at least 0 and at most 50 |
| `weather_years` | Let the weather vary between years |  | `true` | `true` or `false` |
| `outcomes` | Number of simulated futures. More of them take longer |  | 1000 | whole, at least 1000 and at most 100,000 |
| `seed` | Number that starts the random draws. The same number always gives the same result |  | 1 | whole, at least 0 |

<!-- end -->

## Sources

When the tool saves a project, it writes out every value. Under `sources` it lists those that you did not enter yourself, so that the report can say where each number came from:

```json
"sources": {"panel.power_w": "default", "obstacles[0].z_m": "data service"}
```

| Source | Meaning |
| --- | --- |
| `default` | The normal value |
| `data service` | Downloaded, such as heights from the terrain |
| `house` | Follows from the house part that the panels lie on |
| `converted` | Your own value, from a file with an older meaning |

**If you change such a value by hand, remove its line from `sources`.** Otherwise the report calls it a normal value.

## Files from older versions

They still open. One field has changed its meaning: the light through a forest was given for the whole forest, as `transparency_pct`. It is now `light_after_10m_pct`, for every 10 m of trees. The tool converts the old value and shows a warning with both, so that you can check it.
