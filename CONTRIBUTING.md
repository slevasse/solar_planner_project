# Contributing

Thank you for wanting to help. **[Your first change](docs/develop/first-change.md)** goes through one small change, from getting the project to a pull request. [Good first tasks](docs/develop/weak-points.md#good-first-tasks) are waiting for somebody.

## Rules

- **A test with every change.** Watch it fail first. Tests must not use the internet.
- **Never loosen a limit** of accuracy to make a test pass.
- **The documentation changes with the tool.** A changed method, field, option or button includes its page. Run `python docs/generate.py`. The tests find most of what is missing.
- **Texts are in both languages,** in `data/texts_en.json` and `data/texts_sv.json`.
- **Decisions are recorded** in the [logbook](LOGBOOK.md), with the reason. Every requirement has a number in the [specification](PV%20viability%20estimator%20requirements%20specification.md), and the [status document](PV%20viability%20estimator%20requirements%20status.md) says what is done.
- **New dependencies** need a licence that is compatible with AGPL-3.0. Check with `python tools/check_licences.py`, and update the pinned versions with `uv lock`.
- **No private data:** no real addresses, meter files or market prices in tests, examples or pictures.
- By contributing, you agree to license your work under AGPL-3.0.

## Where to look

| Question | Page |
| --- | --- |
| Which file does what? | [The parts and the data](docs/develop/architecture.md), [every file](docs/develop/python.md) |
| How do I add an input, a tax rule, an obstacle, a language or a country? | [Common changes](docs/develop/common-changes.md) |
| How do I run the tests, also in a browser? | [Tests and tools](docs/develop/testing.md) |
| How is something calculated? | [Every method](docs/develop/methods/index.md) |
| What has to be renewed, and when? | [Keeping it up to date](docs/develop/maintenance.md) |
