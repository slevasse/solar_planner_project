"""The documentation: its links, its examples and its drawings (OS-8 to OS-10)."""

import doctest
import re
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
    return re.sub(r"^```.*?^```", "", text, flags=re.M | re.S)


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


def test_every_picture_is_used():
    used = {(p.parent / target).resolve() for p in PAGES
            for picture, _, target in LINK.findall(p.read_text("utf-8")) if picture}
    assert {p.resolve() for p in (DOCS / "images").rglob("*") if p.is_file()} == used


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
