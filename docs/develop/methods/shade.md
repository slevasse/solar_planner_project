# Shade on the panels

**The question:** how much of the light reaches each panel, when houses, trees, hills and other panels stand in the way?

This is the calculation behind the energy. The drawings show [the same shadows](shadows.md) in another way.

## The idea

Stand on a panel and look at the sun. If something is in between, you are in its shade.

The tool does exactly that. For every hour, it follows a straight line, a *ray*, from [six points](places.md#six-points-for-every-panel) on every panel towards the sun, and asks for every object: does the ray go through it? Each object on the way lets through its own share of the light, such as 0% for a house and 20% for a tree with leaves.

A panel also gets light from the whole sky. So the same question is asked for rays in all directions, not only towards the sun.

![A ray from a point on a panel to the sun. A box of 5 m stands 6 m away. The sun at 30° is behind the box, and the sun at 50° stands above it. The limit is 39.8°.](../../images/methods/ray-over-a-box.svg)

## Does a ray meet an object?

A ray starts at the point $\mathbf{p}$ and goes along the arrow $\mathbf{s}$ [to the sun](shadows.md#the-formula). After $t$ metres it is at

$$
\mathbf{p} + t\,\mathbf{s}
$$

Each kind of object has its own test:

| Object | The test |
| --- | --- |
| **Box and free form** | First comes the part of the ray between the bottom and the top of the object. Seen from above, this part is a line on the ground. The ray meets the object if the line starts inside its outline or crosses one of its edges |
| **Tree** | The crown is an egg shape. Everything is stretched so that it becomes a ball with the radius 1. The ray meets it if its closest point is less than 1 from the centre. The trunk is a circle seen from above |
| **House part** | It lies between flat planes: walls, floor and roof. The ray goes in through some and out through others. It meets the house if it comes in through the last one before it goes out through the first one |
| **Row of panels** | A flat rectangle. The place where the ray meets its plane must lie inside the rectangle |
| **Hills and mountains** | No ray. The sun is hidden if it is lower than the [horizon](mountains.md) in its direction |
| **Forest** | How many metres the ray goes [through the trees](forests.md) |

### Example 1: a box

A box is 5 m high, and its nearest wall stands 6 m south of the point. The ray must pass over its upper edge. So the point is lit from this height of the sun:

$$
e = \arctan\frac{5}{6}
$$

```python
>>> from math import atan, cos, degrees, radians, sin, sqrt, tan
>>> round(degrees(atan(5 / 6)), 1)
39.8
>>> import numpy as np
>>> from pvviability.project import Building
>>> from pvviability.shading import crosses, sun_directions
>>> box = Building("Box", x_m=0, y_m=-8, length_m=4, width_m=10, height_m=5)  # from 6 to 10 m
>>> point = np.array([[0.0, 0.0, 0.0]])
>>> [bool(crosses(box, point, sun_directions(180, height))[0, 0]) for height in (39.7, 39.9)]
[True, False]
```

### Example 2: a tree

A tree is 9 m high, with a crown 5 m wide that begins at 3 m. It stands 10 m south of the point. The middle of the crown is therefore 6 m up. It reaches 2.5 m to the sides, and 3 m up and down.

Seen from the side, two rays just touch the crown. For an egg shape with its middle at the distance $d$ and the height $h$, with the half width $a$ and the half height $b$, a touching ray with the slope $m$ fulfils $(h - dm)^2 = b^2 + a^2m^2$. That gives two slopes:

```python
>>> d, h, a, b = 10, 6, 2.5, 3
>>> root = sqrt((h * d)**2 - (d**2 - a**2) * (h**2 - b**2))
>>> [round(degrees(atan((h * d + sign * root) / (d**2 - a**2))), 1) for sign in (-1, 1)]
[16.2, 44.7]
```

The sun is behind the crown between these two heights. The tool agrees, just below and above each of them. The point is moved 1 m to the side here, so that the ray misses the trunk. That narrows the crown a little, so the heights are tried with some room:

```python
>>> from pvviability.project import Tree
>>> tree = Tree("Tree", x_m=0, y_m=-10, height_m=9, crown_diameter_m=5, trunk_height_m=3)
>>> beside = np.array([[1.0, 0.0, 0.0]])
>>> heights = np.array([15, 18, 43, 46])
>>> crosses(tree, beside, sun_directions(np.full(4, 180.0), heights))[0].tolist()
[False, True, True, False]
```

Straight behind the trunk, a lower sun is hidden too:

```python
>>> bool(crosses(tree, point, sun_directions(180, 10))[0, 0])
True
```

### Example 3: a house with a roof

The ridge of a house runs from west to east, 10 m south of the point. The house is 8 m wide, its walls are 3 m high, and its roof has a pitch of 45°. So the ridge is at 3 + 4 × tan 45° = 7 m. Two edges can hide the sun: the edge of the roof, 6 m away and 3 m high, and the ridge, 10 m away and 7 m high. The higher angle decides:

```python
>>> [round(degrees(atan(up / away)), 1) for up, away in ((3, 6), (7, 10))]
[26.6, 35.0]
>>> from pvviability.project import RoofPart
>>> from pvviability.shading import crosses_part
>>> house = RoofPart("House", x_m=0, y_m=-10, length_m=12, width_m=8, wall_height_m=3,
...                  roof="gable", pitch_deg=45, rotation_deg=90)
>>> [bool(crosses_part(house, point, sun_directions(180, height))[0, 0]) for height in (34.9, 35.1)]
[True, False]
```

A house part never shades its own roof. Its panels stand 5 cm out from the roof, so every ray in front of them leaves the house.

## Several objects on one ray

Each lets through its share of what is left, so the shares are multiplied. Through two trees with leaves, 20% of 20% arrives, which is 4%. Shares can differ from month to month.

```python
>>> import pandas as pd
>>> from dataclasses import replace
>>> from pvviability.project import Location, Project, Surface
>>> from pvviability.shading import direct_share
>>> roof = Surface("Roof", tilt_deg=30, azimuth_deg=180, panel_count=1)
>>> two_trees = Project("Example", Location(59.33, 18.07), (roof,),
...                     obstacles=(tree, replace(tree, name="Second", y_m=-16, height_m=14)))
>>> sun = pd.DataFrame({"azimuth": [180.0], "elevation": [30.0]},
...                    index=[pd.Timestamp("2026-06-21 12:00", tz="UTC")])
>>> round(float(direct_share(two_trees, point, sun)[0, 0]), 2)
0.04
```

## The sky

The sky is divided into 5,400 fields of 3° × 2°. For the direction $i$ of each field, a ray says which share $T_i$ of the light comes through. A field counts more if it is larger, and if it is more straight in front of the panel. With the height $e_i$ of the field and its angle $\theta_i$ to the panel, the share of the sky that is left is

$$
\text{sky share} = \frac{\sum_i T_i\,\cos\theta_i\,\cos e_i}{\sum_i \cos\theta_i\,\cos e_i}
$$

### Example 4: a flat panel in a valley

Hills rise to 20° on all sides. For a flat panel, the sum can be done with a formula: exactly $\cos^2 20°$ of the light from an even sky is left.

```python
>>> round(cos(radians(20))**2, 3)
0.883
>>> from pvviability.shading import sky_share
>>> valley = Project("Example", Location(59.33, 18.07), (roof,), horizon_deg=(20.0,) * 48)
>>> flat = np.array([0.0, 0.0, 1.0])
>>> round(float(sky_share(valley, point, flat)[0, 5]), 3)  # in June
0.883
```

## From shares to light

The direct share $D$ of a panel is the average of its six points. The sky share $S$ is the average too. They change the [three kinds of light](light.md):

- **Direct light** becomes $D$ times the light without shade.
- **Sky light** becomes $S\,[D\,s + (1-D)\,s_0]$. Here, $s$ is the sky light without shade. $s_0$ is what is left of it when the sun is hidden, because the bright sky around the sun is then hidden too.
- **Light from the ground** stays as it is.

### Example 5: two of six points in shade

A box is so placed that it hides the sun from the two lowest points of a panel. In that hour, there are 500 W/m² of direct light, 120 from the sky, of which 90 are left when the sun is hidden, and 10 from the ground. Everything around the panel leaves 95% of the sky.

```python
>>> direct_left = 4 / 6
>>> direct = 500 * direct_left
>>> sky = 0.95 * (120 * direct_left + 90 * (1 - direct_left))
>>> round(direct, 1), round(sky, 1), round(direct + sky + 10, 1)
(333.3, 104.5, 447.8)
```

First, the tool finds the share. The lowest edge of the panel is on the ground, and its middle is 2 m north of a wall that is 1.5 m high. A ray at 30° over the top of the wall comes down to 1.5 − 2 × tan 30° = 0.35 m at the middle of the panel. The middle points are 0.44 m up, so they are lit. The lowest points are not:

```python
>>> from pvviability.layout import panel_corners, panel_points
>>> low_wall = Building("Low wall", x_m=0, y_m=-2.5, length_m=1, width_m=10, height_m=1.5)
>>> project = Project("Example", Location(59.33, 18.07), (roof,), obstacles=(low_wall,))
>>> six = panel_points(panel_corners(project, roof))[0]
>>> direct_share(project, six, sun)[:, 0].tolist()
[0.0, 0.0, 1.0, 1.0, 1.0, 1.0]
```

Then it applies the shares to the light:

```python
>>> from pvviability.shading import apply_shading
>>> light = pd.DataFrame({"poa_direct": [500.0], "poa_sky_diffuse": [120.0],
...                       "poa_ground_diffuse": [10.0], "poa_sky_in_shade": [90.0]}, sun.index)
>>> after = apply_shading(light, np.array([4 / 6]), np.full(12, 0.95)).iloc[0]
>>> after[["poa_direct", "poa_sky_diffuse", "poa_global"]].round(1).tolist()
[333.3, 104.5, 447.8]
```

What this does to the electricity is another question: one panel in shade can hold back others. See [Shaded strings](strings.md).

## What is assumed

| Assumption | Effect |
| --- | --- |
| A tree lets through the same share wherever the ray meets it | At the edge of a crown, the real shade is lighter, and in the middle darker |
| Six points for each panel, once an hour | The edge of a shadow moves in steps. Over a year, this averages out |
| The sky is equally bright everywhere when its shade is calculated | Shade in the south takes a little more than calculated, and shade in the north a little less |
| Nothing reflects light except the ground | White walls near a panel would give a little more |
| Light from the ground is never in shade | A little too much light, see [Light on a panel](light.md#what-is-assumed) |

## How it saves time

A year has about 4,400 hours of daylight, and the record has 19 years. Three things keep this quick:

- An object is only tested for the rays that pass near it, inside a ball around it.
- Objects that lie wholly behind the mountains or below the panels are left out.
- The share of the sky is the same all year, except for objects that change with the months.

None of them changes the result, and tests compare it with and without them.

## How it is checked

- **VA-4:** known answers, such as an object that lets through everything, nothing or a part, for a whole year.
- **VA-5:** the edge of the shadow of a box, within 5 cm, for several positions of the sun.
- `test_sky_above_a_level_horizon` and `test_sky_beside_an_endless_wall` compare the share of the sky with formulas.
- `test_crossing_agrees_with_the_drawn_shape` compares the test for a house with the triangles that are drawn.
- `compare_shade` in `test_site_map.py` compares the calculation with the map and the 3D view, at thousands of points.
- The examples on this page are tests too.

## Where it is in the code

| What | Where |
| --- | --- |
| The share of direct light for every point and hour | `direct_share` in [shading.py](../../../src/pvviability/shading.py) |
| The share of sky light | `sky_share` in [shading.py](../../../src/pvviability/shading.py) |
| The tests for each kind of object | `crosses`, `crosses_part`, `_crosses_prism`, `_crosses_tree`, `crosses_planes` and `_crosses_rectangle` in [shading.py](../../../src/pvviability/shading.py) |
| Applying the shares to the light | `apply_shading` in [shading.py](../../../src/pvviability/shading.py) |
| The light on every panel | `_light_per_panel` in [production.py](../../../src/pvviability/production.py) |
| Which objects are left out | `hidden_by_terrain` and `_near` in [shading.py](../../../src/pvviability/shading.py) |

**If you change something here,** run `python -m pytest tests/test_shading.py tests/test_forest.py tests/test_house.py tests/test_site_map.py tests/test_many_objects.py`. The drawings must keep showing the same shade, see [Shadows in the drawings](shadows.md#where-it-is-in-the-code).
