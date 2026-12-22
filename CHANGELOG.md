# Changelog

All notable changes to unified-libs are documented in this file. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and releases
use [Semantic Versioning](https://semver.org/).

## [2.0.0] - 2026-12-22

### Added

- Standalone standard-library libraries: `cfb`, `hyphenation`, `math`, `odttf`,
  `ooxml_crypto`, `table_formula`, `textprep`, `unicode_text`, and `xml`.
- Optional extras for each library plus an `all` extra, with no third-party
  runtime dependencies in the base wheel.
- PEP 561 `py.typed` markers for typed downstream consumers.
- Table formula grammar specification in `docs/table_formula_spec.md`.
- Third-party notices for Unicode Character Database and Moby Hyphenator II
  data in `THIRD_PARTY_NOTICES.md`.

### Verification

- Test suite, Ruff lint checks, and wheel build smoke verification run in CI.

[2.0.0]: https://github.com/berkaygediz/unified-libs/releases/tag/v2.0.0
