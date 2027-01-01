# From light to electricity

**The question:** how much electricity does a panel make from the light that reaches it, and how much of that arrives at the socket?

## The idea

A panel of 440 W gives 440 W in a laboratory: with 1000 W/m² of light, straight on, at 25 °C. On a roof it is almost never like that. So the tool starts with this ideal, and then takes away one loss after another, hour by hour:

| Step | What is lost | A usual size in a year |
| --- | --- | --- |
| 1. **Sunlight** | Nothing yet. The light on the panel without shade | |
| 2. **Shade** | What [other things take away](shade.md) | Depends on the place |
| 3. **Reflection** | Light that bounces off the glass, mostly when it comes in low | 3% |
| 4. **Weak light** | A panel is less efficient on a grey day | 1% |
| 5. **Temperature** | A hot panel gives less. A cold one gives more | 0 to 2%, more where it is hot |
| 6. **Strings** | A panel in shade [holds back the others](strings.md) | 0 to 5% |
| 7. **Cables, dirt, snow and mismatch** | 2% each | 8% |
| 8. **Inverter** | It turns direct current into alternating current | 3% |
| 9. **Limit of the inverter** | What is above its largest power | 0 to 1% |

These are the steps of the diagram with the losses in the results.

## The formulas

### Reflection

Light straight from the front goes through the glass. Light from the side partly bounces off. The model of Martin and Ruiz gives the share that gets through, for light at the angle $\theta$:

$$
\frac{1 - e^{-\cos\theta/a}}{1 - e^{-1/a}} \qquad a = 0.16
$$

For the light from the sky and from the ground, which comes from many directions at once, there are two similar formulas that depend only on the pitch.

### Temperature of the panel

The Faiman model says how much warmer than the air a panel gets. With the light $G$ and the wind $v$:

$$
T = T_\text{air} + \frac{G}{u_0 + u_1 v} \qquad u_1 = 6.2
$$

The number $u_0$ follows from the data sheet of the panel. It has a temperature called NOCT, often 45 °C, which was measured with 800 W/m², 20 °C and a wind of 1 m/s. So $u_0 = 800 / (\text{NOCT} - 20) - 6.2$.

### Efficiency

Compared with the laboratory, the panel then gives

$$
\underbrace{\left(1 + k_1 \ln g + k_2 \ln^2 g\right)}_{\text{weak light}}
\cdot
\underbrace{\left(1 + \frac{\gamma}{100}\,(T - 25)\right)}_{\text{temperature}}
\qquad g = \frac{G_\text{in}}{1000}
$$

$G_\text{in}$ is the light that is left after the reflection, while $G$ above is all light on the panel.

$k_1 = -0.006756$ and $k_2 = -0.016444$ describe panels of crystalline silicon. $\gamma$ is on the data sheet, often −0.30% for each degree.

### Example 1: a hot and a cold panel

A panel has a NOCT of 45 °C. There are 800 W/m² of light and a wind of 2 m/s. How warm does it get in summer at 25 °C, and in winter at −5 °C? And what does that do to its power?

```python
>>> u0 = 800 / (45 - 20) - 6.2
>>> round(u0, 1)
25.8
>>> for air in (25, -5):
...     panel = air + 800 / (u0 + 6.2 * 2)
...     print(f"air {air} °C: panel {panel:.1f} °C, power {-0.30 * (panel - 25):+.1f}%")
air 25 °C: panel 45.9 °C, power -6.3%
air -5 °C: panel 15.9 °C, power +2.7%
>>> from pvviability.production import cell_temperature
>>> print([f"{cell_temperature(800, air, 2, noct_c=45):.1f}" for air in (25, -5)])
['45.9', '15.9']
```

### Example 2: a grey day

With 100 W/m², is the panel as efficient as with 1000?

```python
>>> from math import log
>>> g = 0.1
>>> f"{1 - 0.006756 * log(g) - 0.016444 * log(g)**2:.1%}"
'92.8%'
>>> from pvviability.production import relative_efficiency
>>> f"{float(relative_efficiency(100, 25, -0.30)):.1%}"
'92.8%'
```

### Example 3: one hour from start to end

Ten panels of 440 W look south with a pitch of 35°. It is 11:00 UTC on 21 June in Stockholm. Flat ground gets 750 W/m², of which 150 come from the sky. The air has 22 °C, and the wind blows at 3 m/s.

First comes [the light on the panels](light.md):

```python
>>> import pandas as pd
>>> from pvviability.irradiance import surface_irradiance
>>> from pvviability.project import Location, Project, Surface
>>> place = Location(59.33, 18.07)
>>> weather = pd.DataFrame({"ghi": 750.0, "dhi": 150.0, "temp_air": 22.0, "wind_speed": 3.0},
...                        [pd.Timestamp("2026-06-21 11:00", tz="UTC")])
>>> light = surface_irradiance(weather, place, 35, 180).iloc[0]
>>> direct, sky, ground = light.poa_direct, light.poa_sky_diffuse, light.poa_ground_diffuse
>>> print(f"{direct:.0f} direct, {sky:.0f} from the sky, {ground:.0f} from the ground")
740 direct, 172 from the sky, 14 from the ground
```

Then one loss after another, by hand:

```python
>>> from math import cos, exp, radians
>>> import pvlib
>>> through = (1 - exp(-cos(radians(light.aoi)) / 0.16)) / (1 - exp(-1 / 0.16))
>>> from_sky, from_ground = pvlib.iam.martin_ruiz_diffuse(35).values()    # the two similar formulas
>>> inside = direct * through + sky * from_sky + ground * from_ground
>>> panel = 22 + (direct + sky + ground) / (u0 + 6.2 * 3)
>>> g = inside / 1000
>>> weak = 1 - 0.006756 * log(g) - 0.016444 * log(g)**2
>>> warm = 1 - 0.30 / 100 * (panel - 25)
>>> power = 4.4 * g * weak * warm * (1 - 0.08) * 0.97
>>> print(f"{inside:.0f} W/m² inside the glass, panel at {panel:.0f} °C, {power:.2f} kW")
916 W/m² inside the glass, panel at 43 °C, 3.41 kW
```

The inverter has a limit too. If nobody has chosen one, it is the power of the panels divided by 1.2, so 3.67 kW here. That is more than the result, so nothing is cut off. The tool agrees:

```python
>>> from pvviability.production import simulate
>>> project = Project("Example", place, (Surface("Roof", 35, 180, panel_count=10),))
>>> print(f"{simulate(project, weather).ac_kwh.iloc[0]:.2f} kWh in this hour")
3.41 kWh in this hour
```

A power of 1 kW for one hour is 1 kWh, so the number is the same for both.

## Older panels

Panels lose about 1% in the first year, and 0.4 percentage points in every year after that:

```python
>>> 100 - 1 - 24 * 0.4                                          # % in year 25
89.4
>>> from pvviability.production import ageing_factor
>>> from pvviability.project import Panel
>>> f"{ageing_factor(25, Panel()):.1%}"
'89.4%'
```

The production in the results is for new panels. The table with 25 years, and all money, include ageing.

## Many years of weather

The same is done for every hour of the weather record, normally 19 years from 2005 to 2023. The figure for a year is the average of these years. The band around it goes from the worst to the best of them.

The band can also show standard deviations. Then it is the spread between whole years, or between the same month in different years. The limits of the year are not the sum of the limits of the months, because a bad June is seldom followed by a bad July *and* a bad August.

## What is assumed

| Assumption | Effect |
| --- | --- |
| Cables, dirt, snow and mismatch: 2% each | A judgement. Snow can be given for each month, which matters in the north |
| The inverter is 97% efficient at every power | A little too good in weak light |
| The panels cool as on an open frame. Air can move behind them | Panels built into the roof get hotter and give some percent less |
| Every hour is one step | Short peaks behind clouds are averaged out, so slightly less is cut off by the limit |
| All panels are of the same kind | True for one installation |

## How it is checked

- `test_production.py` tests every step: the temperature under the conditions of NOCT, the efficiency, the limit, two roofs with one inverter, and that every stage is lower than the one before, apart from the temperature.
- **VA-2, a comparison with PVGIS** for five places and seven directions, is prepared. **It has not been done yet.** See the [status](../../../PV%20viability%20estimator%20requirements%20status.md).
- The examples on this page are tests too.

## Where it is in the code

| What | Where |
| --- | --- |
| **All steps** | `simulate` in [production.py](../../../src/pvviability/production.py) |
| The steps inside a panel | `_panel_stages` in [production.py](../../../src/pvviability/production.py) |
| Temperature and efficiency | `cell_temperature` and `relative_efficiency` in [production.py](../../../src/pvviability/production.py) |
| Ageing | `ageing_factor` in [production.py](../../../src/pvviability/production.py) |
| The band around the average | `monthly_spread` and `yearly_spread` in [spread.py](../../../src/pvviability/spread.py) |

**If you change something here,** run `python -m pytest tests/test_production.py tests/test_shaded_production.py tests/test_fit_and_strings.py`. The names of the stages appear in the results, the report and the charts, with a text in both languages for each.
