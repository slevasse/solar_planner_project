# Tests and tools

## Running the tests

```
python -m pytest tests/test_shading.py       # one file, a few seconds
python -m pytest -k forest                   # every test with "forest" in its name
python -m pytest                             # everything, about three minutes
```

With `python -m pip install pytest-xdist`, `python -m pytest -n 4` takes about one minute. Do not use more workers than half of your processor cores. Five files have tests with a time limit, such as "the 3D view answers within half a second", and these fail on a busy computer. If a test about time fails, run it alone before you look for a mistake.

Some tests are skipped when something is missing: the browser tests without a browser, the site of the documentation without its packages, and the comparison with PVGIS as long as there is no recorded data.

## What each kind of test is for

| Kind | Where | What it protects |
| --- | --- | --- |
| Known answers | Most files, such as `test_irradiance.py` and `test_economics.py` | One method, against an answer worked out without the tool: by hand, from a law, or from an independent spreadsheet |
| Ways that must agree | `test_site_map.py`, `test_forest.py` | The same shade from the calculation, the map and the 3D view, at thousands of points |
| Balance | `test_balance.py` | No energy appears or disappears in any hour |
| The interface | `test_app.py` | Every page opens and does what it says, without a browser |
| The browser | `tests/browser/` | What needs a mouse: the map and the 3D view |
| Texts | `test_words_and_charts.py` | Every text exists in every language, and every key in the code exists |
| Documentation | `test_docs.py` | Examples, tables, links, drawings, the parts of the tool, and [Your first change](first-change.md) |
| Guides | `test_guides.py` | The figures, steps and names of buttons in the guides for users |
| Against PVGIS | `tests/validation/` | The whole production model, against an independent one |

## Rules for tests

- **No internet.** Every class that downloads takes the function for it as an argument, so a test can give it a made-up answer. `Weather` in `test_verdict.py` is two years without clouds, and `valley()` in `conftest.py` is a real valley, stored with the tests.
- **No real market prices** and no private places.
- **An answer from somewhere else.** A test that repeats the formula of the code finds nothing. Neither does a number that was copied from the output.
- **Watch it fail.** Before you trust a new test, see it fail for the right reason.
- **No dates that pass.** Work with `Project.price_year` or a fixed `today`, not with "last year".

## When a test fails

1. Run it alone. If it passes, it was probably about time.
2. Read the last line that starts with `E`. Many tests say there what to do.
3. Was the change that broke it intended? Then change the test, and say why in the pull request. If not, the mistake is in your change.
4. **Never make a limit wider.** If a limit of accuracy fails, find out which hour, place or object is wrong.

## In the browser

```
python -m pip install -e ".[browser]"
python -m playwright install chromium
python -m pytest tests/browser
```

`PVVIABILITY_BROWSER=firefox` uses Firefox, after `python -m playwright install firefox`.

## Against PVGIS

The production is to be compared with PVGIS for five sites and seven directions, with and without terrain. The data has not been recorded yet, because PVGIS was unavailable, so **the results are not validated**, and these tests are skipped.

```
python validation/record_pvgis.py    # download the reference data once
python validation/compare.py         # show the differences
python -m pytest tests/validation    # check them against the limits
```

## The documentation

```
python -m pip install -e ".[docs]"
python docs/generate.py                              # tables, from the code
python docs/drawings.py                              # drawings, from the code
python docs/screenshots.py                           # pictures of the interface. Needs the extra "browser"
python -m sphinx -W -b html docs build/docs          # the site, in build/docs/index.html
```

**The pictures and figures in the guides** come from one example house. Its sunlight and terrain are stored in `docs/data/`, so nothing is downloaded. `test_guides.py` compares every amount in the guides with the tool, follows [Your first result](../use/first-result.md) step by step, and checks that buttons have the names that the guides use. The pictures are not compared by a test, because every computer draws a little differently. So run the script when a page of the interface changes, and look at each picture.

Python blocks that start with `>>>` are run by the tests, from the top of a page to the bottom. Blocks that only show something are marked `py` instead of `python`.

## Other tools

| Command | What for |
| --- | --- |
| `python tools/check_licences.py` | Checks that every package may be used with AGPL-3.0. Run it after adding one, in an environment with nothing else in it |
| `uv lock` | Notes the exact versions for the start scripts and the container, after a change of the packages in `pyproject.toml` |
| `python validation/make_economics_sheet.py` | Writes the spreadsheet that the money is checked against |
| `tools/build_….py` | Made the household and the pattern of prices from open data. Only needed to renew them |

## What GitHub runs

For every push and pull request, [tests.yml](../../.github/workflows/tests.yml) runs the tests on Linux, Windows and macOS with two versions of Python, the browser tests in Chromium and Firefox, the check of licences, the three start scripts and the container. [docs.yml](../../.github/workflows/docs.yml) builds this site. From the branch `main`, it is also published.
