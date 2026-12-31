"""Makes the drawings for the pages about the methods: python docs/drawings.py

The places of shadows come from the tool itself, so a drawing always shows what the tool does.
Distances in the drawings are in metres. Every drawing has its own scale.
"""

from math import cos, radians, sin
from pathlib import Path

import numpy as np
import shapely

from pvviability.elevation import Ground, Heights
from pvviability.project import Building
from pvviability.scene import Mesh, obstacle_mesh, shadow

FOLDER = Path(__file__).parent / "images" / "methods"
INK, QUIET, SUN, SHADE, THING, EARTH, BLUE = (
    "#1f2933", "#667085", "#c77700", "#c3c9d3", "#d9c3a3", "#7d8f63", "#1f5fa8")


class Drawing:
    """A picture in metres, with x to the right and y up."""

    def __init__(self, left, right, low, high, scale, title):
        self.left, self.high, self.scale = left, high, scale
        self.size = (right - left) * scale, (high - low) * scale
        self.title, self.parts = title, []

    def at(self, x, y):
        return round((x - self.left) * self.scale, 1), round((self.high - y) * self.scale, 1)

    def line(self, *points, colour=INK, width=2, dash=None, arrow=False):
        places = " ".join(f"{x:g},{y:g}" for x, y in (self.at(*p) for p in points))
        more = (f' stroke-dasharray="{dash}"' if dash else "") + (
            f' marker-end="url(#{colour[1:]})"' if arrow else "")
        self.parts.append(f'<polyline points="{places}" fill="none" stroke="{colour}" '
                          f'stroke-width="{width}"{more}/>')

    def area(self, points, fill, colour="none", dash=None):
        places = " ".join(f"{x:g},{y:g}" for x, y in (self.at(*p) for p in points))
        more = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(f'<polygon points="{places}" fill="{fill}" stroke="{colour}" '
                          f'stroke-width="1.5"{more}/>')

    def dot(self, x, y, colour=BLUE, size=4.5):
        x, y = self.at(x, y)
        self.parts.append(f'<circle cx="{x:g}" cy="{y:g}" r="{size}" fill="{colour}"/>')

    def text(self, x, y, words, colour=INK, anchor="middle", size=15):
        x, y = self.at(x, y)
        self.parts.append(f'<text x="{x:g}" y="{y:g}" fill="{colour}" text-anchor="{anchor}" '
                          f'font-size="{size}">{words}</text>')

    def svg(self):
        width, height = (f"{round(s):g}" for s in self.size)
        heads = "".join(
            f'<marker id="{c[1:]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
            f'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
            f'fill="{c}"/></marker>' for c in (INK, SUN, BLUE))
        return "\n".join([
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" font-family="system-ui, sans-serif">',
            f"<title>{self.title}</title>", f"<defs>{heads}</defs>",
            f'<rect width="{width}" height="{height}" rx="8" fill="#ffffff"/>',
            *self.parts, "</svg>", ""])


def pole(height, ground=Ground(), elevation=30):
    """Return how far north the shadow of the top of a pole lies, and how high, with sun in the south."""
    top = Mesh(np.array([[0.0, 0.0, height]]), np.empty((0, 3), dtype=int))
    _, north, up = shadow(top, 180, elevation, ground)[0]
    return north, up


def shadow_of_a_pole():
    far, _ = pole(5)
    d = Drawing(-4.6, 11.2, -1.6, 7.9, 46, "The shadow of a pole, seen from the side")
    d.line((-4.2, 0), (10.8, 0), colour=EARTH, width=3)
    d.line((0, 0), (far, 0), colour=SHADE, width=9)
    rise = np.array([-cos(radians(30)), sin(radians(30))])
    d.line(np.array((far, 0)) + rise * 14.6, (far, 0), colour=SUN, width=1.6, arrow=True)
    lower = np.array([0, (far - 4.4) * np.tan(radians(30))])  # this ray meets the pole farther down
    d.line(lower + rise * 4.6, lower, colour=SUN, width=1.6, arrow=True)
    d.line(lower, (far - 4.4, 0), colour=SUN, width=1.2, dash="4 5")
    d.line((0, 0), (0, 5), width=6)
    d.dot(0, 5)
    d.dot(far, 0)
    d.text(-0.35, 1.2, "h = 5 m", anchor="end")
    turn = np.radians(np.linspace(150, 180, 12))
    d.line(*((far + 2 * np.cos(a), 2 * np.sin(a)) for a in turn), colour=INK, width=1.3)
    d.text(far - 2.25, 0.36, "e = 30°", anchor="end")
    d.line((0, -0.55), (far, -0.55), width=1.3, arrow=True)
    d.text(far / 2, -1.15, f"shadow, {far:.2f} m")
    d.text(0.3, 5.15, "top of the pole", BLUE, "start")
    d.text(far + 0.25, 0.35, "its shadow", BLUE, "start")
    d.text(-2.0, 7.3, "sunrays", SUN, "start")
    return d


def shadow_of_a_box():
    box = Building("Box", 0, 0, length_m=4, width_m=3, height_m=5)
    corners = obstacle_mesh(box).vertices
    moved = shadow(obstacle_mesh(box), 210, 30)[:, :2]
    base, top = corners[:4, :2], moved[4:]
    d = Drawing(-6, 10.2, -4.2, 10.8, 40, "The shadow of a box, seen from above")
    d.area(shapely.get_coordinates(shapely.convex_hull(shapely.multipoints(moved)))[:-1], SHADE)
    d.area(top, "none", BLUE, dash="5 4")
    for a, b in zip(base, top):
        d.line(a, b, colour=BLUE, width=1.3, arrow=True)
    d.area(base, THING, INK)
    for p in top:
        d.dot(*p)
    d.text(0, -0.1, "box, 5 m high")
    d.text(4.33, 9.8, "the top, moved", BLUE)
    d.text(1.0, 4.4, "shadow")
    way = np.array([sin(radians(210)), cos(radians(210))])
    d.line(way * 4.6 + [-2.2, 1.6], way * 2.6 + [-2.2, 1.6], colour=SUN, width=3, arrow=True)
    d.text(-4.1, -3.3, "from the sun", SUN)
    d.line((-4.8, 8.2), (-4.8, 10), width=2, arrow=True)
    d.text(-4.8, 7.5, "north")
    return d


def shadow_on_a_slope():
    d = Drawing(-2.4, 17, -2.2, 21.8, 32, "The same pole on three kinds of ground")
    for north, lift, words in ((0.1, 14, "rises 10%"), (0, 7, "flat"), (-0.1, 0, "falls 10%")):
        far, up = pole(5, Ground(0, north))
        d.line((-2, lift - 2 * north), (12, lift + 12 * north), colour=EARTH, width=3)
        d.line((0, lift), (far, lift + up), colour=SHADE, width=9)
        d.line((-2, lift + 5 + 2 * np.tan(radians(30))), (far, lift + up), colour=SUN, width=1.6,
               arrow=True)
        d.line((0, lift), (0, lift + 5), width=6)
        d.dot(far, lift + up)
        d.text(12.3, lift + 12 * north - 0.15, f"{words}: {far:.2f} m", anchor="start")
    return d


def bank():
    """Return flat ground with a bank of 2 m between 4 and 6 m north."""
    line = np.arange(-20.0, 21.0, 2.0)
    height = np.where(line >= 6, 2.0, 0.0)
    return Ground(heights=Heights(line, np.repeat(height[:, None], len(line), axis=1)))


def shadow_on_a_bank():
    far, up = pole(5, bank())
    d = Drawing(-3, 11, -1, 6.9, 50, "The shadow of a pole that meets a bank")
    d.area([(-2.6, -0.4), (-2.6, 0), (4, 0), (6, 2), (10.4, 2), (10.4, -0.4)], "#e6ebdc")
    d.line((-2.6, 0), (4, 0), (6, 2), (10.4, 2), colour=EARTH, width=3)
    d.line((0, 0), (4, 0), (far, up), colour=SHADE, width=9)
    d.line((-2.4, 5 + 2.4 * np.tan(radians(30))), (far, up), colour=SUN, width=1.6, arrow=True)
    d.line((far, up), (5 / np.tan(radians(30)), 0), colour=SUN, width=1.2, dash="4 5")
    d.line((0, 0), (0, 5), width=6)
    d.dot(far, up)
    d.text(far + 0.1, up + 0.6, f"here, {far:.2f} m away", BLUE, "start")
    d.text(8.7, 0.45, "not here", QUIET, "start")
    return d


def two_ways():
    far, _ = pole(3)
    d = Drawing(-4, 12.6, -1.5, 7.4, 44, "Two ways to find a shadow")
    d.line((-3.6, 0), (12.2, 0), colour=EARTH, width=3)
    d.line((1, 0), (far + 1, 0), colour=SHADE, width=9)
    d.area([(0, 0), (0, 3), (1, 3), (1, 0)], THING, INK)
    slope = np.tan(radians(30))
    d.line((1, 3), (far + 1, 0), colour=BLUE, arrow=True)
    d.line((3.8, 0), (1, 2.8 * slope), colour=SUN, arrow=True)
    d.line((8.4, 0), (-0.6, 9 * slope), colour=SUN, arrow=True)
    for x, name in ((3.8, "A, in shade"), (8.4, "B, in the sun")):
        d.dot(x, 0, SUN)
        d.text(x, -0.75, name, SUN)
    d.text(3.4, 6.7, "The drawings: from the object down", BLUE, "start")
    d.text(3.4, 6.05, "The calculation: from a point up to the sun", SUN, "start")
    d.text(-0.75, 5.35, "to the sun", SUN, "end")
    return d


def all_drawings() -> dict[str, str]:
    return {f"{make.__name__.replace('_', '-')}.svg": make().svg() for make in (
        shadow_of_a_pole, shadow_of_a_box, shadow_on_a_slope, shadow_on_a_bank, two_ways)}


if __name__ == "__main__":
    FOLDER.mkdir(parents=True, exist_ok=True)
    for old in FOLDER.iterdir():
        old.unlink()
    for name, drawing in all_drawings().items():
        (FOLDER / name).write_text(drawing, encoding="utf-8")
