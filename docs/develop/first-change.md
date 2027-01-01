# Your first change

This page goes through one small change from the beginning to a pull request. You need [Git](https://git-scm.com), Python 3.12 or later, and an account on GitHub for the last step.

**The change:** for a project without money, the result shows six numbers, such as the production of a year. We add a seventh: **the highest power in an hour**. That tells whether the inverter ever works at its limit.

It is an exercise, and not part of the tool. A test of the project applies the changes on this page to a copy and runs them, so the steps work with the version that you have.

## 1. Get the project

Make a fork on [GitHub](https://github.com/slevasse/solar_planner_project), then:

```
git clone https://github.com/YOUR-NAME/solar_planner_project.git
cd solar_planner_project
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -e ".[app,test]"
git switch -c highest-power
```

With `-e`, Python uses the files in this folder. What you change works at once, without installing again.

Try whether everything works before you change something:

```
python -m pytest tests/test_report_and_inputs.py
```

It should end with `passed` after a few seconds. All tests together take about four minutes. `python -m pip install pytest-xdist` and then `python -m pytest -n 4` makes that one minute.

## 2. Find the place

Start the tool with `pvviability app`, open `examples/stockholm.json` with **Open a project file**, choose **How much energy?** and press **Calculate**. Then look for something nearby that you can see. Next to where our number should be, it says "Share that becomes electricity".

**Texts are the best way into the code.** Search for that sentence:

```
git grep -n "Share that becomes electricity"
```

Besides this page, it is in `src/pvviability/data/texts_en.json`, with the name `number_conversion`. Now search for `conversion` in the Python files:

```
git grep -n "conversion" -- "src/*.py" "tests/*.py"
```

This leads to `energy_numbers()` in [figures.py](../../src/pvviability/figures.py), and to its test in [test_report_and_inputs.py](../../tests/test_report_and_inputs.py). The function gets a `Simulated`, the result of a calculation, and returns every number as text. If you want to know what else is in there, see [The parts and the data](architecture.md#what-happens-after-calculate).

## 3. Write a test that fails

What should the number be? We need a case where we know the answer without the tool. An inverter of 2.5 kW, with panels of 8.8 kW on a clear day, gives exactly 2.5 kW.

In these blocks, lines with `+` are new, and lines with `-` go away:

```diff
--- a/tests/test_report_and_inputs.py
+++ b/tests/test_report_and_inputs.py
@@ -13,7 +13,7 @@
 from pvviability.layout import suggest_rows  # noqa: E402
 from pvviability.places import likely_zone  # noqa: E402
 from pvviability.project import (  # noqa: E402
-    Battery, Building, Finance, PeakFee, ProjectError, Shape, Tree)
+    Battery, Building, Finance, Inverter, PeakFee, ProjectError, Shape, Tree)
 from pvviability.report import report_html  # noqa: E402
 from pvviability.weather import HorizonData  # noqa: E402
 from pvviability.words import texts, translate  # noqa: E402
@@ -183,6 +183,12 @@
     assert numbers["after_shade"] == f"{received['shaded']:,.0f}\u00a0kWh"
 
 
+def test_the_highest_power_is_that_of_the_inverter_on_a_clear_day():
+    small = replace(PROJECT, goal="energy", inverter=Inverter(ac_rating_kw=2.5))
+    done = simulate_production(small, Sources(Weather()), (2021, 2022))
+    assert energy_numbers(done)["peak"] == "2.5\u00a0kW"
+
+
 def test_energy_chart_shows_received_and_delivered(energy):
     figure, table = energy_chart(energy)
     assert len(table) == 12 and len(figure.data) == 2
```

`PROJECT` and `Weather` are already in the test files: a house in Stockholm, and two years without clouds. No test may use the internet. `\u00a0` is a space where no new line can begin.

Run the file again. One test fails, with `KeyError: 'peak'`. **That is what we want.** A test that passes before the change does not test the change.

## 4. Make it pass

The production is one value for each hour, in kWh. 2.5 kWh in one hour are 2.5 kW on average, so the highest value is the number we want:

```diff
--- a/src/pvviability/figures.py
+++ b/src/pvviability/figures.py
@@ -11,7 +11,7 @@
 GROUPS = {"tab_energy": ("production", "per_kwp", "shade", "self", "covered", "saving"),
           "tab_money": ("cost", "npv", "payback", "payback_interest", "irr", "lcoe", "battery")}
 ALIKE = 0.02  # panels that differ by less, compared with the average panel, count as the same
-ENERGY = ("received", "received_m2", "after_shade", "production", "per_kwp", "conversion")
+ENERGY = ("received", "received_m2", "after_shade", "production", "per_kwp", "conversion", "peak")
 
 
 def key_numbers(a: Analysis, language: str = "en") -> dict[str, str]:
@@ -117,7 +117,9 @@
         "after_shade": kwh(received["shaded"]),
         "production": kwh(delivered),
         "per_kwp": kwh(delivered / done.project.total_kwp),
-        "conversion": percent(result.conversion, language, 1)}
+        "conversion": percent(result.conversion, language, 1),
+        # One value per hour, so the highest kWh is also the highest average kW.
+        "peak": f"{number(float(result.ac_kwh.max()), language, 1)}\u00a0kW"}
 
 
 def spread_note(done: Simulated, kind: str, language: str = "en") -> str:
```

`number()` writes it as the language does, with a comma in Swedish.

Run the tests again. The new one passes, but **four others fail now.** Read what they say:

- Three stop with `KeyError: 'number_peak'`. The report wants to write a label, and there is none.
- `test_energy_numbers` has a list of all numbers, and ours is not in it.

## 5. Add the texts

Every text exists in English and in Swedish. If you do not speak Swedish, write your best guess and say so in the pull request.

```diff
--- a/src/pvviability/data/texts_en.json
+++ b/src/pvviability/data/texts_en.json
@@ -246,6 +246,7 @@
  "number_received_m2": "The same per square metre",
  "number_after_shade": "Sunlight after shade",
  "number_conversion": "Share that becomes electricity",
+ "number_peak": "Highest power in an hour",
  "number_cost": "Paid at the start, after deductions",
  "cases": "From worst to best case",
  "cases_text": "{low} if everything goes badly, {high} if everything goes well.",
--- a/src/pvviability/data/texts_sv.json
+++ b/src/pvviability/data/texts_sv.json
@@ -246,6 +246,7 @@
  "number_received_m2": "Samma per kvadratmeter",
  "number_after_shade": "Solljus efter skugga",
  "number_conversion": "Andel som blir el",
+ "number_peak": "Högsta effekt under en timme",
  "number_cost": "Betalas i början, efter avdrag",
  "cases": "Från sämsta till bästa fall",
  "cases_text": "{low} om allt går dåligt, {high} om allt går bra.",
```

Now only `test_energy_numbers` fails. This test is right to complain, as the list has changed. But we changed it on purpose, so the test has to follow:

```diff
--- a/tests/test_report_and_inputs.py
+++ b/tests/test_report_and_inputs.py
@@ -177,7 +177,7 @@
     received = energy.production.received().sum() / 2  # two years of weather
     numbers = energy_numbers(energy)
     assert list(numbers) == [
-        "received", "received_m2", "after_shade", "production", "per_kwp", "conversion"]
+        "received", "received_m2", "after_shade", "production", "per_kwp", "conversion", "peak"]
     assert numbers["received"] == f"{received['open']:,.0f}\u00a0kWh"
     assert numbers["received_m2"] == f"{received['open'] / 39.776:,.0f}\u00a0kWh/m²"
     assert numbers["after_shade"] == f"{received['shaded']:,.0f}\u00a0kWh"
```

**Think each time before you change an old test.** If it fails for a reason that you did not intend, the mistake is in your change.

## 6. Look at it

Start the tool again, open `examples/stockholm.json` with **Open a project file**, choose **How much energy?** and calculate. The number is there. It is also in the report and on the page **Compare**, without any more work, because all three read the same list.

Look at it in Swedish too.

## 7. Finish

Run everything once more:

```
python -m pytest
```

One test is now skipped that ran before: `test_the_first_change_works_as_the_page_says` follows this page in a copy, and that only works as long as the change has not been made.

If you have changed a page of the documentation, a field of the project file, an option of the command or an assumption, see [Tests and tools](testing.md#the-documentation) for what else to run.

Write down what you decided in [LOGBOOK.md](../../LOGBOOK.md): the next free number, what, and why. "The highest hour, and not the highest moment, because the weather has one value per hour" would be such a line.

Then commit, push and open a pull request:

```
git add -A
git commit -m "show the highest power in an hour"
git push -u origin highest-power
```

GitHub shows a button for the pull request. Say what changed and how you checked it. The tests then run on Windows, macOS and Linux.

## Where to go from here

- [Common changes](common-changes.md): lists of steps for a new input, a new obstacle, a new tax rule and others.
- [How it calculates](methods/index.md): read the page about a method before you change it.
- [Weak points and first tasks](weak-points.md#good-first-tasks): what is waiting for somebody.
