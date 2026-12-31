"""The guides for users: their figures, their steps, and the names of buttons (OS-8)."""

import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("plotly")
DOCS = Path(__file__).parents[1] / "docs"
sys.path.insert(0, str(DOCS))
import example  # noqa: E402

from pvviability import charts  # noqa: E402
from pvviability.conclusion import verdict_lines  # noqa: E402
from pvviability.economics import inverter_replacement_cost  # noqa: E402
from pvviability.figures import (  # noqa: E402
    energy_numbers, key_numbers, panel_groups, weakest_panel)
from pvviability.words import text, texts  # noqa: E402

USE = DOCS / "use"
GUIDES = sorted(p for p in USE.rglob("*.md")
                if p.name not in ("project-file.md", "command-line.md", "words.md", "index.md"))
AMOUNT = re.compile(r"SEK -?[\d,.]*\d|-?[\d,.]*\d(?: kWh\b|%| years\b)")
# Amounts that no calculation gives: what the reader enters, and what is true for every house.
GENERAL = {
    "SEK 95,000", "SEK 60,000", "14000 kWh", "9333 kWh", "10 kWh",  # entered
    "SEK 50,000", "SEK 40,000", "15%", "50%", "97%",  # the tax rules
    "80%", "78%", "82%",  # around the limits of the verdict
    "SEK 175",  # test_the_weakest_panel_is_worth_what_the_guide_says
    "1%", "2%", "5%", "15 years", "19 years", "20 years", "0.1 kWh", "1 kWh"}


@pytest.fixture(scope="module")
def known():
    """Return every amount that the tool shows for the example house."""
    energy, money, battery = example.energy(), example.money(), example.battery()
    said = [weakest_panel(energy), str(panel_groups(energy)), *energy_numbers(energy).values()]
    for a in (money, battery):
        _, headline, reasons = verdict_lines(a, "en")
        said += [headline, *reasons, *key_numbers(a).values()]
        said += [f"SEK {round(v):,}" for v in a.verdict.cases.values()]
        for chart in (charts.effect_chart, charts.cash_chart):
            said += [f"SEK {round(v):,}" for v in chart(a)[1].to_numpy().ravel()]
        said += [f"{round(v):,} kWh" for v in charts.monthly_chart(a)[1].to_numpy().ravel()]
    for chart in (charts.loss_chart, charts.energy_chart):
        said += [f"{abs(round(v)):,} kWh" for v in chart(energy)[1].to_numpy().ravel()]

    # What the pages work out from these numbers, with the digits to which they round it.
    used, sold = money.value.self_used_kwh[0], money.value.exported_kwh[0]
    first, with_battery = (a.flow.purchase_saving[0, 1] + a.flow.export_income[0, 1]
                           for a in (money, battery))
    said += [f"SEK {round(value, digits):,.0f}" for value, digits in (
        (example.MONEY["finance.installed_cost"] + money.flow.net[0, 0], 0),  # the deduction
        (inverter_replacement_cost(money.project), 0),
        (first - money.flow.net[0, 1], -1),  # maintenance
        (with_battery - first, -2), (money.flow.net[0, 0] - battery.flow.net[0, 0], -3),
        (money.flow.net_present_value[0] - battery.flow.net_present_value[0], 0),
        (-money.verdict.cases["low"], 0))]
    said += [f"{round(kwh, -2):,.0f} kWh" for kwh in (used, sold)]
    return {found for words in said for found in AMOUNT.findall(words.replace("\u00a0", " "))}


@pytest.mark.parametrize("page", ["first-result.md", "guides/battery.md", "guides/costs.md", *(
    f"result/{p.name}" for p in sorted((USE / "result").glob("*.md")))])
def test_the_figures_in_the_guides_are_those_of_the_tool(page, known):
    """After a new price year, run docs/example.py and write the new figures into the guides."""
    found = set(AMOUNT.findall((USE / page).read_text("utf-8")))
    assert found - known - GENERAL == set()


def rows(page):
    """Return the rows of all tables on a page, by their first cell, without the bold marks."""
    lines = re.findall(r"^\| (.*) \|$", (USE / page).read_text("utf-8"), re.M)
    cells = [line.replace("**", "").split(" | ") for line in lines]
    return {first: others for first, *others in cells}


def test_each_figure_in_the_tables_belongs_to_its_line():
    """An amount can be right, and stand in the wrong line or column."""
    energy, money, battery = example.energy(), example.money(), example.battery()
    numbers = [{key: value.replace("\u00a0", " ") for key, value in key_numbers(a).items()}
               for a in (money, battery)]
    kinds = [verdict_lines(a, "en")[0] for a in (money, battery)]

    found = rows("guides/battery.md")
    for label, key in (("Solar power used at home", "self"), ("Saved in the first year", "saving"),
                       ("Paid at the start, after deductions", "cost"), ("Net present value", "npv")):
        assert found[label] == [n[key] for n in numbers], label
    assert found["Verdict"] == kinds

    found = rows("result/money.md")
    for key in ("cost", "payback", "payback_interest", "npv", "irr", "lcoe"):
        assert found[text(f"number_{key}")][0] == numbers[0][key], key

    found, losses = rows("result/energy.md"), charts.loss_chart(energy)[1]["kWh"]
    names = list(losses.index)[1:-1]
    assert len(names) == 8
    for name in names:
        assert found[name][0] == f"{abs(round(losses[name])):,} kWh", name


def test_the_weakest_panel_is_worth_what_the_guide_says():
    """Calculate the example without it. Most of what it gives is sold, so an average is too much."""
    from dataclasses import replace

    from pvviability.analysis import analyse
    from pvviability.weather import PVGIS_YEARS

    full = example.money()
    main, wing = full.project.surfaces
    fewer = analyse(
        replace(full.project, surfaces=(main, replace(wing, panel_count=wing.panel_count - 1))),
        example.sources(), PVGIS_YEARS, accept_gaps=True)
    lost, used = (float((getattr(full.value, name) - getattr(fewer.value, name))[0])
                  for name in ("produced_kwh", "self_used_kwh"))
    saved = float(full.flow.purchase_saving[0, 1] + full.flow.export_income[0, 1]
                  - fewer.flow.purchase_saving[0, 1] - fewer.flow.export_income[0, 1])
    page = (USE / "result" / "energy.md").read_text("utf-8")
    assert f"about SEK {5 * round(saved / 5)} a year" in page
    assert used / lost < 0.25 and "less than a quarter of it is used at home" in page


def test_the_first_result_comes_out_as_the_guide_says(monkeypatch, tmp_path):
    """Do what the guide says, with the names of the fields and the values on the page."""
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    from test_app import MAIN, field, finish, press, shown

    from pvviability.app import state
    from pvviability.project import load_project
    from pvviability.weather import WeatherError
    from pvviability.words import Message

    class Silent:
        def fetch(self, location, start_year, end_year):
            raise WeatherError(Message("error_pvgis"))

    def sources(project, settings):
        assert settings.prices == "bill" or project.goal == "energy"
        found = example.sources()
        return found if settings.weather == "open-meteo" else type(found)(Silent(), found.horizon)

    monkeypatch.setenv("PVVIABILITY_DATA", str(tmp_path / "projects"))
    monkeypatch.setenv("PVVIABILITY_CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(state, "make_sources", sources)
    monkeypatch.setattr(state, "elevation_source", example.Land)
    page = (USE / "first-result.md").read_text("utf-8")

    def named(label):
        assert f"**{label}**" in page or f"**{label}." in page, label
        return label

    def enter(label, value):
        assert f"{value:g}" in page or f"{value:.2f}" in page, value
        field(at, label).set_value(value).run()

    at = AppTest.from_file(str(MAIN), default_timeout=60).run()
    # Streamlit's test cannot upload a file. This is what the page does with one.
    at.session_state.project = state.replace(
        load_project(example.HOUSE), household=state.Household(), finance=state.Finance(None))
    at.run()
    field(at, named(text("goal"))).set_value("energy").run()
    assert named(text("goal_energy"))
    press(at, named(text("calculate")))
    finish(at)
    assert text("error_pvgis") in shown(at)
    press(at, named(text("use_open_meteo")))
    finish(at)
    press(at, named(text("fill_gaps")))
    finish(at)
    production = energy_numbers(at.session_state.analysis)["production"].replace("\u00a0", " ")
    assert f"about {production}" in page

    at.sidebar.radio[0].set_value("setup").run()
    field(at, text("goal")).set_value("verdict").run()
    assert named(text("goal_verdict"))

    def step(number, name):
        assert named(text(f"step_{name}"))
        field(at, text("page_setup")).set_value(number).run()

    step(2, "size")
    enter(named(text("main_fuse")), 20.0)
    step(3, "use")
    enter(text("use_kwh"), 14000.0)
    field(at, named(text("heated_with_power"))).check().run()
    assert at.session_state.project.household.heating_kwh == 9333 and "9333 kWh" in page
    assert named(text("contract_fixed"))
    field(at, text("contract")).set_value("fixed").run()
    press(at, named(text("use_bill_price")))
    enter(text("bill_price"), 0.80)
    step(4, "cost")
    at.number_input[0].set_value(95000.0).run()
    assert "95000" in page
    press(at, text("calculate"))
    finish(at)
    result, expected = at.session_state.analysis, example.money()
    assert key_numbers(result) == key_numbers(expected)
    assert result.verdict.share_positive == expected.verdict.share_positive
    kind, headline, _ = verdict_lines(result, "en")
    assert f'The verdict is "{kind}"' in page and re.search(r"\d+%", headline)[0] in page


def test_the_guides_name_every_part_of_the_interface():
    said = "".join(p.read_text("utf-8") for p in GUIDES)
    names = [key for key in texts("en")
             if key.startswith(("page_", "step_", "tab_", "section_", "goal_"))]
    assert len(names) > 25
    missing = [text(key) for key in names if f"**{text(key)}" not in said
               and key != "goal_note"]
    assert missing == []


# In bold for another reason: the names of buttons elsewhere, and what matters in a sentence.
OTHER = {"Code", "Download ZIP", "Upload", "Radiation components"}
STRESSED = {
    "Keep the black window open", "Drag the house", "What you sell", "check the nearest ones",
    "Above zero is good", "with VAT and before deductions", "4% a year", "Do not attach your project",
    "In Sweden, a new project uses real market prices", "The price of the installation", "A new inverter",
    "At least a year", "Gaps", "Downloads"}


@pytest.mark.parametrize("page", GUIDES, ids=lambda p: p.name)
def test_buttons_and_fields_have_the_names_that_the_guides_use(page):
    """What is in bold is a name in the interface, or a sentence or its beginning."""
    ours = {name for words in texts("en").values() for name in (words, words.partition(" (")[0])}
    wrong = [words for words in re.findall(r"\*\*([^*\n]+)\*\*", page.read_text("utf-8"))
             if words not in ours | OTHER | STRESSED
             and not re.search(r"[.,:?]\"?$", words)]
    assert wrong == []
