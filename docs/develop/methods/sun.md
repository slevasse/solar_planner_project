# The sun

**The question:** where in the sky is the sun at a given moment, and when does it rise and set?

## The idea

Two angles say where the sun is: its *azimuth*, the compass direction, and its *elevation*, the height above the horizon. They depend on the place, the day of the year and the time.

The tool does not calculate them itself. It uses the package [pvlib](https://pvlib-python.readthedocs.io/), which follows the method of the American laboratory NREL. That is exact to less than a thousandth of a degree. The simple formulas below come close, and are good for checking.

## A simple formula

The axis of the earth is tilted by 23.44°. So the sun moves north and south of the equator during the year. This angle is the *declination* $\delta$. On day number $n$ of the year, it is about

$$
\delta = 23.44° \cdot \sin\left(360° \cdot \frac{284 + n}{365}\right)
$$

The earth turns 15° every hour. If $H$ is the angle that it has turned since the sun was highest, the elevation $e$ at the latitude $\varphi$ is

$$
\sin e = \sin\varphi \sin\delta + \cos\varphi \cos\delta \cos H
$$

At its highest point, where $H = 0$, this becomes $e = 90° - \varphi + \delta$.

![The path of the sun over Stockholm on three days, as height against compass direction. It reaches 54° on 21 June, 31° at the equinox and 7° on 21 December.](../../images/methods/sun-paths.svg)

## Example 1: the highest sun in Stockholm

```python
>>> from math import acos, degrees, radians, sin, tan
>>> def declination(day):
...     return 23.44 * sin(radians(360 * (284 + day) / 365))
>>> for name, day in (("21 June", 172), ("21 December", 355)):
...     print(f"{name}: {90 - 59.33 + declination(day):.1f}°")
21 June: 54.1°
21 December: 7.2°
```

`sun_path` follows the sun through one day. Its highest point is the same, but not at 12 o'clock:

```python
>>> import datetime as dt
>>> from pvviability.project import Location
>>> from pvviability.scene import sun_path
>>> stockholm = Location(59.33, 18.07)
>>> for day in (dt.date(2026, 6, 21), dt.date(2026, 12, 21)):
...     path = sun_path(stockholm, day, minutes=1)
...     top = path.loc[path.elevation.idxmax()]
...     print(f"{top.elevation:.1f}° at {top.name:%H:%M}, in the direction {top.azimuth:.0f}°")
54.1° at 12:50, in the direction 180°
7.2° at 11:46, in the direction 180°
```

In June, the clock shows summer time, so the sun is highest about an hour later. In December, it is highest before 12, because Stockholm lies east of the place for which the clock is right (15° east).

## Example 2: the length of a day

The sun is up as long as $\sin e > 0$. It rises and sets where $\cos H = -\tan\varphi\tan\delta$, and the day lasts $2H / 15°$ hours:

```python
>>> for day in (172, 355):
...     turned = degrees(acos(-tan(radians(59.33)) * tan(radians(declination(day)))))
...     print(f"{2 * turned / 15:.1f} hours")
18.3 hours
5.7 hours
>>> for day in (dt.date(2026, 6, 21), dt.date(2026, 12, 21)):
...     print(f"{len(sun_path(stockholm, day, minutes=1)) / 60:.1f} hours")
18.3 hours
5.7 hours
```

## Time

- **Everything is calculated in UTC,** which has no summer time. Local time is only for showing and for reading files.
- **The time zone** follows from the coordinates:

```python
>>> from pvviability.localtime import timezone_of
>>> timezone_of(stockholm), timezone_of(Location(45.51, 6.92))
('Europe/Stockholm', 'Europe/Paris')
```

- **Every hour of weather gets one position of the sun.** It is that of the time in the data. For values that are averages over an hour, that time is the middle of the hour.

## What is assumed

| Assumption | Effect |
| --- | --- |
| The air does not bend the light | In reality, the sun can be seen a few minutes earlier in the morning and later in the evening. There is hardly any light then |
| One position for each hour | A shadow jumps from hour to hour. Over a year, the jumps average out |
| Below 2°, there is no direct light | Then all light counts as light from the sky. Without this limit, the calculation would divide by almost nothing |

## How it is checked

- `test_scene.py` checks the time zone, the change to summer time, and that the path covers the whole local day.
- `test_irradiance.py` checks that east gets its sun in the morning, and that no time is rounded. Half an hour of difference would change the light on an eastern roof by several percent.
- The examples on this page are tests too. They compare pvlib with an independent formula.

## Where it is in the code

| What | Where |
| --- | --- |
| The sun for every hour of weather | `surface_irradiance` in [irradiance.py](../../../src/pvviability/irradiance.py) |
| The sun at one moment | `sun_position` in [scene.py](../../../src/pvviability/scene.py) |
| The sun through one day | `sun_path` in [scene.py](../../../src/pvviability/scene.py) |
| Time zones | [localtime.py](../../../src/pvviability/localtime.py) |

**If you change something here,** keep one rule: the light and the shade of an hour must use the same position of the sun. `surface_irradiance` therefore returns it together with the light, and the shade reads it from there.
