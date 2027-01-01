# How the tool works

For programmers, and for anybody who wants to check the method. You need some Python, but no knowledge of solar power.

**Start contributing**

- [Your first change](first-change.md): from getting the project to a pull request, with a small example.
- [Weak points, first tasks and decisions](weak-points.md): what is waiting for somebody, and why some things are as they are.
- [Contributing](../../CONTRIBUTING.md): the rules for changes.

**How it is built**

- [The parts and the data](architecture.md): what uses what, what happens after **Calculate**, and what is stored.
- [The interface](interface.md): how a page is drawn, the map and the 3D view.
- [Python reference](python.md): use the tool from your own programs, and find every file.

**How it calculates**

- [The calculation on one page](../calculations.md): the steps from the sun to the verdict.
- [Every method](methods/index.md): with its idea, its formula and an example that you can follow by hand.
- [All assumptions](assumptions.md): the numbers that nobody has measured, and how much they matter.

**Change it, and keep it right**

- [Common changes](common-changes.md): lists of steps for a new input, tax rule, obstacle, source of data, plot, method, language or country.
- [Tests and tools](testing.md): how to run them, and what to do when one fails.
- [Keeping it up to date](maintenance.md): what gets old, when to look, and how to make a release.

```{toctree}
:hidden:
:caption: Start contributing

first-change
weak-points
```

```{toctree}
:hidden:
:caption: How it is built

architecture
interface
python
```

```{toctree}
:hidden:
:caption: How it calculates

../calculations
methods/index
assumptions
```

```{toctree}
:hidden:
:caption: Change it, and keep it right

common-changes
testing
maintenance
```
