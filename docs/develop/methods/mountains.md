# Hills and mountains

**The question:** when is the sun hidden behind the land, near the house and many kilometres away?

## The idea

From the house, the land forms a line against the sky: the *horizon*. In flat country it lies at 0°. In a deep valley it can lie at 30°. While the sun is lower than this line, it is hidden.

The line depends only on the land, so it is calculated once: its height in 48 directions, one for every 7.5°. After that, it only takes one comparison to know whether the sun is hidden.

## Where the heights come from

The heights come from Copernicus GLO-30, which satellites measured from 2010 to 2015. The tool downloads two squares around the house:

| Square | Cells | Reaches |
| --- | --- | --- |
| Near | 30 m | 5.5 km to every side |
| Far | 240 m | As far as the user chooses, normally 60 km and at most 100 km |

Only the pieces that are needed are downloaded. Land closer than 100 m is left out, because the heights include roofs and trees: the house itself must not become a hill.

## The formula

A cell at the distance $d$ is $\Delta h$ metres higher than the ground at the house. Its angle above the horizontal would be $\arctan(\Delta h / d)$, if the earth were flat. But the earth curves away below, and hides a part of everything far off:

$$
\text{drop} = 0.87 \cdot \frac{d^2}{2R}
\qquad\qquad
\text{angle} = \arctan\frac{\Delta h - \text{drop}}{d}
$$

$R$ = 6,371 km is the radius of the earth. The factor 0.87 is there because the air bends light a little along the earth, which makes up for 13% of the curve.

![A house and a mountain far away on a curved earth. The straight line from the house passes above the ground. The mountain looks lower by the drop.](../../images/methods/curve-of-the-earth.svg)

For every direction, seven rays go out over the land. Each finds the highest angle among the cells that it crosses. The height of the horizon is the average of the seven. So a narrow peak does not fill a whole step of 7.5°.

### Example 1: a mountain, near and far

A mountain is 1000 m higher than the house. How high in the sky does it stand at 10 km, and at 50 km?

```python
>>> from math import acos, atan, cos, degrees, radians, sin, tan
>>> for away in (10_000, 50_000):
...     drop = 0.87 * away**2 / (2 * 6_371_000)
...     print(f"{away / 1000:.0f} km: drop {drop:.1f} m, {degrees(atan(1000 / away)):.2f}° "
...           f"without the curve, {degrees(atan((1000 - drop) / away)):.2f}° with it")
10 km: drop 6.8 m, 5.71° without the curve, 5.67° with it
50 km: drop 170.7 m, 1.15° without the curve, 0.95° with it
```

Nearby, the curve hardly matters. At 50 km, it hides a sixth of the mountain.

To ask the tool, flat land is put around the house, and a ring of mountains around that:

```python
>>> import numpy as np
>>> from pvviability.elevation import Elevation, horizon_from
>>> def land(line, cell, height):
...     x, y = (v.ravel() for v in np.meshgrid(line, line))
...     return Elevation(x, y, height(x, y), cell, "made up", "")
>>> near = land(np.arange(-5490, 5500, 90.0), 90, lambda x, y: 0 * x)
>>> turn = np.radians(np.arange(0, 360, 0.25))
>>> for away in (10_000, 50_000):
...     ring = Elevation(away * np.sin(turn), away * np.cos(turn), 0 * turn + 1000, 240, "made up", "")
...     horizon = horizon_from(near, ring)
...     print(len(horizon), f"{min(horizon):.2f}° to {max(horizon):.2f}°")
48 5.67° to 5.67°
48 0.95° to 0.95°
```

## When does the sun come over the mountain?

The sun is hidden while its height is above 0° but below the horizon in its direction. Between the 48 directions, the horizon is read along a straight line.

### Example 2: a day in a valley

A house in Stockholm would have hills of 10° on all sides. On 20 March, the sun stands right above the equator, so its height follows from $\sin e = \cos\varphi \cos H$, see [The sun](sun.md#a-simple-formula). It is higher than 10° as long as $\cos H > \sin 10° / \cos\varphi$:

```python
>>> turned = degrees(acos(sin(radians(10)) / cos(radians(59.33))))
>>> print(f"{2 * turned / 15:.1f} hours of sun, instead of 12")
9.3 hours of sun, instead of 12
>>> import datetime as dt
>>> from pvviability.project import Location, Project, Surface
>>> from pvviability.scene import hours_of_sun
>>> roof = Surface("Roof", tilt_deg=30, azimuth_deg=180, panel_count=1)
>>> valley = Project("Example", Location(59.33, 18.07), (roof,), horizon_deg=(10.0,) * 48)
>>> for start, end in hours_of_sun(valley, dt.date(2026, 3, 20)):
...     print(f"{start:%H:%M} to {end:%H:%M}, {(end - start).total_seconds() / 3600:.1f} hours")
07:20 to 16:35, 9.2 hours
```

`hours_of_sun` goes through the day in steps of 5 minutes. The line under the map shows its answer.

The horizon also hides a part of the sky, and with it some sky light. See [the example of the valley](shade.md#example-4-a-flat-panel-in-a-valley).

## Shade in the landscape

The view **Landscape** shows which land lies in shade at a given moment. That needs an answer for thousands of points, not only for the house.

The land is cut into strips that point towards the sun. In each strip, the tool walks from the sun's side to the other and remembers the highest ray so far. A point below that ray is in shade.

### Example 3: the shadow of a ridge

A long hill from west to east is 200 m high and flat on top. The sun stands in the south, 10° high. The shadow reaches this far to the north of its edge:

```python
>>> round(200 / tan(radians(10)))
1134
>>> from pvviability.scene import Land, land_in_sun
>>> line = np.arange(-3000.0, 3001.0, 100.0)
>>> height = np.zeros((len(line), len(line)))
>>> height[(line >= -500) & (line <= 0)] = 200  # its northern edge is at 0
>>> lit = land_in_sun(Land(line, height, line, height), azimuth_deg=180, elevation_deg=10)
>>> north, middle = line > 0, len(line) // 2
>>> print("in shade up to", line[north][~lit[north, middle]].max(), "m")
in shade up to 1000.0 m
```

The points of this land lie 100 m apart, and the hill is read at points between them as well. So the end of a drawn shadow is right to about one or two of these steps, not to the metre. In the tool, the step is 2% of the distance shown: 100 m if the view reaches 5 km to every side.

## What is assumed

| Assumption | Effect |
| --- | --- |
| The heights include trees and buildings | A forest on the edge of a hill makes the horizon a little higher |
| Land closer than 100 m is left out | A steep slope right behind the house is not in the horizon. Draw what gives shade there |
| 48 directions, with straight lines between them | A deep, narrow gap between two mountains is evened out |
| The horizon is the same for all panels | True for a house. Panels far apart, or high above the ground, see a little less of it |
| In the view **Landscape**, the land is a net of 101 × 101 points | A ridge that is narrower than one step looks lower, and its shadow shorter. This is only the drawing: the energy uses the horizon |
| The sun is a point | It really takes about 2 to 5 minutes to rise fully over a ridge |

## How it is checked

- **VA-9, made-up land:** a ridge and a mountain with known heights are found within 0.5°.
- **VA-9, real land:** the comparison with the horizon of PVGIS is prepared, for one flat and one mountain site. **It has not been done yet.**
- `test_the_landscape_agrees_with_the_horizon_at_the_house` compares the two methods on this page with each other, in a real valley.
- The examples on this page are tests too.

## Where it is in the code

| What | Where |
| --- | --- |
| Downloading the heights | `CopernicusSource` and `read_tile` in [elevation.py](../../../src/pvviability/elevation.py) |
| **The horizon** | `horizon_from` in [elevation.py](../../../src/pvviability/elevation.py) |
| Whether the sun is hidden | `behind_terrain` in [shading.py](../../../src/pvviability/shading.py) |
| From when to when the sun is seen | `hours_of_sun` in [scene.py](../../../src/pvviability/scene.py) |
| Shade in the landscape | `landscape` and `land_in_sun` in [scene.py](../../../src/pvviability/scene.py) |

**If you change something here,** run `python -m pytest tests/test_elevation.py tests/test_scene.py`. The result is stored with the downloads, under a name with the place and the distance. If the method changes, change that name in `fetch_horizon` too. Otherwise, old results are used again.
