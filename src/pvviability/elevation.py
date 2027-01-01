"""Terrain heights from Copernicus, and the horizon that follows from them (DS-7)."""

import json
import math
import struct
import zlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
import requests
from scipy.spatial import cKDTree

from .project import Location
from .weather import HORIZON_STEPS, HorizonData, HorizonError, WeatherCache, _now
from .words import Message

TILES_URL = "https://copernicus-dem-30m.s3.amazonaws.com/"
COPERNICUS_NAME = "Copernicus GLO-30"
TIMEOUT_S = 20
START_BYTES = 16_384  # holds all tables. They take under 2 kB

EARTH_RADIUS_M = 6_371_000
METRES_PER_DEGREE = math.pi * EARTH_RADIUS_M / 180
BENDING = 0.87  # light bends along the earth, which hides 13% of its curve

NEAR_M, NEAR_CELL_M = 5_500, 30
FAR_M, FAR_CELL_M = 60_000, 240
FARTHEST_M = 100_000
CLOSEST_M = 100  # the heights include buildings and trees, which the user draws
SLOPE_M = 30, 150   # from here to there, the cells decide the even slope near the house
EVEN_M, REAL_M = 60, 150  # an even slope out to the first, real heights from the second
GROUND_M = 1500     # how far the ground is known
FLAT_M = 0.05       # a difference that nobody sees
RAYS = 7  # for each step of the horizon. Their average is the height for that step


@dataclass(frozen=True)
class Elevation:
    """Heights around a site, as a list of square cells."""

    x_m: np.ndarray       # (cells,), from the site origin
    y_m: np.ndarray
    height_m: np.ndarray  # above sea level
    cell_m: float
    source: str
    downloaded_at: str


@dataclass(frozen=True, eq=False)
class Heights:
    """Heights above the site origin on a square net, with the same steps east and north."""

    line_m: np.ndarray    # (n,), evenly spaced
    height_m: np.ndarray  # (n, n), rows from south to north


@dataclass(frozen=True)
class Ground:
    """The ground: an even slope, in metres up per metre east and north, or a net of heights.

    The net includes the slope near the house, where cells of 30 m cannot show the garden.
    """

    east: float = 0.0
    north: float = 0.0
    heights: Heights | None = None

    @property
    def flat(self) -> bool:
        return self.heights is None and self.east == self.north == 0

    def at(self, x_m, y_m):
        """Return the height above the ground at the site origin."""
        if self.heights is None:
            return self.east * x_m + self.north * y_m
        line, z = self.heights.line_m, self.heights.height_m
        step, last = line[1] - line[0], len(line) - 1
        column = np.clip((np.asarray(x_m, dtype=float) - line[0]) / step, 0, last)
        row = np.clip((np.asarray(y_m, dtype=float) - line[0]) / step, 0, last)
        i, j = np.minimum(row.astype(int), last - 1), np.minimum(column.astype(int), last - 1)
        up, right = row - i, column - j
        return ((z[i, j] * (1 - right) + z[i, j + 1] * right) * (1 - up)
                + (z[i + 1, j] * (1 - right) + z[i + 1, j + 1] * right) * up)

    def lowest(self, corners) -> float:
        """Return the lowest ground under an outline, also between its corners."""
        return float(self.at(*_across(corners).T).min())

    def highest(self, corners) -> float:
        """Return the highest ground under an outline, also between its corners."""
        return float(self.at(*_across(corners).T).max())


def _across(corners) -> np.ndarray:
    """Return points on the lines from every corner to every other."""
    points = np.asarray(corners, dtype=float)[:, :2]
    share = np.linspace(0, 1, 17 if len(points) < 10 else 9)[:, None, None, None]
    return (points[:, None] * share + points[None] * (1 - share)).reshape(-1, 2)


@dataclass(frozen=True)
class Terrain:
    """Everything that the views need to know about the land around a site."""

    near: Elevation
    far: Elevation
    ground: Ground
    horizon_deg: tuple[float, ...] | None  # None: its own source gave no answer
    outer_deg: float  # the most that the outer half of the distance adds to the horizon


class ElevationSource(Protocol):
    """Gives heights in a square around a place. reach_m is half its side, cell_m the step."""

    def fetch(self, location: Location, reach_m: float, cell_m: float) -> Elevation: ...


def read_tile(latitude: int, longitude: int, bounds: tuple[float, float, float, float],
              shape: tuple[int, int], get: Callable = requests.get) -> np.ndarray | None:
    """Download a part of one tile, as rows from north to south.

    A tile covers one degree and is named by its south-west corner. bounds are west, south,
    east and north. Return None if the tile does not exist, because it is all sea.

    All tiles have the same layout: a TIFF file with blocks of compressed heights, at full
    detail and at a half, a quarter and an eighth of it. Only the blocks needed are downloaded.
    """
    name = (f"Copernicus_DSM_COG_10_{'N' if latitude >= 0 else 'S'}{abs(latitude):02d}_00_"
            f"{'E' if longitude >= 0 else 'W'}{abs(longitude):03d}_00_DEM")

    def download(first: int, count: int):
        reply = get(f"{TILES_URL}{name}/{name}.tif", timeout=TIMEOUT_S,
                    headers={"Range": f"bytes={first}-{first + count - 1}"})
        if reply.status_code == 404:
            return None
        reply.raise_for_status()
        whole = reply.status_code != 206  # something on the way ignored the range
        return reply.content[first:first + count] if whole else reply.content

    start = download(0, START_BYTES)
    if start is None:
        return None
    levels = _levels(start)
    west, south, east, north = bounds
    wanted = shape[0] / (north - south)  # cells per degree
    level = min(levels, key=lambda v: abs(math.log(v.height / wanted)))

    # Cells are counted from their middle: the first of the full detail lies on the corner.
    down = latitude + 1 - north + (np.arange(shape[0]) + 0.5) * (north - south) / shape[0]
    right = west - longitude + (np.arange(shape[1]) + 0.5) * (east - west) / shape[1]
    row = ((down * levels[0].height + 0.5) * level.height / levels[0].height).astype(int)
    column = ((right * levels[0].width + 0.5) * level.width / levels[0].width).astype(int)
    row, column = row.clip(0, level.height - 1), column.clip(0, level.width - 1)

    heights = np.empty(shape)
    size = level.block
    across = math.ceil(level.width / size)
    for i in np.unique(row // size):
        for j in np.unique(column // size):
            block = _block(download(level.offsets[i * across + j], level.counts[i * across + j]),
                           size)
            rows, columns = row // size == i, column // size == j
            heights[np.ix_(rows, columns)] = block[np.ix_(row[rows] % size, column[columns] % size)]
    return heights


@dataclass(frozen=True)
class _Level:
    width: int
    height: int
    block: int  # blocks are square
    offsets: tuple[int, ...]
    counts: tuple[int, ...]


def _levels(start: bytes) -> list[_Level]:
    """Read the tables at the start of a TIFF file, with the full detail first."""
    if start[:4] != b"II*\0":
        raise ValueError("not an elevation tile")
    [at], levels = struct.unpack_from("<I", start, 4), []
    while at:
        [count] = struct.unpack_from("<H", start, at)
        tags = {}
        for i in range(count):
            tag, kind, number, value = struct.unpack_from("<HHII", start, at + 2 + 12 * i)
            if tag in (324, 325) and number > 1:  # the value is where the list is
                value = struct.unpack_from(f"<{number}I", start, value)
            tags[tag] = value
        known = {259: 8, 317: 3, 258: 32, 339: 3, 322: tags[323]}  # deflated 32-bit floats
        if any(tags[tag] != value for tag, value in known.items()):
            raise ValueError("an elevation tile of an unknown kind")
        offsets, counts = (v if isinstance(v, tuple) else (v,) for v in (tags[324], tags[325]))
        levels.append(_Level(tags[256], tags[257], tags[322], offsets, counts))
        [at] = struct.unpack_from("<I", start, at + 2 + 12 * count)
    return levels


def _block(content: bytes, size: int) -> np.ndarray:
    """Unpack one block. Rows hold the first bytes of all heights, then the second, and so on,
    each as the difference from the byte before."""
    parts = np.frombuffer(zlib.decompress(content), np.uint8).reshape(size, 4 * size)
    parts = np.cumsum(parts, axis=1, dtype=np.uint8).reshape(size, 4, size)
    return np.ascontiguousarray(parts.transpose(0, 2, 1)).view(">f4")[..., 0]


class CopernicusSource:
    """Heights from Copernicus GLO-30, downloaded once and then cached. Also gives the horizon."""

    def __init__(self, cache_dir: Path, read: Callable = read_tile):
        self._cache = WeatherCache(cache_dir)
        self._read = read

    def fetch(self, location: Location, reach_m: float, cell_m: float) -> Elevation:
        """Return the heights in a square that reaches reach_m from the site to every side."""
        name = f"{self._place(location)}_{reach_m:.0f}_{cell_m:.0f}.npz"
        try:
            with np.load(self._cache.folder / name, allow_pickle=False) as saved:
                return Elevation(saved["x_m"], saved["y_m"], saved["height_m"], cell_m,
                                 COPERNICUS_NAME, str(saved["downloaded_at"]))
        except Exception:  # missing, or damaged in any of the ways a zip file can be
            pass
        cells = self._download(location, reach_m, cell_m)

        def write(path: Path) -> None:
            with path.open("wb") as f:
                np.savez_compressed(f, x_m=cells.x_m, y_m=cells.y_m, height_m=cells.height_m,
                                    downloaded_at=np.array(cells.downloaded_at))

        self._cache.folder.mkdir(parents=True, exist_ok=True)
        self._cache.replace(name, write)
        return cells

    def fetch_horizon(self, location: Location, reach_km: float = FAR_M / 1000) -> HorizonData:
        """Return how high the land stands in every direction, up to reach_km away."""
        distance = "" if 1000 * reach_km == FAR_M else f"_{reach_km:g}km"
        name = f"{self._place(location)}_horizon{distance}.json"
        try:
            info = json.loads((self._cache.folder / name).read_text(encoding="utf-8"))
            return HorizonData(**info | {"heights_deg": tuple(info["heights_deg"])})
        except (OSError, ValueError, KeyError, TypeError):
            pass  # missing or damaged
        near, far = _cells(self, location, reach_km)
        data = HorizonData(horizon_from(near, far, reach_m=1000 * reach_km), COPERNICUS_NAME,
                           far.downloaded_at)
        self._cache.replace(name, lambda f: f.write_text(json.dumps(asdict(data)), encoding="utf-8"))
        return data

    @staticmethod
    def _place(location: Location) -> str:
        return f"copernicus-30_{location.latitude:.4f}_{location.longitude:.4f}"

    def _download(self, location: Location, reach_m: float, cell_m: float) -> Elevation:
        latitude, longitude = round(location.latitude, 4), round(location.longitude, 4)
        north_step = cell_m / METRES_PER_DEGREE
        east_step = north_step / math.cos(math.radians(latitude))
        high = reach_m / cell_m * north_step
        wide = reach_m / cell_m * east_step

        def part(corner: tuple[int, int]):
            south, west = corner
            bounds = (max(west, longitude - wide), max(south, latitude - high),
                      min(west + 1, longitude + wide), min(south + 1, latitude + high))
            rows = round((bounds[3] - bounds[1]) / north_step)
            columns = round((bounds[2] - bounds[0]) / east_step)
            if rows < 1 or columns < 1:
                return None  # a strip narrower than half a cell
            shape = rows, columns
            heights = self._read(south, (west + 180) % 360 - 180, _wrapped(bounds, west), shape)
            if heights is None:
                if corner == (math.floor(latitude), math.floor(longitude)):
                    raise HorizonError(Message("error_no_elevation"))
                heights = np.zeros(shape)  # sea
            y = bounds[3] - (np.arange(rows) + 0.5) * (bounds[3] - bounds[1]) / rows
            x = bounds[0] + (np.arange(columns) + 0.5) * (bounds[2] - bounds[0]) / columns
            x, y = np.meshgrid((x - longitude) * cell_m / east_step,
                               (y - latitude) * cell_m / north_step)
            return x.ravel(), y.ravel(), np.nan_to_num(heights).ravel()

        corners = [(south, west)
                   for south in range(math.floor(latitude - high), math.floor(latitude + high) + 1)
                   for west in range(math.floor(longitude - wide), math.floor(longitude + wide) + 1)]
        try:
            with ThreadPoolExecutor(6) as pool:
                parts = [p for p in pool.map(part, corners) if p is not None]
        except (OSError, ValueError, KeyError, struct.error, zlib.error) as e:
            raise HorizonError(Message("error_elevation")) from e
        x, y, height = (np.concatenate(values) for values in zip(*parts))
        return Elevation(x, y, height, cell_m, COPERNICUS_NAME, _now())


def _cells(source: ElevationSource, location: Location, reach_km: float):
    """Return the near and the far heights. All distances up to 60 km share one download."""
    return (source.fetch(location, NEAR_M, NEAR_CELL_M),
            source.fetch(location, FAR_M if 1000 * reach_km <= FAR_M else FARTHEST_M, FAR_CELL_M))


def load_terrain(source: ElevationSource, location: Location, reach_km: float) -> Terrain:
    """Return the ground, the land and the horizon, counted out to reach_km."""
    near, far = _cells(source, location, reach_km)
    heights = horizon_from(near, far, reach_m=1000 * reach_km)
    inner = horizon_from(near, far, reach_m=500 * reach_km)
    return Terrain(near, far, ground_near(near), heights,
                   max(h - i for h, i in zip(heights, inner)))


def ground_near(near: Elevation) -> Ground:
    """Return the ground: an even slope at the house, and the real heights farther out."""
    slope, level = _slope_near(near)
    line = np.arange(-GROUND_M, GROUND_M + 1, NEAR_CELL_M, dtype=float)
    x, y = np.meshgrid(line, line)
    # The average of nine cells, so that single roofs and trees do not stand out as spikes.
    found = cKDTree(np.column_stack([near.x_m, near.y_m])).query(
        np.column_stack([x.ravel(), y.ravel()]), 9)[1]
    real = near.height_m[found].mean(axis=1).reshape(x.shape) - level
    share = ((np.hypot(x, y) - EVEN_M) / (REAL_M - EVEN_M)).clip(0, 1)
    share = share**2 * (3 - 2 * share)  # without a bend at either end
    height = slope.at(x, y) * (1 - share) + real * share
    if np.abs(height).max() < FLAT_M:
        return Ground()
    return Ground(slope.east, slope.north, Heights(line, height))


def slope_near(near: Elevation) -> Ground:
    """Return the slope of the ground from 30 to 150 m away.

    The heights include roofs and trees. Cells far off the slope therefore count for little.
    """
    return _slope_near(near)[0]


def _slope_near(near: Elevation) -> tuple[Ground, float]:
    """Return the slope, and its height above sea level at the site origin."""
    distance = np.hypot(near.x_m, near.y_m)
    around = (distance >= SLOPE_M[0]) & (distance <= SLOPE_M[1])
    height = near.height_m[around]
    cells = np.column_stack([near.x_m[around], near.y_m[around], np.ones(around.sum())])
    weight = np.ones(len(cells))
    for _ in range(30):
        root = np.sqrt(weight)[:, None]
        slope = np.linalg.lstsq(cells * root, height * root[:, 0], rcond=None)[0]
        weight = 1 / np.maximum(np.abs(height - cells @ slope), 0.1)
    return Ground(float(slope[0]), float(slope[1])), float(slope[2])


def _wrapped(bounds: tuple[float, float, float, float], west: int):
    """Return bounds past the date line as the tile there counts them."""
    shift = (west + 180) % 360 - 180 - west
    return bounds[0] + shift, bounds[1], bounds[2] + shift, bounds[3]


def horizon_from(near: Elevation, far: Elevation, steps: int = HORIZON_STEPS,
                 reach_m: float = FAR_M) -> tuple[float, ...]:
    """Return the height of the terrain in degrees, at equal steps clockwise from north.

    Rays go out from the ground at the site. Each finds the highest angle among the cells that
    it crosses, and the rays around a step are averaged. Fine cells count out to NEAR_M, and
    coarse ones from there to reach_m.
    """
    ground = near.height_m[np.argmin(near.x_m**2 + near.y_m**2)]
    rays = steps * RAYS
    highest = np.zeros(rays)  # land below the horizontal hides nothing
    for part, first_m, last_m in (
            (near, CLOSEST_M, min(NEAR_M, reach_m)), (far, NEAR_M, reach_m)):
        distance = np.hypot(part.x_m, part.y_m)
        wanted = (distance > first_m) & (distance <= last_m)
        distance = distance[wanted]
        drop = BENDING * distance**2 / (2 * EARTH_RADIUS_M)
        angle = np.degrees(np.arctan2(part.height_m[wanted] - ground - drop, distance))
        middle = np.degrees(np.arctan2(part.x_m[wanted], part.y_m[wanted])) * rays / 360
        half = np.degrees(np.arctan(part.cell_m / 2 / distance)) * rays / 360
        # A cell that falls between two rays counts for the nearest one.
        ray = np.minimum(np.ceil(middle - half), np.round(middle)).astype(int)
        last = np.maximum(np.floor(middle + half), np.round(middle)).astype(int)
        while len(ray):
            np.maximum.at(highest, ray % rays, angle)
            more = ray < last
            ray, last, angle = ray[more] + 1, last[more], angle[more]
    around = np.roll(highest, RAYS // 2).reshape(steps, RAYS)
    return tuple(float(h) for h in around.mean(axis=1).round(3))
