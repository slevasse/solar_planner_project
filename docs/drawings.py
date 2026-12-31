"""Makes the drawings for the pages about how the tool works: python docs/drawings.py

The places of shadows come from the tool itself, so a drawing always shows what the tool does.
Distances in the drawings are in metres. Every drawing has its own scale.
"""

import datetime as dt
from dataclasses import replace
from math import cos, radians, sin
from pathlib import Path

import numpy as np
import shapely

from generate import PARTS
from pvviability.elevation import Ground, Heights
from pvviability.house import faces, fill_face, with_house
from pvviability.layout import panel_corners
from pvviability.project import Building, Location, Project, RoofPart, Surface
from pvviability.scene import Mesh, obstacle_mesh, shadow, sun_path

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


def arc(centre, radius, start, end):
    """Return points on a part of a circle. The angles count from the right, against the clock."""
    turn = np.radians(np.linspace(start, end, 24))
    return [(centre[0] + radius * np.cos(a), centre[1] + radius * np.sin(a)) for a in turn]


def panel_on_a_roof():
    d = Drawing(-0.9, 6.3, -0.75, 2.45, 105, "A panel on a roof, from the side and straight on")
    rise, run = 1.76 * sin(radians(30)), 1.76 * cos(radians(30))
    d.line((-0.6, -0.35), (2.3, -0.35 + 2.9 * np.tan(radians(30))), colour=EARTH, width=3)
    d.line((0, 0.09), (run, rise + 0.09), colour=BLUE, width=7)
    d.line((0, -0.45), (run, -0.45), width=1.3, arrow=True)
    d.text(run / 2, -0.66, f"{run:.2f} m")
    d.line((2.0, 0.09), (2.0, rise + 0.09), width=1.3, arrow=True)
    d.text(2.08, 0.5, f"{rise:.2f} m", anchor="start")
    d.text(0.55, 0.85, "1.76 m", BLUE, "end")
    d.text(0.8, 2.15, "from the side")
    left, low = 4.0, 0.1
    d.area([(left, low), (left + 1.13, low), (left + 1.13, low + 1.76), (left, low + 1.76)],
           "#dbe7f5", BLUE)
    for across in (0.25, 0.75):
        for up in (1 / 6, 0.5, 5 / 6):
            d.dot(left + 1.13 * across, low + 1.76 * up, SUN, 5.5)
    d.text(left + 0.565, -0.2, "1.13 m")
    d.text(left + 1.23, 0.9, "1.76 m", anchor="start")
    d.text(left + 0.565, 2.15, "straight on, with its six points")
    return d


def sun_paths():
    wide, high = 13 / 360, 5.4 / 60  # drawing units for a degree
    d = Drawing(-1.1, 13.4, -1.1, 6, 52, "The path of the sun over Stockholm on three days")
    for degrees in range(0, 61, 20):
        d.line((0, degrees * high), (13, degrees * high), colour=SHADE, width=1)
        d.text(-0.12, degrees * high - 0.09, f"{degrees}°", QUIET, "end")
    for name, at in (("north", 0), ("east", 90), ("south", 180), ("west", 270), ("north", 360)):
        d.line((at * wide, 0), (at * wide, -0.12), colour=QUIET, width=1)
        d.text(at * wide, -0.5, name, QUIET)
    for month, day, words in ((6, 21, "21 June"), (3, 20, "20 March"), (12, 21, "21 December")):
        path = sun_path(Location(59.33, 18.07), dt.date(2026, month, day), 10)
        d.line(*zip(path.azimuth * wide, path.elevation * high), colour=SUN, width=2.5)
        d.text(180 * wide, path.elevation.max() * high + 0.17,
               f"{words}: {path.elevation.max():.0f}°")
    return d


def three_kinds_of_light():
    d = Drawing(-5.2, 6.4, -1.1, 5.3, 62, "The three kinds of light on a panel")
    d.line((-4.8, 0), (6, 0), colour=EARTH, width=3)
    d.line((0, 0.9), (1.9, 2), colour=BLUE, width=8)
    d.line((0.25, 1), (0.25, 0), width=2)
    d.line((1.65, 1.8), (1.65, 0), width=2)
    middle = np.array([0.88, 1.52])
    d.line((-3.9, 4.9), middle, colour=SUN, width=5, arrow=True)
    d.text(-3.9, 3.6, "direct light", SUN)
    for turn in (155, 118, 95, 72, 50):
        away = np.array([np.cos(np.radians(turn)), np.sin(np.radians(turn))])
        d.line(middle + away * 3.1, middle + away * 0.45, colour=BLUE, width=1.6, dash="6 4",
               arrow=True)
    d.text(3.2, 4.2, "light from the sky", BLUE, "start")
    for start, at in ((-2.9, 0.15), (-1.9, 0.5)):
        d.line((start - 0.8, 1.3), (start, 0.03), colour=INK, width=1.5, arrow=True)
        d.line((start, 0.03), (at, 0.95 + at * 0.58), colour=INK, width=1.5, arrow=True)
    d.text(-2.6, -0.6, "light from the ground")
    return d


def ray_over_a_box():
    limit = np.degrees(np.arctan(5 / 6))
    d = Drawing(-1.8, 13.4, -1.3, 9.3, 48, "Rays from a point to the sun, and a box in between")
    d.line((-1.4, 0), (13, 0), colour=EARTH, width=3)
    d.area([(6, 0), (6, 5), (10, 5), (10, 0)], THING, INK)
    d.text(8, 2.1, "box, 5 m high")
    for turn, far, words in ((50, 11.2, "50°: in the sun"), (30, 10.5, "30°: in shade")):
        end = far * np.array([np.cos(np.radians(turn)), np.sin(np.radians(turn))])
        if turn == 30:
            into = np.array([6, 6 * np.tan(np.radians(30))])
            d.line((0, 0), into, colour=SUN)
            d.line(into, end * 1.2, colour=SUN, dash="4 5", arrow=True)
            d.text(10.95, 5.35, words, SUN, "start")
        else:
            d.line((0, 0), end, colour=SUN, arrow=True)
            d.text(end[0] - 0.4, end[1], words, SUN, "end")
    d.line((0, 0), (10.2, 10.2 * 5 / 6), colour=INK, width=1.3, dash="7 5")
    d.text(10.3, 8.6, f"the limit: {limit:.1f}°")
    d.line(*arc((0, 0), 2.2, 0, limit), width=1.3)
    d.line((0, -0.45), (6, -0.45), width=1.3, arrow=True)
    d.text(3, -1.0, "6 m")
    d.dot(0, 0)
    d.text(-0.25, 0.35, "point", BLUE, "end")
    return d


def curve_of_the_earth():
    d = Drawing(-1.6, 14.2, -4.2, 3.9, 50, "A mountain far away on a curved earth. Not to scale")
    ground = [(x, -0.018 * x**2) for x in np.linspace(-1.2, 13.8, 40)]
    d.area([*ground, (13.8, -4), (-1.2, -4)], "#e6ebdc")
    d.line(*ground, colour=EARTH, width=3)
    foot = -0.018 * 11**2
    d.area([(9, -0.018 * 81), (11, foot + 4.6), (13, -0.018 * 169)], "#b9c4a5", EARTH)
    d.area([(-0.4, 0), (-0.4, 0.5), (0, 0.85), (0.4, 0.5), (0.4, 0)], THING, INK)
    d.line((0, 0.05), (13.6, 0.05), colour=INK, width=1.3, dash="7 5")
    d.text(4.6, 0.25, "horizontal at the house", INK)
    d.line((0, 0.05), (11, foot + 4.6), colour=SUN, width=2, arrow=True)
    d.text(5.3, 1.75, "angle to the top", SUN)
    d.line((11, 0.05), (11, foot), colour=BLUE, width=1.8, arrow=True)
    d.text(11.2, -0.9, "drop", BLUE, "start")
    d.line((0, -3.2), (11, -3.2), width=1.3, arrow=True)
    d.text(5.5, -3.75, "distance d")
    return d


def two_grounds():
    def real(x):
        return -0.12 * x + 9 * np.sin(x / 38) * np.exp(-((x - 260) / 190) ** 2)

    tall = 3  # heights are drawn larger, so that the slope can be seen
    line = np.arange(-60, 351, 2.0)
    share = ((np.abs(line) - 60) / 90).clip(0, 1)
    share = share**2 * (3 - 2 * share)
    even = -0.12 * line
    ground = even * (1 - share) + real(line) * share
    d = Drawing(-85, 375, -165, 75, 1.75, "The ground from the side. Heights are drawn three times larger")
    for left, right, colour in ((-60, 60, "#e6ebdc"), (60, 150, "#f3e3c8"), (150, 350, "#dbe7f5")):
        d.area([(left, -138), (left, 60), (right, 60), (right, -138)], colour)
    d.line(*zip(line, real(line) * tall), colour=BLUE, width=1.5, dash="5 4")
    d.line(*zip(line, even * tall), colour=QUIET, width=1.5, dash="5 4")
    d.line(*zip(line, ground * tall), colour=INK, width=3.5)
    d.area([(-7, 0), (-7, 12), (0, 20), (7, 12), (7, 0)], THING, INK)
    d.text(0, 44, "even slope")
    d.text(105, 44, "a mix")
    d.text(250, 44, "measured heights")
    for at in (0, 60, 150):
        d.text(at, -155, f"{at} m", QUIET)
    d.text(236, -122, "the slope, continued", QUIET)
    return d


def way_through_a_forest():
    d = Drawing(-9, 88, -6, 38, 9.2, "A ray through the edge of a forest")
    d.area([(30, 0), (30, 20), (80, 20), (80, 0)], "#cfdcc0", EARTH)
    d.line((-6, 0), (85, 0), colour=EARTH, width=3)
    d.area([(-5, 0), (-5, 4), (0.5, 7), (0.5, 0)], THING, INK)
    slope = np.tan(radians(20))
    into, out = (30, 5 + 30 * slope), (15 / slope, 20)
    d.line((0, 5), into, colour=SUN, width=2)
    d.line(into, out, colour=INK, width=5)
    d.line(out, (80, 5 + 80 * slope), colour=SUN, width=2, arrow=True)
    d.dot(0, 5)
    d.dot(*into, colour=INK)
    d.dot(*out, colour=INK)
    d.text(42.5, 16.6, f"{(out[0] - 30) / cos(radians(20)):.1f} m of trees", anchor="start")
    d.text(60, 8, "forest, 20 m high")
    d.text(74, 34.6, "to the sun, 20°", SUN, "end")
    for at in (30, out[0], 80):
        d.line((at, 0), (at, -0.9), colour=QUIET, width=1)
        d.text(at, -3.6, f"{at:.4g} m".replace("41.21", "41.2"), QUIET)
    return d


def panels_on_a_hip_roof():
    part = RoofPart("House", 0, 0, length_m=14, width_m=8, wall_height_m=3, roof="hip",
                    pitch_deg=30, rotation_deg=90)
    roof = Surface("South", None, None, part="House", face="right")
    project = Project("Drawing", Location(59.33, 18.07), (roof,), house=(part,))
    project = with_house(replace(project, surfaces=(fill_face(project, roof),)))
    flat = np.array([1, 1 / cos(radians(30))])  # a face seen from the south, turned to look at it
    corners = [((x, y + 4) * flat) for x, y, _ in faces(part)[1].corners]
    d = Drawing(-8.6, 8.6, -1.1, 5.6, 46, "Panels on a hip roof, seen straight on")
    d.area(corners, "#ead9bf", INK)
    for panel in panel_corners(project, project.surfaces[0]):
        d.area([((x, y + 4) * flat) for x, y, _ in panel], "#dbe7f5", BLUE)
    d.line((-7, -0.35), (7, -0.35), width=1.3, arrow=True)
    d.text(0, -0.85, "14 m")
    d.text(0, 4.85, "6 m")
    d.line((7.6, 0), (7.6, corners[2][1]), width=1.3, arrow=True)
    d.text(7.5, 2.2, f"{corners[2][1]:.2f} m", anchor="end")
    return d


def parts_of_the_tool():
    """Not in metres: one unit is a hundredth of the width."""
    step, top = 7.2, 7.2 * len(PARTS) - 1.2
    d = Drawing(0, 100, -1.5, top + 1.5, 7.6, "The parts of the tool, each on top of those it uses")
    d.text(5, top - 1.8, "uses", QUIET)
    d.line((5, top - 3), (5, 0), arrow=True)
    for number, (name, _, modules) in enumerate(PARTS):
        low = number * step
        d.area([(10, low), (99, low), (99, low + 6), (10, low + 6)], "#f2f5f9", BLUE)
        d.text(12, low + 2.2, name, BLUE, "start", 16)
        d.text(32, low + 2.2, ", ".join(modules), INK, "start", 14)
    return d


def from_calculate_to_the_result():
    """Not in metres: one unit is a hundredth of the width."""
    steps = (  # what comes in from outside, the data, and the function that makes the next
        ("", "Project", "what the user entered", "with_house, fetch, fill_gaps"),
        ("weather, terrain", "WeatherData", "sun, temperature and wind of 19 years", "simulate"),
        ("", "ProductionResult", "kWh in every hour of these years", "build_period"),
        ("recent weather, prices", "Period", "production, use and price, hour by hour", "Scenario.base"),
        ("", "CashFlow", "the money of 25 years", "judge"),
        ("", "Verdict", "1,000 futures, and what they say", "put together"),
        ("", "Analysis", "all of it together, for the pages and the report", ""))
    gap, top = 12.5, 12.5 * len(steps)
    d = Drawing(0, 100, 3.5, top + 1, 7.6, "What is made from what after Calculate")
    for number, (outside, name, what, make) in enumerate(steps):
        high = top - number * gap
        d.area([(31, high - 7), (31, high), (75, high), (75, high - 7)], "#f2f5f9", BLUE)
        d.text(53, high - 2.9, name, BLUE, size=16)
        d.text(53, high - 5.6, what, size=13)
        if make:
            d.line((53, high - 7), (53, high - gap), arrow=True)
            d.text(54.5, high - 7 - (gap - 7) / 2 - 0.6, make, QUIET, "start", 14)
        if outside:
            d.text(28, high - 2.6, outside, SUN, "end", 14)
            d.line((8, high - 3.9), (31, high - 3.9), colour=SUN, arrow=True)
    d.line((75, top - 2 * gap - 3.5), (80, top - 2 * gap - 3.5), colour=QUIET, dash="4 4")
    d.text(81, top - 2 * gap - 3.2, "energy only", QUIET, "start", 14)
    d.text(81, top - 2 * gap - 5.6, "stops here", QUIET, "start", 14)
    return d


def all_drawings() -> dict[str, str]:
    return {f"{make.__name__.replace('_', '-')}.svg": make().svg() for make in (
        shadow_of_a_pole, shadow_of_a_box, shadow_on_a_slope, shadow_on_a_bank, two_ways,
        panel_on_a_roof, sun_paths, three_kinds_of_light, ray_over_a_box, curve_of_the_earth,
        two_grounds, way_through_a_forest, panels_on_a_hip_roof, parts_of_the_tool,
        from_calculate_to_the_result)}


if __name__ == "__main__":
    FOLDER.mkdir(parents=True, exist_ok=True)
    for old in FOLDER.iterdir():
        old.unlink()
    for name, drawing in all_drawings().items():
        (FOLDER / name).write_text(drawing, encoding="utf-8")
