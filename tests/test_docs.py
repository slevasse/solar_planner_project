"""The documentation: its links, its examples and its drawings (OS-8 to OS-10)."""

import ast
import doctest
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
DOCS = ROOT / "docs"
PAGES = sorted(p for p in DOCS.rglob("*.md"))
LINK = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)\)")
sys.path.insert(0, str(DOCS))


def name(path: Path) -> str:
    return str(path.relative_to(DOCS))


def without_code(text: str) -> str:
    return re.sub(r"^```.*?^```|`[^`\n]+`", "", text, flags=re.M | re.S)


@pytest.mark.parametrize("page", [*PAGES, ROOT / "README.md", ROOT / "CONTRIBUTING.md"],
                         ids=lambda p: p.name if p.parent == ROOT else name(p))
def test_every_link_leads_somewhere_and_every_picture_has_a_text(page):
    for picture, text, target in LINK.findall(without_code(page.read_text("utf-8"))):
        assert not picture or len(text) > 20, f"{target} needs a text for those who cannot see it"
        if not re.match(r"(https?|mailto):|#", target):
            path = page.parent / target.split("#")[0].replace("%20", " ")
            assert path.exists(), target


@pytest.mark.parametrize("page", [p for p in PAGES if "```python" in p.read_text("utf-8")],
                         ids=name)
def test_the_examples_on_the_page_are_right(page):
    """Run every block of Python on a page, from top to bottom, and compare what it prints."""
    blocks = re.finditer(r"^```python\n(.*?)^```", page.read_text("utf-8"), re.M | re.S)
    known, runner = {}, doctest.DocTestRunner(optionflags=doctest.NORMALIZE_WHITESPACE)
    for block in blocks:
        line = page.read_text("utf-8")[:block.start(1)].count("\n")
        test = doctest.DocTestParser().get_doctest(block[1], known, name(page), str(page), line)
        assert test.examples, f"line {line}: an example starts with >>>"
        said = []
        runner.run(test, out=said.append, clear_globs=False)
        known = test.globs
        assert not said, "".join(said)


def test_the_drawings_are_up_to_date():
    """After a change, run python docs/drawings.py."""
    import drawings

    made = drawings.all_drawings()
    folder = DOCS / "images" / "methods"
    assert sorted(made) == sorted(p.name for p in folder.iterdir())
    for file, drawing in made.items():
        assert (folder / file).read_text("utf-8") == drawing, file


def test_every_picture_is_used_and_small():
    used = {(p.parent / target).resolve() for p in PAGES
            for picture, _, target in LINK.findall(without_code(p.read_text("utf-8"))) if picture}
    assert {p.resolve() for p in (DOCS / "images").rglob("*") if p.is_file()} == used
    assert [p.name for p in used if p.stat().st_size > 300_000] == []


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    build = pytest.importorskip("sphinx.cmd.build")
    pytest.importorskip("furo")
    pytest.importorskip("myst_parser")
    out = tmp_path_factory.mktemp("site")
    # -W: a warning, such as a page that is in no menu, is an error.
    assert build.main(["-q", "-W", "--keep-going", "-b", "html", str(DOCS), str(out)]) == 0
    return out


def test_the_site_builds_and_loads_nothing_from_other_servers(site):
    pages = [p for p in site.rglob("*.html")]
    assert len(pages) > 3
    for page in pages:
        text = page.read_text("utf-8")
        loaded = re.findall(r'<(?:script|img|iframe|source)[^>]+src="(https?:[^"]+)', text)
        loaded += [tag for tag in re.findall(r"<link[^>]+>", text)
                   if re.search(r'href="https?:', tag) and 'rel="canonical"' not in tag]
        assert loaded == [], page.name
    for style in site.rglob("*.css"):
        assert not re.search(r"(@import|url\()\s*[\"']?(https?:)?//", style.read_text("utf-8")), style


def test_the_generated_tables_are_up_to_date():
    """After a change, run python docs/generate.py."""
    import generate

    found = 0
    for page in PAGES:
        old = page.read_text("utf-8")
        assert generate.filled(old) == old, name(page)
        found += old.count("<!-- table: ")
    assert found >= 20


def test_every_field_of_a_project_is_described():
    import dataclasses

    import generate
    from pvviability import project

    page = (DOCS / "use" / "project-file.md").read_text("utf-8")
    classes = [c for c in vars(project).values() if dataclasses.is_dataclass(c)]
    assert len(classes) > 15
    for cls in classes:
        assert f"<!-- table: fields {cls.__name__} -->" in page, cls.__name__
        for field in dataclasses.fields(cls):
            label, note = generate.about(cls, field.name)
            assert label or note, f"{cls.__name__}.{field.name} needs a description"
            if field.default is None:
                assert note, f"{cls.__name__}.{field.name}: say what happens when it is empty"


def test_the_list_of_assumptions_has_every_number_that_a_project_starts_with():
    import dataclasses

    import generate
    from pvviability import project as p

    listed = {place for rows in generate.ASSUMPTIONS.values() for _, places, *_ in rows
              for place in places.split()}
    needed = {f"project:{cls.__name__}.{field.name}"
              for cls in (p.Panel, p.Losses, p.Inverter, p.Battery, p.Tariff, p.Finance, p.Uncertainty)
              for field in dataclasses.fields(cls)
              if type(field.default) in (int, float)}
    needed |= {"project:RoofPart.pitch_deg", "project:PANELS_PER_INVERTER_KW", "outlines:WALL_M"}
    # The seed changes nothing about a house. The other two do nothing until something is entered.
    assert needed - listed == {
        "project:Uncertainty.seed", "project:Finance.battery_cost", "project:Finance.loan_amount"}
    page = (DOCS / "develop" / "assumptions.md").read_text("utf-8")
    for group in generate.ASSUMPTIONS:
        assert f"<!-- table: assumptions {group} -->" in page, group


def test_the_folders_are_where_the_page_says():
    from pvviability.cli import default_cache_dir, default_data_dir

    page = (DOCS / "use" / "settings.md").read_text("utf-8")
    for label, folder in (("Projects", default_data_dir), ("Downloads", default_cache_dir)):
        home = [folder(system, {}).as_posix().replace(Path.home().as_posix(), "~")
                for system in ("linux", "darwin")]
        windows = folder("win32", {"LOCALAPPDATA": "%LOCALAPPDATA%"}).as_posix().replace("/", "\\")
        assert f"| {label} | `{home[0]}` | `{home[1]}` | `{windows}` |" in page


def test_the_numbers_in_the_text_are_those_of_the_code():
    """Formulas and tables that are written by hand, with the values that the code uses now."""
    from pvviability import outlines, project, verdict
    from pvviability.rules import load_rules

    rules, date = load_rules("SE"), "2027-01-01"
    f, u, solar, battery, share, limit = (
        project.Finance(None), project.Uncertainty(),
        *(rules.value(name, date) for name in ("solar_deduction_pct", "battery_deduction_pct",
                                               "deduction_cost_share_pct", "deduction_limit_per_person")))
    vat, free = 1 + rules.value("vat_pct", date) / 100, rules.value("export_tax_free_amount", date)
    worth, marginal = verdict.WORTH_IT_SHARE, verdict.MARGINAL_SHARE
    said = {
        "develop/methods/prices.md": [
            rf"= (\text{{spot}} + \text{{energy tax}}) \cdot {vat:g} + "
            r"\text{fee of the supplier} + \text{fee of the grid}",
            rf"= \text{{price on the bill}} + \text{{energy tax}} \cdot {vat:g} + "
            r"\text{fee of the grid}"],
        "develop/methods/verdict.md": [
            f"| Price of the installation | ±{u.cost_pct:g}% |",
            f"| Electricity use | ±{u.consumption_pct:g}% |",
            f"| Production | ±{u.production_pct:g}% |",
            f"| Growth of prices, for bought and for sold power | ±{u.price_growth_points:g} percentage",
            f"| At least {worth:.0%} | **Worth it** |",
            f"| {marginal:.0%} to {worth:.0%} | **Marginal** |",
            f"| Below {marginal:.0%} | **Not worth it** |"],
        "develop/methods/money.md": [
            f"**Bought electricity gets more expensive,** by {f.purchase_growth_pct:g}% a year",
            f"**Maintenance and new parts get more expensive,** by {f.cost_growth_pct:g}% a year",
            f"is {solar:g}% of labour and materials. These count as {share:g}% of a fixed price",
            f"at most {limit:,.0f} kr for each person", f"For a battery it is {battery:g}%",
            f"free of tax up to {free:,.0f} kr a year"],
        "develop/methods/map-data.md": [
            f"| {outlines.FLOOR_M:g} m for each level |", f"| Neither | {outlines.NEIGHBOUR_M:g} m |",
            f"walls of {outlines.WALL_M:g} m", f"never below {outlines.LEAST_WALL_M:g} m"],
        "use/guides/costs.md": [
            f"- {solar:g}% on solar panels and {battery:g}% on batteries",
            f"With a fixed price, {share:g}% of it counts",
            f"At most SEK {limit:,.0f} for each person and year",
            f"**Maintenance,** {f.maintenance_pct:g}% of the price each year",
            f"**A new inverter** after {f.inverter_replacement_year} years",
            f"It compares with **{f.discount_rate_pct:g}% a year**"],
        "use/result/money.md": [f"no tax to pay on that, up to SEK {free:,.0f} a year"],
        "use/result/verdict.md": [
            f"calculates {u.outcomes:,} possible futures",
            f"| **Worth it** | at least {worth:.0%} of the futures |",
            f"| **Marginal** | {100 * marginal:.0f} to {worth:.0%} |",
            f"| **Not worth it** | fewer than {marginal:.0%} |"]}
    missing = [(page, words) for page, all_words in said.items() for words in all_words
               if words not in (DOCS / page).read_text("utf-8")]
    assert missing == []


def test_the_notes_about_fields_and_limits_are_all_used():
    import generate
    from pvviability import project

    for key in (*generate.NOTES, *generate.RELATIVE):
        cls, field = key.split(".")
        assert field in getattr(project, cls).__dataclass_fields__, key


def test_every_option_of_the_commands_is_described():
    import generate

    page = (DOCS / "use" / "command-line.md").read_text("utf-8")
    for command, parser in generate.commands().items():
        assert f"<!-- table: options {command} -->" in page, command
        for action in generate.actions(parser):
            assert action.help, f"{command} {action.dest} needs a help text"


def test_every_module_is_in_the_list():
    page = (DOCS / "develop" / "python.md").read_text("utf-8")
    package = ROOT / "src" / "pvviability"
    for path in package.rglob("*.py"):
        module = path.relative_to(package).as_posix()
        assert module == "__init__.py" or f"[{module}]" in page, module


def imports(path: Path) -> set[tuple[str, bool]]:
    """Return the modules of the tool that a file imports, and whether it does so at the top."""
    tree, found = ast.parse(path.read_text("utf-8")), set()
    package = ROOT / "src" / "pvviability"
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level:
            folder = path.parents[node.level - 1].joinpath(*(node.module or "").split("."))
            for file in [folder.with_suffix(".py"), *(folder / f"{n.name}.py" for n in node.names)]:
                if file.exists():
                    found.add((file.relative_to(package).parts[0].removesuffix(".py"), node in tree.body))
    return found


def test_a_part_only_uses_the_parts_below_it():
    """The drawing and the table of the parts say so, and new code has to keep it true."""
    import generate

    place = {module: number for number, (_, _, modules) in enumerate(generate.PARTS)
             for module in modules}
    package = ROOT / "src" / "pvviability"
    files = [p for p in package.rglob("*.py") if p.name != "__init__.py" or p.parent != package]
    assert set(place) == {p.relative_to(package).parts[0].removesuffix(".py") for p in files}
    upward = set()
    for path in files:
        module = path.relative_to(package).parts[0].removesuffix(".py")
        for used, at_top in imports(path):
            if place[used] > place[module]:
                assert not at_top, f"{module} is below {used}"
                upward.add((module, used))
    # The checks of a project use the house. They import it only when they run.
    assert upward == {("project", used) for used in ("house", "layout", "shading")}


def follow(diff: str, folder: Path) -> None:
    """Make the changes of a diff. Each part has to fit at exactly one place."""
    for file in re.split(r"^--- .*\n", diff, flags=re.M)[1:]:
        name, _, rest = file.partition("\n")
        path = folder / name.removeprefix("+++ b/")
        text = path.read_text("utf-8")
        for part in re.split(r"^@@.*\n", rest, flags=re.M)[1:]:
            lines = part.splitlines()
            old, new = ("\n".join(line[1:] for line in lines if line[:1] in ("", " ", sign))
                        for sign in "-+")
            assert text.count(old) == 1, f"The page does not fit {path.name} any more:\n{old}"
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8")


def made(diff: str, folder: Path) -> bool:
    """Return whether a folder already has the changes of a diff."""
    name = re.search(r"^\+\+\+ b/(.*)", diff, re.M)[1]
    new = re.findall(r"^\+(?!\+\+)(.*\S.*)", diff, re.M)
    return bool(new) and set(new) <= set((folder / name).read_text("utf-8").splitlines())


def test_the_change_on_the_page_is_noticed_when_it_is_made(tmp_path):
    """Whoever has followed the page runs all tests, and has to see that nothing is broken."""
    page = (DOCS / "develop" / "first-change.md").read_text("utf-8")
    first = re.search(r"^```diff\n(.*?)^```", page, re.M | re.S)[1]
    shutil.copytree(ROOT / "tests", tmp_path / "tests",
                    ignore=shutil.ignore_patterns("__pycache__", "browser"))
    if made(first, ROOT):
        pytest.skip("The change on the page is already made here.")
    assert not made(first, tmp_path)
    follow(first, tmp_path)
    assert made(first, tmp_path)


def test_the_first_change_works_as_the_page_says(tmp_path):
    """Follow the page step by step in copies of the project, and count the tests that fail."""
    page = (DOCS / "develop" / "first-change.md").read_text("utf-8")
    diffs = re.findall(r"^```diff\n(.*?)^```", page, re.M | re.S)
    if made(diffs[0], ROOT):
        pytest.skip("The change on the page is already made here, by somebody who follows it.")
    failing = [1, 4, 1, 0]  # after each step
    assert len(diffs) == len(failing)
    runs = []
    for step in range(1, len(diffs) + 1):
        folder = tmp_path / str(step)
        for part in ("src", "tests"):
            shutil.copytree(ROOT / part, folder / part,
                            ignore=shutil.ignore_patterns("__pycache__", "browser"))
        for diff in diffs[:step]:
            follow(diff, folder)
        runs.append(subprocess.Popen(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", folder,
             "tests/test_report_and_inputs.py"], cwd=folder, text=True, encoding="utf-8",
            env=os.environ | {"PYTHONPATH": str(folder / "src"), "PYTHONIOENCODING": "utf-8",
                              "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"},
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT))
    for step, (run, count) in enumerate(zip(runs, failing), 1):
        said = run.communicate()[0]
        assert ("passed" in said) and said.count("\nFAILED ") == count, f"step {step}:\n{said}"
        if step == 1:
            assert "KeyError: 'peak'" in said
        if step == 2:
            assert said.count("KeyError: 'number_peak'") >= 3
