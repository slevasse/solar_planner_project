"""Draws on the map in a real browser. Tests without a browser have missed such errors (D101).

Needs the extra "browser" and once `playwright install chromium`. Skipped without them.
PVVIABILITY_BROWSER chooses another browser, for example firefox."""

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")

PAGE = Path(__file__).with_name("editor_page.py")
BROWSER = os.environ.get("PVVIABILITY_BROWSER", "chromium")
HOUSE, BOX = "house[0]", "obstacles[0]"


@pytest.fixture(scope="module")
def address():
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    server = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", str(PAGE), "--server.port", str(port),
         "--server.address", "127.0.0.1", "--server.headless", "true",
         "--browser.gatherUsageStats", "false"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(150):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/_stcore/health", timeout=1)
                break
            except OSError:
                time.sleep(0.2)
        yield f"http://127.0.0.1:{port}"
    finally:
        server.terminate()
        server.wait(10)


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        try:
            opened = getattr(p, BROWSER).launch()
        except playwright.Error as e:
            if os.environ.get("CI"):
                raise
            pytest.skip(f"no browser: {str(e).splitlines()[0]}")
        yield opened
        opened.close()


class Editor:
    def __init__(self, page):
        self.page = page
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.route("https://tile.openstreetmap.org/**", lambda route: route.abort())  # no network

    def state(self):
        return json.loads(self.page.get_by_test_id("stCode").inner_text())

    @property
    def house(self):
        return self.state()["project"]["house"][0]

    @property
    def obstacles(self):
        return self.state()["project"]["obstacles"]

    def does(self, action, events=1):
        """Run the action, and return the seconds until Python has answered."""
        wanted = self.state()["events"] + events
        action()
        started = time.perf_counter()
        while self.state()["events"] < wanted:
            assert time.perf_counter() - started < 5, f"no answer from Python {self.errors}"
            time.sleep(0.01)
        taken = time.perf_counter() - started
        self.page.wait_for_timeout(150)  # until the map has drawn the answer
        return taken

    def shape(self, name):
        return self.page.locator(f'[data-id="{name}"]')

    def spot(self, name, across=0.2, down=0.2):
        box = self.shape(name).bounding_box()
        return box["x"] + across * box["width"], box["y"] + down * box["height"]

    def select(self, name, **where):
        self.does(lambda: self.page.mouse.click(*self.spot(name, **where)))

    def drag(self, start, by, steps=6):
        def go():
            mouse = self.page.mouse
            mouse.move(*start)
            mouse.down()
            mouse.move(start[0] + by[0], start[1] + by[1], steps=steps)
            mouse.up()
        return self.does(go)

    def handle(self, kind, number=0):
        box = self.page.locator(f".handle.{kind}").nth(number).bounding_box()
        return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    def on_map(self, across, down):
        box = self.page.locator(".site-map .map").bounding_box()
        return box["x"] + across * box["width"], box["y"] + down * box["height"]

    def add(self, kind, across, down):
        self.page.locator(f"[data-tool={kind}]").click()
        self.does(lambda: self.page.mouse.click(*self.on_map(across, down)))

    def view(self):
        return self.page.locator(".leaflet-map-pane").evaluate("e => e.style.transform")


@pytest.fixture
def editor(browser, address):
    page = browser.new_page(viewport={"width": 1000, "height": 1000})
    page.set_default_timeout(5000)
    made = Editor(page)
    page.goto(address)
    made.shape(HOUSE).wait_for(timeout=20_000)
    page.wait_for_timeout(300)
    yield made
    assert made.errors == []
    page.close()


def test_a_dragged_and_turned_house_keeps_its_size_and_the_view(editor):
    editor.select(HOUSE)
    view = editor.view()
    assert editor.drag(editor.spot(HOUSE), (70, -45)) < 1
    assert editor.house["x_m"] > 1 and editor.house["y_m"] > 1
    assert (editor.house["length_m"], editor.house["width_m"]) == pytest.approx((12, 8), abs=0.01)
    editor.drag(editor.handle("turn"), (60, 90))
    assert editor.house["rotation_deg"] % 1 == 0 and editor.house["rotation_deg"] != 90
    assert (editor.house["length_m"], editor.house["width_m"]) == pytest.approx((12, 8), abs=0.01)
    assert editor.view() == view


@pytest.mark.parametrize("corner", range(4))
def test_a_corner_resizes_and_the_opposite_corner_stays(editor, corner):
    editor.select(HOUSE)
    fixed = editor.handle("size", (corner + 2) % 4)
    middle = editor.handle("size", corner)
    out = [15 if m > f else -15 for m, f in zip(middle, fixed)]
    editor.drag(middle, out)
    assert editor.house["length_m"] > 12.2 and editor.house["width_m"] > 8.2
    assert editor.house["rotation_deg"] == pytest.approx(90, abs=0.01)
    assert editor.handle("size", (corner + 2) % 4) == pytest.approx(fixed, abs=1.5)


def test_add_a_building_drag_it_and_remove_it(editor):
    editor.add("building", 0.15, 0.2)
    assert editor.state()["selected"] == BOX
    before = editor.obstacles[0]
    editor.drag(editor.spot(BOX, 0.5, 0.3), (40, 0))
    after = editor.obstacles[0]
    assert after["x_m"] > before["x_m"] + 0.5
    assert after["y_m"] == pytest.approx(before["y_m"], abs=0.1)
    editor.page.get_by_text("Run again").click()
    editor.page.wait_for_timeout(300)
    assert editor.obstacles[0] == after
    editor.does(editor.page.locator("[data-tool=remove]").click)
    assert editor.obstacles == []


def test_tree_and_shape(editor):
    editor.add("tree", 0.12, 0.3)
    crown = editor.obstacles[0]["crown_diameter_m"]
    editor.drag(editor.handle("size"), (20, 0))
    assert editor.obstacles[0]["crown_diameter_m"] > crown
    editor.page.locator("[data-tool=shape]").click()
    corners = [editor.on_map(*at) for at in ((0.8, 0.1), (0.95, 0.1), (0.95, 0.3))]
    for corner in corners:
        editor.page.mouse.click(*corner)
    editor.does(lambda: editor.page.mouse.click(*corners[0]))
    assert len(editor.obstacles[1]["outline"]) == 3
    editor.drag(editor.handle("extra"), (0, -20))
    assert len(editor.obstacles[1]["outline"]) == 4


def test_the_keyboard_alone_is_enough(editor):
    keys = editor.page.keyboard
    editor.shape(HOUSE).focus()
    editor.does(lambda: keys.press("Enter"))
    assert editor.state()["selected"] == HOUSE
    editor.does(lambda: keys.press("Shift+ArrowRight"))
    assert editor.house["x_m"] == pytest.approx(1, abs=0.01)
    editor.page.locator("[data-tool=building]").focus()
    keys.press("Enter")
    editor.page.locator(".map").focus()
    editor.does(lambda: keys.press("Enter"))
    assert len(editor.obstacles) == 1
    editor.shape(BOX).focus()
    editor.does(lambda: keys.press("Delete"))
    assert editor.obstacles == []


def test_quick_changes_after_each_other_all_arrive(editor):
    editor.shape(HOUSE).focus()
    editor.does(lambda: editor.page.keyboard.press("Enter"))
    for _ in range(10):
        editor.page.keyboard.press("Shift+ArrowUp")
    editor.page.wait_for_timeout(1500)
    assert editor.house["y_m"] == pytest.approx(10, abs=0.05)


def test_a_refused_change_goes_back_and_the_map_still_answers(editor):
    editor.page.locator("[data-tool=shape]").click()
    corners = [editor.on_map(*at) for at in ((0.75, 0.05), (0.95, 0.05), (0.95, 0.3), (0.75, 0.3))]
    for corner in corners:
        editor.page.mouse.click(*corner)
    editor.does(lambda: editor.page.mouse.click(*corners[0]))
    outline = editor.obstacles[0]["outline"]
    start = editor.handle("size", 0)
    editor.drag(start, (170, 60))  # over the opposite side, so the outline crosses itself
    assert editor.obstacles[0]["outline"] == outline
    assert editor.handle("size", 0) == pytest.approx(start, abs=1)
    editor.drag(start, (-10, -5))
    assert editor.obstacles[0]["outline"] != outline
