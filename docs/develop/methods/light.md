# Light on a panel

**The question:** how much sunlight falls on a tilted panel, if the weather data only says how much falls on flat ground?

## The idea

The light on a panel comes from three sides:

1. **Direct light,** straight from the sun. It depends on the angle at which it meets the panel.
2. **Sky light,** scattered by air and clouds. It comes from the whole sky, but more from the part around the sun.
3. **Light from the ground,** reflected by grass, roofs and streets. A steep panel sees more of the ground.

![A tilted panel with the three kinds of light: a ray from the sun, several arrows from the sky, and arrows that bounce off the ground.](../../images/methods/three-kinds-of-light.svg)

The weather data has two values for every hour, both on flat ground and in watts per square metre: all light together, called `ghi`, and the light from the sky alone, called `dhi`. Clouds are included in both.

Even without any shade, a panel does not get what flat ground gets. This page adds up the light without shade. [Shade on the panels](shade.md) then takes away what is blocked.

## The formulas

**Direct light.** The part of `ghi` that is not from the sky comes from the sun. On flat ground it is spread out, more so when the sun is low. Seen straight on, it is stronger:

$$
B = \frac{\text{ghi} - \text{dhi}}{\sin e}
\qquad\text{and on the panel}\qquad
B \cos\theta
$$

$e$ is the elevation of the sun. $\theta$ is the angle between the sunrays and the direction in which the panel looks. If the sun is behind the panel, the direct light is zero.

**Light from the ground.** The ground reflects 20% of all light, evenly to all sides. A panel with the pitch $\beta$ sees this share of it:

$$
0.2 \cdot \text{ghi} \cdot \frac{1 - \cos\beta}{2}
$$

**Sky light.** If the sky were equally bright everywhere, a panel would get $\frac{1+\cos\beta}{2}$ of `dhi`. In reality, the sky is brighter around the sun. The tool uses the model of Muneer (1990), like PVGIS. First comes the share $k$ of the direct light that reaches the ground, compared with the light $B_0$ outside the atmosphere. In clear weather it is about 0.7, and under thick clouds 0:

$$
k = B / B_0
$$

Then the sky light is `dhi` times this factor:

$$
(1-k)\left[\frac{1+\cos\beta}{2} + N f\right] + k\,\frac{\cos\theta}{\sin e}
$$

$$
f = \sin\beta - \beta\cos\beta - \pi\sin^2\tfrac{\beta}{2}
\qquad
N = 0.00263 - 0.712\,k - 0.6883\,k^2
$$

The first part is the even sky, a little corrected. The second part is the bright area around the sun, which behaves like direct light. $\beta$ is in radians.

There are two other cases. If the sun is behind the panel, the factor is $\frac{1+\cos\beta}{2} + 0.252271 f$. If the sun is lower than 5.7°, the second part has another form, so that it does not grow without end.

## Example: one hour in June

The roof looks south with a pitch of 35°. It is 21 June at 12:00 in Stockholm. The weather data says 700 W/m² in total, of which 200 come from the sky.

```python
>>> from math import cos, pi, radians, sin
>>> import pandas as pd, pvlib
>>> from pvviability.project import Location
>>> from pvviability.scene import sun_position
>>> stockholm = Location(59.33, 18.07)
>>> noon = pd.Timestamp("2026-06-21 12:00", tz="Europe/Stockholm")
>>> sun = sun_position(stockholm, noon).iloc[0]
>>> print(f"elevation {sun.elevation:.1f}°, direction {sun.azimuth:.1f}°")
elevation 53.1°, direction 160.9°
```

**Direct light.** The angle $\theta$ follows from the arrow to the sun and the arrow out of the roof. Its cosine is the sum of their parts multiplied, east with east, north with north and up with up:

```python
>>> height, direction, pitch = radians(sun.elevation), radians(sun.azimuth), radians(35)
>>> to_sun = sin(direction) * cos(height), cos(direction) * cos(height), sin(height)
>>> out_of_roof = 0, -sin(pitch), cos(pitch)
>>> cos_theta = sum(s * o for s, o in zip(to_sun, out_of_roof))
>>> straight_on = (700 - 200) / sin(height)
>>> direct = straight_on * cos_theta
>>> round(straight_on, 1), round(cos_theta, 3), round(direct, 1)
(625.6, 0.98, 613.4)
```

**Light from the ground:**

```python
>>> ground = 0.2 * 700 * (1 - cos(pitch)) / 2
>>> round(ground, 1)
12.7
```

**Sky light:**

```python
>>> outside = float(pvlib.irradiance.get_extra_radiation(noon.dayofyear))
>>> k = straight_on / outside
>>> f = sin(pitch) - pitch * cos(pitch) - pi * sin(pitch / 2)**2
>>> n = 0.00263 - 0.712 * k - 0.6883 * k**2
>>> even_sky = (1 - k) * ((1 + cos(pitch)) / 2 + n * f)
>>> around_sun = k * cos_theta / sin(height)
>>> sky = 200 * (even_sky + around_sun)
>>> round(k, 2), round(even_sky, 2), round(around_sun, 2), round(sky, 1)
(0.47, 0.53, 0.58, 222.8)
```

Now the tool, for the same hour:

```python
>>> from pvviability.irradiance import surface_irradiance
>>> weather = pd.DataFrame({"ghi": [700.0], "dhi": [200.0]}, pd.DatetimeIndex([noon]).tz_convert("UTC"))
>>> light = surface_irradiance(weather, stockholm, tilt_deg=35, azimuth_deg=180).iloc[0]
>>> light[["poa_direct", "poa_sky_diffuse", "poa_ground_diffuse"]].round(1).tolist()
[613.4, 222.8, 12.7]
>>> round(direct + sky + ground), round(light.poa_global)
(849, 849)
```

The roof gets more light than flat ground, because it is tilted towards the sun.

## What is assumed

| Assumption | Effect |
| --- | --- |
| The ground reflects 20% | Right for grass and most surroundings. Fresh snow reflects far more, so steep panels get more in snowy winters than the tool says |
| The light does not change within an hour | Light that comes and goes with single clouds is evened out |
| Direct light can never be stronger than outside the atmosphere | Catches mistakes in the data with a low sun. What is cut off counts as sky light, so the total stays |
| Light from the ground has no shade | A little too much light where a house stands close to a wall. It is only a few percent of all light |

## How it is checked

- `test_irradiance.py` checks that a flat panel gets exactly the light on flat ground, that the parts add up, and that the factor for the sky agrees with values worked out from the published model.
- The comparison with PVGIS (VA-1) is prepared for five places and seven orientations, but **has not been done yet**.
- The example on this page is a test too.

## Where it is in the code

| What | Where |
| --- | --- |
| All three kinds of light | `surface_irradiance` in [irradiance.py](../../../src/pvviability/irradiance.py) |
| The factor for the sky | `muneer_factor` in [irradiance.py](../../../src/pvviability/irradiance.py) |
| Where the weather comes from | `PvgisSource` and `PvgisFile` in [weather.py](../../../src/pvviability/weather.py), and [open_meteo.py](../../../src/pvviability/open_meteo.py) |

**If you change something here,** all results change, and those of older reports no longer agree. Run `python -m pytest tests/test_irradiance.py tests/test_production.py tests/validation`, and write in the logbook why the new model is better. The limits of the comparison with PVGIS must not be loosened.
