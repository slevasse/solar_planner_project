"""The pvviability command."""

import argparse
import calendar
import datetime as dt
import os
import re
import sys
from collections.abc import Mapping
from dataclasses import fields, replace
from pathlib import Path

import pandas as pd

from .layout import check_fit
from .localtime import to_local
from .production import ProductionResult, simulate
from .project import (
    Project, ProjectError, check_project, load_project, monthly_transparency)
from .weather import (
    PVGIS_YEARS, Gap, HorizonSource, PvgisSource, WeatherData, WeatherError, WeatherGapError,
    WeatherSource, fill_gaps)

LIFETIME_YEARS = 25

STAGE_LABELS = {
    "sunlight": "sunlight on the panels",
    "shading": "after shading",
    "reflection": "after reflection",
    "low_light": "after weak-light losses",
    "temperature": "after panel temperature",
    "strings": "after shaded panels limit their string",
    "system": "after cables, dirt, snow and mismatch",
    "inverter": "after the inverter",
    "output": "after the inverter's power limit",
}

# Label and unit of every input except the surfaces.
INPUTS = {
    "location.latitude": ("Latitude", "°"),
    "location.longitude": ("Longitude", "°"),
    "panel.power_w": ("Panel power", " W"),
    "panel.length_m": ("Panel length", " m"),
    "panel.width_m": ("Panel width", " m"),
    "panel.efficiency_pct": ("Panel efficiency", "%"),
    "panel.temp_coeff_pct_per_c": ("Power change with temperature", "% per °C"),
    "panel.noct_c": ("Nominal operating temperature", " °C"),
    "panel.first_year_loss_pct": ("Ageing in year 1", "%"),
    "panel.yearly_loss_pct": ("Ageing in later years", "% per year"),
    "inverter.ac_rating_kw": ("Inverter power", " kW"),
    "inverter.efficiency_pct": ("Inverter efficiency", "%"),
    "inverter.per_panel": ("Optimiser or inverter per panel", ""),
    "losses.cables_pct": ("Cable losses", "%"),
    "losses.dirt_pct": ("Dirt losses", "%"),
    "losses.snow_pct": ("Snow losses", "%"),
    "losses.mismatch_pct": ("Mismatch losses", "%"),
}


def main(argv: list[str] | None = None, source: WeatherSource | None = None) -> int:
    """Run the command. source must supply both weather and the terrain horizon."""
    args = _parser().parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # some Windows consoles lack some letters
    source = source or PvgisSource(args.cache or default_cache_dir(sys.platform, os.environ))
    try:
        project = load_project(args.project)
        warnings = check_project(project)
        if args.command == "scene":
            return _scene(project, args, source)
        weather = source.fetch(project.location, *args.years)
        if project.horizon_deg is None and not args.no_horizon:
            project = _with_terrain(project, source)
        frame, gaps = fill_gaps(weather.frame, *args.years, accept_long=args.accept_gaps)
        result = simulate(project, frame)
        if args.csv:
            _write_csv(project, result, args.csv)
    except WeatherGapError as e:
        print("Error: the weather data has long gaps. The longest, in local time:",
              *_longest(e.gaps, project),
              "Add --accept-gaps to fill them with the average of other years.",
              sep="\n", file=sys.stderr)
        return 1
    except (ProjectError, WeatherError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"Error: could not write {e.filename}: {e.strerror}.", file=sys.stderr)
        return 1
    print(_report(project, warnings, weather, args.years, gaps, result))
    return 0


def _scene(project: Project, args: argparse.Namespace, source: HorizonSource) -> int:
    try:
        from .scene_figure import scene_figure
    except ModuleNotFoundError as e:
        if e.name != "plotly":
            raise
        print('Error: the 3D view needs Plotly. Install it with: python -m pip install plotly',
              file=sys.stderr)
        return 1
    if project.horizon_deg is None and not args.no_horizon:
        project = _with_terrain(project, source)
    html = scene_figure(project, args.date).to_html(include_plotlyjs=True, auto_play=False)
    args.out.write_text(html, encoding="utf-8")
    print(f"Saved the 3D view to {args.out}. Open it in a browser.")
    return 0


def _with_terrain(project: Project, source: HorizonSource) -> Project:
    try:
        horizon = source.fetch_horizon(project.location)
    except WeatherError as e:
        raise WeatherError(f"The terrain horizon is missing. {e}\n"
                           "Add --no-horizon to leave hills and mountains out.") from e
    return replace(project, horizon_deg=horizon.heights_deg,
                   sources=project.sources | {"horizon_deg": "data service"})


def default_cache_dir(platform: str, env: Mapping[str, str]) -> Path:
    """Return the pvviability folder inside the user's standard cache folder."""
    if platform == "win32":
        base = env.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    elif platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    else:
        base = env.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "pvviability"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pvviability", description="Estimate the electricity production of solar panels.")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="estimate the production of a project")
    scene = commands.add_parser("scene", help="save a 3D view with moving shadows as a web page")
    for command in (run, scene):
        command.add_argument("project", type=Path, metavar="PROJECT.json")
        command.add_argument("--cache", type=Path, metavar="DIR",
                             help="folder for downloaded weather and terrain")
        command.add_argument("--no-horizon", action="store_true",
                             help="leave out shade from hills and mountains")
    scene.add_argument("--date", type=dt.date.fromisoformat, metavar="YYYY-MM-DD",
                       default=dt.date(dt.date.today().year, 6, 21), help="default: 21 June")
    scene.add_argument("--out", type=Path, default=Path("scene.html"), metavar="OUT.html")
    run.add_argument("--years", type=_years, default=PVGIS_YEARS, metavar="FIRST-LAST",
                     help="weather years to use, such as 2005-2023 or 2023 (default: all)")
    run.add_argument("--csv", type=Path, metavar="OUT.csv", help="save hourly production")
    run.add_argument("--accept-gaps", action="store_true",
                     help="fill weather gaps over 3 hours with the average of other years")
    return parser


def _years(text: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d{4})(?:-(\d{4}))?", text)
    if not match:
        raise argparse.ArgumentTypeError(f"{text!r} is not a year or a range such as 2005-2023")
    return int(match[1]), int(match[2] or match[1])


def _write_csv(project: Project, result: ProductionResult, path: Path) -> None:
    local = to_local(result.ac_kwh.index, project.location)
    table = result.ac_kwh.to_frame()
    table.insert(0, "time_local", [time.isoformat() for time in local])
    with path.open("w", encoding="utf-8", newline="") as f:
        table.to_csv(f, index_label="time_utc", float_format="%.4f",
                     date_format="%Y-%m-%dT%H:%M:%SZ")


def _report(project: Project, warnings: list[str], weather: WeatherData,
            years: tuple[int, int], gaps: tuple[Gap, ...], result: ProductionResult) -> str:
    yearly = result.yearly()
    average = yearly.mean()
    lifetime = result.lifetime(project.panel, LIFETIME_YEARS)
    if len(yearly) > 1:
        spread = f"{yearly.std():,.0f} kWh (standard deviation)"
    else:
        spread = "needs at least two years of weather"

    lines = [project.name, "=" * len(project.name), ""]
    lines += [f"Warning: {w}" for w in warnings]
    if warnings:
        lines.append("")
    lines += [
        f"Estimated production: {average:,.0f} kWh per year with new panels",
        f"  Per installed kWp:       {average / project.total_kwp:,.0f} kWh per kWp",
        f"  Year-to-year variation:  {spread}",
        f"  Year 1, with ageing:     {lifetime[1]:,.0f} kWh",
        f"  Year {LIFETIME_YEARS}, with ageing:    {lifetime[LIFETIME_YEARS]:,.0f} kWh",
        "",
        "This is an estimate.",
        *_shading_lines(project, result),
        *_fit_lines(project),
        "",
        "Average production by month"]
    lines += [f"  {calendar.month_name[m]:<10}{kwh:>8,.0f} kWh"
              for m, kwh in result.monthly().items()]

    lines += ["", "From sunlight to electricity, average per year"]
    previous = None
    for stage, kwh in result.stages_kwh.items():
        change = f"{100 * (kwh / previous - 1):+7.1f}%" if previous else ""
        lines.append(f"  {STAGE_LABELS[stage]:<40}{kwh:>8,.0f} kWh{change}")
        previous = kwh

    lines += ["", "Inputs", *_inputs(project)]

    period = f"{years[0]}-{years[1]}" if years[0] != years[1] else str(years[0])
    lines += [
        "",
        f"Sunlight and weather: {weather.source}, database {weather.database}, {period}",
        "  Source: European Commission, Joint Research Centre. "
        f"Downloaded {weather.downloaded_at[:10]}.",
        *_gap_lines(gaps, project)]
    return "\n".join(lines)


def _shading_lines(project: Project, result: ProductionResult) -> list[str]:
    count = len(project.obstacles)
    included = [f"{count} obstacle{'s' if count > 1 else ''}"] if count else []
    if project.horizon_deg is not None:
        included.append("the terrain horizon")
    if any(s.row_spacing_m is not None for s in project.surfaces):
        included.append("rows shading each other")
    if not included:
        return ["No shading included: hills, buildings and trees lower the result."]
    lines = [f"Shading included: {', '.join(included)}."]
    if project.horizon_deg is None:
        lines.append("Hills are not included, and may lower the result.")
    for surface, lost in zip(project.surfaces, result.panel_shading):
        lines.append(f'  Sunlight lost to shade on "{surface.name}": {lost.mean():.1%} on '
                     f"average, {lost.min():.1%} to {lost.max():.1%} per panel")
    return lines


def _fit_lines(project: Project) -> list[str]:
    lines = []
    for surface in project.surfaces:
        fit = check_fit(project, surface)
        layout = f"{surface.rows} x {fit.columns} panels"
        space = f"{fit.needed_width_m:.1f} m across and {fit.needed_length_m:.1f} m up"
        if fit.fits is None:
            text = f"not checked, because the roof size is missing. {layout} need {space}"
        elif fit.fits:
            text = f"yes. {layout} need {space}. There is room for {fit.most_panels} panels"
        else:
            text = f"no, see the warning above. {layout} need {space}"
        lines.append(f'Do the panels fit on "{surface.name}"? {text[0].upper()}{text[1:]}.')
    return lines


def _inputs(project: Project) -> list[str]:
    lines = []
    for i, s in enumerate(project.surfaces):
        size = f"{s.kwp} kWp" if s.kwp is not None else f"{s.panel_count} panels"
        lines.append(f"  {f'Surface "{s.name}"':<32}{size}, tilt {s.tilt_deg}°, "
                     f"azimuth {s.azimuth_deg}° (user)")
        lines += _details(project, f"surfaces[{i}]", s, ("tilt_deg", "azimuth_deg"))
    for i, o in enumerate(project.obstacles):
        lines.append(f'  {type(o).__name__} "{o.name}"')
        lines += _details(project, f"obstacles[{i}]", o)
    if project.horizon_deg is not None:
        lines.append(f"  {'Terrain horizon':<32}{min(project.horizon_deg)}° to "
                     f"{max(project.horizon_deg)}° ({project.source_of('horizon_deg')})")
    for key, (label, unit) in INPUTS.items():
        section, name = key.split(".")
        value = getattr(getattr(project, section), name)
        if key == "inverter.ac_rating_kw":
            value = round(project.ac_rating_kw, 2)
        elif isinstance(value, bool):
            value = "yes" if value else "no"
        lines.append(f"  {label:<32}{value}{unit} ({project.source_of(key)})")
    return lines


def _details(project: Project, key: str, item, shown: tuple[str, ...] = ()) -> list[str]:
    """List the values of a surface or obstacle that are set and not shown already."""
    lines = []
    for f in fields(item):
        value = getattr(item, f.name)
        if f.name == "transparency_pct" and not isinstance(value, (int, float)):
            value = "/".join(f"{100 * share:g}" for share in monthly_transparency(item))
            unit_note = " from January to December"
        else:
            unit_note = ""
        if f.name in ("name", "panel_count", "kwp", *shown) or value is None:
            continue
        label, unit = f.name, ""
        for ending, text in (("_deg", "°"), ("_pct", "%"), ("_m", " m")):
            if f.name.endswith(ending):
                label, unit = f.name.removesuffix(ending), text
        if isinstance(value, bool):
            value = "yes" if value else "no"
        lines.append(f"    {label.replace('_', ' '):<30}{value}{unit}{unit_note} "
                     f"({project.source_of(f'{key}.{f.name}')})")
    return lines


def _gap_lines(gaps: tuple[Gap, ...], project: Project) -> list[str]:
    if not gaps:
        return ["  No gaps in the data."]
    lines = [f"  {sum(g.hours for g in gaps)} missing hours in {len(gaps)} gaps were filled. "
             "Gaps up to 3 hours are interpolated,",
             "  and longer ones use the average of other years. The longest, in local time:"]
    return lines + _longest(gaps, project)


def _longest(gaps: tuple[Gap, ...], project: Project) -> list[str]:
    longest = sorted(gaps, key=lambda g: -g.hours)[:5]
    starts = to_local(pd.DatetimeIndex([g.start for g in longest]), project.location)
    return [f"    {g.hours} hours from {start:%Y-%m-%d %H:%M}"
            for g, start in zip(longest, starts)]
