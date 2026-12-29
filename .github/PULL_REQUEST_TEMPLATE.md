## Summary

Describe the change and affected packages.

## Verification

- [ ] `uv run pytest -W error` passes
- [ ] `uv run ruff check src tests benchmarks tools` passes
- [ ] `uv run python tools/lib_benchmarks.py` passes
- [ ] Core remains pure Python standard library (`dependencies = []`) and acyclic
