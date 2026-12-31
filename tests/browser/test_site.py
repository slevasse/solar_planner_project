"""The 3D view under Site and shade, in the real interface (UX-9)."""

import re
import shutil
from pathlib import Path

import numpy as np
import pytest

import pvviability
from pvviability.elevation import (
    FAR_CELL_M, NEAR_CELL_M, NEAR_M, CopernicusSource)
from pvviability.project import load_project

MAIN = Path(pvviability.__file__).parent / "app" / "main.py"
EXAMPLE = Path(__file__).parents[2] / "examples" / "stockholm_shaded.json"
PLOT = "document.querySelector('.js-plotly-plot')"
CAMERA = f"() => {{ const e = {PLOT}._fullLayout.scene._scene.getCamera().eye; return [e.x, e.y, e.z] }}"
TIME = f"() => {{ const s = {PLOT}._fullLayout.sliders[0]; return s.steps[s.active].label }}"
SUNRISE = f"() => {PLOT}._fullLayout.sliders[0].steps[0].label"
SUN = f"() => {{ const t = {PLOT}._fullData.find(t => t.name === 'Sun'); return t.x[0] }}"


@pytest.fixture(scope="module")
def address(serve, tmp_path_factory):
    folder = tmp_path_factory.mktemp("site")
    (folder / "projects").mkdir()
    shutil.copy(EXAMPLE, folder / "projects")
    # Stored terrain that falls to the south, so that nothing is downloaded.
    project = load_project(EXAMPLE)
    source = CopernicusSource(folder / "cache", lambda south, west, bounds, shape: np.linspace(
        1100, 0, shape[0])[:, None] * np.ones(shape))
    source.fetch(project.location, NEAR_M, NEAR_CELL_M)
    source.fetch(project.location, 1000 * project.horizon_km, FAR_CELL_M)
    with serve(MAIN, PVVIABILITY_DATA=str(folder / "projects"),
               PVVIABILITY_CACHE=str(folder / "cache")) as found:
        yield found, project.name


@pytest.fixture
def page(browser, address):
    playwright = pytest.importorskip("playwright.sync_api")
    page = browser.new_page(viewport={"width": 1300, "height": 1200}, locale="en-GB")
    page.set_default_timeout(10_000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(address[0])
    page.get_by_test_id("stSidebar").get_by_role("combobox").first.click()
    page.get_by_role("option", name=address[1], exact=True).click()
    page.get_by_test_id("stBaseButton-secondary").filter(has_text=re.compile("^Open$")).click()
    # A click before the project is open would be lost.
    name = page.get_by_test_id("stSidebar").get_by_role("textbox", name="Project name")
    playwright.expect(name).to_have_value(address[1])
    page.get_by_text("Site and shade").first.click()
    page.get_by_text("Landscape", exact=True).wait_for()
    page.wait_for_function(f"() => {PLOT}?._fullLayout?.scene?._scene")
    page.wait_for_timeout(1500)
    yield page
    assert errors == []
    page.close()


def resting_camera(page):
    """Return the camera once it stood still for a second. It glides on after the hand lets go."""
    seen = []
    for _ in range(40):
        seen.append(page.evaluate(CAMERA))
        if len(seen) > 4 and np.ptp(seen[-5:], axis=0).max() < 0.001:
            break
        page.wait_for_timeout(250)
    return np.array(seen[-1])


def turn(page):
    """Turn the view with the mouse, and return the camera from before and after."""
    before = resting_camera(page)
    page.locator(".js-plotly-plot").first.scroll_into_view_if_needed()
    box = page.locator(".js-plotly-plot").first.bounding_box()
    middle = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(*middle)
    page.mouse.down()
    page.mouse.move(middle[0] + 150, middle[1] + 20, steps=5)
    page.mouse.up()
    after = resting_camera(page)
    assert np.abs(after - before).max() > 0.3
    return after


def move_time(page, share):
    rail = page.locator(".slider-rail-touch-rect").first.bounding_box()
    before = page.evaluate(TIME)
    page.mouse.click(rail["x"] + share * rail["width"], rail["y"] + rail["height"] / 2)
    page.wait_for_function(f"old => ({TIME})() !== old", arg=before)
    page.wait_for_function(f"() => {PLOT}._fullLayout._currentFrame === ({TIME})()")


def move_date(page):
    """Change the month from June to March."""
    before = page.evaluate(SUNRISE)
    page.get_by_test_id("stDateInput").first.get_by_role("spinbutton", name="month").click()
    page.keyboard.type("03")
    page.keyboard.press("Tab")  # to the day
    page.keyboard.press("Tab")  # and out of the field, which is when it counts
    page.wait_for_function(f"old => ({SUNRISE})() !== old", arg=before)


def show(page, view):
    if view == "landscape":
        page.get_by_text("Landscape", exact=True).click()
        page.wait_for_function(f"() => {PLOT}?.data?.[0]?.type === 'surface'")
        page.wait_for_timeout(1500)


@pytest.mark.parametrize("view", ["near", "landscape"])
def test_the_camera_stays_when_the_time_moves(page, view):
    show(page, view)
    turned = turn(page)
    for share in (0.2, 0.7):
        move_time(page, share)
        assert resting_camera(page) == pytest.approx(turned, abs=0.01)
    turned = turn(page)  # also after the first steps
    move_time(page, 0.4)
    assert resting_camera(page) == pytest.approx(turned, abs=0.01)


@pytest.mark.parametrize("view", ["near", "landscape"])
def test_the_camera_stays_when_the_date_moves(page, view):
    show(page, view)
    turned = turn(page)
    move_date(page)
    assert resting_camera(page) == pytest.approx(turned, abs=0.01)
    move_time(page, 0.2)  # the slider now has the times of the new day
    assert resting_camera(page) == pytest.approx(turned, abs=0.01)
    turned = turn(page)  # Plotly itself forgets the camera after a second drawing
    move_time(page, 0.7)
    assert resting_camera(page) == pytest.approx(turned, abs=0.01)


def test_the_camera_stays_when_the_landscape_reaches_farther(page):
    show(page, "landscape")
    turned = turn(page)
    before = page.evaluate(SUN)
    page.get_by_text("20 km", exact=True).click()
    page.wait_for_function(f"old => ({SUN})() !== old", arg=before)
    assert resting_camera(page) == pytest.approx(turned, abs=0.01)


def test_playback_keeps_the_camera_and_stops_when_the_date_moves(page):
    turned = turn(page)
    start = page.evaluate(TIME)
    page.get_by_text("Play", exact=True).click()
    page.wait_for_function(f"old => ({TIME})() !== old", arg=start)
    move_date(page)
    page.wait_for_timeout(500)
    first = page.evaluate(f"() => [({TIME})(), ({SUN})()]")
    page.wait_for_timeout(700)
    assert page.evaluate(f"() => [({TIME})(), ({SUN})()]") == first
    assert resting_camera(page) == pytest.approx(turned, abs=0.01)
