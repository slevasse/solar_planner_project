"""Panels to choose from: a few typical ones, and the CEC list that comes with pvlib."""

import json
from dataclasses import asdict, fields
from functools import cache
from pathlib import Path

import pandas as pd
import pvlib

from .project import Panel, ProjectError

TYPICAL = {
    "Typical 440 W": Panel(),
    "Typical 400 W": Panel(power_w=400, length_m=1.72, width_m=1.13, efficiency_pct=20.6,
                           temp_coeff_pct_per_c=-0.34),
    "Typical 500 W, large": Panel(power_w=500, length_m=1.96, width_m=1.13, efficiency_pct=22.6,
                                  temp_coeff_pct_per_c=-0.29)}
CREDIT = "California Energy Commission panel list of 2019, through pvlib and NREL SAM"


@cache
def _cec() -> pd.DataFrame:
    table = pvlib.pvsystem.retrieve_sam("CECMod").T
    numbers = ["STC", "A_c", "Length", "Width", "gamma_r", "T_NOCT"]
    table[numbers] = table[numbers].astype(float)
    known = (table.Length > 0) & (table.Width > 0) & (table.STC > 0) & (table.T_NOCT > 20)
    crystalline = table.Technology.isin(["Mono-c-Si", "Multi-c-Si"])
    return table[known & crystalline & table.gamma_r.between(-2, 0)]


def find_panels(words: str, limit: int = 50) -> list[str]:
    """Return the names of panels that contain every word."""
    names = _cec().index
    for word in words.lower().split():
        names = names[names.str.lower().str.replace("_", " ").str.contains(word, regex=False)]
    return [*(n for n in TYPICAL if all(w in n.lower() for w in words.lower().split())),
            *names[:limit]]


def get_panel(name: str) -> Panel:
    """Return a panel by a name from find_panels()."""
    if name in TYPICAL:
        return TYPICAL[name]
    row = _cec().loc[name]
    length, width = sorted((float(row.Length), float(row.Width)), reverse=True)
    return Panel(power_w=round(float(row.STC), 1), length_m=length, width_m=width,
                 efficiency_pct=round(float(row.STC) / 10 / (length * width), 1),
                 temp_coeff_pct_per_c=round(float(row.gamma_r), 3),
                 noct_c=round(float(row.T_NOCT), 1))


def read_panel(path: Path | str, text: str | None = None) -> Panel:
    """Read a panel from a JSON file with the same names as in a project file."""
    try:
        values = json.loads(Path(path).read_text(encoding="utf-8") if text is None else text)
        known = {f.name for f in fields(Panel)}
        if not isinstance(values, dict) or (unknown := sorted(values.keys() - known)):
            raise ProjectError(f"Unknown field in the panel file: {', '.join(unknown)}."
                               if isinstance(values, dict) else "It holds no named values.")
        return Panel(**values)
    except (OSError, ValueError) as e:
        raise ProjectError(f"The panel file {path} cannot be used: {e}") from e


def write_panel(panel: Panel) -> str:
    """Return a panel as the text of a JSON file, which read_panel() can read."""
    return json.dumps(asdict(panel), indent=2) + "\n"
