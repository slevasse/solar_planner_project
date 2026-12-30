"""Terrain from elevation data (DS-7, VA-9), without network."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import requests
from conftest import VALLEY, valley

from pvviability.analysis import terrain_of
from pvviability.elevation import (
    CopernicusSource, Elevation, Ground, horizon_from, load_terrain, read_tile, restore_heights,
    set_heights, slope_near)
from pvviability.project import (
    Building, Location, Project, RoofPart, Surface, Tree, with_value, without)
from pvviability.weather import HorizonError
from pvviability.words import translate

STOCKHOLM = Location(59.33, 18.07)
BORDER = Location(59.50, 18.001)  # 57 m east of the border between two tiles


def land(height, reach, cell):
    """Return cells around the origin. height(x, y) gives the height above sea level."""
    line = np.arange(-reach, reach + 1, cell, dtype=float)
    x, y = (a.ravel() for a in np.meshgrid(line, line))
    return Elevation(x, y, np.broadcast_to(height(x, y), x.shape).astype(float), cell, "test", "")


def horizon(height):
    return np.array(horizon_from(land(height, 5490, 30), land(height, 60000, 240)))


def test_flat_land_and_sea_have_no_horizon():
    assert (horizon(lambda x, y: 0) == 0).all()
    assert (horizon(lambda x, y: 700) == 0).all()


def test_a_ridge_has_the_height_it_should():
    heights = horizon(lambda x, y: np.where(abs(y - 5000) < 30, 500, 0))
    assert len(heights) == 48
    assert heights[0] == pytest.approx(np.degrees(np.arctan(500 / 5000)), abs=0.5)  # 5.69
    assert heights[24] == 0


def test_a_far_mountain_is_lowered_by_the_curve_of_the_earth():
    heights = horizon(lambda x, y: np.where(abs(x - 50000) < 300, 2000, 0))
    drop = 0.87 * 50000**2 / (2 * 6_371_000)
    assert heights[12] == pytest.approx(np.degrees(np.arctan((2000 - drop) / 50000)), abs=0.05)


def test_a_narrow_peak_does_not_fill_a_whole_direction():
    # 60 m wide at 5 km is under 1 degree, and one direction stands for 7.5.
    heights = horizon(lambda x, y: np.where((abs(y - 5000) < 40) & (abs(x) < 40), 500, 0))
    assert 0 < heights[0] < 2.5 and heights[1] == heights[47] == 0


def test_a_building_nearby_is_not_a_hill():
    assert (horizon(lambda x, y: np.where(np.hypot(x - 50, y) < 25, 20, 0)) == 0).all()


def test_no_negative_heights_from_a_hill():
    assert (horizon(lambda x, y: 300 - np.hypot(x, y) / 20) == 0).all()


def test_the_distance_decides_which_mountains_count():
    def height(x, y):
        return np.where((abs(y - 8000) < 300) & (abs(x) < 3000), 900, 0) + np.where(abs(x - 3000) < 40, 200, 0)

    near, far = land(height, 5490, 30), land(height, 60000, 240)
    at = {km: horizon_from(near, far, reach_m=1000 * km) for km in (2, 5, 10, 60)}
    assert at[10] == at[60] == horizon_from(near, far)
    assert at[10][0] > 5 and at[5][0] == 0
    assert at[5][12] > 3 and at[2][12] == 0


def test_the_valley_is_steep_all_around():
    near, far = valley()
    heights = np.array(horizon_from(near, far))
    assert 15 < heights.mean() < 25 and heights.max() > 28
    # Nothing beyond 5 km matters here, because the mountains nearby are higher.
    assert np.abs(heights - horizon_from(near, far, reach_m=5500)).max() < 0.5


class Valley:
    """A source for the test site that counts what is asked of it."""

    def __init__(self):
        self.asked = []

    def fetch(self, location, reach_m, cell_m):
        self.asked.append((reach_m, cell_m))
        return valley()[cell_m > 30]


def test_everything_about_the_terrain_is_loaded_together():
    source = Valley()
    found = load_terrain(source, VALLEY, 60)
    assert found.horizon_deg == horizon_from(*valley()) and found.ground == slope_near(found.near)
    assert found.outer_deg < 0.5  # what the land from 30 to 60 km adds
    assert load_terrain(source, VALLEY, 4).outer_deg > 0.5
    assert source.asked == 2 * [(5500, 30), (60000, 240)]  # one file serves all distances to 60 km
    load_terrain(source, VALLEY, 80)
    assert source.asked[-1] == (100000, 240)


def test_no_direction_is_missed_just_outside_the_skipped_area():
    heights = horizon(lambda x, y: np.where((np.hypot(x, y) > 110) & (np.hypot(x, y) < 160), 30, 0))
    assert heights.min() > 8


# The source


class Tiles:
    """A stand-in for the download. heights maps a tile to its height, or to an error."""

    def __init__(self, heights, other=None):
        self.heights, self.other, self.calls = heights, other, []

    def __call__(self, latitude, longitude, bounds, shape):
        self.calls.append((latitude, longitude))
        west, south, east, north = bounds
        assert longitude <= west < east <= longitude + 1 and latitude <= south < north <= latitude + 1
        height = self.heights.get((latitude, longitude), self.other)
        if isinstance(height, Exception):
            raise height
        return None if height is None else np.full(shape, height, dtype=float)


def test_a_site_at_a_tile_border_joins_the_tiles(tmp_path):
    tiles = Tiles({(59, 17): 100, (59, 18): 20})
    got = CopernicusSource(tmp_path, tiles).fetch(BORDER, 5500, 30)
    assert set(tiles.calls) == {(59, 17), (59, 18)}
    assert (got.height_m[got.x_m < -100] == 100).all() and (got.height_m[got.x_m > 0] == 20).all()
    assert got.x_m.min() == pytest.approx(-5500, abs=60) and got.y_m.max() == pytest.approx(5500, abs=60)
    # Every cell is there once.
    assert len(got.x_m) == pytest.approx((11000 / 30) ** 2, rel=0.02)
    assert got.cell_m == 30 and "Copernicus" in got.source and got.downloaded_at


def test_a_missing_tile_is_sea(tmp_path):
    got = CopernicusSource(tmp_path, Tiles({(59, 18): 20})).fetch(BORDER, 5500, 30)
    assert (got.height_m[got.x_m < -100] == 0).all()


def test_no_heights_for_the_site_itself_is_not_sea(tmp_path):
    # The free data has no tiles for a few countries, and a house does not stand in the sea.
    with pytest.raises(HorizonError):
        CopernicusSource(tmp_path, Tiles({(59, 17): 20})).fetch(BORDER, 5500, 30)


def test_a_failed_download_is_not_sea(tmp_path):
    source = CopernicusSource(tmp_path, Tiles({(59, 18): 20, (59, 17): OSError("no network")}))
    with pytest.raises(HorizonError):
        source.fetch_horizon(BORDER)
    assert not list(tmp_path.iterdir())
    with pytest.raises(HorizonError) as e:
        terrain_of(BORDER, source)
    assert translate(e.value, "sv") != translate(e.value, "en")
    assert "Terränghorisonten saknas" in translate(e.value, "sv")


def test_the_second_time_reads_the_cache(tmp_path):
    first = CopernicusSource(tmp_path, Tiles({}, other=20))
    data, cells = first.fetch_horizon(STOCKHOLM), first.fetch(STOCKHOLM, 5500, 30)
    offline = CopernicusSource(tmp_path, Tiles({}, other=OSError("no network")))
    assert offline.fetch_horizon(STOCKHOLM) == data
    assert "Copernicus" in data.source and set(data.heights_deg) == {0}
    again = offline.fetch(STOCKHOLM, 5500, 30)
    assert (again.height_m == cells.height_m).all() and again.downloaded_at == cells.downloaded_at


def test_every_distance_has_its_own_horizon_in_the_cache(tmp_path):
    source = CopernicusSource(tmp_path, Tiles({}, other=20))
    source.fetch_horizon(STOCKHOLM, 60)
    [old] = tmp_path.glob("*horizon*")
    assert old.name == "copernicus-30_59.3300_18.0700_horizon.json"  # as before there was a choice
    source.fetch_horizon(STOCKHOLM, 10)
    assert len(list(tmp_path.glob("*horizon*"))) == 2


def test_a_damaged_cache_is_downloaded_again(tmp_path):
    CopernicusSource(tmp_path, Tiles({}, other=20)).fetch_horizon(STOCKHOLM)
    for file in tmp_path.iterdir():
        file.write_bytes(b"broken")
    tiles = Tiles({}, other=20)
    assert set(CopernicusSource(tmp_path, tiles).fetch_horizon(STOCKHOLM).heights_deg) == {0}
    assert tiles.calls


def test_the_date_line(tmp_path):
    tiles = Tiles({}, other=5)
    CopernicusSource(tmp_path, tiles).fetch(Location(-16.8, 179.99), 5500, 30)
    assert set(tiles.calls) == {(-17, 179), (-17, -180)}


# Reading a tile. The file was written by GDAL in the layout of the real tiles, with the height
# 10 x row + column / 4. It covers 59 to 60 degrees north and 18 to 19 east.
TILE = (Path(__file__).parent / "data" / "small_tile.tif").read_bytes()


def server(content=TILE, status=206):
    def get(url, headers, timeout):
        first, last = map(int, headers["Range"].removeprefix("bytes=").split("-"))
        get.urls.append(url)
        get.bytes += last + 1 - first
        part = content[first:last + 1] if status == 206 else content

        def raise_for_status():
            if status >= 400:
                raise requests.HTTPError(str(status))

        return SimpleNamespace(status_code=status, content=part, raise_for_status=raise_for_status)

    get.urls, get.bytes = [], 0
    return get


def expected(bounds, shape):
    west, south, east, north = bounds
    rows = (60 - north + (np.arange(shape[0]) + 0.5) * (north - south) / shape[0]) * 256
    columns = (west - 18 + (np.arange(shape[1]) + 0.5) * (east - west) / shape[1]) * 256
    return 10 * rows[:, None] + columns[None, :] / 4


@pytest.mark.parametrize("status", (206, 200))  # 200: something on the way ignores Range
@pytest.mark.parametrize("bounds, shape", [
    ((18.3, 59.2, 18.8, 59.6), (102, 128)),     # full detail, across four blocks
    ((18.0, 59.0, 19.0, 60.0), (128, 128)),     # the overview
    ((18.0, 59.98, 18.02, 60.0), (5, 5))])      # a corner
def test_reading_a_part_of_a_tile(bounds, shape, status):
    get = server(status=status)
    got = read_tile(59, 18, bounds, shape, get)
    assert got.shape == shape
    cell = 256 * (bounds[3] - bounds[1]) / shape[0]
    assert abs(got - expected(bounds, shape)).max() <= 10.25 * max(cell, 1) / 2 + 0.01
    assert abs((got - expected(bounds, shape)).mean()) < 5.2
    assert "N59_00_E018_00" in get.urls[0]


def test_names_south_and_west():
    get = server()
    read_tile(-17, -9, (-9, -17, -8, -16), (128, 128), get)
    assert "S17_00_W009_00" in get.urls[0]


def test_a_tile_that_does_not_exist():
    assert read_tile(59, 18, (18, 59, 19, 60), (9, 9), server(status=404)) is None


@pytest.mark.parametrize("get", [
    server(status=503), server(status=403), server(b"<html>Log in to the network</html>", 200),
    server(b""), server(TILE[:3000]), server(TILE.replace(b"II*", b"MM*", 1))])
def test_a_bad_answer_is_never_flat_land(tmp_path, get):
    def read(*args):
        return read_tile(*args, get)

    with pytest.raises(HorizonError):
        CopernicusSource(tmp_path, read).fetch(STOCKHOLM, 5500, 30)
    assert not list(tmp_path.iterdir())


def test_the_comparison_with_pvgis_is_ready(tmp_path):
    """VA-9 waits for PVGIS. This runs the comparison itself on made-up replies."""
    import pandas as pd
    from compare import terrain_production
    from conftest import clear_sky
    from record_pvgis import HOURLY_YEARS, TERRAIN_SITES

    from pvviability.weather import PvgisSource

    def hourly(latitude, longitude, start, end, **_):
        sky = pd.concat([clear_sky(Location(latitude, longitude), y) for y in range(start, end + 1)])
        return pd.DataFrame({"poa_direct": sky.ghi - sky.dhi, "poa_sky_diffuse": sky.dhi,
                             "temp_air": 10.0, "wind_speed": 2.0}), {
            "inputs": {"meteo_data": {"radiation_db": "test"}}}

    def horizon(height):
        return lambda **_: (pd.Series(float(height), index=np.arange(0, 360, 7.5)), {})

    for site, height in (("Stockholm", 0), ("Chamonix", 15)):
        source = PvgisSource(tmp_path, hourly, horizon(height))
        source.fetch(TERRAIN_SITES[site], *HOURLY_YEARS)
        source.fetch_horizon(TERRAIN_SITES[site])
        CopernicusSource(tmp_path, Tiles({}, other=20)).fetch_horizon(TERRAIN_SITES[site])
    tool, pvgis = terrain_production("Stockholm", tmp_path)
    assert tool == pytest.approx(pvgis)
    tool, pvgis = terrain_production("Chamonix", tmp_path)
    assert pvgis < 0.99 * tool


# The ground near the house, and the landscape (VI-19)


def test_the_slope_near_the_house_is_found_also_with_roofs_and_trees_on_it():
    cells = land(lambda x, y: 200 - 0.10 * y + 0.03 * x, 1000, 30)
    found = slope_near(cells)
    assert (found.east, found.north) == pytest.approx((0.03, -0.10), abs=1e-6)
    distance = np.hypot(cells.x_m, cells.y_m)
    near = np.flatnonzero((distance > 30) & (distance < 150))
    height = cells.height_m.copy()
    height[near[::7]] += 10
    found = slope_near(replace(cells, height_m=height))
    assert (found.east, found.north) == pytest.approx((0.03, -0.10), abs=0.005)


def test_ground():
    ground = Ground(east=0.0, north=-0.1)
    assert ground.at(5, 20) == pytest.approx(-2) and ground.at(0, 0) == 0
    assert Ground(0, 0).at(np.array([1, 2]), np.array([3, 4])).tolist() == [0, 0]


def test_heights_follow_the_ground_only_when_asked_and_can_be_put_back():
    project = Project("Test", STOCKHOLM, (Surface("Roof", 30, 180, panel_count=4),),
                      house=(RoofPart("House", 0, -10, 10, 8, 3),),
                      obstacles=(Building("Shed", 0, 20, 3, 3, 3), Tree("Oak", 10, 0, 9, 5, 2, z_m=1)))
    project = with_value(project, "obstacles[1].z_m", 1.0)
    moved, old = set_heights(project, Ground(0, -0.1))
    assert moved.house[0].z_m == 1.0 and moved.obstacles[0].z_m == -2.0
    assert moved.obstacles[1].z_m == 0 and moved.source_of("house[0].z_m") == "data service"
    assert moved.surfaces == project.surfaces
    assert restore_heights(moved, old) == project
    twins = replace(project, obstacles=(project.obstacles[0], replace(project.obstacles[0], z_m=2)))
    assert restore_heights(*set_heights(twins, Ground(0, -0.1))).obstacles == twins.obstacles
    # What the user has changed or removed since then is left alone.
    later = without(with_value(moved, "obstacles[1].z_m", 5.0), "obstacles", 0)
    back = restore_heights(later, old)
    assert back.house[0].z_m == 0 and back.obstacles[0].z_m == 5.0
