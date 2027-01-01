# Buildings and forests from the map

**The question:** how do the buildings and forests of OpenStreetMap become objects that give shade?

## The idea

Volunteers have drawn most buildings and many forests in OpenStreetMap. The tool can fetch those around the house, so that nobody has to draw them again. OpenStreetMap knows the *outline* quite well. It often does not know the *height*, and the height decides how long a shadow is.

So everything that comes from the map can be changed, and the tool says for how many objects it had to guess.

## Fetching

One question goes to a public server of OpenStreetMap. It has the coordinates and the distance, and nothing else. The answer is kept on the computer, so the same place is not asked for twice.

## The height of a building

| The map has | The tool takes |
| --- | --- |
| A height, such as `7.5` or `7,5 m` | That height |
| A number of levels | 3 m for each level |
| Neither | 5 m |

The table is for the buildings around. For the user's own house, the tool needs the height of the *walls*, which end below the roof. If the map has a height, it is the height of the ridge, so the roof is taken away from it. If it has levels, they end where the roof begins. If it has neither, the house gets walls of 3 m. They are never below 2 m. This height also decides how high the panels are, so check it.

### Example 1: the walls of a house

The map says 7 m for a house that is 8 m wide. The tool starts with a gable roof of 27°:

```python
>>> from math import radians, tan
>>> round(7 - 8 / 2 * tan(radians(27)), 1)
5.0
```

## The own house: the smallest rectangle

A house in the tool is made of [rectangles](house.md). So the outline is replaced by the smallest rectangle around it. One side of this rectangle always lies along an edge of the outline, so it is enough to try every edge.

An L-shaped house does not fill its rectangle. The tool says how much of it is covered, and suggests a second part if it is little.

### Example 2: an L-shaped house

A house of 12 × 8 m lacks a corner of 4 × 4 m:

```python
>>> f"{(12 * 8 - 4 * 4) / (12 * 8):.0%}"
'83%'
>>> from pvviability.geo import to_map
>>> from pvviability.outlines import Outline, as_house
>>> from pvviability.project import Location, Project, Surface
>>> place = Location(59.33, 18.07)
>>> project = Project("Example", place, (Surface("Roof", 35, 180, 10),))
>>> corners = [(-6, -4), (6, -4), (6, 0), (2, 0), (2, 4), (-6, 4)]
>>> on_the_map = Outline(tuple(to_map(place, x, y) for x, y in corners), height_m=7, name="")
>>> with_house, covered = as_house(project, on_the_map, "House")
>>> part = with_house.house[0]
>>> part.length_m, part.width_m, float(part.wall_height_m), f"{covered:.0%}"
(12.0, 8.0, 5.0, '83%')
```

## The buildings around

The other buildings keep their exact outline. All of them are added in one step, the nearest first, and [stand on the ground](ground.md#objects-stand-on-the-ground). At most 300 are added.

A building is left out if

- more than half of it lies on something that is drawn already,
- it was added before, also if the user has moved or removed it since,
- it would cover the user's own house. OpenStreetMap sometimes has one outline for a whole row of houses.

### Example 3: added once, not twice

```python
>>> from pvviability.elevation import Ground
>>> from pvviability.outlines import create_buildings
>>> def square(x, y, height):
...     return Outline(tuple(to_map(place, x + a, y + b) for a, b in ((0, 0), (8, 0), (8, 8), (0, 8))),
...                    height, "")
>>> neighbours = [square(20, 0, 6.0), square(-30, 5, None)]
>>> created = create_buildings(with_house, neighbours, Ground(), "Neighbour")
>>> created.added, created.unknown, [o.height_m for o in created.project.obstacles]
(2, 1, [6.0, 5.0])
>>> again = create_buildings(created.project, neighbours, Ground(), "Neighbour")
>>> again.added, again.skipped
(0, 2)
```

## Forests

Forests are cut off at the distance that the user chooses. Clearings on the map stay clearings.

| Unknown | What the tool takes |
| --- | --- |
| Height | 20 m |
| Kind of trees | With leaves, so [less shade in winter](forests.md#the-formula). Conifers if the map says so |

Around the house, 5 m stay free of trees. Without a house, it is 15 m around the place. Pieces below 100 m² and narrow strips are left out. At most 100 forests are added.

## What is assumed

| Assumption | Effect |
| --- | --- |
| 5 m for a building of unknown height | Right for a small house. A garage is lower, and a block of flats much higher. **Check the ones to the south** |
| 3 m for each level | 2.5 to 3.5 m are usual |
| Flat roofs on all buildings around | If the map has a height, it is that of the ridge, and the whole building counts as that high: **a little too much shade.** If it has levels, the roof above them is missing: a little too little |
| The map is up to date | New buildings can be missing, and single trees almost always are |

## How it is checked

- `test_odd_heights` tries many ways to write a height.
- `test_my_house_is_the_smallest_rectangle` compares with known rectangles.
- `test_creates_all_buildings_and_never_twice` and `test_what_was_moved_or_removed_by_hand_does_not_come_back` check the rules above.
- `test_only_coordinates_and_a_general_name_are_sent_and_only_once` checks what leaves the computer.
- The examples on this page are tests too. No test asks the real server.

## Where it is in the code

| What | Where |
| --- | --- |
| Fetching | `buildings_near` and `forests_near` in [outlines.py](../../../src/pvviability/outlines.py) |
| The own house | `as_house` in [outlines.py](../../../src/pvviability/outlines.py) |
| Adding all buildings or forests | `create_buildings` and `create_forests` in [outlines.py](../../../src/pvviability/outlines.py) |

**If you change something here,** run `python -m pytest tests/test_outlines.py`. The answers are kept under a name with the place and the distance. If you store more about each object, change the name in `_load`. Otherwise, old answers are read again.
