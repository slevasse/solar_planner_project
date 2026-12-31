# PV viability estimator: design and plan for the documentation

31 December 2026. Waiting for approval by the owner.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task by task. Steps use checkboxes for tracking.

**Goal:** Full documentation in English that a homeowner, a user of the command line and a developer can each use without help, and that cannot quietly become wrong.

**Spec:** Part 1 of this document, and OS-3, OS-5, OS-7, UX-6 and UX-7 in the [requirements](PV%20viability%20estimator%20requirements%20specification.md).

# Part 1: design

## What we want

- A homeowner without solar knowledge gets from the front page to a first verdict, and understands how far to trust it.
- Every input field, every command option and every function meant for others is described.
- The formulas, sources, assumptions and limits stand in one place, so that somebody else can check them.
- When the tool changes, the documentation changes with it, or a test fails.

**Not included:** Swedish (decision of the owner, for now), videos, one site per version, and help inside the app beyond a link. The plans, the requirements and the logbook are project records and stay outside the manual.

## Pages

| Part | Pages |
| --- | --- |
| Front page | What the tool does, what it does not do, a picture, and where to start |
| 1. Get started | Install. Your first result, with an example house |
| 2. Guides | Draw the house. Place the panels. Trees, buildings and forests. Hills and mountains. Electricity use and meter files. Prices and contracts. Batteries. Costs, loans and tax deduction. Compare designs. Save and share. Print a report |
| 3. Understand the result | The verdict. Energy and shade. Money. How certain it is. What is not counted. Words explained |
| 4. How it calculates | Overview. Sun and shade. Panels and inverter. Use and battery. Prices. Money. Uncertainty. Data sources. How it is checked |
| 5. Reference | Project file. Command line. Python. Settings and folders. Files that can be read and written |
| 6. For developers | How the parts work together. Tests. Add a country, a language, an obstacle or a data source. This documentation |
| Help | Common problems. Your data and privacy |

The texts in the present guides are kept where they are right, and moved into these pages. The README becomes a short front page with links. `CONTRIBUTING.md` stays, because GitHub looks for it there, and points to part 6.

## Approaches

**Where it is read**

- **A website on GitHub Pages, built from Markdown in the repository. Proposed.** It has search and a menu. The owner has to switch Pages on once.
- Only Markdown files: nothing to build, but no search, and hard to find the way in for people who do not know GitHub.
- Inside the app: works offline, but cannot be read before installing.

**What builds it.** Two were tried on the present guides on 31 December 2026:

| Tool | Found |
| --- | --- |
| **Sphinx 9.2 with Furo and MyST. Proposed** | Shows the guides correctly. Side menu and search. Reads the Python descriptions itself. Reports links to missing pages, and can fail the build on them. No fonts from outside. Formulas load a script from outside unless it is stored with the site |
| Zensical 0.1.8 | Quick and good-looking, but very young. It broke a list in the user guide apart, and loads fonts from Google |
| Material for MkDocs | Not tried. Its makers announced support only until November 2026, and recommend Zensical |

All packages are only needed to build the documentation, not to use the tool. Sphinx 9.2 needs Python 3.13.

## How it stays right

- **Generated from the code:** the tables of the project file, the options of the command line and the Python reference.
- **Screenshots by a script** from the example projects, with stored data. One command renews all of them.
- **Checked by tests:** commands and Python examples in the pages run. Every input field, option and page of the app is mentioned. Links between pages work.
- **Built for every change** on GitHub, and published only from `main`.

## Style

Short pages with one subject each. Say what to do first, then why. Words from the interface in bold and exactly as in the app. Every technical word is explained where it first appears or linked to **Words explained**. All pictures have a text for people who cannot see them. No private address or place in any picture: only the example projects, in Stockholm and at 45.51, 6.92.

The pages say openly that the comparison with PVGIS has not been done yet, and that results are an estimate and not financial advice.

# Part 2: plan

**Architecture:** `docs/` holds the pages and `conf.py`. `docs/generate.py` writes the reference tables from the code while the site is built. `docs/screenshots.py` starts the app with the example projects and takes the pictures with Playwright. Diagrams are SVG files.

**Tech stack:** a new extra `docs` in `pyproject.toml`: `sphinx`, `furo`, `myst-parser`. Playwright from the extra `browser`.

## Global constraints

- Branch `documentation`, which starts from `step-6`. Nothing here changes a result of the tool.
- Decisions and findings go in the [logbook](LOGBOOK.md). A fault found in the tool while writing is noted there. It gets its own commit with a test if it is small, and otherwise waits for the owner.
- What a page says about the tool is tried in the tool, or read in the code, before it is written.
- The built site loads nothing from other servers.
- No market prices in examples or pictures that would give away real price lists (OS-6). Pictures show results, not tables of prices.
- Tests need no internet. All new packages pass `tools/check_licences.py`.
- The README section that the owner has not committed is left alone until the owner says what to do with it.

## Review focus

1. A homeowner follows "Your first result" word for word on a clean computer, and gets the figures on the page.
2. A field, option or page is added to the tool without documentation: a test must fail and name it.
3. A formula on a page differs from the code. Each formula names the function it describes, and a reviewer compares them.
4. Old links to `docs/user-guide.md` and `docs/calculations.md`, from the README, the app or elsewhere, must still lead somewhere.
5. The site is opened on a phone, with the keyboard only, and in dark mode.

## Tasks

### Task 1: the site and its checks

**Files:** create `docs/conf.py`, `docs/index.md`, one `index.md` per part, `docs/_static/`, `.github/workflows/docs.yml`, `tests/test_docs.py`. Change `pyproject.toml`, `uv.lock`, `tools/check_licences.py`.

- [ ] `test_docs.py`: every page is in a menu, every link between files leads to a file, and no page loads anything from another server. Watch it fail.
- [ ] Set up Sphinx with the parts above. `python -m sphinx -W -b html docs build/docs` must end without a warning. The script for formulas is stored in `docs/_static/`, with its licence.
- [ ] The workflow builds the site for every change, and publishes it from `main` only.
- [ ] Add the requirement OS-8: "The documentation is a website built from the repository. Its reference is generated from the code, and its examples are tested."

### Task 2: the reference, generated

**Files:** create `docs/generate.py`, `docs/reference/*.md`. Extend `tests/test_docs.py`.

- [ ] Tests: every field of every class in `project.py` is in the table, with its unit, normal value and limits. Every option of the five commands is on the page. A field without a description fails, by name.
- [ ] The labels come from `texts_en.json`, the normal values from the classes, and the limits from the checks in `project.py`, recorded while they run.
- [ ] Choose the functions meant for others: `load_project`, `save_project`, `check_project`, `simulate_production`, `analyse`, `report_html` and the data sources. Give each a full description. The page says that everything else can change without notice.
- [ ] Three Python examples, run by a test with stored data: production of a project, a verdict, and comparing ten directions.

### Task 3: pictures

**Files:** create `docs/screenshots.py`, `docs/images/`.

- [ ] The script opens the example projects with stored terrain, sunlight and made-up prices, and takes about 20 pictures at one size. It needs no internet, except for the map background, which comes from OpenStreetMap and is credited in the picture.
- [ ] A test: every picture in a page exists, is used, has a text, and is smaller than 300 kB.
- [ ] Look at every picture.

### Task 4: get started and the guides (parts 1 and 2)

- [ ] Move and complete the present user guide. "Your first result" uses `examples/stockholm_l_house.json`, and a test compares its figures with the tool.
- [ ] A test: every page and every step of the app has a guide that names it as the app does.
- [ ] `docs/user-guide.md` stays as a short page that leads to the new ones.

### Task 5: understand the result, and help (part 3)

- [ ] One worked example runs through all pages of this part, with its figures checked by the same test as in task 4.
- [ ] The words explained come from the texts in the app, so both say the same.
- [ ] Common problems: from the error texts in the app and the open findings in the logbook that a user can meet, each with a way around.

### Task 6: how it calculates (part 4)

- [ ] Turn the present text into the nine pages, with the formula, the meaning and unit of each letter, the source, the assumption and the function in the code.
- [ ] For five formulas, a test calculates the example on the page and compares it with the tool: light on a tilted panel, temperature, light through a forest, net present value and payback.
- [ ] The list of assumptions gives the value, where it comes from and how much it matters.

### Task 7: for developers, the README and the app (part 6)

- [ ] A diagram of the parts and the data between them, and what happens when the user presses **Calculate**.
- [ ] Shorten the README, and move its project file and options to part 5. Link to the site from **Help and sources** in the app.
- [ ] Update the status document, the logbook and the release checklist.

### Task 8: checks and independent review

- [ ] The whole test suite, the site build without warnings, and the points under "Review focus".
- [ ] One independent review of the whole branch, as in the steps before. Fix what matters, and note the rest.

## What the owner has to do

- Switch on GitHub Pages: Settings, Pages, Source "GitHub Actions". Only after `documentation` is merged.
- Say whether the new section "Run webapp from python" in the README should be kept. Its content would be part of "Install".
