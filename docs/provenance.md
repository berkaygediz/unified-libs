# Data and Golden Provenance

This file records the sources of generated data and checked-in golden fixtures
in unified-libs and how to regenerate or review them.

## Unicode segmentation tables

`src/unified_libs/unicode_text/_segdata.py` holds the Unicode 17.0.0
Grapheme_Cluster_Break, Word_Break, Indic_Conjunct_Break,
Extended_Pictographic, and Ideographic ranges.

`tools/unicode_text/gen_segdata.py` generates them from Unicode Character
Database text files (`GraphemeBreakProperty.txt`, `WordBreakProperty.txt`,
`emoji-data.txt`, `DerivedCoreProperties.txt`, and `PropList.txt`). Pass the
UCD directory as the first positional argument, through the `UCD_DIR`
environment variable, or at `UCD/` in a source checkout. By default, the
generator writes the canonical unicode_text module; an explicit output path
writes that file instead. `THIRD_PARTY_NOTICES.md` reproduces the Unicode
license notice.

The bidi and line-break tables under `src/unified_libs/textprep/` also derive
from Unicode Character Database 17.0.0 data; the test suite verifies them.
These generators use no network access or external capture.

## Moby Hyphenator II break table

`tools/hyphenation/gen_hyphdata.py` generates
`src/unified_libs/hyphenation/hyph_data.py` from Grady Ward's public-domain
Moby Hyphenator II word list (Project Gutenberg e-text 3204). The generator's
docstring documents the source path. No copyright notice is required;
`THIRD_PARTY_NOTICES.md` records the source for provenance.

## Reviewed textprep golden fixtures

`tests/textprep/golden/textprep_golden.json` and
`tests/textprep/golden/linebreak_cases.json` are checked-in vectors
for Unicode segmentation, bidi, analysis, measurement, rich-inline layout, and
line breaking. Their `provenance` records identify them as rule-based vectors
derived from owned oracles and Unicode 17.0.0 behavior, with no external
capture.

The original offline generator script (`textprep-vectors`,
referenced by the test docstrings and the JSON `provenance.generator` field) is
absent from this repository snapshot. The JSON fixtures are the reviewed source
of truth. Treat any fixture change as a deliberate behavior change
against the Unicode/layout rules; do not regenerate blindly or copy from an
external implementation.

## STIX Two Math constants and glyph bounds

`src/unified_libs/math/layout/stix_constants.py` and
`src/unified_libs/math/layout/stix_ink_data.py` hold numeric data extracted from
STIX Two Math Regular (upstream project:
<https://github.com/stipub/stixfonts>). unified-libs does not redistribute the
font binary.

- `tools/extract_math_constants.py` reads the OpenType `MATH` table with
  `fontTools` and emits `stix_constants.py` (MATH constants, with ratios as
  fractions of the em where appropriate).
- `tools/extract_math_ink_bounds.py` reads the `glyf` outline bounds with
  `fontTools` and emits `stix_ink_data.py`. The generated file records the
  source font's SHA-256 digest
  (`562551b15b836e6e01d1b7350909baf3c8c8d83260c1190fbf4544333e6936de` in the
  current revision) and units per em.

Both extraction scripts accept the STIX Two Math Regular font path as an
argument or through the `STIX_TWO_MATH_FONT` environment variable. They are
developer tools only; `fontTools` is not a runtime dependency of unified-libs.
`STIX-Two-Math-LICENSE.txt` holds the STIX Two Math copyright notice and the
full SIL Open Font License 1.1 text; `THIRD_PARTY_NOTICES.md` has the
attribution summary.
