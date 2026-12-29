"""The pvviability command."""

import argparse
import calendar
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path

from .production import ProductionResult, simulate
from .project import Project, ProjectError, check_project, load_project
from .weather import (
    PVGIS_YEARS, Gap, PvgisSource, WeatherData, WeatherError, WeatherGapError, WeatherSource,
    fill_gaps)

LIFETIME_YEARS = 25

STAGE_LABELS = {
    "sunlight": "sunlight on the panels",
    "reflection": "after reflection",
    "low_light": "after weak-light losses",
    "temperature": "after panel temperature",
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
    "losses.cables_pct": ("Cable losses", "%"),
    "losses.dirt_pct": ("Dirt losses", "%"),
    "losses.snow_pct": ("Snow losses", "%"),
    "losses.mismatch_pct": ("Mismatch losses", "%"),
}


def main(argv: list[str] | None = None, source: WeatherSource | None = None) -> int:
    args = _parser().parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # some Windows consoles lack some letters
    source = source or PvgisSource(args.cache or default_cache_dir(sys.platform, os.environ))
    try:
        project = load_project(args.project)
        warnings = check_project(project)
        weather = source.fetch(project.location, *args.years)
        frame, gaps = fill_gaps(weather.frame, *args.years, accept_long=args.accept_gaps)
        result = simulate(project, frame)
        if args.csv:
            _write_csv(result, args.csv)
    except WeatherGapError as e:
        print(f"Error: {e}\nAdd --accept-gaps to fill them with the average of other years.",
              file=sys.stderr)
        return 1
    except (ProjectError, WeatherError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"Error: could not write {e.filename}: {e.strerror}.", file=sys.stderr)
        return 1
    print(_report(project, warnings, weather, args.years, gaps, result))
    return 0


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
    run.add_argument("project", type=Path, metavar="PROJECT.json")
    run.add_argument("--years", type=_years, default=PVGIS_YEARS, metavar="FIRST-LAST",
                     help="weather years to use, such as 2005-2023 or 2023 (default: all)")
    run.add_argument("--csv", type=Path, metavar="OUT.csv", help="save hourly production")
    run.add_argument("--cache", type=Path, metavar="DIR", help="folder for downloaded weather")
    run.add_argument("--accept-gaps", action="store_true",
                     help="fill weather gaps over 3 hours with the average of other years")
    return parser


def _years(text: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d{4})(?:-(\d{4}))?", text)
    if not match:
        raise argparse.ArgumentTypeError(f"{text!r} is not a year or a range such as 2005-2023")
    return int(match[1]), int(match[2] or match[1])


def _write_csv(result: ProductionResult, path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        result.ac_kwh.to_csv(f, index_label="time_utc", float_format="%.4f",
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
        "This is an estimate. No shading included: hills, buildings and trees lower the result.",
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
        *_gap_lines(gaps)]
    return "\n".join(lines)


def _inputs(project: Project) -> list[str]:
    lines = []
    for s in project.surfaces:
        size = f"{s.kwp} kWp" if s.kwp is not None else f"{s.panel_count} panels"
        lines.append(f"  {f'Surface "{s.name}"':<32}{size}, tilt {s.tilt_deg}°, "
                     f"azimuth {s.azimuth_deg}° (user)")
    for key, (label, unit) in INPUTS.items():
        section, name = key.split(".")
        value = getattr(getattr(project, section), name)
        if key == "inverter.ac_rating_kw":
            value = round(project.ac_rating_kw, 2)
        lines.append(f"  {label:<32}{value}{unit} ({project.source_of(key)})")
    return lines


def _gap_lines(gaps: tuple[Gap, ...]) -> list[str]:
    if not gaps:
        return ["  No gaps in the data."]
    lines = [f"  {sum(g.hours for g in gaps)} missing hours in {len(gaps)} gaps were filled. "
             "Gaps up to 3 hours are interpolated,",
             "  and longer ones use the average of other years. The longest:"]
    longest = sorted(gaps, key=lambda g: -g.hours)[:5]
    return lines + [f"    {g.hours} hours from {g.start:%Y-%m-%d %H:%M} UTC" for g in longest]
