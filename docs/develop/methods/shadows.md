# Shadows in the drawings

**The question:** where on the ground does the shadow of a house or a tree fall at a given moment?

The map and the 3D view draw these shadows. The energy is calculated in another way, which gives the same shadows. [The last example](#why-the-drawings-and-the-calculation-agree) shows why.

## The idea

The sun is so far away that all its rays are parallel. Every point of an object stops one ray. The shadow of that point is the place where this ray would have met the ground.

So the shadow of a whole object is made in two steps:

1. Move every corner of the object along the sunrays, away from the sun, until it meets the ground.
2. Fill the area between the moved corners.

![A pole seen from the side. A sunray passes its top and meets the ground 8.66 m away. The shadow lies between the pole and that place.](../../images/methods/shadow-of-a-pole.svg)

## The formula

Two angles say where the sun is. The *azimuth* $a$ is its compass direction, clockwise from north: 90° is east and 180° is south. The *elevation* $e$ is its height above the horizon.

From them follows an arrow of length 1 that points at the sun. Its three parts point east, north and up:

$$
\mathbf{s} = (\sin a \cos e,\ \cos a \cos e,\ \sin e)
$$

A point at height $h$ above flat ground goes down along this arrow until its height is used up. Every metre along the ray lowers it by $\sin e$ metres, so the way is $h / \sin e$ metres long:

$$
\text{shadow of } \mathbf{p} = \mathbf{p} - \frac{h}{\sin e}\,\mathbf{s}
$$

Seen from above, the shadow then lies this far away, straight away from the sun:

$$
L = \frac{h}{\tan e}
$$

## Example 1: a pole

A pole is 5 m high. The sun stands in the south, 30° above the horizon. By hand:

```python
>>> from math import cos, radians, sin, tan
>>> round(5 / tan(radians(30)), 2)
8.66
```

The shadow of the top lies 8.66 m to the north. Now the tool. A `Mesh` is a list of points, and a list of triangles between them. A single point needs no triangles.

```python
>>> import numpy as np
>>> from pvviability.scene import Mesh, shadow
>>> top_of_pole = Mesh(np.array([[0.0, 0.0, 5.0]]), np.empty((0, 3), dtype=int))
>>> east, north, up = shadow(top_of_pole, azimuth_deg=180, elevation_deg=30)[0]
>>> round(float(north), 2)
8.66
```

The same pole in Stockholm, at noon in winter and in summer, shows how much the height of the sun matters:

```python
>>> import pandas as pd
>>> from pvviability.project import Location
>>> from pvviability.scene import sun_position
>>> for day in ("2026-12-21", "2026-06-21"):
...     moment = pd.Timestamp(f"{day} 12:00", tz="Europe/Stockholm")
...     sun = sun_position(Location(59.33, 18.07), moment)
...     height = float(sun.elevation.iloc[0])
...     print(day, f"sun at {height:.1f}°, shadow {5 / tan(radians(height)):.1f} m")
2026-12-21 sun at 7.2°, shadow 39.7 m
2026-06-21 sun at 53.1°, shadow 3.8 m
```

## Example 2: a box

A box is 3 m wide from west to east, 4 m long from south to north, and 5 m high. The sun stands in the south-southwest, at 210°, and again 30° high.

The four corners at the bottom are on the ground already, so they stay. The four corners at the top all move by the same amount, 8.66 m straight away from the sun:

```python
>>> length = 5 / tan(radians(30))
>>> move = -length * sin(radians(210)), -length * cos(radians(210))
>>> [round(m, 2) for m in move]
[4.33, 7.5]
```

So the top corner in the southwest, at (−1.5, −2), throws its shadow at (2.83, 5.5). The tool finds the same for all four:

```python
>>> from pvviability.project import Building
>>> from pvviability.scene import obstacle_mesh
>>> box = Building("Box", x_m=0, y_m=0, length_m=4, width_m=3, height_m=5)
>>> moved = shadow(obstacle_mesh(box), azimuth_deg=210, elevation_deg=30)
>>> print(moved[4:, :2].round(2))
[[2.83 5.5 ]
 [5.83 5.5 ]
 [5.83 9.5 ]
 [2.83 9.5 ]]
```

![A box seen from above. Its top is moved to the northeast. The shadow is the area around the bottom of the box and the moved top.](../../images/methods/shadow-of-a-box.svg)

The shadow is the area around all eight points. The map and the 3D view fill it in different ways:

- **The map** draws the tightest outline around the points, their *convex hull*. That is right for a box, because a box has no hollows. Other objects are first cut into pieces without hollows: a tree into its trunk and its crown, and a free form into prisms with three sides.
- **The 3D view** moves every triangle on the surface of the object. Together, their shadows cover the same area.

## Example 3: ground that is not flat

On a slope, the ground comes up to meet the shadow, or falls away from it. Say that the ground rises by $g$ metres per metre in the direction of the shadow. The shadow then ends where the ray and the ground have the same height:

$$
h - L \tan e = g L
\quad\Rightarrow\quad
L = \frac{h}{\tan e + g}
$$

For the pole of 5 m, on ground that rises 10%, is flat, or falls 10% towards the north:

```python
>>> [round(5 / (tan(radians(30)) + rise), 2) for rise in (0.1, 0, -0.1)]
[7.38, 8.66, 10.47]
>>> from pvviability.elevation import Ground
>>> [round(float(shadow(top_of_pole, 180, 30, Ground(east=0, north=rise))[0, 1]), 2)
...  for rise in (0.1, 0, -0.1)]
[7.38, 8.66, 10.47]
```

![The same pole on ground that rises, is flat and falls. The shadow is 7.38, 8.66 and 10.47 m long.](../../images/methods/shadow-on-a-slope.svg)

If the ground falls as steeply as the sunrays, the shadow has no end. The tool therefore never counts the ray as less than about 3° steeper than the ground.

**Uneven ground** has no such formula. The tool then follows the ray in steps, which start at half a metre and grow. Once it is below the ground, the last step is halved 14 times. That finds the place to within millimetres near the object.

As an example, a bank of 2 m begins 4 m north of the pole and ends at 6 m. The ray has the height $5 - y \tan e$, and the bank the height $y - 4$. They are the same at $y = 9 / (1 + \tan e)$:

```python
>>> round(9 / (1 + tan(radians(30))), 2)
5.71
>>> from pvviability.elevation import Heights
>>> line = np.arange(-20.0, 21.0, 2.0)                    # a point every 2 m
>>> height = np.where(line >= 6, 2.0, 0.0)                # from south to north
>>> bank = Ground(heights=Heights(line, np.repeat(height[:, None], len(line), axis=1)))
>>> round(float(shadow(top_of_pole, 180, 30, bank)[0, 1]), 2)
5.71
```

![A pole whose shadow meets a bank. The shadow climbs the bank and ends 5.71 m away, instead of behind the bank.](../../images/methods/shadow-on-a-bank.svg)

Between two corners, the shadow of a straight wall must also bend with the ground. So on uneven ground, more points than the corners are moved. The 3D view cuts the edges into pieces, of at most 10 m near the house, and the map takes five points along every edge.

## Why the drawings and the calculation agree

The energy is not calculated from these shadows. A panel is lit from different directions in every hour of the year, and it lies on a roof, not on the ground. So the calculation goes the other way: from a point on a panel up to the sun. If the ray meets an object on its way, the point is in shade.

![A wall seen from the side. A ray from point A up to the sun meets the wall, so A is in shade. The ray from point B passes over the wall, so B is in the sun. The shadow drawn from the top of the wall ends between them.](../../images/methods/two-ways.svg)

Both ask the same question from its two ends, so they must give the same answer. For the box from example 2, with the sun in the south, the shadow ends 8.66 m behind its north wall, which stands at 2 m. Here are two points, 5 cm before and 5 cm after that line:

```python
>>> from pvviability.shading import direct_share
>>> from pvviability.project import Project, Surface
>>> roof = Surface("Roof", tilt_deg=30, azimuth_deg=180, panel_count=1)
>>> project = Project("Example", Location(59.33, 18.07), (roof,), obstacles=(box,))
>>> end = 2 + 5 / tan(radians(30))
>>> points = np.array([[0, end - 0.05, 0], [0, end + 0.05, 0]])
>>> sun = pd.DataFrame({"azimuth": [180.0], "elevation": [30.0]},
...                    index=[pd.Timestamp("2026-06-21 12:00", tz="UTC")])
>>> direct_share(project, points, sun)[:, 0].tolist()     # the share of direct light
[0.0, 1.0]
```

The first point gets no direct light, and the second gets all of it.

## What is assumed

| Assumption | Effect |
| --- | --- |
| The sun is a point | Real shadows have a soft edge, because the sun is half a degree wide. 10 m from the object, the edge is about 10 cm wide |
| Shadows are drawn on the ground only | A shadow on a wall or a roof is not drawn. The shade on the panels is shown by their colour, which comes from the calculation |
| Below 3°, the sun counts as 3° high | Longer shadows would leave the picture. This is for the drawings only |
| A crown has 12 sides | The edge of its shadow is a little inside that of a round crown |
| While the sun is behind a mountain, everything is in shade | Then no single shadows are drawn |

The shadows of forests have several zones, because light fades on its way through the trees. The shadows of mountains in the landscape are found by following rays over the land. Both use other methods than this page.

## How it is checked

- `test_va5_shadow_length_of_a_box` compares the edge of a shadow with the formula above, 5 cm on either side.
- `compare_shade` takes thousands of random points on the ground and asks the map, the 3D view and the calculation whether each is in shade. On flat ground, at most 3% of the points in shade may differ. On real, uneven ground it is 4%, because shadows are drawn with straight pieces.
- The examples on this page are tests too.

## Where it is in the code

| What | Where |
| --- | --- |
| The arrow to the sun | `sun_directions` in [shading.py](../../../src/pvviability/shading.py) |
| The position of the sun at a moment | `sun_position` in [scene.py](../../../src/pvviability/scene.py) |
| The corners and triangles of an object | `obstacle_mesh` in [scene.py](../../../src/pvviability/scene.py), and `part_mesh` in [house.py](../../../src/pvviability/house.py) |
| **Moving the corners to the ground** | `shadow` in [scene.py](../../../src/pvviability/scene.py), and `_shadow_on_hills` for uneven ground |
| The shadows on the map | `shadows` in [app/site_map](../../../src/pvviability/app/site_map/__init__.py). The script `editor.js` only draws them |
| The shadows in the 3D view | `_Scene` in [scene_figure.py](../../../src/pvviability/scene_figure.py) |
| The ray from a point to the sun | `direct_share` in [shading.py](../../../src/pvviability/shading.py) |

**If you change something here,** run `python -m pytest tests/test_scene.py tests/test_site_map.py tests/test_shading.py tests/test_docs.py`. A new kind of object must be added in three places: `crosses` for the calculation, `obstacle_mesh` for the drawings, and `_solids` for the map. Add it to `EVERYTHING` in `tests/test_site_map.py` too. The test then fails if the three do not agree.
