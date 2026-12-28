# Contributing to unified-libs

unified-libs is a set of standalone, standard-library-only Python libraries.
Keep changes focused, tested, and consistent with the existing layout.

## Development setup

Requires Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --locked --extra dev
uv run pytest
uv run ruff check src tests benchmarks tools
uv run python -m build
```

Run the benchmark smoke suite before opening a pull request:

```bash
uv run python tools/lib_benchmarks.py
```

Run one benchmark with `uv run python -P benchmarks/<name>.py`; the `-P` flag
prevents the sibling `benchmarks/xml.py` from shadowing the standard-library
`xml` package. The runner accepts `--lib <name>` to select one of the 12
libraries.

## Guidelines

- Keep runtime code dependency-free: the base package and every library must
  use only the Python standard library.
- Keep shared helpers in their owning library. Libraries may import each other
  only through documented one-way dependencies on lower-level unified-libs
  packages that avoid duplicating shared code. Keep the graph acyclic,
  document changes in the README, and keep this edge list current:
  - `math` -> `xml`, `unicode_text`
  - `textprep` -> `unicode_text`
  - `ooxml_crypto` -> `cfb`
  - `ooxml` -> `xml`, `odttf`, `math`
  - `opc` -> `xml`
  - `xlsx` -> `opc`, `xml`, `sheet`, `numfmt`
  - `xls` -> `cfb`, `sheet`
  - `ods` -> `xml`, `sheet`
  No other inter-library imports are allowed.
- Keep type markers (`py.typed`) and public docstrings. New public functions
  need type annotations and tests.
- Add focused tests under `tests/` for behavior changes and bug fixes.
- Update `docs/table_formula_spec.md` for formula grammar or semantics changes,
  `docs/provenance.md` for generated data or golden fixture changes, and
  `THIRD_PARTY_NOTICES.md` (plus any license file) for bundled third-party data
  changes.
- Run `ruff check src tests benchmarks tools`, `pytest`, and the benchmark
  smoke runner before opening a pull request. For packaging changes, also
  verify the wheel and source distribution with `python -m build`.

## Pull requests

Describe the problem, approach, and verification performed. Keep changes small
and reviewable, avoid unrelated formatting churn, and call out any change that
could affect downstream consumers. By contributing, you agree that your
contributions are licensed under the Apache License, Version 2.0.

## Reporting issues

Open an issue with a minimal reproduction, Python version, affected library,
and observed versus expected behavior. Report security issues privately as
described in [SECURITY.md](SECURITY.md).
