# The ground

**The question:** how high is the ground around the house, and how high does each building stand?

A house in a valley is easy to get wrong. If the neighbour's house stands 5 m further down the slope, its shadow is much shorter than on flat land.

## The idea

The same satellite heights as for [the mountains](mountains.md) give the shape of the ground. But a cell is 30 m wide. It cannot show a garden, and it contains roofs and trees. So the tool uses two descriptions, and goes smoothly from one to the other:

| Distance from the house | The ground is |
| --- | --- |
| 0 to 60 m | An even slope, found from the cells between 30 and 150 m away |
| 60 to 150 m | A mix of the two |
| 150 m to 1.5 km | The measured heights, each the average of nine cells |

All heights count from the ground at the house, which is 0. If the ground never differs by more than 5 cm from that, the land is flat.

![The ground from the side. Near the house it is a straight slope. Farther out it follows the measured heights, and in between it goes from one to the other.](../../images/methods/two-grounds.svg)

## The even slope

A slope has three numbers: how much it rises for each metre east ($a$), for each metre north ($b$), and its height at the house ($c$):

$$
h(x, y) = a\,x + b\,y + c
$$

About 80 cells lie between 30 and 150 m away. The usual way to find $a$, $b$ and $c$ would make the *squares* of all differences as small as possible. But then, one cell on a high roof pulls the whole slope up.

The tool makes the *differences themselves* as small as possible. Then a cell far away from the slope counts for little, much as with a median. This is done step by step: find a slope, give every cell the weight 1 / (its distance from the slope), and find the slope again. 30 rounds are enough.

### Example 1: a slope with roofs on it

The land falls 10 m for every 100 m to the north. Every seventh cell near the house holds a building, which makes it 10 m too high. What do the two ways find?

```python
>>> import numpy as np
>>> from pvviability.elevation import Elevation, ground_near, slope_near
>>> line = np.arange(-2010, 2011, 30.0)
>>> x, y = (v.ravel() for v in np.meshgrid(line, line))
>>> height = 200 - 0.10 * y
>>> distance = np.hypot(x, y)
>>> near = np.flatnonzero((distance >= 30) & (distance <= 150))
>>> len(near)
80
>>> height[near[::7]] += 10
>>> cells = np.column_stack([x, y, np.ones(len(x))])[near]
>>> east, north, level = np.linalg.lstsq(cells, height[near], rcond=None)[0]  # the usual way
>>> print(f"usual: {100 * north:.1f} m for 100 m, at the house {level:.1f} m")
usual: -10.1 m for 100 m, at the house 201.5 m
>>> weight = np.ones(len(near))
>>> for _ in range(30):  # as described here
...     root = np.sqrt(weight)[:, None]
...     found = np.linalg.lstsq(cells * root, height[near] * root[:, 0], rcond=None)[0]
...     weight = 1 / np.maximum(abs(height[near] - cells @ found), 0.1)
>>> print(f"this way: {100 * found[1]:.1f} m for 100 m, at the house {found[2]:.1f} m")
this way: -10.0 m for 100 m, at the house 200.0 m
>>> print(f"tool: {100 * slope_near(Elevation(x, y, height, 30, 'made up', '')).north:.1f} m for 100 m")
tool: -10.0 m for 100 m
```

The usual way puts the ground at the house 1.5 m too high, as an average of ground and roofs.

## From one ground to the other

Between 60 and 150 m, the share of the measured heights grows from 0 to 1. With $s$ as the part of the way from 60 to 150 m, this share is

$$
w = s^2\,(3 - 2s)
$$

This curve starts and ends flat, so the ground has no bend where one description meets the other.

### Example 2: a hill 100 m away

The land is flat, but 100 m east of the house, the measured heights are 9 m higher. How high is the ground there?

```python
>>> s = (100 - 60) / (150 - 60)
>>> share = s**2 * (3 - 2 * s)
>>> round(share, 3), round(share * 9, 2)
(0.417, 3.75)
```

For the tool, the hill gets twelve cells, from 60 to 150 m east. They are too few to tilt the even slope:

```python
>>> hill = (x >= 60) & (x <= 150) & (np.abs(y) <= 30)
>>> ground = ground_near(Elevation(x, y, 50 + 9.0 * hill, 30, "made up", ""))
>>> round(float(ground.at(100, 0)), 2), abs(round(float(ground.at(50, 0)), 2))
(3.79, 0.02)
```

The small difference comes from the net of 30 m in which the tool keeps the ground. Between its points, it goes along straight lines.

## Objects stand on the ground

The button that puts everything on the ground, and every building that comes from OpenStreetMap, follow one rule: **an object stands on the lowest ground under it.** So nothing floats. Its height counts from there too, as in OpenStreetMap.

| Object | Rule |
| --- | --- |
| Building, free form | The lowest ground under its outline, rounded down to 0.1 m |
| House parts that touch | One level for all of them, the lowest ground under any of them |
| Tree | The ground under its trunk |
| Chimney and other things on the house | Move up and down with the house |
| Forest | Follows the ground: its top is everywhere the same height above it |

On a steep slope, a low building could disappear into the hill. If nobody has given its height, it becomes high enough to rise 3 m above the highest ground under it, or 2 m for the walls of the house. A height from the user or from OpenStreetMap is never changed.

### Example 3: a building on a slope

The land falls 20 m for every 100 m to the north. The middle of a building is 20 m north of the house. It is 10 m long from south to north, and 8 m wide. Its height is not known, so it has the usual 5 m.

```python
>>> lowest = -0.20 * (20 + 5)
>>> highest = -0.20 * (20 - 5)
>>> print(f"stands at {lowest:.1f} m, needs {highest - lowest + 3:.1f} m")
stands at -5.0 m, needs 5.0 m
>>> from pvviability.elevation import Ground
>>> from pvviability.project import Building, Location, Project, Surface
>>> from pvviability.standing import stand
>>> neighbour = Building("Neighbour", x_m=0, y_m=20, length_m=10, width_m=8, height_m=5)
>>> project = Project("Example", Location(59.33, 18.07), (Surface("Roof", 30, 180, 10),),
...                   obstacles=(neighbour,), sources={"obstacles[0].height_m": "default"})
>>> on_ground = stand(project, "obstacles[0]", Ground(north=-0.20)).obstacles[0]
>>> on_ground.z_m, on_ground.height_m
(-5.0, 5)
```

It needs exactly the 5 m that it has. On a slope twice as steep, it grows:

```python
>>> on_ground = stand(project, "obstacles[0]", Ground(north=-0.40)).obstacles[0]
>>> on_ground.z_m, on_ground.height_m
(-10.0, 7.0)
```

What the difference means for the shade: the top of the neighbour's house is not 5 m above the ground at the house, but 0 m. It gives no shade there at all.

## What is assumed

| Assumption | Effect |
| --- | --- |
| Even ground within 60 m | A terrace or a steep bank in the garden is not seen. Change **Height above ground** of what stands there |
| The heights are from 2010 to 2015, with trees and roofs | An average of nine cells still lies a few metres high in a forest or a dense village |
| The house itself stands level | Right for almost all houses |
| Beyond 1.5 km, the ground is as at 1.5 km | Only matters for objects that far away, which are not used |

## How it is checked

- `test_the_slope_near_the_house_is_found_also_with_roofs_and_trees_on_it` is the first example, with a slope in both directions.
- `test_far_from_the_house_the_ground_has_its_real_shape` compares made-up hills with the result, and looks for steps.
- `test_the_ground_in_the_valley` uses a real, steep valley.
- `test_nothing_floats` and the others in `test_standing.py` try every kind of object on several slopes.
- The examples on this page are tests too.

## Where it is in the code

| What | Where |
| --- | --- |
| The ground, and its height at a point | `Ground` and `ground_near` in [elevation.py](../../../src/pvviability/elevation.py) |
| The even slope | `slope_near` in [elevation.py](../../../src/pvviability/elevation.py) |
| Putting objects on the ground, and back | `stand`, `set_heights` and `restore_heights` in [standing.py](../../../src/pvviability/standing.py) |
| Moving an object that stands on the ground | `follow` in [standing.py](../../../src/pvviability/standing.py) |

**If you change something here,** run `python -m pytest tests/test_elevation.py tests/test_standing.py tests/test_forest.py`. The ground is not stored in the project file: it is calculated again from the downloaded heights. The heights of the objects *are* stored, so a change here only reaches them when they are put on the ground again.
