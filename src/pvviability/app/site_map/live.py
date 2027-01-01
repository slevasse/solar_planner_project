"""The live 3D view. It keeps the camera while the project changes (UX-9)."""

from functools import cache

import plotly.graph_objects as go
import streamlit as st
from plotly.offline import get_plotlyjs

from ...scene_figure import CONFIG
from . import _source

LOADED = """
export default function () {
  window.pvviabilityPlotly ??= Promise.resolve(window.Plotly)
  window.pvviabilityPlotlyIsHere?.(window.Plotly)
}"""


@cache
def _library():
    """Load the script that belongs to the installed plotly. It never changes, so it is sent once."""
    return st.components.v2.component("pvviability_plotly", js=get_plotlyjs() + LOADED,
                                      isolate_styles=False)


@cache
def _view():
    # Plotly puts its styles in the page, so this cannot be a separate world of its own.
    return st.components.v2.component(
        "pvviability_live_scene", html='<div class="live-scene" role="group"></div>',
        js=_source("scene.js"), isolate_styles=False)


def live_scene(figure: go.Figure, key: str, alt: str, height: int) -> None:
    figure.update_layout(height=height)
    _view()(key=key, data={"figure": figure.to_json(), "alt": alt, "height": height,
                           "config": CONFIG})
    _library()(key=f"{key}_library")
