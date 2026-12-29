import numpy as np
import pandas as pd
import pytest
from conftest import clear_sky

from pvviability.irradiance import surface_irradiance
from pvviability.project import Building, Location, Project, Shape, Surface, Tree
from pvviability.shading import (
    apply_shading, crosses, direct_share, sky_share, sun_directions)

STOCKHOLM = Location(59.33, 18.07)
FLAT = np.array([0.0, 0.0, 1.0])
ORIGIN = np.zeros((1, 3))
WALL = Building("Wall", 0, -5, length_m=1, width_m=200, height_m=10)


def project(*obstacles, horizon_deg=None, **surface):
    values = {"name": "Roof", "tilt_deg": 0, "azimuth_deg": 180, "panel_count": 1} | surface
    return Project("Test", STOCKHOLM, (Surface(**values),), obstacles=obstacles,
                   horizon_deg=horizon_deg)


def sun(azimuth, elevation, month=6):
    index = pd.DatetimeIndex([f"2023-{month:02d}-15 12:00"], tz="UTC")
    return pd.DataFrame({"azimuth": [azimuth], "elevation": [elevation]}, index=index)


def is_hit(obstacle, point, azimuth, elevation):
    return bool(crosses(obstacle, np.array([point], dtype=float),
                        sun_directions(azimuth, elevation))[0, 0])


# VA-5: shadow edges against hand calculations, 5 cm on either side

@pytest.mark.parametrize("azimuth, elevation", [(180, 45), (180, 10), (180, 60)])
def test_va5_shadow_length_of_a_box(azimuth, elevation):
    box = Building("Box", 0, 0, length_m=2, width_m=4, height_m=3)
    # The back wall is at y = 1, and the shadow reaches height / tan(elevation) behind it.
    edge = 1 + 3 / np.tan(np.radians(elevation))
    assert is_hit(box, (0, edge - 0.05, 0), azimuth, elevation)
    assert not is_hit(box, (0, edge + 0.05, 0), azimuth, elevation)
    # The side walls are at x = -2 and x = 2, parallel to the sunrays.
    assert is_hit(box, (1.95, edge - 0.05, 0), azimuth, elevation)
    assert not is_hit(box, (2.05, edge - 0.05, 0), azimuth, elevation)


def test_va5_diagonal_sun_and_rotated_box():
    # Turned by 45 degrees with the sun in the south-west, the box faces the sun again.
    box = Building("Box", 10, 20, length_m=2, width_m=4, height_m=3, z_m=1, rotation_deg=45)
    ahead = np.array([1, 1, 0]) / np.sqrt(2)      # away from the sun
    sideways = np.array([1, -1, 0]) / np.sqrt(2)
    edge = 1 + (3 + 1) / np.tan(np.radians(30))
    base = np.array([10, 20, 0])
    assert is_hit(box, base + (edge - 0.05) * ahead + 1.95 * sideways, 225, 30)
    assert not is_hit(box, base + (edge + 0.05) * ahead, 225, 30)
    assert not is_hit(box, base + (edge - 0.05) * ahead + 2.05 * sideways, 225, 30)
    # The box stands 1 m above the ground, so light passes under it.
    under = 1 / np.tan(np.radians(30)) - 1
    assert is_hit(box, base + (under + 0.05) * ahead, 225, 30)
    assert not is_hit(box, base + (under - 0.05) * ahead, 225, 30)


def test_va5_panel_height_shortens_the_shadow():
    box = Building("Box", 0, 0, length_m=2, width_m=4, height_m=3)
    assert is_hit(box, (0, 1 + 1 - 0.05, 2), 180, 45)
    assert not is_hit(box, (0, 1 + 1 + 0.05, 2), 180, 45)


def test_obstacle_behind_the_point_casts_no_shade():
    assert not is_hit(Building("Box", 0, 5, 2, 4, 3), (0, 0, 0), 180, 20)


def test_l_shaped_outline():
    shed = Shape("Shed", ((0, 0), (4, 0), (4, 2), (2, 2), (2, 6), (0, 6)), height_m=100)
    assert is_hit(shed, (1, 7, 0), 180, 10)        # behind the long arm
    assert is_hit(shed, (3, 7, 0), 180, 10)        # behind the short arm
    assert is_hit(shed, (3, 4, 0), 180, 10)        # in the notch, short arm to the south
    assert not is_hit(shed, (3, 4, 0), 90, 10)     # the notch is open to the east
    assert is_hit(shed, (3, 4, 0), 270, 10)


def test_tree():
    tree = Tree("Oak", 0, -10, height_m=12, crown_diameter_m=6, trunk_height_m=4)
    middle = np.degrees(np.arctan2(8, 10))
    assert is_hit(tree, (0, 0, 0), 180, middle)
    assert is_hit(tree, (0, 0, 0), 180, 5)                   # trunk
    assert not is_hit(tree, (1, 0, 0), 180, 5)               # beside the trunk
    assert is_hit(tree, (2.9, -10, 0), 180, 89.9)            # under the edge of the crown
    assert not is_hit(tree, (3.1, -10, 0), 180, 89.9)
    assert not is_hit(tree, (0, 0, 0), 180, 60)              # above the crown


# VA-4: transparency

@pytest.mark.parametrize("obstacles, share", [
    ([100], 1), ([0], 0), ([50], 0.5), ([50, 50], 0.25), ([80, 100], 0.8)])
def test_va4_direct_light(obstacles, share):
    walls = [Building("Wall", 0, -5 - i, 0.5, 200, 10, transparency_pct=pct)
             for i, pct in enumerate(obstacles)]
    got = direct_share(project(*walls), ORIGIN, sun(180, 30))
    assert got == pytest.approx(np.array([[share]]))


def test_va4_whole_year():
    w = clear_sky(STOCKHOLM)
    light = surface_irradiance(w, STOCKHOLM, 35, 180)

    def shaded(pct):
        p = project(Building("Wall", 0, -5, 1, 200, 10, transparency_pct=pct))
        position = pd.DataFrame({"azimuth": light.sun_azimuth, "elevation": light.sun_elevation})
        n = np.array([0, -np.sin(np.radians(35)), np.cos(np.radians(35))])
        return apply_shading(light, direct_share(p, ORIGIN, position)[0],
                             sky_share(p, ORIGIN, n)[0])

    nothing, half, opaque = shaded(100), shaded(50), shaded(0)
    parts = ["poa_direct", "poa_sky_diffuse", "poa_ground_diffuse", "poa_global"]
    pd.testing.assert_frame_equal(nothing[parts], light[parts], rtol=1e-3)
    middle = (nothing.poa_direct + opaque.poa_direct) / 2
    assert half.poa_direct.to_numpy() == pytest.approx(middle.to_numpy(), rel=1e-3)
    assert opaque.poa_global.sum() < half.poa_global.sum() < nothing.poa_global.sum()
    blocked = direct_share(project(WALL), ORIGIN, sun(180, 30))
    assert blocked[0, 0] == 0


def test_shade_never_adds_light():
    light = surface_irradiance(clear_sky(STOCKHOLM), STOCKHOLM, 90, 90)
    dark = apply_shading(light, np.zeros(len(light)), np.ones(12))
    assert (dark.poa_global <= light.poa_global + 1e-9).all()


def test_transparency_follows_the_month():
    tree = Tree("Oak", 0, -10, 12, 6, 4)
    share = [direct_share(project(tree), ORIGIN, sun(180, 38, m))[0, 0] for m in (1, 7)]
    assert share == pytest.approx([0.6, 0.2])
    sky = sky_share(project(tree), ORIGIN, FLAT)[0]
    assert sky[6] < sky[0] < 1


# Terrain and sky

def test_horizon_blocks_the_sun_by_direction():
    p = project(horizon_deg=(0, 0, 20, 0))  # north, east, south, west
    got = [direct_share(p, ORIGIN, sun(a, e))[0, 0]
           for a, e in ((180, 19), (180, 21), (135, 9), (135, 11), (90, 1), (315, 1))]
    assert got == [0, 1, 0, 1, 1, 1]


@pytest.mark.parametrize("height", [5, 20, 33.3, 60])
def test_sky_above_a_level_horizon(height):
    got = sky_share(project(horizon_deg=(height,)), ORIGIN, FLAT)
    assert got == pytest.approx(np.full((1, 12), np.cos(np.radians(height)) ** 2), abs=2e-3)


def test_sky_beside_an_endless_wall():
    # For a flat point, a long wall at angle h hides (1 - cos h) / 2 of the sky.
    wall = Building("Wall", 0, -10.5, length_m=1, width_m=1e5, height_m=10)
    got = sky_share(project(wall), ORIGIN, FLAT)
    assert got[0, 0] == pytest.approx(1 - (1 - np.cos(np.radians(45))) / 2, abs=5e-3)


def test_sky_behind_a_wall_does_not_count():
    behind = Building("Wall", 0, 5, length_m=1, width_m=200, height_m=50)
    south_wall = np.array([0, -1.0, 0])
    assert sky_share(project(behind), ORIGIN, south_wall) == pytest.approx(np.ones((1, 12)))


def test_free_standing_rows_shade_the_row_behind():
    p = project(tilt_deg=30, panel_count=2, rows=2, row_spacing_m=2.5)
    top = 1.76 * np.sin(np.radians(30))                        # of the first row
    distance = 2.5 - 1.76 * np.cos(np.radians(30))
    limit = np.degrees(np.arctan2(top, distance))
    second_row = np.array([[0, 2.5, 0.0]])
    assert direct_share(p, second_row, sun(180, limit - 0.5))[0, 0] == 0
    assert direct_share(p, second_row, sun(180, limit + 0.5))[0, 0] == 1
    first_row = np.array([[0, 0.1, 0.1 * np.tan(np.radians(30))]])
    assert direct_share(p, first_row, sun(180, 5))[0, 0] == 1


def test_night_is_not_blocked():
    assert direct_share(project(WALL), ORIGIN, sun(0, -20))[0, 0] == 1
