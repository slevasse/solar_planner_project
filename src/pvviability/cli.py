"""The pvviability command."""

import argparse
import calendar
import datetime as dt
import importlib.util
import os
import re
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import fields, replace
from pathlib import Path

import pandas as pd

from .analysis import (
    Analysis, Simulated, Sources, analyse, ground_of, simulate_production, terrain_of,
    with_terrain)
from .conclusion import verdict_lines
from .consumption import read_meter
from .elevation import CopernicusSource, ElevationSource
from .figures import price_years
from .house import DERIVED, can_turn
from .inputs import ON_FACE, in_words
from .layout import check_fit
from .localtime import timezone_of, to_local
from .open_meteo import OpenMeteoSource
from .prices import TOKEN_VARIABLE, UNITS, ElprisetPrices, EntsoePrices, PriceError, read_prices
from .production import ProductionResult
from .project import (
    MeterData, Project, ProjectError, check_project, load_project, monthly_transparency,
    save_project)
from .rules import RuleError, load_rules
from .tables import TableError
from .weather import (
    PVGIS_YEARS, Gap, HorizonError, HorizonSource, PvgisFile, PvgisSource, WeatherError,
    WeatherGapError, WeatherSource)
from .words import money, number, percent, text

LIFETIME_YEARS = 25
TERRAIN = ("copernicus", "pvgis", "none")

STAGE_LABELS = {
    "sunlight": "what the sunlight could give at rated power",
    "shading": "after shading",
    "reflection": "after reflection",
    "low_light": "after weak-light losses",
    "temperature": "after panel temperature",
    "strings": "after shaded panels limit their string",
    "system": "after cables, dirt, snow and mismatch",
    "inverter": "after the inverter",
    "output": "after the inverter's power limit",
}

UNIT_ENDINGS = {
    "_per_kwh": " per kWh", "_per_cycle_pct": "% per cycle", "_deg": "°", "_pct": "%",
    "_m": " m", "_kwh": " kWh", "_kw": " kW", "_a": " A", "_c": " °C"}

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


def main(argv: list[str] | None = None, source: WeatherSource | None = None,
         recent: WeatherSource | None = None) -> int:
    """Run the command. source replaces PVGIS for weather and terrain, and recent Open-Meteo."""
    args = _parser().parse_args(argv)
    if args.command == "app":
        return _app(args)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # some Windows consoles lack some letters
    try:
        project = load_project(args.project)
        return COMMANDS[args.command](project, args, source, recent)
    except WeatherGapError as e:
        print("Error: the weather data has long gaps. The longest, in local time:",
              *_longest(e.gaps, project),
              "Add --accept-gaps to fill them with estimates from other years or the days around.",
              sep="\n", file=sys.stderr)
    except HorizonError as e:
        other = "copernicus" if args.terrain == "pvgis" else "pvgis"
        print(f"Error: {e}\nAdd --terrain {other} to take the terrain "
              "from another source, or --no-horizon to leave hills and mountains out.", file=sys.stderr)
    except (ProjectError, WeatherError, PriceError, RuleError, TableError) as e:
        print(f"Error: {e}", file=sys.stderr)
    except OSError as e:
        print(f"Error: could not write {e.filename}: {e.strerror}.", file=sys.stderr)
    return 1


def _app(args: argparse.Namespace) -> int:
    """Start the interface. It answers only this computer unless another address is given."""
    if importlib.util.find_spec("streamlit") is None:
        print('Error: the interface needs more packages. Install them with: '
              'python -m pip install "pvviability[app]"', file=sys.stderr)
        return 1
    options = {
        "server.address": args.address, "server.port": args.port,
        "server.headless": str(args.no_browser).lower(), "server.showEmailPrompt": "false",
        "browser.gatherUsageStats": "false", "theme.base": "light",
        "theme.primaryColor": "#1757ac", "client.toolbarMode": "viewer",
        "server.maxUploadSize": 50}
    command = [sys.executable, "-m", "streamlit", "run",
               str(Path(__file__).parent / "app" / "main.py"),
               *(f"--{name}={value}" for name, value in options.items())]
    if sys.platform != "win32":
        sys.stdout.flush()
        os.execv(sys.executable, command)  # becomes the server, so stopping one stops both
    try:
        return subprocess.call(command)
    except KeyboardInterrupt:
        return 0


def _run(project: Project, args: argparse.Namespace, source, recent) -> int:
    done = simulate_production(project, _sources(args, source), args.years, args.accept_gaps)
    if args.csv:
        write_production(done.project, done.production, args.csv)
    print(_report(done))
    return 0


def _verdict(project: Project, args: argparse.Namespace, source, recent) -> int:
    sources = _sources(args, source)
    cache = args.cache or default_cache_dir(sys.platform, os.environ)
    prices, wanted = None, args.price_source  # --price-source alone means market prices too
    if args.market_prices:
        wanted = wanted or "elprisetjustnu"
    elif not (wanted or args.price_file or args.bill_price or args.no_recent_year):
        wanted = project.price_source  # what the project was saved with
        if wanted == "file":
            raise ProjectError("This project uses prices from a file. Add --price-file with that "
                               "file, or --bill-price to use the price on the bill.")
    if args.price_file:
        prices = read_prices(args.price_file, timezone_of(project.location), args.price_unit)
    market = None
    if wanted in ("elprisetjustnu", "entsoe") and prices is None:
        currency = project.finance.currency if project.finance else "SEK"
        market = ElprisetPrices(cache, currency) if wanted == "elprisetjustnu" else (
            EntsoePrices(os.environ.get(TOKEN_VARIABLE), cache, currency))
    sources = replace(
        sources, market=market, price_file=prices,
        recent=None if args.no_recent_year else recent or OpenMeteoSource(cache),
        rules=load_rules(project.country, args.rules) if args.rules else None)
    result = analyse(project, sources, args.years, args.accept_gaps)
    if args.csv:
        write_hours(result, args.csv)
    print(_verdict_report(result))
    return 0


def _meter(project: Project, args: argparse.Namespace, source, recent) -> int:
    meter, notes = read_meter(args.file, timezone_of(project.location), args.time_column,
                              args.use_column, args.accept_gaps)
    household = project.household
    if household is None:
        from .project import Household

        household = Household(meter=meter)
    else:
        household = replace(household, meter=meter, yearly_kwh=None, heating_kwh=0.0)
    project = replace(project, household=household)
    check_project(project)
    out = args.out or args.project
    save_project(project, out)
    print(*notes, f"Read {sum(meter.kwh):,.0f} kWh over {_days(meter):.0f} days, and saved it in "
          f"{out}.", sep="\n")
    return 0


def _days(meter: MeterData) -> float:
    return len(meter.kwh) * meter.step_minutes / 1440


def _sources(args: argparse.Namespace, source) -> Sources:
    cache = args.cache or default_cache_dir(sys.platform, os.environ)
    pvgis = source or PvgisSource(cache)
    weather = pvgis
    if args.weather_file:
        weather = PvgisFile(args.weather_file)
    elif args.weather == "open-meteo":
        weather = source or OpenMeteoSource(cache)
    return Sources(weather, _terrain_source(args, source),
                   ground=_ground_source(args, source))


def _terrain_source(args: argparse.Namespace, source: HorizonSource | None) -> HorizonSource | None:
    if args.no_horizon or args.terrain == "none":
        return None
    cache = args.cache or default_cache_dir(sys.platform, os.environ)
    return source or (PvgisSource if args.terrain == "pvgis" else CopernicusSource)(cache)


def _ground_source(args: argparse.Namespace, source) -> ElevationSource | None:
    """Return where the ground under forests comes from. PVGIS only knows the horizon."""
    if args.no_horizon or args.terrain == "none":
        return None
    cache = args.cache or default_cache_dir(sys.platform, os.environ)
    return getattr(source, "ground", None) if source else CopernicusSource(cache)


def _scene(project: Project, args: argparse.Namespace, source: HorizonSource, recent) -> int:
    check_project(project)
    try:
        from .scene_figure import CONFIG, scene_figure
    except ModuleNotFoundError as e:
        if e.name != "plotly":
            raise
        print('Error: the 3D view needs Plotly. Install it with: python -m pip install plotly',
              file=sys.stderr)
        return 1
    terrain = _terrain_source(args, source)
    if project.horizon_deg is None and terrain is not None:
        project = with_terrain(project, terrain_of(
            project.location, terrain, project.horizon_km))
    ground = ground_of(project, _ground_source(args, source))
    html = scene_figure(project, args.date, ground=ground).to_html(
        include_plotlyjs=True, auto_play=False, config=CONFIG)
    args.out.write_text(html, encoding="utf-8")
    print(f"Saved the 3D view to {args.out}. Open it in a browser.")
    return 0


def default_cache_dir(platform: str, env: Mapping[str, str]) -> Path:
    """Return the folder for downloads: the user's standard one, or PVVIABILITY_CACHE."""
    if own := env.get("PVVIABILITY_CACHE"):
        return Path(own)
    if platform == "win32":
        # Not beside the projects: this folder can be deleted at any time.
        base = env.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
        return Path(base) / "pvviability" / "downloads"
    if platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    else:
        base = env.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "pvviability"


def default_data_dir(platform: str, env: Mapping[str, str]) -> Path:
    """Return the folder for saved projects: the user's standard one, or PVVIABILITY_DATA."""
    if own := env.get("PVVIABILITY_DATA"):
        return Path(own)
    if platform == "win32":
        base = env.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    elif platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = env.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(base) / "pvviability" / "projects"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pvviability", description="Estimate what solar panels produce and are worth.")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="estimate the production of a project")
    verdict = commands.add_parser("verdict", help="estimate whether a project is worth its cost")
    scene = commands.add_parser("scene", help="save a 3D view with moving shadows as a web page")
    meter = commands.add_parser("meter", help="read a meter file into a project")
    app = commands.add_parser("app", help="open the interface in the browser")
    app.add_argument("--port", type=int, default=8501,
                     help="number of the port on which the interface answers (default: 8501)")
    app.add_argument("--address", default="localhost",
                     help="who may connect: this computer only (default), or 0.0.0.0 for all")
    app.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    for command in (run, verdict, scene, meter):
        command.add_argument("project", type=Path, metavar="PROJECT.json", help="the project file")
    for command in (run, verdict, scene):
        command.add_argument("--cache", type=Path, metavar="DIR",
                             help="folder for downloaded data")
        command.add_argument("--terrain", choices=TERRAIN, default=TERRAIN[0],
                             help="where hills and mountains come from (default: copernicus)")
        command.add_argument("--no-horizon", action="store_true",
                             help="leave out shade from hills and mountains")
    for command in (run, verdict):
        command.add_argument("--years", type=_years, default=PVGIS_YEARS, metavar="FIRST-LAST",
                             help="weather years to use, such as 2005-2023 or 2023 (default: all)")
        command.add_argument("--csv", type=Path, metavar="OUT.csv", help="save the hourly values")
        command.add_argument("--accept-gaps", action="store_true",
                             help="fill weather gaps over 3 hours with estimates")
        command.add_argument("--weather", choices=("pvgis", "open-meteo"), default="pvgis",
                             help="where the long weather record comes from (default: pvgis)")
        command.add_argument("--weather-file", type=Path, metavar="FILE",
                             help="hourly data downloaded from the PVGIS website")
    verdict.add_argument("--market-prices", action="store_true",
                         help="use real market prices")
    verdict.add_argument("--bill-price", action="store_true",
                         help="use the price on the bill, also if the project was saved with "
                              "another source of prices")
    verdict.add_argument("--price-source", choices=("elprisetjustnu", "entsoe"),
                         help="where market prices come from: elprisetjustnu.se, for Sweden "
                              f"(default), or ENTSO-E, with your token in {TOKEN_VARIABLE}")
    verdict.add_argument("--price-file", type=Path, metavar="FILE.csv",
                         help="spot prices without VAT, one per hour or 15 minutes")
    verdict.add_argument("--price-unit", choices=UNITS, default="SEK/kWh",
                         help="unit of the prices in the file (default: SEK/kWh)")
    verdict.add_argument("--no-recent-year", action="store_true",
                         help="do not download the sunlight of a recent year from Open-Meteo")
    verdict.add_argument("--rules", type=Path, metavar="RULES.json",
                         help="your own tax rules instead of the built-in ones")
    scene.add_argument("--date", type=dt.date.fromisoformat, metavar="YYYY-MM-DD",
                       default=dt.date(dt.date.today().year, 6, 21),
                       help="the day to show (default: 21 June)")
    scene.add_argument("--out", type=Path, default=Path("scene.html"), metavar="OUT.html",
                       help="the web page to write (default: scene.html)")
    meter.add_argument("file", type=Path, metavar="METER.csv",
                       help="measured use, with one time and one value in kWh per row")
    meter.add_argument("--time-column", metavar="NAME",
                       help="the column with the times, if the file has more than two columns")
    meter.add_argument("--use-column", metavar="NAME", help="the column with the kWh")
    meter.add_argument("--accept-gaps", action="store_true",
                       help="fill gaps over 3 hours with the average for the weekday and time")
    meter.add_argument("--out", type=Path, metavar="OUT.json",
                       help="save as another project file")
    return parser


COMMANDS = {"run": _run, "verdict": _verdict, "scene": _scene, "meter": _meter}


def _years(text: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d{4})(?:-(\d{4}))?", text)
    if not match:
        raise argparse.ArgumentTypeError(f"{text!r} is not a year or a range such as 2005-2023")
    return int(match[1]), int(match[2] or match[1])


def write_production(project: Project, result: ProductionResult, path: Path) -> None:
    """Save production and the sunlight on the panels for every hour of the weather record."""
    local = to_local(result.ac_kwh.index, project.location)
    table = result.ac_kwh.to_frame()
    table.insert(0, "time_local", [time.isoformat() for time in local])
    received = result.received()
    table["sunlight_open_kwh"], table["sunlight_kwh"] = received["open"], received["shaded"]
    with path.open("w", encoding="utf-8", newline="") as f:
        table.to_csv(f, index_label="time_utc", float_format="%.4f",
                     date_format="%Y-%m-%dT%H:%M:%SZ")


def write_hours(a: Analysis, path: Path) -> None:
    """Save production, use, battery, grid and price for every step of the compared period."""
    flows = a.flows
    frame = a.period.frame
    table = pd.DataFrame({
        "time_local": [t.isoformat() for t in frame.index.tz_convert(a.period.timezone)],
        "production_kwh": frame.production_kwh, "use_kwh": frame.use_kwh,
        "import_kwh": flows.imported[:, 0], "export_kwh": flows.exported[:, 0],
        "battery_kwh": flows.level[:, 0], "spot_per_kwh": frame.spot}, frame.index)
    with path.open("w", encoding="utf-8", newline="") as f:
        table.to_csv(f, index_label="time_utc", float_format="%.4f",
                     date_format="%Y-%m-%dT%H:%M:%SZ")


def _verdict_report(a: Analysis) -> str:
    project, v, value = a.project, a.verdict, a.value
    currency = project.finance.currency
    kind, headline, reasons = verdict_lines(a)
    produced, used = float(value.produced_kwh[0]), float(value.used_kwh[0])
    self_used = float(value.self_used_kwh[0])

    def amount(x, decimals=0):
        return money(x, currency, decimals=decimals).replace("\u00a0", " ")

    def years(x):
        return "not within the period" if x is None else f"{x:.1f} years"

    def rate(x):
        return "none" if x is None else f"{x:.1%}"

    lines = [project.name, "=" * len(project.name), ""]
    lines += [f"Warning: {w}" for w in a.warnings]
    lines += [""] if a.warnings else []
    lines += [f"Verdict: {kind}", headline, "", *(f"- {r}" for r in reasons), "",
              text("disclaimer"), "",
              "An average year with new panels",
              f"  {'Production':<34}{produced:>10,.0f} kWh"
              f" ({produced / project.total_kwp:,.0f} per kWp)",
              f"  {'Sunlight lost to shade':<34}{percent(a.simulated.production.shade_loss, decimals=1):>10}",
              f"  {'Electricity use':<34}{used:>10,.0f} kWh",
              f"  {'Own use of the solar power':<34}{self_used:>10,.0f} kWh"
              f" ({percent(self_used / produced)} of the production)",
              f"  {'Share of your use covered':<34}{percent(self_used / used):>10}",
              f"  {'Sold to the grid':<34}{float(value.exported_kwh[0]):>10,.0f} kWh",
              f"  {'Saved on the electricity bill':<34}"
              f"{amount(float(value.purchase_saving[0])):>14}",
              f"  {'Income from sold power':<34}{amount(float(value.export_income[0])):>14}", ""]
    flow = a.flow
    lines += [f"Money over {project.finance.years} years",
              f"  {'Paid at the start, after deductions':<40}{amount(-flow.net[0, 0]):>14}",
              f"  {'Net present value':<40}{amount(flow.net_present_value[0]):>14}",
              f"  {'  if everything goes badly':<40}{amount(v.cases['low']):>14}",
              f"  {'  if everything goes well':<40}{amount(v.cases['high']):>14}",
              f"  {'Internal rate of return':<40}{rate(flow.internal_rate_of_return()):>14}",
              f"  {'Payback':<40}{years(flow.payback_years()):>14}",
              f"  {'Payback, counting interest':<40}"
              f"{years(flow.payback_years(discounted=True)):>14}",
              f"  {'Cost per kWh produced, panels only':<40}"
              f"{amount(a.solar_flow.cost_per_kwh[0], 2):>14}"]
    if (table := price_years(a)) is not None:
        lines += ["", text("chart_years")]
        lines += ["  " + "".join(f"{cell:<26}" if i == 0 else f"{cell:>24}"
                                 for i, cell in enumerate(row)).replace("\u00a0", " ")
                  for row in (table[0], *table[1])]
    if (b := a.battery_flow) is not None:
        lines += ["The battery on its own",
                  f"  {'Net present value':<40}{amount(b.net_present_value[0]):>14}",
                  f"  {'Payback':<40}{years(b.payback_years()):>14}"]
    lines += ["", "What the net present value depends on (low to high end of the range)"]
    lines += [f"  {text(e.name)[0].upper() + text(e.name)[1:]:<40}{number(e.low):>12} to "
              f"{number(e.high):>10}" for e in v.effects]
    lines += ["", *a.period.notes]
    lines += ["", "Inputs", *_inputs(a.project), "", *_source_lines(a.simulated),
              *a.period.sources]
    if a.rules is not None:
        date = project.finance.start_date
        lines.append(f"Tax rules: {a.rules.country}, last checked {a.rules.last_checked}, for "
                     f"{date}. Your own values replace them")
        lines += [f"  {name.replace('_', ' '):<40}{rule['value']:>8}  {rule['source']}"
                  for name, rule in a.rules.applied(date).items()]
    return "\n".join(lines)


def _source_lines(done: Simulated) -> list[str]:
    first, last = done.years
    period = f"{first}-{last}" if first != last else str(first)
    lines = [f"Sunlight and weather: {done.weather.source}, database {done.weather.database}, "
             f"{period}. Downloaded {done.weather.downloaded_at[:10]}."]
    if "PVGIS" in done.weather.source:
        lines.append("  Source: European Commission, Joint Research Centre.")
    return lines + _gap_lines(done.gaps, done.project)


def _report(done: Simulated) -> str:
    project, warnings, result = done.project, done.warnings, done.production
    yearly = result.yearly()
    average = yearly.mean()
    received = result.received().sum() / len(yearly)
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
        f"Sunlight on the panels: {received['open']:,.0f} kWh per year, or "
        f"{received['open'] / sum(result.area_m2):,.0f} kWh per m2",
        f"  Left after shade:        {received['shaded']:,.0f} kWh",
        f"  Turned into electricity: {result.conversion:.1%}",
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

    lines += ["", *_source_lines(done)]
    return "\n".join(lines)


def _shading_lines(project: Project, result: ProductionResult) -> list[str]:
    count = len(project.obstacles)
    included = [f"{count} obstacle{'s' if count > 1 else ''}"] if count else []
    if project.house:
        parts = len(project.house)
        included.append(f"{parts} house part{'s' if parts > 1 else ''}")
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
                     f"azimuth {s.azimuth_deg}° "
                     f"({'user' if can_turn(s) else 'from the house'})")
        lines += _details(project, f"surfaces[{i}]", s, (
            "tilt_deg", "azimuth_deg", *(DERIVED if s.part else ON_FACE)))
    for i, part in enumerate(project.house):
        lines.append(f'  House part "{part.name}"')
        lines += _details(project, f"house[{i}]", part)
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
    for section in ("household", "battery", "tariff", "finance", "uncertainty"):
        if (item := getattr(project, section)) is not None and project.finance is not None:
            lines.append(f"  {section.capitalize()}")
            lines += _details(project, section, item)
    return lines


def _details(project: Project, key: str, item, shown: tuple[str, ...] = ()) -> list[str]:
    """List the values of a surface or obstacle that are set and not shown already."""
    lines = []
    for f in fields(item):
        value = getattr(item, f.name)
        if f.name in ("transparency_pct", "light_after_10m_pct") and not isinstance(value, (int, float)):
            value = "/".join(f"{100 * share:g}" for share in monthly_transparency(item))
            unit_note = " from January to December"
        else:
            unit_note = ""
        if f.name in ("name", "panel_count", "kwp", *shown) or value is None:
            continue
        label, unit = f.name, ""
        for ending, name in UNIT_ENDINGS.items():
            if f.name.endswith(ending):
                label, unit = f.name.removesuffix(ending), name
                break
        if f.name == "meter":
            value = f"{sum(value.kwh):,.0f} kWh over {_days(value):.0f} days"
        elif f.name == "peak_fees":
            value = "; ".join(str(fee) for fee in value) or "none"
        elif f.name in ("outline", "holes"):
            value = in_words(value, "en", f.name)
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
