"""Take the pictures of the guides, from the real interface with stored data.

Run it after a change that shows, and look at every picture before you commit it:

    python -m pip install -e ".[app,browser]"
    playwright install chromium
    python docs/screenshots.py            # all of them
    python docs/screenshots.py money      # only one group, see the functions below

It needs no internet.
"""

import contextlib
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import replace
from pathlib import Path

import example
from playwright.sync_api import sync_playwright

from pvviability.project import load_project, save_project, with_value

HERE = Path(__file__).parent
PICTURES = HERE / "images" / "app"
HOUSE, WITH_MONEY, WITH_BATTERY, MARKET, FOREST = (
    "Stockholm, L-shaped house", "My house", "My house, with battery", "My house, hourly prices",
    "Mountain house beside a forest")
AROUND = 12  # pixels of white around a picture


def write_projects(folder: Path) -> None:
    house = example.with_money(load_project(example.HOUSE))
    battery = replace(example.with_battery(house), name=WITH_BATTERY)
    market = with_value(replace(house, name=MARKET), "tariff.contract", "hourly")
    for number, project in enumerate((
            load_project(example.HOUSE), replace(house, name=WITH_MONEY), battery,
            replace(market, price_source="elprisetjustnu"),
            load_project(example.ROOT / "examples" / "mountain_forest.json"))):
        save_project(project, folder / f"{number}.json")


@contextlib.contextmanager
def interface():
    """Start the interface in a folder of its own, and give its address."""
    with tempfile.TemporaryDirectory() as folder, socket.socket() as free:
        projects = Path(folder) / "projects"
        projects.mkdir()
        write_projects(projects)
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
        free.close()
        server = subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", str(HERE / "screenshots_page.py"),
             "--server.port", str(port), "--server.address", "127.0.0.1",
             "--server.headless", "true", "--browser.gatherUsageStats", "false",
             "--client.toolbarMode", "viewer"],
            env=os.environ | {"PVVIABILITY_DATA": str(projects),
                              "PVVIABILITY_CACHE": str(Path(folder) / "cache")})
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


class Camera:
    """A page of the interface, with short names for what the pictures need."""

    def __init__(self, browser, address: str, width: int = 1100):
        self.page = browser.new_page(viewport={"width": width, "height": 3600}, locale="en-GB",
                                     device_scale_factor=1.5)
        self.page.set_default_timeout(30_000)
        self.page.goto(address)
        self.main = self.page.get_by_test_id("stMain")
        self.side = self.page.get_by_test_id("stSidebar")
        self.text("What do you want to know?").wait_for()
        self.rest()

    def rest(self, seconds: float = 0.5) -> None:
        """Wait until the page has finished drawing."""
        self.page.wait_for_timeout(300)
        self.page.wait_for_function(
            "() => !document.querySelector('[data-testid=stStatusWidget]')")
        self.page.wait_for_timeout(1000 * seconds)

    def text(self, words: str, exact: bool = False):
        return self.main.get_by_text(words, exact=exact).first

    def shown(self, words: str, number: int = 0):
        """Return a text on the open tab. The other tabs hold the same texts, but hidden."""
        return self.main.get_by_text(words).locator("visible=true").nth(number)

    def press(self, name: str, where=None) -> None:
        (where or self.main).get_by_role("button", name=name, exact=True).first.click()
        self.rest()

    def go(self, page: str) -> None:
        self.side.locator("label").filter(has_text=re.compile(f"^{page}$")).click()
        self.rest()

    def step(self, name: str) -> None:
        self.main.locator("label").filter(has_text=re.compile(rf"^\d\. {name}$")).click()
        self.rest()

    def tab(self, name: str) -> None:
        self.main.get_by_role("tab", name=name, exact=True).click()
        self.rest()

    def open(self, project: str) -> None:
        self.go("Your home")
        self.side.get_by_role("combobox").first.click()
        self.page.get_by_role("option", name=project, exact=True).click()
        self.rest()
        # The list has a small button with the same name.
        self.side.get_by_test_id("stBaseButton-secondary").filter(
            has_text=re.compile("^Open$")).click()
        self.side.locator(f'input[value="{project}"]').first.wait_for()
        self.rest()

    def calculate(self) -> None:
        self.go("Your home")
        self.press("Calculate")

    def wait_for_result(self) -> None:
        self.text("Download the report").wait_for()
        self.rest(1.5)

    def turn(self, right: int, further: int) -> None:
        """Turn the 3D view by dragging, and go farther away."""
        box = self.page.locator(".live-scene, .js-plotly-plot").first.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        self.page.mouse.move(x, y)
        self.page.mouse.down()
        self.page.mouse.move(x + right, y, steps=10)
        self.page.mouse.up()
        self.page.mouse.wheel(0, further)
        self.rest(2)

    def field(self, words: str):
        return self.main.get_by_test_id("stNumberInput").filter(has_text=words).first

    def box_with(self, words: str):
        """Return the innermost frame with this text."""
        return self.main.get_by_test_id("stVerticalBlock").filter(
            has=self.page.get_by_text(words, exact=True)).last

    def take(self, name: str, first=None, last=None, area=None, more: int = 0,
             scale: str = "device") -> None:
        """Take a picture from the top of one element to the bottom of another.

        more adds pixels below. scale="css" gives fewer pixels, for a picture with much detail.
        """
        self.page.mouse.move(1, 1)  # so that nothing shows its help
        self.rest()
        box = (area or self.main.get_by_test_id("stMainBlockContainer")).bounding_box()
        if area is None:  # without its wide margins
            inner = self.main.get_by_test_id("stMainBlockContainer").locator(
                "[data-testid=stVerticalBlock]").first.bounding_box()
            box |= {"x": inner["x"], "width": inner["width"]}
        top = (first.bounding_box() if first else box)["y"]
        end = (last or first).bounding_box() if last or first else box
        bottom = end["y"] + end["height"] + more
        path = PICTURES / f"{name}.png"
        self.page.screenshot(path=path, scale=scale, clip={
            "x": max(box["x"] - AROUND, 0), "y": max(top - AROUND, 0),
            "width": box["width"] + 2 * AROUND, "height": bottom - top + 2 * AROUND})
        print(f"{path.name}: {path.stat().st_size / 1000:.0f} kB")


def start(browser, address):
    c = Camera(browser, address)
    c.take("start", area=c.page.locator("body"), last=c.text("Still needed"))
    c.side.get_by_text("Open a project file").first.click()
    c.rest()
    c.take("open-file", area=c.side, first=c.side.get_by_text("Project name"),
           last=c.side.get_by_test_id("stFileUploader"))


def roof(browser, address):
    c = Camera(browser, address, 1500)
    # The example stands on a square in the middle of Stockholm, where no house could be.
    c.page.route("https://tile.openstreetmap.org/**", lambda route: route.abort())
    c.step("Roof")
    c.take("roof-without-drawing", c.main.get_by_test_id("stExpander"), more=AROUND,
           area=c.main.get_by_test_id("stExpander"))
    c.open(HOUSE)
    c.step("Roof")
    c.page.locator(".site-map .map").wait_for()
    c.page.locator('[data-id="house[0]"]').click(force=True)
    c.text("The ground near the house").wait_for()
    c.rest(4)
    c.take("roof", c.text("Show shadows on"), c.text("The ground near the house"),
           more=6)
    part = c.box_with("Selected")
    c.take("house-part", part, area=part, more=AROUND)
    around = c.box_with("From OpenStreetMap, within")
    c.take("surroundings", around, area=around)
    c.step("Size")
    c.rest(3)
    c.take("size", c.field("Main house, north side"), c.field("Main fuse in amperes"),
           area=c.box_with("Main fuse in amperes"))


def site(browser, address):
    c = Camera(browser, address)
    c.open(FOREST)
    c.go("Site and shade")
    c.text("Landscape", exact=True).wait_for()
    c.rest(4)
    c.turn(400, 40)
    c.take("forest", c.text("Show shadows on"), c.text("the sun reaches the house"))
    c.text("Landscape", exact=True).click()
    c.rest(6)
    c.take("landscape", c.text("Show", exact=True), c.text("the sun reaches the house"),
           scale="css")


def energy(browser, address):
    c = Camera(browser, address)
    top = c.page.get_by_role("heading", name="Result")
    c.open(HOUSE)
    c.main.locator("label").filter(has_text=re.compile("^How much energy")).click()
    c.rest()
    c.calculate()
    c.text("could not be finished").wait_for()
    c.take("result-failed", top, c.text("Calculate again"))
    c.press("Use Open-Meteo instead of PVGIS")
    c.text("Fill the gaps").wait_for()
    c.press("Fill the gaps with estimates")
    c.wait_for_result()
    c.take("result-energy", top, c.text("Show the numbers"))
    c.tab("Panels")
    c.take("panels", c.text("gives least"), c.shown("Show the numbers"))
    c.tab("Losses")
    c.take("losses", c.text("From sunlight to electricity"), c.shown("Show the numbers"))
    c.tab("Sun and shade")
    c.take("shade", c.text("Shade on the panels"), c.shown("Show the numbers"))


def money(browser, address):
    c = Camera(browser, address)
    c.open(WITH_MONEY)
    c.step("Electricity")
    c.take("electricity", c.text("How do you want"), c.field("Grid company's transfer fee"))
    c.step("Cost")
    c.take("cost", c.text("Price of the installation"), c.field("Taking everything down"))
    skip_the_problems(c)
    c.take("verdict", c.page.get_by_role("heading", name="Result"), c.text("PVGIS"))
    c.tab("Money")
    c.take("money", c.shown("Paid at the start"), c.shown("From worst to best case"),
           more=30)
    c.take("cash", c.text("When does it pay"), c.shown("Show the numbers"))
    c.take("outcomes", c.text("How the simulated"), c.shown("Show the numbers", 1))
    c.take("matters", c.text("What matters most?"), c.shown("Show the numbers", 2))
    c.tab("Energy")
    c.take("months", c.text("An average year, month by month"), c.shown("Show the numbers", 1))
    c.take("week", c.text("One day or week"), c.shown("Show the numbers", 2))
    c.open(MARKET)
    c.calculate()
    c.wait_for_result()
    c.tab("Money")
    c.take("price-years", c.text("The same with the prices"),
           c.main.get_by_test_id("stTable").first)
    c.go("Compare")
    c.main.get_by_role("combobox").click()
    for name in (WITH_MONEY, WITH_BATTERY):
        c.page.get_by_role("option", name=name, exact=True).click()
        c.rest()
    c.page.keyboard.press("Escape")
    c.press("Calculate")
    c.wait_for_result()
    c.take("compare", c.text("Choose up to four"), c.text("Doing nothing costs"))


def advanced(browser, address):
    c = Camera(browser, address)
    c.open(WITH_MONEY)
    c.go("Advanced settings")
    c.main.get_by_text("Money", exact=True).click()
    c.rest()
    c.take("advanced", c.text("Money", exact=True), c.field("Interest you could earn"))


def skip_the_problems(c) -> None:
    """Calculate, with the choices that the guide "Your first result" explains."""
    c.calculate()
    c.press("Use Open-Meteo instead of PVGIS")
    c.press("Fill the gaps with estimates")
    c.wait_for_result()


GROUPS = {f.__name__: f for f in (start, roof, site, energy, money, advanced)}


def main(chosen: list[str]) -> None:
    PICTURES.mkdir(parents=True, exist_ok=True)
    with interface() as address, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for name, group in GROUPS.items():
            if not chosen or name.startswith(tuple(chosen)):
                try:
                    group(browser, address)
                except Exception:
                    browser.contexts[-1].pages[0].screenshot(path=HERE.parent / "build" / f"{name}-failed.png")
                    raise
        browser.close()


if __name__ == "__main__":
    main(sys.argv[1:])
