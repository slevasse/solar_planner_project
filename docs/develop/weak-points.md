# Weak points, first tasks and decisions

## Weak points

What the tool does not do well. Users read about the first four in the guides. The numbers are those of the findings in the [logbook](../../LOGBOOK.md), which says more about each.

| What | Why | How bad |
| --- | --- | --- |
| **The production has not been compared with PVGIS** | The service has been unavailable. The tests are written and wait for data | Not known. This is the most important thing to do |
| **How light fades in a forest** is an assumption (D246) | No measurement was found that fits houses | Large beside a forest to the south |
| **Heights contain a part of the trees and houses** (F7, F15) | The satellite sees the top of what stands there, in cells of 30 m | A forest can stand some metres too high, and near hills can be off by as much |
| **A battery that follows prices** can be empty too early (F45) | The plan keeps energy only if it can later use all of it | The battery is worth more than the tool says. This strategy is off at the start |
| **Shade on a part of a panel** counts as its average | Real panels have three groups of cells, and one shaded group can switch off a third | Small over a year, larger for a chimney close to the panels |
| **Sharp ridges** look too low in the view **Landscape** (F44) | The land is read between the points of a net | Only the picture. The calculation uses another way |
| **Land across some borders** counts as sea (F6) | Some tiles of the heights are not free | Hills there are not seen |
| **Very large roofs** are slow (F3) | Every panel is sent to the browser for each change | 100 × 100 m needs patience |

## Good first tasks

Each of these is small, wanted, and needs no knowledge of solar power. Do [Your first change](first-change.md) before.

| Task | Where | Finding |
| --- | --- | --- |
| Buildings under the ground, and those marked as "no building", should not be created. Look at the tags `location=underground`, `layer` and `building=no`. The answers in the cache are already read, so the name of their file has to change | `_outlines()` in [outlines.py](../../src/pvviability/outlines.py) | F28 |
| In the polar night, the page says that the sun does not rise above the mountains, also where there are none. It needs a sentence of its own | The text `sun_never`, in [site.py](../../src/pvviability/app/site.py) | F27 |
| The note after creating forests should say how many got a height of 20 m because it is not known | `Created` in [outlines.py](../../src/pvviability/outlines.py) and [roof.py](../../src/pvviability/app/roof.py) | F29 |
| A price service that does not answer lets the user wait for four minutes. Shorter waiting and fewer tries, and **Cancel** should work between them | [prices.py](../../src/pvviability/prices.py) | F36 |
| If a price file is too short for the last year, the error should offer an earlier one | `build_period()` in [matching.py](../../src/pvviability/matching.py) | F37 |
| The page **Compare** should offer the price on the bill when the market prices cannot be had, as the page **Result** does | [compare.py](../../src/pvviability/app/compare.py) | F40 |

If you take one, write so in an issue on GitHub, so that nobody else does the same.

## Decisions that shape the tool

These explain much of what may look strange at first. Every one is in the logbook with its reason.

| Decision | Why | No. |
| --- | --- | --- |
| The tool **never changes a source of data by itself** | The user would get a weaker result without knowing it | D82 |
| **Shade is calculated for every hour and every panel,** and not read from a table made before | Exact for thin and near things, and still fast enough | D22, D23 |
| **The panels of one surface are one string,** unless the user says otherwise | Counting every panel alone would be too kind to shaded roofs | D32 |
| **Real years, hour by hour:** sun, use and prices of the same hour belong together | Sunny hours have low prices. Averages would hide that | D243 |
| **Uncertainty is part of the answer.** The verdict is a share of 1,000 futures | A single number would look more certain than it is | D64 |
| **Everything the user did not enter is marked** | A reader of the report can see what was guessed | D5 |
| **The map and the 3D view show what is calculated,** and a test compares them | The user checks the drawing by looking at the shadows | D171 |
| **Nothing is shared.** Projects stay on the computer, and visitors from other computers cannot reach its folders | A project holds an address and the electricity use | D118 |
