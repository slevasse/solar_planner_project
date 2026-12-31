# Shaded strings

**The question:** what happens to the whole installation when one panel is in shade?

## The idea

Panels on a roof are usually connected one after the other, in a *string*. The same current runs through all of them, like water through one long hose. A panel in shade cannot carry as much current. Then the inverter has a choice:

- **Go slowly:** use a small current that every panel can supply. All of them give as much as the weakest one.
- **Skip the weak ones:** use a large current. A diode in each weak panel leads the current past it, and that panel gives nothing.

The inverter tries both, and takes what gives most.

## The formula

Sort the panels by power, the strongest first: $P_1 \ge P_2 \ge \dots \ge P_n$. If the $k$ strongest work, each of them gives as much as the weakest among them. So the string gives

$$
P = \max_k \; k \cdot P_k
$$

### Example 1: four panels, and a shadow on one

Three panels could give 300 W each. How much does the string give, if the fourth is in light, medium or deep shade?

```python
>>> import numpy as np
>>> from pvviability.production import string_power
>>> for fourth in (280, 240, 200, 50):
...     together, skipped = 4 * fourth, 3 * 300
...     tool = string_power(np.array([[300.0], [300], [300], [fourth]]))[0]
...     print(f"{fourth:3} W: all four {together}, three without it {skipped}, tool {tool:.0f}")
280 W: all four 1120, three without it 900, tool 1120
240 W: all four 960, three without it 900, tool 960
200 W: all four 800, three without it 900, tool 900
 50 W: all four 200, three without it 900, tool 900
```

Above 225 W, the weak panel stays in. Below that, it is skipped. The most costly shade is just there: all four panels could give 1,125 W on their own, but the string gives 900.

With **optimisers or microinverters**, every panel works alone. Then the installation gives the sum. The difference between the two is the loss called **Strings** in the results.

## How much does each panel give?

The tab **Panels** in the results shows this for every panel, in two ways:

- **What it delivers.** The working panels of a string share the result equally. A panel that is skipped gives nothing. All panels together give the production of the installation.
- **What would be lost without it.** The string is calculated again without this panel. This is the better number for the question "is this panel worth its price?".

### Example 2: a panel that is not missed

```python
>>> from pvviability.production import string_parts
>>> power = np.array([[300.0], [300], [300], [240]])
>>> delivers, without = string_parts(power)
>>> delivers[:, 0].tolist(), (string_power(power) - without)[:, 0].tolist()
([240.0, 240.0, 240.0, 240.0], [240.0, 240.0, 240.0, 60.0])
```

All four deliver 240 W. But without the fourth, the other three would give 900 W between them, so it only adds 60 W. Each of the strong ones adds 240 W: without it, three panels are left, and the weakest of them decides.

The second row adds up to 780 W, not to 960 W. That is right: the panels depend on each other, so their contributions cannot simply be added.

The losses after the string, such as cables and the inverter, are shared in proportion. If the inverter is at its limit, a panel less may cost nothing in that hour. The tool takes that into account too.

## What is assumed

| Assumption | Effect |
| --- | --- |
| All panels of a surface form one string, and the inverter follows each surface on its own | Two surfaces never hold each other back. With two surfaces on one input, they would |
| A panel is either whole or skipped | Real panels have three diodes, so a third can be skipped. The tool is a little too strict when a shadow covers only the edge of a panel |
| The voltage of a panel in shade does not change | Right within a few percent |
| The inverter always finds the best current | Good inverters do, simple ones may stay at a worse point |

## How it is checked

- `test_string_power_bypasses_weak_panels_when_that_pays` has known answers.
- `test_what_each_panel_of_a_string_gives` and `test_a_string_without_each_of_its_panels` compare the quick way with a slow one that really leaves out each panel.
- `test_the_panels_together_give_the_whole_production` checks the sum.
- The examples on this page are tests too.

## Where it is in the code

| What | Where |
| --- | --- |
| The power of a string | `string_power` in [production.py](../../../src/pvviability/production.py) |
| What each panel gives, and what is lost without it | `string_parts` and `_panel_energy` in [production.py](../../../src/pvviability/production.py) |
| The picture with all panels | `_panels` in [app/result.py](../../../src/pvviability/app/result.py) |

**If you change something here,** run `python -m pytest tests/test_fit_and_strings.py tests/test_shaded_production.py`. `string_power` and `string_parts` must follow the same rule, and a test compares them.
