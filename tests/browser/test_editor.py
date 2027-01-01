"""Draws on the map in a real browser. Tests without a browser have missed such errors (D101)."""

import json
import time
from pathlib import Path

import pytest

PAGE = Path(__file__).with_name("editor_page.py")
HOUSE, BOX = "house[0]", "obstacles[0]"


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


@pytest.fixture(scope="module")
def address(serve):
    with serve(PAGE) as found:
        yield found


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


def test_a_forest_is_drawn_corner_by_corner_moved_and_reshaped(editor):
    editor.page.locator("[data-tool=forest]").click()
    corners = [editor.on_map(*at) for at in ((0.7, 0.1), (0.9, 0.1), (0.9, 0.3), (0.7, 0.3))]
    for corner in corners:
        editor.page.mouse.click(*corner)
    editor.does(lambda: editor.page.keyboard.press("Enter"))
    [wood] = editor.obstacles
    assert len(wood["outline"]) == 4 and wood["height_m"] == 20 and "trunk_height_m" not in wood
    forest = editor.shape("obstacles[0]")
    assert forest.get_attribute("fill") == "url(#forest)"
    assert editor.page.locator(".handle.size").count() == 4
    editor.drag(editor.spot("obstacles[0]", 0.3, 0.6), (40, 30))
    moved = editor.obstacles[0]
    assert moved["outline"] == wood["outline"] and moved["x_m"] > wood["x_m"]
    editor.drag(editor.handle("size", 2), (30, 30))
    assert editor.obstacles[0]["outline"][2] != wood["outline"][2]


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
    for _ in range(40):  # on a busy computer, the last ones take a while
        editor.page.wait_for_timeout(250)
        if editor.house["y_m"] > 9.9:
            break
    editor.page.wait_for_timeout(500)
    assert editor.house["y_m"] == pytest.approx(10, abs=0.05)


def test_no_step_is_lost_while_python_is_slow(editor):
    """Steps are pressed while an earlier one is still on its way, over several answers."""
    editor.shape(HOUSE).focus()
    editor.does(lambda: editor.page.keyboard.press("Enter"))
    editor.page.get_by_text("Slow", exact=True).click()
    editor.page.wait_for_timeout(1500)
    editor.shape(HOUSE).focus()
    for _ in range(12):
        editor.page.keyboard.press("Shift+ArrowUp")
        editor.page.wait_for_timeout(150)
    editor.page.wait_for_timeout(2500)
    assert editor.house["y_m"] == pytest.approx(12, abs=0.05)


def test_changes_to_several_objects_all_arrive_while_python_is_slow(editor):
    """Three objects are moved, one of them twice, and one is added, before the first answers."""
    page = editor.page
    for x in (-14, 14):
        page.locator("[data-tool=building]").click()
        house = editor.shape(HOUSE).bounding_box()
        scale = house["width"] / 12
        editor.does(lambda: page.mouse.click(
            house["x"] + house["width"] / 2 + x * scale / 2, house["y"] - 40))
    before = editor.obstacles
    page.get_by_text("Slow", exact=True).click()
    page.wait_for_timeout(1500)
    for name in (HOUSE, "obstacles[0]", "obstacles[1]", HOUSE):
        editor.shape(name).focus()
        page.keyboard.press("Enter")
        page.keyboard.press("Shift+ArrowDown")
    free = editor.on_map(0.1, 0.9)
    page.locator("[data-tool=tree]").click()
    page.mouse.click(*free)
    page.wait_for_timeout(5000)
    assert editor.house["y_m"] == pytest.approx(-2, abs=0.05)
    assert [o["y_m"] for o in editor.obstacles[:2]] == pytest.approx(
        [o["y_m"] - 1 for o in before], abs=0.05)
    assert len(editor.obstacles) == 3


@pytest.mark.parametrize("second", ["remove", "move"])
def test_after_a_waiting_removal_no_other_object_is_hit(editor, second):
    """An addition and a removal give the old count again, but not the old numbers."""
    page = editor.page
    for x in (-14, 14, 26):
        page.locator("[data-tool=building]").click()
        house = editor.shape(HOUSE).bounding_box()
        scale = house["width"] / 12
        editor.does(lambda: page.mouse.click(
            house["x"] + house["width"] / 2 + x * scale / 2, house["y"] - 40))
    before = editor.obstacles
    page.get_by_text("Slow", exact=True).click()
    page.wait_for_timeout(1500)
    free = editor.on_map(0.1, 0.9)
    page.locator("[data-tool=tree]").click()
    page.mouse.click(*free)
    for name, keys in (("obstacles[0]", ["Delete"]),
                       ("obstacles[1]", ["Delete"] if second == "remove" else ["Shift+ArrowDown"] * 2)):
        editor.shape(name).focus()
        page.keyboard.press("Enter")
        for key in keys:
            page.keyboard.press(key)
    page.wait_for_timeout(5000)
    left = editor.obstacles
    assert before[2] in left  # it was never touched
    assert before[0] not in left and len(left) in (2, 3)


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


@pytest.mark.parametrize("drag", [False, True])
def test_a_quick_edit_after_a_removal_does_not_hit_another_object(editor, drag):
    """The slow page answers late, as on a slow computer."""
    page = editor.page
    for x in (-14, 14, 26):
        editor.does(lambda: page.locator("[data-tool=building]").click(), events=0)
        house = editor.shape(HOUSE).bounding_box()
        scale = house["width"] / 12
        editor.does(lambda: page.mouse.click(
            house["x"] + house["width"] / 2 + x * scale / 2, house["y"] - 40))
    editor.select(BOX)
    before = editor.obstacles
    page.get_by_text("Slow", exact=True).click()
    page.wait_for_timeout(1500)
    start = editor.spot("obstacles[1]")
    page.locator("[data-tool=remove]").click()
    page.wait_for_timeout(100)
    page.mouse.click(*start)
    if drag:
        page.mouse.move(*start)
        page.mouse.down()
        page.mouse.move(start[0] + 5, start[1] - 40, steps=4)
        page.mouse.up()
    page.wait_for_timeout(4000)
    assert editor.obstacles == before[1:]
    assert editor.state()["selected"] is None
    assert editor.shape("obstacles[0]").get_attribute("aria-pressed") == "false"
