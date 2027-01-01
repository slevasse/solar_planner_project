"""Settings for the documentation site: python -m sphinx -W -b html docs build/docs"""

import re
from pathlib import Path, PurePosixPath
from posixpath import normpath

project = "PV viability estimator"
author = "the contributors"
project_copyright = "the contributors, AGPL-3.0"
html_title = project

extensions = ["myst_parser", "sphinx.ext.autodoc"]
autodoc_typehints = "none"
autodoc_preserve_defaults = True
myst_enable_extensions = ["dollarmath", "colon_fence"]
myst_heading_anchors = 3
exclude_patterns = ["_static/mathjax/LICENSE", "release-checklist.md"]  # a record of the project

html_theme = "furo"
html_static_path = ["_static"]
html_css_files = ["changes.css"]
# Stored here, so that the site loads nothing from other servers.
mathjax_path = "mathjax/tex-svg.js"
extensions.append("sphinx.ext.mathjax")

REPOSITORY = "https://github.com/slevasse/solar_planner_project/blob/main/"
OUTSIDE = re.compile(r"\]\(((?:\.\./)+[^)\s]+)\)")


def link_to_repository(app, page, source):
    """Let a link to a file outside docs/, or to a page left out, lead to GitHub."""
    def replaced(found):
        path = normpath(str(PurePosixPath("docs", page).parent / found[1]))
        inside = path.startswith("docs/") and path.removeprefix("docs/") not in exclude_patterns
        return found[0] if inside else f"]({REPOSITORY}{path})"

    source[0] = OUTSIDE.sub(replaced, source[0])


def setup(app):
    app.connect("source-read", link_to_repository)
