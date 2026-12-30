"""A page with only the map editor, for the browser tests. It writes the project as text."""

import json
import time
from dataclasses import asdict

import pandas as pd
import streamlit as st

from pvviability.app.site_map import answer, site_map
from pvviability.project import Location, Project, RoofPart, Surface

s = st.session_state
if "project" not in s:
    s.project = Project(
        "Test", Location(59.33, 18.07),
        (Surface("South", None, None, panel_count=6, part="House", face="right"),),
        house=(RoofPart("House", 0, 0, 12, 8, 3, rotation_deg=90),), goal="energy")
    s.selected, s.events = None, 0


def on_event(event):
    if s.get("slow"):
        time.sleep(0.6)
    s.events += 1
    s.project, s.selected = answer(s.project, s.selected, event, {})


site_map(s.project, pd.Timestamp("2025-06-21 15:00", tz="Europe/Stockholm"), s.selected, "map",
         on_event, {k: k for k in ("tools", "house", "building", "tree", "shape", "forest", "surface",
                                   "remove", "hint", "hint_add", "hint_shape", "hint_selected", "sun",
                                   "night")}, "en")
st.button("Run again")
st.checkbox("Slow", key="slow")
st.code(json.dumps({"project": asdict(s.project), "selected": s.selected, "events": s.events},
                   default=str), language=None)
