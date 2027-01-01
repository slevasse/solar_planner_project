import math

import pytest

from pvviability.geo import rectangle_from, to_map, to_site
from pvviability.project import Location, ProjectError


@pytest.mark.parametrize("latitude", (59.33, 68.0, -33.9, 0.0))
@pytest.mark.parametrize("x, y", [(200, 0), (0, 200), (-141, 141), (12.34, -56.78)])
def test_to_the_map_and_back(latitude, x, y):
    place = Location(latitude, 18.07)
    assert to_site(place, *to_map(place, x, y)) == pytest.approx((x, y), abs=0.001)


def test_distances_are_real():
    # One minute of latitude is 1,862 m near Stockholm, and one of longitude 948 m (WGS 84).
    place = Location(59.33, 18.07)
    assert to_site(place, 59.33 + 1 / 60, 18.07) == pytest.approx((0, 1856.8), abs=0.5)
    assert to_site(place, 59.33, 18.07 + 1 / 60) == pytest.approx((948.7, 0), abs=0.5)


def test_across_the_date_line():
    x, _ = to_site(Location(-16.8, 179.999), -16.8, -179.999)
    assert x == pytest.approx(213, abs=1)


def turned(length, width, rotation, x=0.0, y=0.0):
    a = math.radians(rotation)
    return [(x + u * math.cos(a) + v * math.sin(a), y - u * math.sin(a) + v * math.cos(a))
            for u, v in ((-width / 2, -length / 2), (width / 2, -length / 2),
                         (width / 2, length / 2), (-width / 2, length / 2))]


@pytest.mark.parametrize("rotation", (0, 30, 90, 275.5))
def test_a_turned_rectangle_is_found_again(rotation):
    got = rectangle_from(turned(12, 7, rotation, 3, -4))
    assert got == pytest.approx((3, -4, 12, 7, rotation), abs=1e-9)


def test_not_a_rectangle():
    for corners in ([(0, 0), (1, 0), (1, 1)], [(0, 0), (1, 1), (2, 2), (3, 3)],
                    [(0, 0), (1, 0), (1, 0), (0, 0)]):
        with pytest.raises(ProjectError):
            rectangle_from(corners)
