"""Small drawings for choosing the direction and the pitch of the roof."""

import base64
import math

import streamlit as st

WALL, ROOF, PANEL, LINE = "#efe6d8", "#c9b299", "#257de0", "#666666"


def show(svg: str, width: int) -> None:
    """Show a drawing. The buttons beside it say the same in words, so its own text is empty."""
    data = base64.b64encode(svg.encode()).decode()
    st.html(f'<img alt="" width="{width}" style="display:block;margin:auto;max-width:100%" '
            f'src="data:image/svg+xml;base64,{data}">')


def roof_from_above(azimuth_deg: float | None) -> str:
    """Return a house seen from above, with panels on the side that faces a direction."""
    panels = ""
    if azimuth_deg is not None:
        # Drawn facing south, which is down, and then turned.
        panels = (f'<g transform="rotate({azimuth_deg - 180:g} 60 60)">'
                  f'<rect x="28" y="34" width="64" height="52" fill="{ROOF}" stroke="{LINE}"/>'
                  f'<line x1="28" y1="60" x2="92" y2="60" stroke="{LINE}"/>'
                  f'<rect x="34" y="64" width="52" height="17" fill="{PANEL}"/>'
                  f'<path d="M60 92 v14 m-6 -7 l6 8 l6 -8" stroke="{PANEL}" stroke-width="3"'
                  ' fill="none"/></g>')
    else:
        panels = (f'<rect x="28" y="34" width="64" height="52" fill="{ROOF}" stroke="{LINE}"/>'
                  f'<line x1="28" y1="60" x2="92" y2="60" stroke="{LINE}"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">{panels}</svg>')


def roof_from_the_side(pitch_deg: float) -> str:
    """Return a house seen from the side, with a panel at a pitch."""
    if pitch_deg >= 80:
        body = (f'<rect x="30" y="20" width="60" height="55" fill="{WALL}" stroke="{LINE}"/>'
                f'<rect x="90" y="28" width="6" height="36" fill="{PANEL}"/>')
    else:
        rise = 35 * math.tan(math.radians(pitch_deg))
        top = 62 - rise
        body = (f'<rect x="25" y="62" width="70" height="{75 - 62}" fill="{WALL}"'
                f' stroke="{LINE}"/>'
                f'<path d="M25 62 L60 {top:.1f} L95 62 Z" fill="{ROOF}" stroke="{LINE}"/>'
                f'<path d="M64 {top + rise * 4 / 35 - 3:.1f} L92 {62 - rise * 3 / 35 - 3:.1f}"'
                f' stroke="{PANEL}" stroke-width="5"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 80">{body}</svg>')
