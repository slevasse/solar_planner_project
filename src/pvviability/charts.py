"""Plots of the results. Every function returns a figure and a table with the same numbers."""

import datetime as dt

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .analysis import Analysis, Simulated
from .elevation import Ground
from .house import outline_on_face, with_house
from .layout import panel_corners
from .localtime import to_local
from .project import Project
from .scene import sun_path
from .shading import blocked_sky
from .spread import monthly_spread
from .words import money, month_names, number, percent, short_months, text

# Colours keep their meaning in every plot. Checked for colour blindness in this order.
USED, SOLD, BOUGHT = "#257de0", "#f47230", "#00b894"
PRODUCED, CONSUMED = "#f2a600", "#6a4ce2"
INK, MUTED, GRID, AXIS, SURFACE = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#ffffff"
LOW_END, HIGH_END = "#84b9f3", "#1757ac"
SCALE = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
DARK_TONE = 4  # from here on, white text reads better on SCALE than black
SHADE_ENDS = (5, 10, 20, 30, 50, 100)  # percent
DRAWN_PX, LABEL_PX = (600, 260), (34, 16)  # the room for a drawing, and for a number in it
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'

Chart = tuple[go.Figure, pd.DataFrame]


def production_chart(done: Simulated, language: str = "en", spread: str = "range") -> Chart:
    """Production in each month of the long record, with its spread between years (VI-17)."""
    months = monthly_spread(done.production.ac_kwh, spread)
    name = text("delivered", language)
    table = pd.DataFrame({name: months.mean})
    _add_limits(table, months, name, language)
    table.index = short_months(language)
    figure = go.Figure(_spread_bars(table.index, months, name, USED, language))
    figure.update_layout(hovermode="x unified", bargap=0.45, showlegend=False)
    figure.update_yaxes(title="kWh")
    return _finish(figure, language), table.round(1)


def _add_limits(table: pd.DataFrame, months, name: str, language: str) -> None:
    if months.shown:
        table[text("lowest_of", language, name=name)] = months.low
        table[text("highest_of", language, name=name)] = months.high


def _spread_bars(x, months, name: str, colour: str, language: str) -> go.Bar:
    """Return bars at the average, with error bars if there is any spread."""
    shown = [number(m, language) if not months.shown else text(
        "spread_of", language, mean=number(m, language), low=number(low, language),
        high=number(high, language)) for m, low, high in zip(months.mean, months.low, months.high)]
    bars = go.Bar(x=x, y=months.mean.to_numpy(), name=name, marker=_bar(colour), customdata=shown,
                  hovertemplate="%{customdata} kWh")
    if months.shown:
        bars.error_y = {"type": "data", "symmetric": False, "color": INK, "thickness": 1.5,
                        "width": 4, "array": (months.high - months.mean).to_numpy(),
                        "arrayminus": (months.mean - months.low).to_numpy()}
    return bars


def energy_chart(done: Simulated, language: str = "en", spread: str = "range") -> Chart:
    """Sunlight on the panels and the electricity it gives, for each month (VI-16, VI-17)."""
    received = done.production.received()
    sunlight = monthly_spread(received["shaded"], spread)
    delivered = monthly_spread(done.production.ac_kwh, spread)
    table = pd.DataFrame({
        text("received_open", language): monthly_spread(received["open"], "none").mean,
        text("received_shaded", language): sunlight.mean,
        text("delivered", language): delivered.mean})
    table[text("share_converted", language)] = 100 * table.iloc[:, 2] / table.iloc[:, 1]
    names = table.columns[1:3]
    for name, months in zip(names, (sunlight, delivered)):
        _add_limits(table, months, name, language)
    table.index = short_months(language)
    figure = go.Figure([
        _spread_bars(table.index, months, name, colour, language)
        for name, months, colour in zip(names, (sunlight, delivered), (PRODUCED, USED))])
    figure.update_layout(barmode="group", hovermode="x unified", bargap=0.3)
    figure.update_yaxes(title="kWh")
    return _finish(figure, language), table.round(1)


def monthly_chart(a: Analysis, language: str = "en") -> Chart:
    """Solar power used and sold, and power bought, for each month (VI-7)."""
    flows = a.average_flows
    into = flows.charged.sum() + flows.from_grid.sum()
    solar = flows.charged.sum() / into if into else 1.0  # the rest of the battery is grid power
    local = a.period.frame.index.tz_convert(a.period.timezone)
    table = pd.DataFrame({
        text("used_at_home", language): (flows.self_used + flows.discharged * solar)[:, 0],
        text("sold", language): flows.exported[:, 0],
        text("bought", language): flows.imported[:, 0]}, local)
    table = table.groupby(table.index.month).sum() / a.period.years
    table.index = short_months(language)
    figure = go.Figure()
    for (name, values), colour, sign in zip(table.items(), (USED, SOLD, BOUGHT), (1, 1, -1)):
        figure.add_bar(x=table.index, y=sign * values, name=name, marker=_bar(colour),
                       customdata=[number(v, language) for v in values],
                       hovertemplate="%{customdata} kWh")
    figure.update_layout(barmode="relative", hovermode="x unified", bargap=0.45)
    figure.update_yaxes(title="kWh")
    return _finish(figure, language), table.round(0)


def period_chart(a: Analysis, first: dt.date, days: int, language: str = "en") -> Chart:
    """Production, use, battery and price for a day or a week (VI-8)."""
    flows = a.flows
    frame = a.period.frame
    local = frame.index.tz_convert(a.period.timezone)
    start = pd.Timestamp(first, tz=a.period.timezone)
    shown = (local >= start) & (local < start + pd.DateOffset(days=days))
    hours = a.period.step_hours
    table = pd.DataFrame({
        text("production_kw", language): frame.production_kwh / hours,
        text("use_kw", language): frame.use_kwh / hours,
        text("battery_kwh", language): flows.level[:, 0],
        text("spot_price", language): frame.spot}).set_axis(local)[shown]
    if "cloud_pct" in frame:
        table[text("cloud_cover", language)] = frame.cloud_pct.to_numpy()[shown]
    battery = a.project.battery is not None
    titles = [text("power_kw", language), *([text("battery_kwh", language)] if battery else []),
              text("spot_price", language)]
    figure = make_subplots(len(titles), 1, shared_xaxes=True, vertical_spacing=0.12,
                           subplot_titles=titles, row_heights=[2, *[1] * (len(titles) - 1)])
    for name, colour in zip(table.columns[:2], (PRODUCED, CONSUMED)):
        figure.add_scatter(x=table.index, y=table[name], name=name, line=_line(colour), row=1,
                           col=1, hovertemplate="%{y:.2f} kW")
    if battery:
        figure.add_scatter(x=table.index, y=table.iloc[:, 2], name=table.columns[2],
                           line=_line(MUTED), showlegend=False, row=2, col=1,
                           hovertemplate="%{y:.1f} kWh")
    figure.add_scatter(x=table.index, y=table.iloc[:, 3], name=table.columns[3],
                       line=_line(MUTED, shape="hv"), showlegend=False, row=len(titles), col=1,
                       hovertemplate="%{y:.2f}")
    ticks = pd.date_range(start, periods=days, freq="D") if days > 1 else pd.date_range(
        start, start + pd.DateOffset(days=1), freq="3h", inclusive="left")
    months = short_months(language)
    figure.update_xaxes(tickvals=ticks, ticktext=[
        f"{t.day} {months[t.month - 1]}" if days > 1 else f"{t:%H:%M}" for t in ticks])
    figure.update_layout(hovermode="x unified")
    _finish(figure, language, height=200 + 130 * len(titles))
    figure.update_layout(margin_t=70, legend_y=1.08)  # room for the title of the first plot
    return figure, table.round(3)


def loss_chart(done: Simulated, language: str = "en") -> Chart:
    """Where the sunlight goes on its way to electricity (VI-9)."""
    stages = done.production.stages_kwh
    names, values = list(stages), list(stages.values())
    lost = [values[0], *np.diff(values), values[-1]]
    labels = [text(f"stage_{n}", language) for n in names] + [text("stage_delivered", language)]
    keep = [i for i, v in enumerate(lost) if i in (0, len(lost) - 1) or abs(v) > 0.5]
    figure = go.Figure(go.Waterfall(
        orientation="h", y=[labels[i] for i in keep], x=[lost[i] for i in keep],
        measure=["absolute" if i == 0 else "total" if i == len(lost) - 1 else "relative"
                 for i in keep],
        totals={"marker": {"color": USED}}, decreasing={"marker": {"color": "#c2c2c2"}},
        increasing={"marker": {"color": USED}}, connector={"visible": False}, width=0.5,
        text=[number(lost[i], language) for i in keep], textposition="outside",
        hovertemplate="%{y}: %{text} kWh<extra></extra>", cliponaxis=False))
    figure.update_yaxes(autorange="reversed", showgrid=False)
    figure.update_xaxes(title="kWh", range=[0, values[0] * 1.12])
    table = pd.DataFrame({"kWh": lost, "%": [100 * v / values[0] for v in lost]}, labels).round(1)
    return _finish(figure, language, height=420), table


def cash_chart(a: Analysis, language: str = "en") -> Chart:
    """The sum of all payments, year by year, and when it turns positive (VI-10, VI-18)."""
    total = np.cumsum(a.flow.net[0])
    low, high = a.verdict.cash_low, a.verdict.cash_high
    years = np.arange(len(total))
    table = pd.DataFrame({text("cash_sum", language): total,
                          text("cash_year", language): a.flow.net[0],
                          text("cash_low", language): low, text("cash_high", language): high},
                         pd.Index(years, name=text("year", language)))
    figure = go.Figure(go.Scatter(
        x=np.r_[years, years[::-1]], y=np.r_[high, low[::-1]], fill="toself", mode="lines",
        line={"width": 0}, fillcolor="rgba(37, 125, 224, 0.18)", hoverinfo="skip",
        name=text("cash_band", language)))
    figure.add_trace(go.Scatter(
        x=years, y=total, line=_line(USED), mode="lines", name=text("cash_sum", language),
        customdata=[_money(a, v, language) for v in total], hovertemplate="%{customdata}"))
    figure.add_hline(y=0, line={"color": MUTED, "width": 1.5, "dash": "6px,4px"})
    payback = a.flow.payback_years()
    if payback is not None:
        figure.add_scatter(
            x=[payback], y=[0], mode="markers+text", showlegend=False,
            marker={"size": 11, "color": USED, "line": {"width": 2, "color": SURFACE}},
            text=[text("payback_after", language, years=number(payback, language, 1))],
            textposition="bottom right" if payback < years[-1] / 2 else "bottom left",
            textfont={"color": INK, "size": 13}, hoverinfo="skip")
    figure.update_layout(hovermode="x unified", showlegend=False)
    figure.update_xaxes(title=text("year", language), dtick=5)
    figure.update_yaxes(title=a.project.finance.currency)
    return _finish(figure, language), table.round(0)


def outcome_chart(a: Analysis, language: str = "en") -> Chart:
    """How the net present value is spread over the simulated outcomes (VI-18)."""
    outcomes = a.verdict.outcomes
    counts, edges = np.histogram(outcomes, bins=_bins_through_zero(outcomes))
    middles = (edges[:-1] + edges[1:]) / 2
    names = [f"{_money(a, low, language)} – {_money(a, high, language)}"
             for low, high in zip(edges, edges[1:])]
    table = pd.DataFrame({text("outcomes_here", language): counts},
                         pd.Index(names, name=text("npv", language)))
    figure = go.Figure(go.Bar(
        x=middles, y=counts, width=np.diff(edges), customdata=names,
        marker={"color": [USED if m > 0 else MUTED for m in middles],
                "line": {"color": SURFACE, "width": 1}},
        hovertemplate="%{customdata}: %{y}<extra></extra>"))
    figure.add_vline(x=0, line={"color": INK, "width": 1.5, "dash": "6px,4px"})
    figure.update_layout(showlegend=False, bargap=0)
    figure.update_xaxes(title=a.project.finance.currency)
    figure.update_yaxes(title=text("outcomes_here", language))
    return _finish(figure, language, height=300), table


def _bins_through_zero(values: np.ndarray, about: int = 30) -> np.ndarray:
    """Return edges of equal bins, with one edge at zero, so no bar holds both signs."""
    low, high = float(values.min()), float(values.max())
    step = (high - low) / about
    if step <= 1e-9 * max(1.0, abs(low), abs(high)):  # every outcome is the same
        step = max(1.0, abs(low) / 10)
    return np.arange(np.floor(low / step), np.floor(high / step) + 2) * step


def effect_chart(a: Analysis, language: str = "en") -> Chart:
    """Which inputs change the result most (VI-11)."""
    effects = a.verdict.effects
    base = a.verdict.cases["base"]
    names = [_capital(text(e.name, language)) for e in effects]
    table = pd.DataFrame({text("at_low_end", language): [e.low for e in effects],
                          text("at_high_end", language): [e.high for e in effects]}, names)
    figure = go.Figure()
    for name, colour in zip(table.columns, (LOW_END, HIGH_END)):
        figure.add_bar(
            y=names, x=table[name] - base, base=base, orientation="h", name=name, width=0.45,
            marker={"color": colour, "cornerradius": 4}, hovertemplate="%{customdata}",
            customdata=[_money(a, v, language) for v in table[name]])
    figure.add_vline(x=base, line={"color": MUTED, "width": 1.5})
    figure.update_layout(barmode="overlay", hovermode="y unified")
    figure.update_yaxes(autorange="reversed", showgrid=False)
    figure.update_xaxes(title=f"{text('npv', language)}, {a.project.finance.currency}")
    return _finish(figure, language, height=320), table.round(0)


def heat_chart(done: Simulated, language: str = "en") -> Chart:
    """Average production by hour and month (VI-12)."""
    kwh = done.production.ac_kwh
    local = to_local(kwh.index, done.project.location)
    table = kwh.groupby([local.hour, local.month]).mean().unstack().reindex(range(24)).fillna(0)
    table.columns = short_months(language)
    table.index = [f"{h:02d}" for h in table.index]
    figure = go.Figure(go.Heatmap(
        z=table, x=table.columns, y=table.index, colorscale=SCALE, zmin=0, xgap=2, ygap=2,
        colorbar={"title": "kW", "thickness": 12, "outlinewidth": 0},
        hovertemplate="%{x} %{y}:00: %{z:.2f} kW<extra></extra>"))
    figure.update_yaxes(autorange="reversed", title=text("hour", language), dtick=3,
                        showgrid=False)
    figure.update_xaxes(showgrid=False)
    return _finish(figure, language, height=480), table.round(2)


def sun_chart(project: Project, month: int = 6, language: str = "en",
              ground: Ground = Ground()) -> Chart:
    """The sun's path over the year, with terrain and obstacles as seen from the panels (VI-6)."""
    project = with_house(project)
    names = month_names(language)
    azimuths, heights = np.arange(0, 360, 2.0), np.arange(0, 90, 1.0)
    blocked = blocked_sky(project, azimuths, heights, month, ground)
    figure = go.Figure()
    if blocked.any():
        figure.add_heatmap(
            x=azimuths, y=heights, z=np.where(blocked > 0, 100 * blocked, np.nan), zmin=0,
            zmax=100, colorscale=["#efefef", "#7d7d7d"], showscale=False,
            hovertemplate=text("blocks", language, share="%{z:.0f}%") + "<extra></extra>")
    rows = []
    days = [(12, "#84b9f3"), (3, "#338ced"), (6, "#0e3d7e")]
    for number_, colour in days:
        path = sun_path(project.location, dt.date(2025, number_, 21))
        if path.empty:
            continue
        path = path[path.azimuth.diff().fillna(0) > -180]
        label = f"21 {names[number_ - 1]}"
        figure.add_scatter(
            x=path.azimuth, y=path.elevation, name=label, line=_line(colour), mode="lines",
            customdata=[f"{t:%H:%M}" for t in path.index],
            hovertemplate="%{customdata}: %{y:.0f}°<extra>" + label + "</extra>")
        rows += [(label, f"{t:%H:%M}", round(z), round(e)) for t, z, e in zip(
            path.index[::4], path.azimuth[::4], path.elevation[::4])]
    if project.horizon_deg is not None:
        steps = np.linspace(0, 360, len(project.horizon_deg) + 1)
        line = [*project.horizon_deg, project.horizon_deg[0]]
        figure.add_scatter(x=steps, y=line, name=text("terrain", language), fill="tozeroy",
                           mode="lines", line={"color": "#7a6a58", "width": 2},
                           fillcolor="rgba(122,106,88,0.35)",
                           hovertemplate="%{y:.0f}°<extra>" + text("terrain", language)
                           + "</extra>")
    directions = [text(d, language) for d in ("north", "east", "south", "west", "north")]
    figure.update_xaxes(tickvals=[0, 90, 180, 270, 360], ticktext=directions, range=[0, 360])
    figure.update_yaxes(title=text("height_deg", language), dtick=15,
                         range=[0, min(90, 10 + max(e for *_, e in rows))] if rows else [0, 90])
    table = pd.DataFrame(rows, columns=[text(k, language) for k in (
        "day", "time", "direction_deg", "height_deg")])
    return _finish(figure, language, height=420), table


def shade_scale(done: list[Simulated] | list[Analysis]) -> float:
    """Return the end of one colour scale for the shade on every panel, in percent (VI-4).

    It takes a few fixed values, so that most results have the same scale.
    """
    worst = 100 * max(float(loss.max()) for d in done
                      for loss in d.simulated.production.panel_shading)
    return next(end for end in SHADE_ENDS if worst <= end + 1e-6)


def energy_scale(done: list[Simulated] | list[Analysis]) -> float:
    """Return the end of one colour scale for the energy of every panel, in kWh per year."""
    best = max(float(kwh.max()) for d in done for kwh in d.simulated.production.panel_kwh)
    return max(50.0, 50 * np.ceil(best / 50))


def layout_chart(done: Simulated, number_: int, language: str = "en",
                 most: float | None = None) -> Chart:
    """The panels on one surface, seen straight from above it, coloured by shade (VI-4, PR-7).

    The colours run from 0 to most, or to shade_scale of the design.
    """
    loss = 100 * done.production.panel_shading[number_]
    names = [text("panel_loses", language, number=i, share=percent(value / 100, language, 1))
             for i, value in enumerate(loss, start=1)]
    figure = _panel_map(done, number_, loss, most or shade_scale([done]), names,
                        {"title": text("shade_loss", language), "ticksuffix": "%"})
    table = pd.DataFrame({text("shade_loss", language) + " (%)": loss.round(1)},
                         pd.RangeIndex(1, len(loss) + 1, name=text("panel", language)))
    return _finish(figure, language, height=360), table


def panel_chart(done: Simulated, number_: int, language: str = "en",
                most: float | None = None) -> Chart:
    """The yearly electricity from each panel on one surface (VI-22)."""
    result = done.production
    kwh, needed = result.panel_kwh[number_], result.panel_needed_kwh[number_]
    every = np.concatenate(result.panel_kwh)
    names = [text("panel_gives", language, number=i, kwh=number(value, language),
                  share=percent(value / every.mean(), language))
             for i, value in enumerate(kwh, start=1)]
    figure = _panel_map(done, number_, kwh, most or energy_scale([done]), names,
                        {"title": text("kwh_a_year", language)},
                        [number(value, language) for value in kwh])
    table = pd.DataFrame({
        text("kwh_a_year", language): kwh.round(1),
        text("share_of_total", language): (100 * kwh / every.sum()).round(2),
        text("share_of_average", language): (100 * kwh / every.mean()).round(1),
        text("lost_without", language): needed.round(1)},
        pd.RangeIndex(1, len(kwh) + 1, name=text("panel", language)))
    return _finish(figure, language, height=360), table


def _panel_map(done: Simulated, number_: int, values: np.ndarray, most: float, names: list[str],
               bar: dict, labels: list[str] | None = None) -> go.Figure:
    """Draw the panels of one surface, coloured by a value from 0 to most."""
    project, surface = done.project, done.project.surfaces[number_]
    corners = panel_corners(project, surface)
    origin = np.array([surface.x_m, surface.y_m, surface.z_m])
    right = corners[0, 1] - corners[0, 0]
    up = corners[0, 3] - corners[0, 0]
    flat = np.stack([(corners - origin) @ (v / np.linalg.norm(v)) for v in (right, up)], axis=2)
    figure = go.Figure()
    for outline, value, name in zip(flat, values, names):
        x, y = np.r_[outline, outline[:1]].T
        figure.add_scatter(
            x=x, y=y, fill="toself", mode="lines", line={"color": SURFACE, "width": 2},
            fillcolor=SCALE[_tone(value / most)], showlegend=False, hoveron="fills",
            name=name, hoverinfo="name")
    if surface.part is not None:
        x, y = outline_on_face(project, surface).T
        figure.add_scatter(x=np.r_[x, x[0]], y=np.r_[y, y[0]], mode="lines", showlegend=False,
                           name=surface.name, line={"color": MUTED, "width": 1.5},
                           hoverinfo="skip")
    elif surface.roof_width_m and surface.roof_length_m and surface.row_spacing_m is None:
        half, low = surface.roof_width_m / 2, -surface.edge_margin_m
        figure.add_shape(type="rect", x0=-half, x1=half, y0=low, y1=low + surface.roof_length_m,
                         line={"color": MUTED, "width": 1.5}, layer="below")
    if labels is not None and _room_for_labels(figure, flat):
        middle = flat.mean(axis=1)
        figure.add_scatter(
            x=middle[:, 0], y=middle[:, 1], mode="text", text=labels, showlegend=False,
            hoverinfo="skip", textfont={"size": 12, "color": [
                SURFACE if _tone(value / most) >= DARK_TONE else INK for value in values]})
    figure.add_scatter(x=[None], y=[None], mode="markers", showlegend=False, marker={
        "colorscale": SCALE, "cmin": 0, "cmax": most, "color": [0], "showscale": True,
        "colorbar": {"thickness": 12, "outlinewidth": 0} | bar})
    figure.update_xaxes(title="m", showgrid=False, zeroline=False)
    figure.update_yaxes(title="m", scaleanchor="x", showgrid=False, zeroline=False)
    figure.update_layout(hoverlabel={"namelength": -1})
    return figure


def _room_for_labels(figure: go.Figure, panels: np.ndarray) -> bool:
    """Return whether a number fits on every panel, in a drawing of the usual size."""
    drawn = [(np.array(t.x, float), np.array(t.y, float)) for t in figure.data]
    drawn += [(np.array([s.x0, s.x1]), np.array([s.y0, s.y1])) for s in figure.layout.shapes]
    width, height = (np.ptp(np.concatenate(axis)) for axis in zip(*drawn))
    per_metre = min(DRAWN_PX[0] / width, DRAWN_PX[1] / height)
    return bool((np.ptp(panels, axis=1).min(axis=0) * per_metre >= LABEL_PX).all())


def compare_chart(analyses: list[Analysis], language: str = "en") -> Chart:
    """Net present value of several designs, with the range of 80% of the outcomes (VI-13)."""
    names = [a.project.name for a in analyses]
    base = np.array([a.verdict.cases["base"] for a in analyses])
    low, high = np.array([np.percentile(a.verdict.outcomes, (10, 90)) for a in analyses]).T
    figure = go.Figure(go.Scatter(
        y=names, x=base, mode="markers", showlegend=False,
        marker={"size": 11, "color": USED, "line": {"width": 2, "color": SURFACE}},
        error_x={"type": "data", "symmetric": False, "array": high - base,
                 "arrayminus": base - low, "color": USED, "thickness": 2, "width": 0},
        customdata=[[_money(a, v, language) for v in (b, l, h)] for a, b, l, h in zip(
            analyses, base, low, high)],
        hovertemplate="%{customdata[0]} (%{customdata[1]} – %{customdata[2]})<extra></extra>"))
    figure.add_vline(x=0, line={"color": MUTED, "width": 1.5})
    figure.update_yaxes(autorange="reversed", showgrid=False)
    figure.update_xaxes(title=f"{text('npv', language)}, {analyses[0].project.finance.currency}")
    table = pd.DataFrame({text("npv", language): base, "10%": low, "90%": high}, names).round(0)
    return _finish(figure, language, height=140 + 60 * len(names)), table


def _finish(figure: go.Figure, language: str, height: int = 380) -> go.Figure:
    axis = {"gridcolor": GRID, "linecolor": AXIS, "zerolinecolor": AXIS, "tickfont":
            {"color": MUTED}, "title": {"font": {"color": MUTED, "size": 13}}, "automargin": True}
    figure.update_xaxes(**axis)
    figure.update_yaxes(**axis)
    figure.update_annotations(font={"size": 13, "color": MUTED})
    figure.update_layout(
        height=height, paper_bgcolor=SURFACE, plot_bgcolor=SURFACE,
        font={"family": FONT, "color": INK, "size": 13},
        separators=", " if language == "sv" else ".,",
        margin={"l": 10, "r": 20, "t": 40, "b": 10}, hoverlabel={"bgcolor": SURFACE},
        legend={"orientation": "h", "x": 0, "y": 1.02, "yanchor": "bottom", "title": None})
    return figure


def _bar(colour: str) -> dict:
    return {"color": colour, "cornerradius": 4, "line": {"color": SURFACE, "width": 2}}


def _line(colour: str, shape: str = "linear") -> dict:
    return {"color": colour, "width": 2, "shape": shape}


def _tone(share: float) -> int:
    """Return the place in SCALE for a share of the whole scale."""
    return min(len(SCALE) - 1, int(share * len(SCALE)))


def _money(a: Analysis, value: float, language: str) -> str:
    return money(value, a.project.finance.currency, language)


def _capital(name: str) -> str:
    return name[0].upper() + name[1:]
