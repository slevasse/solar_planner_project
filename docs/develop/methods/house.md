# The house and its roofs

**The question:** what shape does the house have, and where do panels fit on its roofs?

## The idea

A house is built from simple parts, such as a main building and a wing. Each part is a rectangle seen from above, with walls and one of four roofs. From its few measurements follow all corners, and from these the faces of the roof, the place for panels, the shade, and the drawing.

| Roof | Faces for panels |
| --- | --- |
| **Flat** | `top` |
| **Single slope** | `slope`, which looks to the right |
| **Gable** | `left` and `right` |
| **Hip** | `left`, `right`, `front` and `back` |

The *length* of a part is the direction of its ridge. **Direction** says where the front looks: with 0°, the front looks north, and right is east.

## The formulas

With the length $L$, the width $W$, the height of the walls $H$ and the pitch $\beta$:

| | Gable | Hip |
| --- | --- | --- |
| Height of the ridge | $H + \frac{W}{2}\tan\beta$ | the same |
| Length of the ridge | $L$ | $L - W$ |
| From the wall to the ridge, along the roof | $\dfrac{W}{2\cos\beta}$ | the same |

A roof with a single slope rises over the whole width, to $H + W\tan\beta$.

### Example 1: the corners of a house

A house with a hip roof is 14 m long and 8 m wide. Its walls are 3 m high, and the pitch is 30° on all sides.

```python
>>> from math import cos, radians, tan
>>> ridge = 3 + 8 / 2 * tan(radians(30))
>>> up_the_roof = 8 / 2 / cos(radians(30))
>>> print(f"ridge {ridge:.2f} m high and {14 - 8} m long, {up_the_roof:.2f} m up the roof")
ridge 5.31 m high and 6 m long, 4.62 m up the roof
```

The house shall look towards the south with its `right` face. That face lies 90° clockwise from the front, so the front looks east:

```python
>>> from pvviability.house import faces
>>> from pvviability.project import RoofPart
>>> part = RoofPart("House", x_m=0, y_m=0, length_m=14, width_m=8, wall_height_m=3,
...                 roof="hip", pitch_deg=30, rotation_deg=90)
>>> south = next(face for face in faces(part) if face.name == "right")
>>> south.azimuth_deg, south.tilt_deg
(180, 30)
>>> print(south.corners.round(2) + 0.0)
[[-7.   -4.    3.  ]
 [ 7.   -4.    3.  ]
 [ 3.    0.    5.31]
 [-3.    0.    5.31]]
```

The two lower corners are 14 m apart, and the two upper ones 6 m.

## One shape, two descriptions

Every part is *convex*: it has no corner that points inwards. Such a shape can be described in two ways, and the tool uses both:

- **By its corners,** for the drawing and for the outline of a face.
- **By its planes,** for the shade. A point is inside the house if it lies behind all of them. With this, [the test for a ray](shade.md#does-a-ray-meet-an-object) takes only a few sums.

An L-shaped house is not convex, so it needs two parts. They may overlap. That changes nothing: what lies inside another part cannot be seen, and light that is taken away once cannot be taken away twice.

## Panels on a face

Panels lie flat on the roof, 5 cm out from it. They keep a distance from the edges of the face, normally 0.3 m, and must lie wholly within the outline.

### Example 2: how many panels fit?

![The south face of a hip roof, seen straight on: 14 m wide below, 6 m above and 4.62 m up the roof. Two rows of five panels lie on it.](../../images/methods/panels-on-a-hip-roof.svg)

The south face of the house above narrows from 14 m to 6 m. A panel is 1.13 m wide and 1.76 m long, with 2 cm between panels, and the margin is 0.3 m.

A row whose *upper* edge is $u$ metres up the roof can be this wide:

$$
14 - 8 \cdot \frac{u}{4.62} - \text{margins}
$$

The margin along the slanted edges is measured straight across the edge, so it takes more than 0.3 m of the row at each end. With the angle $\gamma$ between the slanted edge and the row, it takes $0.3 / \sin\gamma$.

```python
>>> from math import atan2, floor, sin
>>> slant = atan2(up_the_roof, (14 - 6) / 2)
>>> def room(upper_edge):
...     return 14 - 8 * upper_edge / up_the_roof - 2 * 0.3 / sin(slant)
>>> def panels(upper_edge):
...     return floor((room(upper_edge) + 0.02) / 1.15)
>>> first, second = 0.3 + 1.76, 0.3 + 1.76 + 0.02 + 1.76  # the upper edges of two rows
>>> [(round(room(edge), 2), panels(edge)) for edge in (first, second)]
[(9.64, 8), (6.56, 5)]
```

All rows of an array are equally long, which is how panels are connected and mounted most easily. So there is a choice: one long row, or two rows as long as the upper one:

```python
>>> max(1 * panels(first), 2 * panels(second))
10
```

And the tool:

```python
>>> from pvviability.house import fill_face
>>> from pvviability.project import Location, Project, Surface
>>> roof = Surface("South", tilt_deg=None, azimuth_deg=None, part="House", face="right")
>>> project = Project("Example", Location(59.33, 18.07), (roof,), house=(part,))
>>> filled = fill_face(project, roof)
>>> filled.panel_count, filled.rows
(10, 2)
```

The tool tries every number of rows, and eight starting heights within one row. For each, it asks how much of the width is free in *all* rows. It keeps the choice with the most panels.

## What is checked

**The tool warns** if a panel sticks out over the edge of its face, or if it ends up inside another part of the house. The warning says how many panels do not fit, and how many there is room for. It is only a warning: these panels are still calculated, so the result is too high until the number is right.

An overlapping wing takes away room, and `fill_face` works around it.

## What is assumed

| Assumption | Effect |
| --- | --- |
| Roofs have no overhang | Make the part as large as the roof, not as the walls |
| Both sides of a gable have the same pitch | A roof with two pitches needs two parts with a single slope |
| All rows are equally long | On a triangular face, a few more panels would fit in uneven rows. In the project file, a second surface on the same face can hold them. The interface has one group for each face |
| Panels are 5 cm out from the roof | The usual distance for rails. It has no part in how warm they get |

## How it is checked

- `test_gable`, `test_other_roofs` and `test_a_square_hip_roof_is_a_pyramid` compare corners and areas with formulas.
- `test_faces_look_outwards_and_lie_on_the_solid` tries every roof in several directions.
- `test_filling_a_face_only_gives_panels_that_fit` checks each result with separate code.
- `test_a_part_never_shades_its_own_faces` and `test_crossing_agrees_with_the_drawn_shape` compare the two descriptions of the shape.
- The examples on this page are tests too.

## Where it is in the code

| What | Where |
| --- | --- |
| The corners, faces and planes of a part | `faces` and `planes` in [house.py](../../../src/pvviability/house.py) |
| The panels of a face, placed on the house | `with_house` in [house.py](../../../src/pvviability/house.py) |
| As many panels as possible | `fill_face` in [house.py](../../../src/pvviability/house.py) |
| Whether panels fit | `panels_that_fit` and `panels_inside` in [house.py](../../../src/pvviability/house.py) |
| The rules for a house | `_check_house` in [house.py](../../../src/pvviability/house.py) |

**If you change something here,** run `python -m pytest tests/test_house.py tests/test_layout.py tests/test_shading.py`. For a new kind of roof, add its faces to `FACES`, its corners to `_corners` and its name to `ROOFS` in [project.py](../../../src/pvviability/project.py). The planes, the drawing, the shade and the panels follow by themselves, as long as the shape is convex. The names of the faces need texts in both languages.
