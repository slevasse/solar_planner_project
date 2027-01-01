"""A report as one HTML file, which a browser can print to PDF (VI-15)."""

import datetime as dt
from html import escape
from itertools import groupby

from . import charts
from .analysis import Analysis, Simulated
from .conclusion import verdict_lines
from .figures import (
    ENERGY, GROUPS, data_sources, energy_numbers, key_numbers, panel_groups, price_years,
    spread_note, weakest_panel)
from .inputs import all_inputs
from .words import text, translate

STYLE = """
body { font: 16px/1.5 system-ui, sans-serif; color: #191919; max-width: 800px;
       margin: 2rem auto; padding: 0 1rem; }
h1, h2, h3 { line-height: 1.25; } h2 { margin-top: 2.5rem; }
table { border-collapse: collapse; width: 100%; font-size: 0.9rem; }
th, td { text-align: left; padding: 0.3rem 0.6rem 0.3rem 0; border-bottom: 1px solid #e0e0e0;
         vertical-align: top; }
.verdict { border: 2px solid #191919; border-radius: 8px; padding: 0.5rem 1.2rem; }
.note { color: #595959; }
figure { margin: 1.5rem 0; break-inside: avoid; } figcaption { font-weight: 600; }
tr { break-inside: avoid; } h2, h3 { break-after: avoid; }
"""


def report_html(analyses: list[Analysis] | list[Simulated], language: str = "en",
                today: dt.date | None = None, spread: str = "range") -> str:
    """Return a report as one web page: one design, or several side by side.

    All must come from analyse, or all from simulate_production. language is "en" or "sv". spread
    says what the bands in the plots show, and is one of the KINDS in spread.py.
    """
    def t(key, **values):
        return escape(text(key, language, **values))

    today = today or dt.date.today()
    parts = [f"<h1>{t('report_title')}</h1>",
             f"<p class='note'>{t('report_made', date=today.isoformat())}. {t('disclaimer')} "
             f"{t('not_validated')}</p>"]
    drawn = _Charts()
    scales = charts.energy_scale(analyses), charts.shade_scale(analyses)  # for all designs
    if isinstance(analyses[0], Simulated):
        if len(analyses) > 1:
            numbers = [energy_numbers(done, language) for done in analyses]
            parts += [f"<h2>{t('page_compare')}</h2>",
                      _table(["", *(escape(done.project.name) for done in analyses)],
                             [[t(f"number_{name}"), *(escape(n[name]) for n in numbers)]
                              for name in ENERGY])]
        for done in analyses:
            parts += _energy(done, language, t, drawn, spread, scales)
        return _page(parts, language, t)
    if len(analyses) > 1:
        numbers = [key_numbers(a, language) for a in analyses]
        rows = [[t("verdict"), *(t(a.verdict.kind) for a in analyses)]]
        rows += [[t(f"number_{name}"), *(escape(n.get(name, "–")) for n in numbers)]
                 for group in GROUPS.values() for name in group
                 if any(name in n for n in numbers)]
        parts += [f"<h2>{t('page_compare')}</h2>",
                  _table(["", *(escape(a.project.name) for a in analyses)], rows),
                  drawn.draw(t("npv"), charts.compare_chart(analyses, language)),
                  f"<p class='note'>{t('compare_range')}</p>"]
    for a in analyses:
        parts += _design(a, language, t, drawn, spread, scales)
    return _page(parts, language, t)


def _page(parts: list[str], language: str, t) -> str:
    return (f"<!DOCTYPE html>\n<html lang='{language}'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width'>"
            f"<title>{t('report_title')}</title><style>{STYLE}</style></head>"
            f"<body>{''.join(parts)}</body></html>\n")


class _Charts:
    """Draws charts, and puts the plotting code in the file once."""

    def __init__(self):
        self._first = True

    def draw(self, title: str, chart: charts.Chart) -> str:
        html = chart[0].to_html(full_html=False, include_plotlyjs=self._first,
                                config={"displayModeBar": False, "responsive": True})
        self._first = False
        return f"<figure><figcaption>{title}</figcaption>{html}</figure>"


def _energy(done: Simulated, language: str, t, drawn: _Charts, spread: str,
            scales: tuple[float, float]) -> list[str]:
    """Describe an energy-only run (VI-16)."""
    parts = [f"<h2>{escape(done.project.name)}</h2>"]
    if done.warnings:
        parts += [f"<h3>{t('warnings')}</h3>",
                  _list(translate(w, language) for w in done.warnings)]
    parts += [f"<h3>{t('key_numbers')}</h3>", _table([], [
        [t(f"number_{name}"), escape(value)]
        for name, value in energy_numbers(done, language).items()])]
    parts += [drawn.draw(t("chart_energy"), charts.energy_chart(done, language, spread)),
              f"<p class='note'>{t('chart_energy_note')} "
              f"{escape(spread_note(done, spread, language))}</p>",
              drawn.draw(t("chart_losses"), charts.loss_chart(done, language))]
    parts += _panels(done, language, t, drawn, scales)
    return parts + _inputs(done.project, None, language, t) + [
        f"<h3>{t('report_sources')}</h3>", _list(data_sources(done, language))]


def _panels(done: Simulated, language: str, t, drawn: _Charts,
            scales: tuple[float, float]) -> list[str]:
    """Show what each panel gives (VI-23) and the shade on it (VI-4)."""
    parts = [f"<h3>{t('tab_panels')}</h3><p>{escape(weakest_panel(done, language))}</p>"]
    if (groups := panel_groups(done, language)) is not None:
        header, rows = groups
        parts.append(_table([escape(h) for h in header], [[escape(c) for c in r] for r in rows]))
    for i, surface in enumerate(done.project.surfaces):
        chart = charts.panel_chart(done, i, language, scales[0])
        table = chart[1].reset_index().astype(str)
        parts += [drawn.draw(t("chart_panels", name=surface.name), chart),
                  f"<details><summary>{t('table')}</summary>",
                  _table([escape(c) for c in table.columns], table.to_numpy().tolist()),
                  "</details>"]
    parts.append(f"<p class='note'>{t('chart_panels_note')}</p>")
    return parts + [
        drawn.draw(t("chart_layout", name=surface.name),
                   charts.layout_chart(done, i, language, scales[1]))
        for i, surface in enumerate(done.project.surfaces)]


def _inputs(project, rules, language: str, t) -> list[str]:
    parts = [f"<h3>{t('report_inputs')}</h3>"]
    header = [t("report_input"), t("report_value"), t("report_source")]
    for section, rows in groupby(all_inputs(project, rules, language),
                                 key=lambda row: row.section):
        parts.append(f"<h4>{escape(section)}</h4>" + _table(header, [
            [escape(r.label), escape(r.value), escape(r.source)] for r in rows]))
    return parts


def _design(a: Analysis, language: str, t, drawn: _Charts, spread: str,
            scales: tuple[float, float]) -> list[str]:
    kind, headline, reasons = verdict_lines(a, language)
    numbers = key_numbers(a, language)
    parts = [f"<h2>{escape(a.project.name)}</h2>",
             f"<div class='verdict'><h3>{escape(kind)}</h3><p>{escape(headline)}</p></div>",
             _list(reasons)]
    if a.warnings:
        parts += [f"<h3>{t('warnings')}</h3>", _list(translate(w, language) for w in a.warnings)]
    if a.period.notes:
        parts += [f"<h3>{t('notes')}</h3>",
                  _list(translate(n, language) for n in a.period.notes)]
    parts += [f"<h3>{t('key_numbers')}</h3>", _table([], [
        [t(f"number_{name}"), escape(numbers[name])]
        for group in GROUPS.values() for name in group if name in numbers])]
    if (years := price_years(a, language)) is not None:
        header, rows = years
        parts += [f"<h3>{t('chart_years')}</h3><p class='note'>{t('chart_years_note')}</p>",
                  _table([escape(h) for h in header], [[escape(c) for c in r] for r in rows])]
    parts += [drawn.draw(t("chart_production"),
                         charts.production_chart(a.simulated, language, spread)),
              f"<p class='note'>{escape(spread_note(a.simulated, spread, language))}</p>"]
    parts += [drawn.draw(t(title), chart) for title, chart in (
        ("chart_monthly", charts.monthly_chart(a, language)),
        ("chart_cash", charts.cash_chart(a, language)),
        ("chart_outcomes", charts.outcome_chart(a, language)),
        ("chart_effects", charts.effect_chart(a, language)),
        ("chart_losses", charts.loss_chart(a.simulated, language)))]
    parts += _panels(a.simulated, language, t, drawn, scales)

    parts += _inputs(a.project, a.rules, language, t)
    parts += [f"<h3>{t('report_sources')}</h3>", _list(data_sources(a, language))]
    if a.rules is not None:
        applied = a.rules.applied(a.project.finance.start_date)
        header = [t("report_input"), t("report_value"), t("report_source")]
        parts += [f"<h3>{t('report_rules')}</h3>", _table(header, [
            [escape(name.replace("_", " ")), f"{rule['value']:g}", escape(rule["source"])]
            for name, rule in applied.items()])]
    return parts


def _list(lines) -> str:
    return f"<ul>{''.join(f'<li>{escape(line)}</li>' for line in lines)}</ul>"


def _table(header: list[str], rows: list[list[str]]) -> str:
    """Return a table. The cells must be escaped already."""
    head = "".join(f"<th scope='col'>{h}</th>" for h in header)
    body = "".join(f"<tr><th scope='row'>{first}</th>{''.join(f'<td>{c}</td>' for c in rest)}</tr>"
                   for first, *rest in rows)
    top = f"<thead><tr>{head}</tr></thead>" if header else ""
    return f"<table>{top}<tbody>{body}</tbody></table>"
