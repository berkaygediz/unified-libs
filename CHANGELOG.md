# Changelog

All notable changes to unified-libs are documented in this file. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and releases
use [Semantic Versioning](https://semver.org/).

## [2.5.0] - 2026-12-30

### Changed

- Upgraded CI and Release workflows to current GitHub Actions major versions
  (`actions/checkout@v7`, `actions/setup-python@v7`, `actions/upload-artifact@v7`,
  `actions/download-artifact@v8`, `softprops/action-gh-release@v3`).
- Aligned the package to the unified 2.5.0 ecosystem release line.

## [2.4.1] - 2026-12-29

### Changed

- Added GitHub issue templates, pull request template, and Dependabot
  configuration, and aligned the package to the unified 2.4.1 release line.

## [2.4.0] - 2026-12-29

### Added

- `ooxml.diagrams` & `ooxml.chart_writer`: pure-stdlib DrawingML diagram 5-part
  writer/parser (`DiagramSpec`, `DiagramPayload`, `emit_diagram_parts`,
  `parse_diagram_data_xml`) and native OOXML chart + embedded workbook writer.
- `svg`: pure-stdlib SVG and SVGZ vector decoder package.
- `sheet`, `numfmt`, `xlsx`, `xls`, `ods`: pure-stdlib spreadsheet model,
  number formatter, and XLSX/XLS/ODS readers and writers with font, border,
  alignment, merge, conditional formatting, and freeze-pane support.

### Changed

- Updated CI and Release workflows to current GitHub Actions versions and
  aligned the package to the unified 2.4.0 ecosystem release line.

## [2.3.0] - 2026-12-27

### Added

- `metafile`: pure-stdlib WMF and EMF vector metafile parser (`parse_wmf`,
  `parse_emf`, `parse_metafile`, `dib_to_bmp`) producing geometric primitives
  (`MetaRect`, `MetaRoundRect`, `MetaEllipse`, `MetaPolyline`, `MetaPolygon`,
  `MetaPath`, `MetaText`, `MetaImage`).
- `ooxml.charts`: pure-stdlib DrawingML chart XML parser supporting clustered,
  stacked, and percent-stacked bar/column, line, area, pie, doughnut, scatter,
  and radar charts with theme colors, axes, and legends.
- `msdoc`: list table readers (`read_plf_lst`, `read_plf_lfo`), OfficeArt BLIP
  and inline/floating picture extractors (`extract_officeart_blip`,
  `parse_inline_officeart_shape`, `parse_dgg_bstore`, `parse_dgg_picture_map`),
  section title-page and page-number restart geometry (`title_pg`,
  `page_number_start`), legacy indent/list/tab/caps/LCID/table-border/shading
  SPRMs, and EMF/OfficeArt BLIP decoding in `msdoc.pic`.

### Changed

- Standardized comments, docstrings, and documentation on neutral format
  terminology (`OOXML`, `ODF`, `MS-DOC`).
- Registered the `metafile` package extra and `py.typed` marker across package
  metadata and wheel smoke verification (13 stdlib-only libraries).

## [2.2.0] - 2026-12-26

### Added

- `ooxml_crypto`: pure-Python AES-128/192/256 (CBC/ECB), Blowfish CFB, and a
  pluggable `AesCipher` protocol for MS-OFFCRYPTO Agile/Standard OOXML and
  ODF 1.2/1.3 encryption and decryption (`encrypt_ooxml_agile`, `decrypt_ooxml`,
  `encrypt_odt`, `decrypt_odt`, `is_encrypted_odt`).
- `hyphenation`: pure-stdlib multilingual hyphenation (`hyphenate_word`,
  `hyphenation_points`, `supported_languages`, `normalize_language`) covering
  Turkish TDK syllable rules and major European/Cyrillic languages alongside
  English Moby Hyphenator II.
- `ooxml.symbol_fonts`: complete Unicode mapping tables for legacy symbol fonts
  (`Symbol`, `Wingdings`, `Wingdings 2`, `Wingdings 3`, `Webdings`) covering
  both PUA (`U+F020..U+F0FF`) and 8-bit encodings.
- `textprep`: document line-break exceptions (`PrepareOptions.word_line_break_exceptions`
  and `prepare_rich_inline(..., word_line_break_exceptions=...)`) and
  `textprep.arabic` cross-run ZWJ bridging helpers.
- `xml`: raised `MAX_ELEMENT_COUNT` to `5_000_000` for large legitimate OOXML
  documents while keeping `MAX_ELEMENT_DEPTH = 256` and added an optional
  `max_elements` override to `parse_strict` and `parse_with_expat`.

## [2.1.1] - 2026-12-25

### Changed

- Pointed installation docs to the PyPI release (`pip install unified-libs`,
  `uv add unified-libs`) and added the PyPI project URL to package metadata.
- Copy-edited the Markdown documentation for clarity without changing technical
  content.

### Verification

- Test suite, Ruff lint checks, benchmarks, and wheel build smoke verification
  run in CI.

## [2.1.0] - 2026-12-24

### Added

- `msdoc`: low-level legacy binary (MS-DOC) structure parsers for FIB,
  piece tables, formatting, styles, sections, tables, text boxes, headers,
  footnotes, comments, fonts, and pictures.
- `ooxml`: OOXML unit conversions, schema order, theme parsing, font
  embedding helpers, shared sentinels/shape geometry, and WordprocessingML IR
  records, property/border/style/numbering decoders, and parsing helpers.
- `opc`: Open Packaging Conventions archive, relationships, content types,
  media packing, and stable ZIP rewrite helpers.
- Generic XML tree query helpers in `unified_libs.xml.nodes`.
- Documented one-way dependencies from higher-level packages on lower-level
  unified-libs packages to avoid duplicating shared code.
- Provenance and license records for STIX Two Math numeric data in
  `THIRD_PARTY_NOTICES.md` and `STIX-Two-Math-LICENSE.txt`, plus
  `docs/provenance.md`.
- Source distribution manifest, Python 3.12-3.14 classifiers, benchmark runner
  and direct-execution guards, and expanded wheel smoke checks.

### Changed

- Consolidated duplicate vendored helpers onto their canonical packages:
  `math` now depends on `xml` and `unicode_text`, `textprep` on
  `unicode_text`, and `ooxml_crypto` on `cfb`; the complete acyclic dependency
  graph is documented in `README.md` and `CONTRIBUTING.md`.
- Made `ooxml` root exports lazy and split the WML style, type, and property
  modules into cohesive internal modules while preserving public import paths.
- Hardened benchmark scripts, generator tools, and release checks; the wheel
  smoke check defaults to the version declared in `pyproject.toml`.

### Removed

- Duplicate vendored copies `math/_xml`, `math/_utf16`,
  `textprep/_unicode`, and `ooxml_crypto/_cfb`; imports now use the canonical
  lower-level packages.

### Fixed

- XML: strict declaration/PI parsing and round-tripping, XML 1.0 character
  validation, strict numeric character references, bounded element depth and
  count in parsing and emission, overflow-safe numeric attribute parsing, and
  iterative tree queries and serialization.
- OPC/CFB/crypto: archive entry, size, ratio, and central-directory limits;
  archive close and context-manager support; path and name validation;
  relationship/content-type hardening; CFB FAT/DIFAT validation and byte
  budgets; bounded stream reads; and stream-only encryption detection.
- MS-DOC: non-negative FIB story counts, validated monotonic piece tables,
  main-story text clipping, binary-search CP lookups, linear text-box pairing,
  and truncation/bounds checks.
- OOXML/WML: bounded integer and hex/auto color validation, deep-tree-safe
  property signatures, iterative style inheritance, collision-free style cache
  keys, GUID validation for embedded fonts, and hardened theme parsing.
- Math/textprep/hyphenation/ODTTF/table_formula: consistent `hide_op` handling
  and measurement-context cache invalidation; coherent textprep cache/export
  hooks and soft-hyphen handling; per-word hyphenation filtering and inflected
  stem fallback; strict ODTTF key validation; and localized parentheses/power
  edge-case fixes.
- Tools and provenance: corrected segmentation/table generator paths and
  headers, reproducible STIX extraction scripts, and documented golden
  vector provenance.

### Verification

- Test suite, Ruff lint checks, benchmark smoke checks, and wheel build smoke
  verification run in CI.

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

[2.1.0]: https://github.com/berkaygediz/unified-libs/releases/tag/v2.1.0
[2.1.1]: https://github.com/berkaygediz/unified-libs/releases/tag/v2.1.1
