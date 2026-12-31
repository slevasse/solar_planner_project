# Common changes

Each list says which files a change touches, in the order in which it is easiest. The lists for an input, an obstacle, a tax rule, a country and a language were followed in a copy of the project, so the names of the tests are the ones that you will meet.

Whatever you change: write the test first, run the file with your test often, and all tests at the end. [Your first change](first-change.md) shows how that goes.

## A new input

**Example:** a loss of your own choice, next to the losses in cables and by dirt.

1. **The field.** Add `other_pct: float = 0.0` to the class `Losses` in [project.py](../../src/pvviability/project.py). It needs a default that changes nothing, because [old project files](architecture.md#old-project-files) do not have it.
2. **The limits.** `check_project()` refuses impossible values. For losses, it already goes through all fields. Elsewhere, add a line with `_check_number()`, and a test with a wrong value to `test_project.py`.
3. **What it does.** Here, one more term in `Losses.monthly_pct`. Test it with a case that you can work out: with 10% more losses, the production falls from 7,873 to 7,017 kWh. That is a little more than 10%, because the 10 points come off the 92% that were left.
4. **The label.** Add `field.losses.other_pct` to `texts_en.json` and `texts_sv.json`.
5. **The command.** For a panel, an inverter or losses, add a line to `INPUTS` in [cli.py](../../src/pvviability/cli.py).
6. **The documentation.** Run `python docs/generate.py`. If the label does not say enough, add a sentence to `NOTES` in that file. If the default is a number that nobody has measured, add it to `ASSUMPTIONS` there too.

The page **Advanced settings**, the report and the project file show the field without any more work. The unit comes from the end of the name, such as `_pct`. If the field should also be in the guided steps, add it to [setup.py](../../src/pvviability/app/setup.py) with `project_input()`.

**If you forget something:** `test_every_setting_has_a_label`, `test_every_value_of_the_equipment_is_listed`, `test_every_field_of_a_project_is_described` and `test_the_generated_tables_are_up_to_date` fail and name it. A missing label also stops many tests of the interface with a `KeyError`.

## A tax rule

**Example:** the energy tax changes on 1 January 2028.

1. In [rules_SE.json](../../src/pvviability/data/rules_SE.json), **add** an entry to `energy_tax_per_kwh`:

   ```json
   {"from": "2028-01-01", "value": 0.370, "source": "Lag (1994:1776) om skatt på energi, 11 kap. 3 §"}
   ```

2. **Keep the old entries.** A project counts with the rules of its start date, so earlier ones are still needed. A rule that ends without a successor gets `"to"`.
3. Give the law as the source, not a newspaper. If the change is only proposed, say so in a `"note"`.
4. Set `last_checked` to today, after looking at **all** rules in the file. A year after that date, the tool warns its users.
5. If the change can be worked out by hand, add it to `test_rules_and_prices.py`.

For a rule of a new kind, also add the calculation. Where rules are read, you find `rules.value("…", date)`: taxes in [value.py](../../src/pvviability/value.py), deductions in [economics.py](../../src/pvviability/economics.py).

## A new kind of obstacle

**Example:** a round tower, such as a silo. This is one of the larger changes, because an obstacle is calculated, drawn in two ways, and entered in three.

| Step | File | What |
| --- | --- | --- |
| 1 | [project.py](../../src/pvviability/project.py) | A class `Tower`. Add it to `Obstacle` and `_KINDS`, and its sizes to `_check_obstacle()` |
| 2 | [shading.py](../../src/pvviability/shading.py) | Its shade. If it goes straight up, `outline_corners()` only has to give its corners, here 16 on a circle, and the rest follows. For any other form, write a function like `_crosses_tree()` |
| 3 | [scene.py](../../src/pvviability/scene.py) | Its form in `obstacle_mesh()`. Again, nothing for one that goes straight up |
| 4 | [site_map/\_\_init\_\_.py](../../src/pvviability/app/site_map/__init__.py) | `KINDS`, starting sizes in `NEW`, its corners in `shapes()`, and what moving a corner means in `_move()` |
| 5 | [editor.js](../../src/pvviability/app/site_map/editor.js) | Its colours in `LOOK`, and its button in `toolbar()`. Use a pattern as well as a colour, for people who cannot tell the colours apart |
| 6 | [roof.py](../../src/pvviability/app/roof.py) | `MAP_TEXTS`, the name in `_on_map()`, and the two lists of classes in `_selected()` and `_change()` |
| 7 | [site.py](../../src/pvviability/app/site.py), [inputs.py](../../src/pvviability/inputs.py) | `KINDS` in both, for the table and for the report |
| 8 | Both `texts_….json` | `map_tower`, `towers`, and a `field.obstacles.…` for every new field |
| 9 | [test_site_map.py](../../tests/test_site_map.py) | Put one in `EVERYTHING` |
| 10 | [project-file.md](../use/project-file.md) | A heading with `<!-- table: fields Tower -->`, and an entry in `GROUPS` in [generate.py](../generate.py) |

**Step 9 is the most important one.** The calculation asks which rays to the sun are blocked. The map and the 3D view move the corners of an object along the rays. `compare_shade()` tests 6,000 points on the ground and demands that all three agree.

**If you forget something:** `test_every_kind_of_obstacle_is_known_in_every_place` names the place.

## A new source of data

**Example:** spot prices from another service.

1. **The class.** In [prices.py](../../src/pvviability/prices.py), write one with the same methods as `PriceSource`: `name`, `first` and `fetch(zone, start, end)`. For weather, terrain and hills, see the table in the [Python reference](python.md#sources-of-data).
2. **Check what you get.** Is the time the start or the end of the hour? Is it UTC? Is VAT included? What happens on the two days when the clock changes? Look at some days by hand, and write in the logbook what you found.
3. **Keep the answer** in the cache folder. See [what is stored](architecture.md#what-is-stored-on-the-computer).
4. **Errors** are a `PriceError` with a `Message`, so that the user reads what to do in their own language. Never let a key or token into an error text.
5. **Tests without internet:** take the function that downloads as an argument, `get=None`, and give it a made-up answer in the test. `test_rules_and_prices.py` has examples for both price services.
6. **Make it available:**
   - **Everywhere:** `PRICE_SOURCES` in [project.py](../../src/pvviability/project.py).
   - **In the interface:** `make_sources()` in [state.py](../../src/pvviability/app/state.py), and the choice in `_data_sources()` in [advanced.py](../../src/pvviability/app/advanced.py). The texts `prices_<name>` and `prices_now_<name>` belong to it, in both languages. The second is shown in the step **Electricity**.
   - **For the command:** `_verdict()` in [cli.py](../../src/pvviability/cli.py) makes the source, and `_parser()` lists the names for `--price-source`.
   - Weather and terrain are chosen in the same files, but the command makes them in `_sources()`, `_terrain_source()` and `_ground_source()`.
7. **Licence.** May the data be used and shown like this? Credit it in the README and in `source_market` and similar texts, which the page **Help and sources** shows. No market prices may be put into the project itself.

The tool never changes to another source by itself. If one fails, the user decides.

## A new plot

1. Write a function in [charts.py](../../src/pvviability/charts.py). It gets a finished result, and returns a figure **and a table with the same numbers**, for people who cannot see the figure. End with `_finish()`, which sets fonts, separators and size.
2. Show it with `plot(title, chart, note)` on the page [result.py](../../src/pvviability/app/result.py), and with `drawn.draw()` in [report.py](../../src/pvviability/report.py).
3. Add the title, the names and the note to both text files.
4. Add it to the list in `test_words_and_charts.py` that draws every plot in every language, and test one number in its table.

A plot calculates nothing. If it needs a new number, that belongs in the part below.

## A method of calculation

1. **Read its page** under [How it calculates](methods/index.md). The end of each page says where the method is in the code and what to run.
2. **Work out an example by hand first,** and put it on the page. The tests run it, so it fails until the method does what you want.
3. Change the method.
4. **Run all tests, and look at every number that changes.** For each one, say why it should. If you cannot, you have found a mistake, in the old code or in yours.
5. **Never widen a limit to make a test pass.** The limits against PVGIS and in `compare_shade()` say how good the tool has to be.
6. Update the page: formula, example, what is assumed. If a number that nobody has measured changes, run `python docs/generate.py` for the list of [assumptions](assumptions.md). Run `python docs/drawings.py` for the drawings.
7. If the method works out something that is stored, [change the name of the file](architecture.md#what-is-stored-on-the-computer).
8. Write the decision in the [logbook](../../LOGBOOK.md), with the size of the change for one or two of the example projects. Users will ask why their result is different.

## A text

Change it in `texts_en.json` **and** `texts_sv.json`. Names in braces, such as `{years}`, must be the same in both. Texts are Markdown on the pages and plain in the report.

If a page of this documentation quotes the text in bold, change it there too.

## A language

1. Copy `texts_en.json` to `texts_de.json` and translate the values. Leave the keys.
2. Add it to `LANGUAGES` in [words.py](../../src/pvviability/words.py). It can now be chosen, and the tests check that no text is missing.
3. In the same file, `number()`, `percent()` and `money()` write numbers the English way for every language except Swedish. `_finish()` in [charts.py](../../src/pvviability/charts.py) does the same for the plots.
4. `start_session()` in [state.py](../../src/pvviability/app/state.py) chooses the first language from the browser. It only knows Swedish and English.

## A country

1. Add a file `rules_NO.json` with the same names of rules as `rules_SE.json`, its currency, and the date when it was checked. Every name has to be there. Give a tax or deduction that does not exist in that country the value 0.
2. Add `"NO"` to `COUNTRIES` in [project.py](../../src/pvviability/project.py), and `country_NO` to the text files.
3. `place_changed()` in [state.py](../../src/pvviability/app/state.py) chooses the country from the place. It only knows Sweden.
4. **Look for what is Swedish by nature.** The price zones and elprisetjustnu.se, the typical price over the day, the heating season, the household that was measured, the fees at the start, and the tax on income from sold electricity. Some of it may not fit. The [assumptions](assumptions.md) say where each number comes from.
5. Run `python docs/generate.py`.
