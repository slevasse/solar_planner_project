# PV viability estimator: design and plan for the documentation

31 December 2026. Approved by the owner on the same day.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task by task. Steps use checkboxes for tracking.

**Goal:** Full documentation in English, in two parts. The first lets anybody use the tool. The second explains how it works, well enough for a newcomer to start contributing and for a programmer to keep it up to date. Neither can quietly become wrong.

**Spec:** Part 1 of this document, and OS-3, OS-5, OS-7, UX-6 and UX-7 in the [requirements](PV%20viability%20estimator%20requirements%20specification.md).

# Part 1: design

## What we want

- A homeowner without solar knowledge gets from the front page to a first verdict, and understands how far to trust it.
- Every input field, every command option and every function meant for others is described.
- A programmer who has never seen the code can make a first change, with tests, on the first day, and can find where any later change belongs.
- Every method that calculates something is explained: the idea in words, a drawing where it helps, the formula, an example with numbers that can be followed by hand, the assumptions, and the place in the code.
- A programmer who takes over the tool knows what has to be updated regularly, when, and how.
- When the tool changes, the documentation changes with it, or a test fails.

**Not included:** Swedish (decision of the owner, for now), videos, one site per version, and help inside the app beyond a link. The plans, the requirements and the logbook are project records and stay outside the manual.

## Pages

### Part 1: using the tool

For homeowners first. It needs no knowledge of solar power or programming.

| Section | Pages |
| --- | --- |
| Front page | What the tool does, what it does not do, a picture, and the way into both parts |
| Get started | Install. Your first result, with an example house |
| Guides | Draw the house. Place the panels. Trees, buildings and forests. Hills and mountains. Electricity use and meter files. Prices and contracts. Batteries. Costs, loans and tax deduction. Compare designs. Save and share. Print a report |
| Understand the result | The verdict. Energy and shade. Money. How certain it is. What is not counted. Words explained |
| Look things up | Project file. Command line. Settings and folders. Files that can be read and written |
| Help | Common problems. Your data and privacy |

### Part 2: how the tool works

For programmers, and for anybody who wants to check the method. It needs some Python, but no knowledge of solar power.

| Section | Pages |
| --- | --- |
| Start contributing | Set up the project. A tour of the code. Your first change, from an idea to a pull request. Rules and style |
| How it is built | The parts and what each may use. What happens when the user presses **Calculate**. How the interface works, with its steps, stored values and background work. The map editor and the 3D view, between Python and the browser. Data from the internet, and what is stored. Project files, and how old ones are read |
| How it calculates | One page for every group of methods in the table below |
| Make common changes | Each as a list of steps with a real example from the history: a new input field, tax rule, country, language, kind of obstacle, data source, plot, and method of calculation |
| Keep it up to date | What to do and when: tax rules every year, price years, new versions of the packages, a data source that changes or disappears, the placeholder values, renewing the pictures. How to make a release |
| Tests | What each kind of test is for, how to run them, how to test without internet, the checks against PVGIS, and what to do when one fails |
| Python reference | The functions meant for others, with examples, and a short list of every module |
| Why it is like this | The most important decisions, with links to the logbook. Known weak points, and good first tasks |

### The methods, and the example for each

Every page has the same order: the question, the idea, a drawing, the formula, the example, what is assumed, how well it is checked, and where it is in the code.

| Page | Methods | Example with numbers |
| --- | --- | --- |
| Places and directions | Metres from latitude and longitude, compass directions, pitch, where every panel lies | The four corners of one panel on a roof with a pitch of 30° |
| The sun | Its position, sunrise, local time | The sun in Stockholm at noon on 21 June and 21 December |
| Light on a panel | Direct light, sky light (Muneer), light from the ground | One hour of sunlight on a roof to the south, added up from its three parts |
| **Shade on the panels** | A ray from six points on every panel to the sun. How a ray hits a box, a tree, a free form, a house part and a row of panels. How shade counts for sky light | A box of 5 m at 6 m from a panel: from which height of the sun is the panel lit? The same for a tree. Then one hour with two of six points in shade |
| **Shadows in the drawings** | How a shape is moved along the sunrays to the ground, how a shadow follows uneven ground, and why the map, the 3D view and the calculation agree | A pole of 5 m with the sun at 30°: the tip of its shadow lies 8.7 m away. The same on ground that falls 10%. Then all corners of a box |
| **Hills and mountains** | Heights from Copernicus, the horizon in 48 directions, the curve of the earth, sunrise over a mountain, shade in the landscape | A mountain 1000 m higher at 10 km, with and without the curve of the earth |
| The ground | The slope at the house, the real ground farther out, where objects stand | A house on ground that falls 10% |
| **Light through forests** | The way through the trees, fading with distance, zones of the shadow, clearings | A ray that goes 7 m through trees in leaf, and one through two forests |
| The house and its roofs | House parts between planes, faces, which panels fit | How many panels fit on one hipped face |
| From light to electricity | Reflection, temperature, weak light, losses, inverter limit, ageing | One sunny hour for one panel, from light to the grid, with the loss at each step |
| Shaded strings | The current that gives most power, panels that are skipped, optimisers, energy of each panel | Four panels with one in shade: with and without optimisers |
| Electricity use | A typical house, meter files, heating, electric car and heat pump | One winter day of a house with electric heating |
| Battery | Sun first, then battery, then grid. Charging when power is cheap. Wear | One day, hour by hour, with both strategies |
| Prices and the yearly value | What saved and sold power is worth, market prices of several years, peak fees | One kWh used and one kWh sold, with every fee and tax |
| Money | Cash flow, net present value, return, payback, loan, tax deduction | A small installation over five years, in a table |
| Uncertainty and the verdict | Lowest and highest cases, a thousand futures, spread between years | Five drawn futures and the verdict that follows |
| Buildings and forests from OpenStreetMap | Which outlines are used, how heights are guessed, how doubles are found | One building without a height |

The texts in the present guides are kept where they are right, and moved into these pages. The README becomes a short front page with links. `CONTRIBUTING.md` stays, because GitHub looks for it there, and points to part 2.

## Approaches

**Where it is read**

- **A website on GitHub Pages, built from Markdown in the repository. Proposed.** It has search, a menu, and formulas and drawings that show properly. The owner has to switch Pages on once.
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
- **Every example of a calculation is a small piece of Python on the page.** It calculates the answer step by step, as by hand, and then compares it with the function in the tool. The tests run it. If the method changes, the page fails until it is updated.
- **Drawings of methods come from code**, with the same numbers as the example.
- **Every module is named** in the tour of the code. A test fails when a new one is not.
- **A rule for contributors:** a change to a method, a field or an option includes its page. The tests catch most cases, and the checklist for pull requests names the rest.
- **Built for every change** on GitHub, and published only from `main`.

## Style

Short pages with one subject each. Say what to do first, then why. Words from the interface in bold and exactly as in the app. Every technical word is explained where it first appears or linked to **Words explained**. All pictures have a text for people who cannot see them. No private address or place in any picture: only the example projects, in Stockholm and at 45.51, 6.92.

The pages say openly that the comparison with PVGIS has not been done yet, and that results are an estimate and not financial advice.

# Part 2: plan

**Architecture:** `docs/` holds the pages and `conf.py`. `docs/generate.py` writes the reference tables from the code while the site is built. `docs/screenshots.py` starts the app with the example projects and takes the pictures with Playwright. Diagrams of the structure are SVG files, and drawings of methods are made by `docs/drawings.py`. The examples of the methods are Python blocks in the pages, which `tests/test_docs.py` runs.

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
3. A formula or an example differs from the code. Each names the function it describes, the example is compared with it by a test, and the reviewer compares the formula.
4. A programmer who has not seen the code follows "Your first change" word for word, and gets a tested change.
5. Old links to `docs/user-guide.md` and `docs/calculations.md`, from the README, the app or elsewhere, must still lead somewhere.
6. The site is opened on a phone, with the keyboard only, and in dark mode.

## Tasks

### Task 1: the site and its checks

**Files:** create `docs/conf.py`, `docs/index.md`, `docs/use/` and `docs/develop/` with an `index.md` per section, `docs/_static/`, `.github/workflows/docs.yml`, `tests/test_docs.py`. Change `pyproject.toml`, `uv.lock`, `tools/check_licences.py`.

- [x] `test_docs.py`: every page is in a menu, every link between files leads to a file, and no page loads anything from another server. Watch it fail.
- [x] Set up Sphinx. `python -m sphinx -W -b html docs build/docs` must end without a warning. The script for formulas is stored in `docs/_static/`, with its licence.
- [x] A test runs every Python block that is marked as an example, page by page, without internet.
- [x] The workflow builds the site for every change, and publishes it from `main` only.
- [x] Add the requirements:
  - **OS-8 (Must):** The documentation has one part for users, and one part that explains how the tool works, enough for a newcomer to start contributing and for a programmer to keep the tool up to date.
  - **OS-9 (Must):** Every method of calculation is explained with its idea, formula, assumptions and an example with numbers. The examples are compared with the tool by tests.
  - **OS-10 (Must):** The reference for the project file, the command line and Python is generated from the code.

### Task 2: the reference, generated

**Files:** create `docs/generate.py` and its pages. Extend `tests/test_docs.py`.

- [x] Tests: every field of every class in `project.py` is in the table, with its unit, normal value and limits. Every option of the five commands is on the page. A field without a description fails, by name.
- [x] The labels come from `texts_en.json`, the normal values from the classes, and the limits from the checks in `project.py`, recorded while they run.
- [x] Choose the functions meant for others: `load_project`, `save_project`, `check_project`, `simulate_production`, `analyse`, `report_html` and the data sources. Give each a full description. The page says that everything else can change without notice.
- [x] Three Python examples, run by a test with stored data: production of a project, a verdict, and comparing ten directions.

### Task 3: methods of light and shade

**Files:** create `docs/develop/methods/`, `docs/drawings.py`.

- [x] Write **Shadows in the drawings** first, with its drawings and examples. It sets the pattern for all other pages. Show it to the owner before going on.
- [x] Places and directions, the sun, light on a panel, shade on the panels, hills and mountains, the ground, light through forests, the house and its roofs.
- [x] Each example is first worked out without the tool, and then compared with it. A difference is examined, never adjusted away. It may be a fault in the tool.

### Task 4: methods of electricity and money

- [x] From light to electricity, shaded strings, electricity use, battery, prices and the yearly value, money, uncertainty and the verdict, buildings and forests from OpenStreetMap. The same rules as in task 3.
- [x] One list of all assumptions: the value, where it comes from, how much it matters, and where it stands in the code.
- [x] `docs/calculations.md` stays as a short page that leads to the new ones.

### Task 5: start contributing and how it is built

- [x] The parts and the data between them, and what happens after **Calculate**, each with a diagram. A test compares the diagram of the parts with what the modules really import.
- [x] The interface, the map editor and the 3D view, stored data, and old project files.
- [x] Your first change: a complete small example, from a failing test to a pull request. Follow it in a fresh copy of the project, and fix what does not work.
- [x] Add a description to the functions without one where the name does not say enough. At the moment, 140 of the 405 that other modules can use have none.

### Task 6: make common changes, and keep it up to date

- [x] Every list of steps names its files and tests. Try the lists for a tax rule, an input field and an obstacle in a copy.
- [x] A calendar of what has to be updated, with the command or file for each, and what happens if it is forgotten.
- [x] How to make a release, from the release checklist. Tests, the known weak points, and good first tasks from the open findings in the logbook.

### Task 7: pictures and the guides for users

**Files:** create `docs/screenshots.py`, `docs/images/`.

- [x] The script opens the example projects with stored terrain, sunlight and made-up prices, and takes about 20 pictures at one size. It needs no internet, except for the map background, which comes from OpenStreetMap and is credited in the picture. Look at every picture.
- [x] A test: every picture in a page exists, is used, has a text, and is smaller than 300 kB.
- [x] Move and complete the present user guide. "Your first result" uses `examples/stockholm_l_house.json`, and a test compares its figures with the tool.
- [x] A test: every page and every step of the app has a guide that names it as the app does.
- [x] `docs/user-guide.md` stays as a short page that leads to the new ones.

### Task 8: understand the result, help, the README and the app

- [x] One worked example runs through all pages of **Understand the result**, with its figures checked by the same test.
- [x] The words explained come from the texts in the app, so both say the same.
- [x] Common problems: from the error texts in the app and the open findings in the logbook that a user can meet, each with a way around.
- [x] Shorten the README and `CONTRIBUTING.md`, and link to the site from **Help and sources** in the app.
- [x] Update the status document, the logbook and the release checklist.

### Task 9: checks and independent review

- [ ] The whole test suite, the site build without warnings, and the points under "Review focus".
- [ ] One independent review of the whole branch. The reviewer gets only the documentation at first, follows "Your first change" as a newcomer, and says what was unclear. After that, the reviewer compares every formula with the code.
- [ ] Fix what matters, and note the rest.

## What the owner has to do

- Switch on GitHub Pages: Settings, Pages, Source "GitHub Actions". Only after `documentation` is merged.
- Say whether the new section "Run webapp from python" in the README should be kept. Its content would be part of "Install".
- Look at the first finished page of a method, about shadows, and say whether the level is right (task 3).
- Later, before the release: let a programmer who does not know the tool try "Your first change". This is the real test of part 2.
