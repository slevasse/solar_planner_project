# Places and directions

**The question:** where exactly is every panel, and which way does it look?

Shade, light and drawings all start from these positions. A mistake here would be a mistake everywhere.

## The idea

The place that the user chose on the map becomes the origin of the *site*. Everything else is measured from there in metres: $x$ to the east, $y$ to the north, and $z$ up. A site is so small that it can be treated as flat.

Directions are in degrees, clockwise from north: 90° is east, 180° south and 270° west.

## From the map to metres

The earth is a slightly flattened ball. One degree of latitude (north) and one degree of longitude (east) have these lengths at the latitude $\varphi$:

$$
\text{north} = \frac{\pi}{180}\cdot\frac{a\,(1-e^2)}{(1-e^2\sin^2\varphi)^{3/2}}
\qquad
\text{east} = \frac{\pi}{180}\cdot\frac{a\,\cos\varphi}{\sqrt{1-e^2\sin^2\varphi}}
$$

Here, $a$ = 6,378,137 m is the radius at the equator, and $e^2$ = 0.00669438 says how flat the ball is. These are the numbers of WGS 84, which GPS and all web maps use.

### Example 1: one degree in Stockholm

```python
>>> from math import cos, pi, radians, sin, sqrt
>>> a, e2, latitude = 6_378_137, 0.00669438, radians(59.33)
>>> curve = 1 - e2 * sin(latitude)**2
>>> round(pi / 180 * a * (1 - e2) / curve**1.5), round(pi / 180 * a * cos(latitude) / sqrt(curve))
(111401, 56924)
>>> from pvviability.geo import metres_per_degree, to_site
>>> from pvviability.project import Location
>>> home = Location(59.33, 18.07)
>>> [round(metres) for metres in metres_per_degree(home)]
[111401, 56924]
```

A degree to the east is only about half as long as one to the north. So a house that lies 0.0001° farther north and 0.0001° farther east is this many metres away, first east and then north:

```python
>>> [round(metres, 1) for metres in to_site(home, 59.3301, 18.0701)]
[5.7, 11.1]
```

## The three arrows of a surface

Every surface with panels has three arrows of length 1, at right angles to each other. They follow from its pitch $\beta$ and its direction $\gamma$:

$$
\begin{aligned}
\text{right} &= (-\cos\gamma,\ \sin\gamma,\ 0)\\
\text{up the slope} &= (-\sin\gamma\cos\beta,\ -\cos\gamma\cos\beta,\ \sin\beta)\\
\text{out of the surface} &= (\sin\gamma\sin\beta,\ \cos\gamma\sin\beta,\ \cos\beta)
\end{aligned}
$$

*Right* is as seen by somebody who stands in front of the roof and looks at it.

![Left: a panel seen from the side on a roof with a pitch of 30°. It rises 0.88 m over 1.52 m. Right: the same panel seen straight on, 1.13 m wide and 1.76 m long, with six points in two columns and three rows.](../../images/methods/panel-on-a-roof.svg)

### Example 2: the corners of one panel

One panel of 1.13 × 1.76 m lies on a roof that looks south, with a pitch of 30°. The middle of its lowest edge is 3 m above the origin.

It lies half its width to each side. Up the slope, it goes $1.76\cos 30°$ to the north and $1.76\sin 30°$ up:

```python
>>> round(1.13 / 2, 3), round(1.76 * cos(radians(30)), 3), round(3 + 1.76 * sin(radians(30)), 3)
(0.565, 1.524, 3.88)
>>> from pvviability.layout import panel_corners
>>> from pvviability.project import Project, Surface
>>> roof = Surface("Roof", tilt_deg=30, azimuth_deg=180, panel_count=1, z_m=3)
>>> project = Project("Example", home, (roof,))
>>> print(panel_corners(project, roof)[0].round(3) + 0.0)     # lower left, lower right, upper ...
[[-0.565  0.     3.   ]
 [ 0.565  0.     3.   ]
 [ 0.565  1.524  3.88 ]
 [-0.565  1.524  3.88 ]]
```

## Rows and columns

Panels fill the rows from the front, and every row from the left. The first rows are full, and the last one may be shorter. With $n$ panels in $r$ rows, a full row has $n / r$ panels, rounded up.

### Example 3: five panels in two rows

There are 3 panels in the first row and 2 in the second. From one panel to the next, it is the width and the gap: 1.13 + 0.02 = 1.15 m. The whole row is centred, so its left edge is at −(3 × 1.15 − 0.02) / 2 = −1.715 m.

```python
>>> five = Surface("Roof", tilt_deg=30, azimuth_deg=180, panel_count=5, rows=2)
>>> lower_left = panel_corners(project, five)[:, 0]
>>> print(lower_left[:, 0].round(3))                         # east
[-1.715 -0.565  0.585 -1.715 -0.565]
>>> print((lower_left[:, 1] / cos(radians(30))).round(2) + 0.0)    # up the slope
[0.   0.   0.   1.78 1.78]
```

**Free-standing rows** stand behind each other on the ground. Then `row_spacing_m` is the distance on the ground from the front of one row to the front of the next.

**A size in kWp** instead of a number of panels is turned into the nearest whole number of panels, for the places and the shade. The power stays exactly as given.

## Six points for every panel

Shade is not calculated for the whole area of a panel, but for six points on it: at 1/4 and 3/4 of its width, and at 1/6, 1/2 and 5/6 of its length. Each point stands for one sixth of the panel.

```python
>>> from pvviability.layout import panel_points
>>> points = panel_points(panel_corners(project, roof))[0]
>>> print((points[:, 0] / 1.13 + 0.5).round(2))              # across, as shares of the width
[0.25 0.75 0.25 0.75 0.25 0.75]
>>> print(((points[:, 2] - 3) / sin(radians(30)) / 1.76).round(2))    # up, as shares of the length
[0.17 0.17 0.5  0.5  0.83 0.83]
```

## What is assumed

| Assumption | Effect |
| --- | --- |
| The site is flat, and one degree is equally long everywhere on it | 1 km from the origin, places are wrong by about 25 cm in Stockholm. Next to the house, it cannot be noticed |
| Panels have no thickness | None on the light. On a house part, they stand 5 cm out from the roof |
| Six points for each panel | The edge of a shadow can only move in steps of a sixth of a panel. Over a day, this averages out |

For mountains far away, the tool uses a simple ball instead. That changes distances by less than half a percent.

## How it is checked

- `test_geo.py` goes from the map to the site and back, and compares lengths with known values.
- `test_layout.py` compares corners, rows and columns with values worked out by hand.
- The examples on this page are tests too.

## Where it is in the code

| What | Where |
| --- | --- |
| Metres from latitude and longitude, and back | `metres_per_degree`, `to_site` and `to_map` in [geo.py](../../../src/pvviability/geo.py) |
| The three arrows | `axes` in [layout.py](../../../src/pvviability/layout.py) |
| The corners of every panel | `panel_corners` in [layout.py](../../../src/pvviability/layout.py) |
| The six points | `panel_points` in [layout.py](../../../src/pvviability/layout.py), with `POINTS_ACROSS` and `POINTS_UP` |
| Panels on a house part | `with_house` in [house.py](../../../src/pvviability/house.py), see [The house and its roofs](house.md) |

**If you change something here,** run the whole test suite. Everything else depends on these positions. The map editor calculates positions while the user drags something, in `editor.js`, so change it there too.
