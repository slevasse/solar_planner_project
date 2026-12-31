# Light through forests

**The question:** how much light comes through a forest?

## The idea

A forest is not a wall. At its edge, a ray passes only a few trees, and much of the light gets through. A ray that goes through 100 m of trees arrives with almost nothing.

So a forest in this tool has no single share of light. What counts is the *length of the way* that the ray takes through it. Every 10 m take away the same share of what is left.

## The formula

With $p$ as the share that is left after 10 m, a ray that goes $d$ metres through the forest keeps

$$
T = p^{\,d / 10}
$$

This is the law of Beer and Lambert, which also describes light in coloured water. For leaves it is a well-known approximation in forest science, and it holds best for an even mix of many trees.

| Forest | Left after 10 m | after 20 m | after 40 m |
| --- | --- | --- | --- |
| Evergreen | 32% | 10% | 1% |
| With leaves, May to October | 45% | 20% | 4% |
| Without leaves | 78% | 61% | 37% |

**These numbers are assumptions.** They are chosen so that 40 m of forest let through as much as two tree crowns in a row. The user can give another number for each forest, or one for each month.

### Example 1: the numbers

```python
>>> print(f"{0.45 ** (7 / 10):.2f}")  # 7 m through a forest with leaves
0.57
>>> for left in (0.32, 0.45, 0.78):
...     print([f"{left ** (metres / 10):.0%}" for metres in (10, 20, 40)])
['32%', '10%', '1%']
['45%', '20%', '4%']
['78%', '61%', '37%']
```

## How long is the way?

A ray is in the forest where two things are true: seen from above, it is over the area of the forest, and it is lower than the top of the trees.

The *area* is an outline with any number of corners, and clearings can be cut out of it. The *top* follows [the ground](ground.md), as high above it as the trees are.

![A forest from the side, 20 m high, from 30 to 80 m away. A ray from a panel 5 m up rises by 20° and leaves the forest through its top at 41.2 m. It has gone 11.9 m through the trees.](../../images/methods/way-through-a-forest.svg)

### Example 2: through the edge of a forest

A forest starts 30 m south of a panel and is 50 m deep and 20 m high. The panel is 5 m above the ground, and the sun stands at 20°.

The ray goes in at 30 m. It reaches the height of 20 m after (20 − 5) / tan 20° = 41.2 m, and leaves through the top. Between the two, it goes 11.2 m seen from above. The way itself is a little longer, because it rises:

```python
>>> from math import cos, radians, tan
>>> out = (20 - 5) / tan(radians(20))
>>> way = (out - 30) / cos(radians(20))
>>> print(f"out at {out:.1f} m, {way:.1f} m of trees, {0.45 ** (way / 10):.0%} of the light")
out at 41.2 m, 11.9 m of trees, 39% of the light
```

The tool finds the same, except for 2 cm. It reads the way from [a table](#on-uneven-ground), also on flat ground:

```python
>>> import numpy as np
>>> from pvviability.elevation import Ground
>>> from pvviability.project import Forest
>>> from pvviability.shading import forest_depth
>>> forest = Forest("Forest", ((-200, -80), (200, -80), (200, -30), (-200, -30)), height_m=20)
>>> panel = np.array([[0.0, 0.0, 5.0]])
>>> metres = forest_depth(forest, Ground(), panel, np.array([180.0]), np.array([20.0]))[0, 0]
>>> print(f"{metres:.1f} m of trees")
12.0 m of trees
```

A few degrees decide much. With the sun lower, the ray goes through the whole forest. With the sun higher, it passes above:

```python
>>> for height in (10, 15, 20, 25, 30):
...     metres = forest_depth(forest, Ground(), panel, np.array([180.0]), np.array([float(height)]))
...     print(f"{height}°: {metres[0, 0]:4.1f} m, {0.45 ** (metres[0, 0] / 10):.0%} of the light")
10°: 50.8 m, 2% of the light
15°: 26.9 m, 12% of the light
20°: 12.0 m, 39% of the light
25°:  2.4 m, 82% of the light
30°:  0.0 m, 100% of the light
```

Two forests in a row add their ways, which is the same as multiplying their shares: $p^{a} \cdot p^{b} = p^{a+b}$.

### On uneven ground

There, the top is not flat, and no formula gives the way. The tool cuts each ray over the forest into short pieces, and works out how high the top is seen at both ends of each piece. That gives a table: metres of trees for each direction and for each height of the sun, with one row for every 2% of steepness. For a year of sun positions, and for the whole sky, the way is then read from this table.

With more than 360 directions, they are rounded to whole degrees. A whole year has thousands of them, and half a degree does not matter for a forest.

## Zones in the shadow

In the drawings, the shadow of a forest is lighter at its edge. It has four zones. The borders between them are where 100%, 70%, 35% and 10% of the light is left. The formula, turned around, says how many metres of trees that takes:

$$
d = 10\ \text{m} \cdot \frac{\ln T}{\ln p}
$$

### Example 3: how deep is each zone?

```python
>>> from math import log
>>> print([f"{10 * log(left) / log(0.45):.1f} m" for left in (0.7, 0.35, 0.1)])
['4.5 m', '13.1 m', '28.8 m']
>>> from pvviability.scene import zone_depths
>>> print([f"{metres:.1f} m" for metres in zone_depths(0.45)[1:]])
['4.5 m', '13.1 m', '28.8 m']
```

The outline of such a zone comes from a small trick. A ray goes through at least 4.5 m of trees if one of its points is in the forest, and the point 4.5 m further on is in the forest too. So take the forest, move it 4.5 m along the ray, and keep only what the two have in common. The shadow of *that* smaller forest is the darker zone. The same is done for 13.1 m and 28.8 m.

## The clearing around the house

No forest stands closer than 5 m to the house. The tool cuts this clearing by itself, also when the house is drawn after the forest. When the house moves, the clearing moves too.

## What is assumed

| Assumption | Effect |
| --- | --- |
| The light left after 10 m: 32, 45 and 78% | **The weakest number on this page.** A thin pine forest lets through much more than a dense spruce forest |
| Trees everywhere in the area, from the ground to the top | Low sun gets through more easily in a real forest, between the trunks |
| All trees have the same height | A real edge is uneven |
| 20 m high, if OpenStreetMap does not say | Change it if you know better: it decides how long the shadow is |
| Leaves from May to October | Two weeks earlier or later in some years |
| The measured heights contain a part of the trees | Under a forest, the ground can be some metres too high, and with it the top of the forest |

## How it is checked

- `test_metres_of_trees_against_plain_ray_marching` walks along each ray in small steps and counts those inside the trees. The light agrees within 2 percentage points, also on uneven ground.
- `test_a_forest_shades_where_a_building_of_its_size_does` compares a forest that lets nothing through with a building.
- `test_the_map_and_the_3d_view_show_how_dark_the_shade_is` compares the zones of the drawing with the calculation.
- `test_the_light_does_not_jump_at_the_top_of_a_forest` looks for steps where there are none in nature.
- The examples on this page are tests too.
- **Not checked:** the shares themselves, against light measured in a real forest.

## Where it is in the code

| What | Where |
| --- | --- |
| How many metres a ray goes through the trees | `forest_depth` in [shading.py](../../../src/pvviability/shading.py) |
| The share of light after them | `_light` in [shading.py](../../../src/pvviability/shading.py) |
| The shares after 10 m | `FOREST_LIGHT` in [project.py](../../../src/pvviability/project.py) |
| The zones of the shadow | `forest_shadows`, `zone_depths` and `denser_mesh` in [scene.py](../../../src/pvviability/scene.py) |
| The clearing around the house | `clear_of_house` in [house.py](../../../src/pvviability/house.py) |

**If you change something here,** run `python -m pytest tests/test_forest.py tests/test_site_map.py`. The calculation and the drawing use the same depths, but separate code. The tests compare the two.
