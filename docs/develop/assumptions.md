# All assumptions

Every calculation starts from numbers that nobody has measured at this house. The ones that matter are listed here, and every number that a new project starts with: the value, where it comes from, and how much it matters. Most can be changed for each project, see [the project file](../use/project-file.md).

**The values in these tables are read from the code.** Numbers such as D36 refer to decisions in the [logbook](../../LOGBOOK.md).

If you only check three things about your own house, check these:

1. **The growth of the price of electricity,** and the interest that you compare with. In [the example of the verdict](methods/verdict.md#example-2-the-verdict-of-a-house), the growth has the largest effect of all.
2. **When you use electricity.** A meter file takes the place of the largest assumption about the household.
3. **What stands to the south of the panels,** and how high it is.

## Light and shade

<!-- table: assumptions light -->

| Assumption | Value | Where it comes from | How much it matters | In the code |
| --- | --- | --- | --- | --- |
| Light that the ground reflects | 20% | Usual for grass and streets | Small. More on steep panels, and more with snow | `surface_irradiance.albedo` in [irradiance.py](../../src/pvviability/irradiance.py) |
| Light that a tree lets through: evergreen, with leaves, bare | 10, 20 and 60% | Judgement | Large for a tree close to the panels | `TREE_LIGHT` in [project.py](../../src/pvviability/project.py) |
| Light left after 10 m of forest: evergreen, with leaves, bare | 32, 45 and 78% | Chosen so that 40 m equal two crowns (D246) | Large beside a forest, where the light has not been measured | `FOREST_LIGHT` in [project.py](../../src/pvviability/project.py) |
| Months with leaves | May to October | Usual in Sweden, May to October (D21) | Small | `LEAF_MONTHS` in [project.py](../../src/pvviability/project.py) |
| Height of a forest, if it is not known | 20 m | Usual for a grown forest (D227) | Large beside a forest | `Forest.height_m` in [project.py](../../src/pvviability/project.py) |
| Height of a building around, if it is not known | 5 m | Usual for a small house (D161) | Large for a building to the south | `NEIGHBOUR_M` in [outlines.py](../../src/pvviability/outlines.py) |
| Height of the walls of your own house, if the map does not know it | 3 m | Usual for one floor (D161) | Decides how high the panels are, and so how much shade they get | `WALL_M` in [outlines.py](../../src/pvviability/outlines.py) |
| Pitch of a new roof | 27° | Only a start: enter your own | Medium | `RoofPart.pitch_deg` in [project.py](../../src/pvviability/project.py) |
| Height of a level | 3 m | Used by OpenStreetMap (D161) | Small | `FLOOR_M` in [outlines.py](../../src/pvviability/outlines.py) |
| Share of the curve of the earth that counts | 87% | Light bends along the earth. The usual value in surveying | None nearby, small for far mountains | `BENDING` in [elevation.py](../../src/pvviability/elevation.py) |
| Land that is too close to be a hill | up to 100 m | The heights include the house itself | Only matters for steep land right behind the house | `CLOSEST_M` in [elevation.py](../../src/pvviability/elevation.py) |

<!-- end -->

## From light to electricity

<!-- table: assumptions electricity -->

| Assumption | Value | Where it comes from | How much it matters | In the code |
| --- | --- | --- | --- | --- |
| Power and efficiency of a panel | 440 W, 22% | A usual panel in 2026 | None for the kWh of each kWp | `Panel.power_w`, `Panel.efficiency_pct` in [project.py](../../src/pvviability/project.py) |
| Size of a panel | 1.76 × 1.13 m | A usual panel in 2026 | Decides how many fit on the roof | `Panel.length_m`, `Panel.width_m` in [project.py](../../src/pvviability/project.py) |
| Less power for each degree | -0.3% | Usual on data sheets | Small in Sweden, larger where it is hot | `Panel.temp_coeff_pct_per_c` in [project.py](../../src/pvviability/project.py) |
| NOCT, the warmth of a panel in the standard test | 45 °C | Usual on data sheets | Small | `Panel.noct_c` in [project.py](../../src/pvviability/project.py) |
| Cooling by wind | 6.2 | The Faiman model | Small | `WIND_COOLING` in [production.py](../../src/pvviability/production.py) |
| Weak light | -0.006756 and -0.016444 | The values "pvgis6" of pvlib | About 1% | `LOW_LIGHT_K1`, `LOW_LIGHT_K2` in [production.py](../../src/pvviability/production.py) |
| Loss in cables, by dirt, by snow, by mismatch | 2, 2, 2 and 2% | Judgement (D88 for snow) | **Direct:** one point more is about 1% less electricity | `Losses.cables_pct`, `Losses.dirt_pct`, `Losses.snow_pct`, `Losses.mismatch_pct` in [project.py](../../src/pvviability/project.py) |
| Efficiency of the inverter | 97% | Usual on data sheets | Direct, in the same way | `Inverter.efficiency_pct` in [project.py](../../src/pvviability/project.py) |
| Power of the inverter, if it is not entered | 1 kW for each 1.2 kWp of panels | Judgement | Small. A little is lost on the best days | `PANELS_PER_INVERTER_KW` in [project.py](../../src/pvviability/project.py) |
| Ageing in the first year, and in each later one | 1.0% and 0.4% | Usual in guarantees | 10.6% in year 25, and 5.8% on average over 25 years | `Panel.first_year_loss_pct`, `Panel.yearly_loss_pct` in [project.py](../../src/pvviability/project.py) |
| Free edge around the panels | 0.3 m | **A placeholder** to be checked against rules for mounting (D35) | Decides how many fit on the roof | `Surface.edge_margin_m` in [project.py](../../src/pvviability/project.py) |

<!-- end -->

## The household and the battery

Without a meter file, the hours of use come from one house in Germany, measured in 2019 (D46).

<!-- table: assumptions household -->

| Assumption | Value | Where it comes from | How much it matters | In the code |
| --- | --- | --- | --- | --- |
| No heating above | 17 °C | The Swedish degree days (D47) | Small | `HEATING_LIMIT_C` in [consumption.py](../../src/pvviability/consumption.py) |
| Share of the heating for hot water | 20% | Judgement (D47) | Small | `HOT_WATER_SHARE` in [consumption.py](../../src/pvviability/consumption.py) |
| Usable size and power of a battery | 10 kWh, 5 kW | A usual battery for a house | Only a start: enter your own | `Battery.usable_kwh`, `Battery.power_kw` in [project.py](../../src/pvviability/project.py) |
| What a battery gives back | 90% | Usual on data sheets | Medium for the value of a battery | `Battery.round_trip_efficiency_pct` in [project.py](../../src/pvviability/project.py) |
| Life of a battery | 15 years | Judgement | **Large** for the value of a battery | `Battery.life_years` in [project.py](../../src/pvviability/project.py) |
| Charge that a battery keeps in reserve | 0% | The usable size is already without a reserve | Small | `Battery.min_charge_pct` in [project.py](../../src/pvviability/project.py) |
| Wear of a battery in a year, and in a full cycle | 1.0% and 0.004% | Usual figures, to be checked against data sheets (D61) | Small | `Battery.yearly_fade_pct`, `Battery.fade_per_cycle_pct` in [project.py](../../src/pvviability/project.py) |

<!-- end -->

## Prices and money

Without market prices, the price on the bill follows the average movement of Swedish prices from 2023 to 2025 (D53). Taxes are not assumptions: they are in [rules_SE.json](../../src/pvviability/data/rules_SE.json), with a source for each.

<!-- table: assumptions money -->

| Assumption | Value | Where it comes from | How much it matters | In the code |
| --- | --- | --- | --- | --- |
| Fee of the supplier | 0.08 kr/kWh | **A placeholder** (D60) | Medium. It is on the bill | `Tariff.supplier_fee_per_kwh` in [project.py](../../src/pvviability/project.py) |
| Fee of the grid | 0.26 kr/kWh | Ellevio, price list of June 2026 (D60) | Medium. It is on the bill | `Tariff.grid_fee_per_kwh` in [project.py](../../src/pvviability/project.py) |
| Interest for comparing | 4% | Chosen by the owner, with inflation (D37) | **Large** | `Finance.discount_rate_pct` in [project.py](../../src/pvviability/project.py) |
| Growth of the price of bought electricity | 2% a year | Judgement: as fast as other prices (D37) | **The largest of all** | `Finance.purchase_growth_pct` in [project.py](../../src/pvviability/project.py) |
| Growth of the price of sold power | 0% a year | Judgement | **Large** if most of the power is sold | `Finance.export_growth_pct` in [project.py](../../src/pvviability/project.py) |
| What the buyer pays above the spot price | 0 kr/kWh | Only you know it | Small | `Tariff.export_extra_per_kwh` in [project.py](../../src/pvviability/project.py) |
| Growth of costs | 2% a year | The aim for inflation (D37) | Small | `Finance.cost_growth_pct` in [project.py](../../src/pvviability/project.py) |
| Years that count | 25 | The usual guarantee for power | Large | `Finance.years` in [project.py](../../src/pvviability/project.py) |
| Maintenance | 1% of the price a year | Judgement | Medium | `Finance.maintenance_pct` in [project.py](../../src/pvviability/project.py) |
| Costs outside the quote, extra costs each year, and taking it down | 0, 0 and 0 kr | Only you know them | **Large** if the roof must be repaired | `Finance.other_costs`, `Finance.yearly_costs`, `Finance.removal_cost` in [project.py](../../src/pvviability/project.py) |
| New inverter | after 15 years, 2,000 kr for each kW | **A placeholder** on the careful side (D62) | Medium | `Finance.inverter_replacement_year`, `INVERTER_COST_PER_KW` in [project.py](../../src/pvviability/project.py) |
| Loan, if there is one | 5% for 10 years | Only a start: enter your own | Small | `Finance.loan_rate_pct`, `Finance.loan_years` in [project.py](../../src/pvviability/project.py) |
| People who use the tax deduction | 1 | The careful choice | Only above 50,000 kr | `Finance.deduction_persons` in [project.py](../../src/pvviability/project.py) |

<!-- end -->

## Uncertainty

<!-- table: assumptions uncertainty -->

| Assumption | Value | Where it comes from | How much it matters | In the code |
| --- | --- | --- | --- | --- |
| Range of the price of the installation | ±10% | Judgement (D36) | Moves the verdict towards the middle, or away from it | `Uncertainty.cost_pct` in [project.py](../../src/pvviability/project.py) |
| Range of the electricity use | ±15% | Judgement (D36) | The same | `Uncertainty.consumption_pct` in [project.py](../../src/pvviability/project.py) |
| Range of the production | ±5% | Judgement (D36) | The same | `Uncertainty.production_pct` in [project.py](../../src/pvviability/project.py) |
| Range of the growth of prices | ±2 percentage points | Judgement (D36) | **The largest of the four** | `Uncertainty.price_growth_points` in [project.py](../../src/pvviability/project.py) |
| Number of futures | 1,000 | Enough for the share to be right within about 3 percentage points | None | `Uncertainty.outcomes` in [project.py](../../src/pvviability/project.py) |
| Limits of the verdict | 80% and 50% | Chosen by the owner | Decides the word, not the numbers | `WORTH_IT_SHARE`, `MARGINAL_SHARE` in [verdict.py](../../src/pvviability/verdict.py) |

<!-- end -->

## Things that are left out

Each page about a [method](methods/index.md) has its own list of what is left out, and what that does. The most important ones:

- Snow that lies on the panels for weeks. It is only a loss of 2% in every month, unless you change it.
- What a neighbour builds or plants in the next 25 years.
- Changes in the tax rules.
- Income from services to the grid, for a battery.

## If you change an assumption

Change the value in the code, and the origin and effect in `ASSUMPTIONS` in [generate.py](../generate.py). Then run `python docs/generate.py`. Write the reason in the logbook. A new number that a project starts with must be added to the list, or a test fails.
