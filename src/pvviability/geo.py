"""Between the map and the site: latitude and longitude, and metres from the site origin."""

import math

import numpy as np

from .project import Location, ProjectError
from .words import Message

EQUATOR_M = 6_378_137.0      # WGS 84, as on every web map
FLATNESS = 0.00669437999014  # first eccentricity squared


def metres_per_degree(location: Location) -> tuple[float, float]:
    """Return the length of one degree of latitude and one of longitude at a place."""
    latitude = math.radians(location.latitude)
    curve = 1 - FLATNESS * math.sin(latitude) ** 2
    north = EQUATOR_M * (1 - FLATNESS) / curve ** 1.5
    east = EQUATOR_M * math.cos(latitude) / math.sqrt(curve)
    return math.radians(north), math.radians(east)


def to_map(location: Location, x_m: float, y_m: float) -> tuple[float, float]:
    """Return latitude and longitude of a point on the site. The site is small enough to be flat."""
    north, east = metres_per_degree(location)
    return location.latitude + float(y_m) / north, location.longitude + float(x_m) / east


def to_site(location: Location, latitude: float, longitude: float) -> tuple[float, float]:
    """Return the metres east and north of the site origin. The opposite of to_map()."""
    north, east = metres_per_degree(location)
    apart = (longitude - location.longitude + 180) % 360 - 180
    return apart * east, (latitude - location.latitude) * north


def rectangle_from(corners) -> tuple[float, float, float, float, float]:
    """Return x, y, length, width and rotation of a rectangle from its four corners in metres.

    The corners go around it, starting with the side at the back, which is a width. The rotation
    is the compass direction of the length.
    """
    points = np.array(corners, dtype=float)
    if points.shape != (4, 2) or not np.isfinite(points).all():
        raise ProjectError(Message("error_rectangle"))
    across = (points[1] - points[0] + points[2] - points[3]) / 2
    along = (points[3] - points[0] + points[2] - points[1]) / 2
    width, length = np.hypot(*across), np.hypot(*along)
    if min(width, length) < 1e-6 or abs(across @ along) > 0.05 * width * length:
        raise ProjectError(Message("error_rectangle"))
    x, y = points.mean(axis=0)
    return (float(x), float(y), float(length), float(width),
            math.degrees(math.atan2(*along)) % 360)
