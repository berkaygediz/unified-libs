# Contributing to unified-libs

Thanks for considering a contribution. unified-libs is a set of standalone,
standard-library-only Python libraries. Changes should stay focused, tested,
and consistent with the existing package layout.

## Development setup

Requires Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev
uv run pytest
uv run ruff check src tests benchmarks tools
uv run python -m build
```

## Guidelines

- Keep runtime code dependency-free. The base package and every library must
  work with the Python standard library only.
- Keep shared helpers inside the library that owns them. Libraries should not
  import each other unless the dependency is documented.
- Keep type markers (`py.typed`) and public docstrings in place. New public
  functions need type annotations and tests.
- Add focused tests under `tests/` for behavior changes and bug fixes.
- Update `docs/table_formula_spec.md` when formula grammar or semantics change,
  and update `THIRD_PARTY_NOTICES.md` when bundled third-party data changes.
- Run `ruff check src tests benchmarks tools` and `pytest` before opening a
  pull request.

## Pull requests

Describe the problem, the approach, and the verification performed. Keep
changes small enough to review, avoid unrelated formatting churn, and call out
any change that could affect downstream consumers. By contributing, you agree
that your contributions are licensed under the Apache License, Version 2.0.

## Reporting issues

Open an issue with a minimal reproduction, the Python version, the affected
library, and the observed versus expected behavior. Report security issues
privately as described in [SECURITY.md](SECURITY.md).
