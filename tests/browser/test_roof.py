"""From an empty project to panels on a drawn house, in the real interface (UX-9)."""

import time
from pathlib import Path

import numpy as np
import pytest

import pvviability
from pvviability.elevation import NEAR_CELL_M, NEAR_M, CopernicusSource
from pvviability.project import Location

MAIN = Path(pvviability.__file__).parent / "app" / "main.py"
HOUSE = '[data-id="house[0]"]'
TOP = """name => {
  const trace = document.querySelector('.live-scene')?.data?.find(t => t.name === name)
  if (!trace) return null
  const z = trace.z._inputArray || trace.z
  return Math.max(...Object.values(z).filter(v => typeof v === 'number'))
}"""
CAMERA = "() => document.querySelector('.live-scene')._fullLayout.scene._scene.getCamera().eye"


@pytest.fixture(scope="module")
def address(serve, tmp_path_factory):
    folder = tmp_path_factory.mktemp("roof")
    # Stored terrain that falls 10% to the south, so that nothing is downloaded.
    CopernicusSource(folder / "cache", lambda south, west, bounds, shape: np.linspace(
        1100, 0, shape[0])[:, None] * np.ones(shape)).fetch(
            Location(59.33, 18.07), NEAR_M, NEAR_CELL_M)
    with serve(MAIN, PVVIABILITY_DATA=str(folder / "projects"),
               PVVIABILITY_CACHE=str(folder / "cache")) as found:
        yield found


@pytest.fixture
def page(browser, address):
    page = browser.new_page(viewport={"width": 1500, "height": 1200}, locale="en-GB")
    page.set_default_timeout(10_000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("https://tile.openstreetmap.org/**", lambda route: route.abort())  # no network
    page.goto(address)
    for label, value in (("Latitude", "59.33"), ("Longitude", "18.07")):
        page.get_by_label(label, exact=True).fill(value)
        page.get_by_label(label, exact=True).press("Enter")
        page.wait_for_timeout(500)
    page.get_by_role("button", name="Next").click()
    page.locator(".site-map .map").wait_for()
    page.first_map = page.locator(".site-map .map").element_handle()
    page.wait_for_timeout(1000)
    yield page
    assert errors == []
    page.close()


def draw_house(page):
    page.locator("[data-tool=house]").click()
    box = page.locator(".site-map .map").bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.locator(HOUSE).wait_for()
    page.wait_for_function(f"({TOP})('House') !== null")


def test_the_ground_follows_the_stored_terrain(page):
    page.get_by_text("falls 10% towards the south").wait_for()
    draw_house(page)
    assert page.evaluate(TOP, "Ground") > 1


def test_the_map_stays_when_the_terrain_arrives(page):
    """A new map would forget the tool, the corners drawn so far, and the zoom."""
    page.get_by_text("the sun reaches the house").wait_for()
    page.wait_for_timeout(500)
    assert page.first_map.evaluate("map => map.isConnected")


def seconds_until_new_picture(page, act):
    before = page.evaluate(TOP, "House")
    act()
    started = time.perf_counter()
    page.wait_for_function(f"old => ({TOP})('House') !== old", arg=before, polling=20)
    return time.perf_counter() - started


def test_from_a_drawn_house_to_panels_in_3d(page):
    draw_house(page)
    page.get_by_role("button", name="Next").click()
    page.get_by_role("button", name="Fill").nth(1).click()
    page.wait_for_function(f"({TOP})('House, east side') > 3")
    assert page.locator('[data-id="surfaces[0]"]').count() == 1  # and on the map
    page.wait_for_function("""() => [...document.querySelectorAll('input[type=number]')].some(
        i => i.getAttribute('aria-label') === 'House, east side' && i.value === '16')""")


def resting_camera(page):
    """Return the camera once it stood still for a second. It glides on after the hand lets go."""
    seen = []
    for _ in range(40):
        seen.append(page.evaluate(CAMERA)["x"])
        if len(seen) > 4 and max(seen[-5:]) - min(seen[-5:]) < 0.001:
            break
        page.wait_for_timeout(250)
    return seen[-1]


def test_a_change_is_seen_within_a_second_and_the_camera_stays(page):
    draw_house(page)
    page.wait_for_timeout(500)
    plot = page.locator(".live-scene").bounding_box()
    middle = plot["x"] + plot["width"] / 2, plot["y"] + plot["height"] / 2
    page.mouse.move(*middle)
    page.mouse.down()
    page.mouse.move(middle[0] + 150, middle[1] + 20, steps=5)
    page.mouse.up()
    turned = resting_camera(page)
    assert turned < -0.5  # it was 0.8
    pitch = page.get_by_label("Pitch (°)", exact=True)
    pitch.fill("45")
    assert seconds_until_new_picture(page, lambda: pitch.press("Enter")) < 1
    assert resting_camera(page) == pytest.approx(turned, abs=0.4)

    box = page.locator(HOUSE).bounding_box()  # and a handle on the map
    handle = page.locator(".handle.size").nth(2).bounding_box()
    page.mouse.move(handle["x"] + 12, handle["y"] + 12)
    page.mouse.down()
    page.mouse.move(handle["x"] + 52, handle["y"] - 8, steps=5)
    assert seconds_until_new_picture(page, page.mouse.up) < 1
    assert page.locator(HOUSE).bounding_box()["width"] > box["width"] + 20


def test_the_map_keeps_its_view_while_the_fields_change(page):
    draw_house(page)
    page.get_by_role("button", name="Zoom out").click()
    page.wait_for_timeout(500)
    width = page.locator(HOUSE).bounding_box()["width"]
    walls = page.get_by_label("Wall height, up to the lowest roof edge (m)")
    walls.fill("5")
    walls.press("Enter")
    page.wait_for_function(f"({TOP})('House') > 6")
    assert page.locator(HOUSE).bounding_box()["width"] == pytest.approx(width, abs=1)


def test_the_roof_step_with_the_keyboard_alone(page):
    """UX-7: draw, select, move and remove a house without a mouse."""
    def tab_to(selector):
        for _ in range(60):
            page.keyboard.press("Tab")
            if page.evaluate("""selector => {
                let at = document.activeElement
                while (at?.shadowRoot?.activeElement) at = at.shadowRoot.activeElement
                return Boolean(at?.matches(selector))
            }""", selector):
                return
        raise AssertionError(f"The Tab key does not reach {selector}")

    page.get_by_role("radio", name="2. Roof").focus()
    tab_to("[data-tool=house]")
    page.keyboard.press("Enter")
    tab_to(".map")
    page.keyboard.press("Enter")
    page.wait_for_function(f"({TOP})('House') !== null")
    page.wait_for_timeout(500)
    before = page.locator(HOUSE).bounding_box()
    tab_to(HOUSE)
    page.keyboard.press("Shift+ArrowRight")
    page.wait_for_timeout(700)
    page.keyboard.press("Shift+ArrowRight")  # the house still has the focus
    page.wait_for_timeout(700)
    assert page.locator(HOUSE).bounding_box()["x"] > before["x"] + 5
    tab_to("[aria-label^='Length']")
    page.keyboard.press("Control+a")
    page.keyboard.type("20")
    page.keyboard.press("Enter")
    page.wait_for_timeout(1000)
    assert page.locator(HOUSE).bounding_box()["height"] > before["height"] + 5
    for _ in range(80):  # and back to the house on the map
        page.keyboard.press("Shift+Tab")
        if page.evaluate("""() => {
            let at = document.activeElement
            while (at?.shadowRoot?.activeElement) at = at.shadowRoot.activeElement
            return at?.dataset?.id === 'house[0]' }"""):
            break
    page.keyboard.press("Delete")
    page.locator(HOUSE).wait_for(state="detached")


def test_the_3d_view_is_named_for_screen_readers(page):
    draw_house(page)
    view = page.locator(".live-scene")
    assert "3D" in view.get_attribute("aria-label")
    assert view.get_attribute("role") == "group"  # an image may not hold buttons


def test_no_button_sends_the_drawing_away(page):
    """QU-7: Plotly has a button that uploads the drawing to its own cloud."""
    draw_house(page)
    names = page.locator(".modebar-btn").evaluate_all("all => all.map(b => b.dataset.title)")
    assert names and not [n for n in names if "share" in n.lower() or "cloud" in n.lower()]
