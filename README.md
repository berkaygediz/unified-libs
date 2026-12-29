# unified-libs

Standalone, standard-library-only Python libraries for text, XML, OOXML,
OpenDocument, and spreadsheet processing. Every library ships in the base wheel
and is declared as an optional extra.

## Install

Install the released package from PyPI:

```bash
pip install unified-libs
# or with uv
uv add unified-libs
```

Extras work the same way:

```bash
pip install "unified-libs[unicode-text]"
pip install "unified-libs[all]"
```

Build and install a wheel from a source checkout:

```bash
git clone https://github.com/berkaygediz/unified-libs.git
cd unified-libs
uv build
pip install dist/unified_libs-*.whl
```

The base wheel always includes all 19 libraries. The per-library extras
(`unicode-text`, `xml`, `cfb`, `odttf`, `ooxml-crypto`, `table-formula`,
`hyphenation`, `textprep`, `math`, `metafile`, `msdoc`, `ooxml`, `opc`, `svg`,
`sheet`, `numfmt`, `xlsx`, `xls`, `ods`) add no runtime packages; they exist so
downstream projects can declare the capabilities they use. `all` is an empty
convenience marker for requesting every library; `dev` installs development
tooling (`pytest`, `ruff`, and `build`). Tagged releases attach the built wheel
and source archive to the GitHub release.

## Libraries

| Extra | Import | Purpose |
| --- | --- | --- |
| `unicode-text` | `unified_libs.unicode_text` | UTF-16 code-unit helpers and UAX #29 grapheme/word segmentation |
| `xml` | `unified_libs.xml` | Strict/tolerant XML parsing, node model, emitter/writer helpers, and tree queries |
| `cfb` | `unified_libs.cfb` | Read-only Compound File Binary (OLE2) container reader |
| `odttf` | `unified_libs.odttf` | Open XML embedded font obfuscation and deobfuscation |
| `ooxml-crypto` | `unified_libs.ooxml_crypto` | Encrypted OOXML/ODT detection, MS-OFFCRYPTO `EncryptionInfo` parsing, and AES-256 Agile/Standard encryption & decryption |
| `table-formula` | `unified_libs.table_formula` | Table formula parsing, evaluation, and numeric/picture formatting |
| `hyphenation` | `unified_libs.hyphenation` | Multilingual break-table and algorithmic hyphenation with soft-hyphen insertion |
| `textprep` | `unified_libs.textprep` | Text normalization/analysis, bidi levels, line breaking, layout, and measurement helpers |
| `math` | `unified_libs.math` | MathML parsing/serialization, OMML and LaTeX conversion, and math layout helpers |
| `metafile` | `unified_libs.metafile` | Pure-stdlib WMF and EMF vector metafile parsing into geometric primitives |
| `msdoc` | `unified_libs.msdoc` | Legacy binary document structure parsing helpers for FIB, piece tables, formatting, styles, sections, tables, notes, fonts, and pictures |
| `ooxml` | `unified_libs.ooxml` | OOXML unit conversions, schema order, themes, font embedding, DrawingML charts/diagrams/shapes, and WordprocessingML IR/decoders |
| `opc` | `unified_libs.opc` | Open Packaging Conventions archive access, relationships, content types, media packing, and stable ZIP rewrite helpers |
| `svg` | `unified_libs.svg` | Pure-stdlib Scalable Vector Graphics (SVG / SVGZ) path, shape, style, transform, gradient, and text decoder |
| `sheet` | `unified_libs.sheet` | Spreadsheet coordinates, ranges, sheet/workbook structures, and formula evaluation primitives |
| `numfmt` | `unified_libs.numfmt` | OpenXML spreadsheet number, currency, percentage, date, and duration format parser and formatter |
| `xlsx` | `unified_libs.xlsx` | Pure-stdlib OOXML SpreadsheetML (`.xlsx`) reader and writer |
| `xls` | `unified_libs.xls` | Pure-stdlib legacy BIFF8 (`.xls`) workbook reader over CFB |
| `ods` | `unified_libs.ods` | Pure-stdlib OpenDocument Spreadsheet (`.ods`) reader and writer |

```python
from unified_libs.unicode_text import u16_len
from unified_libs.xml import parse_strict
```

## Requirements

- Python 3.12 or newer (tested on 3.12, 3.13, and 3.14).
- No third-party runtime dependencies; every library uses only the Python
  standard library.

### Dependencies

Imports stay inside the owning package unless a documented one-way dependency
on a lower-level unified-libs package avoids duplicate shared code. The
dependency graph is acyclic. Current edges:

- `cfb`, `unicode_text`, and `xml` are dependency-free lower layers.
- `math` -> `xml`, `unicode_text`
- `odttf`, `hyphenation`, `table_formula`, `metafile`, `msdoc`, `svg`, `sheet`, and `numfmt` are self-contained.
- `textprep` -> `unicode_text`
- `ooxml_crypto` -> `cfb`
- `ooxml` -> `xml`, `odttf`, `math`
- `opc` -> `xml`
- `xlsx` -> `opc`, `xml`, `sheet`, `numfmt`
- `xls` -> `cfb`, `sheet`
- `ods` -> `xml`, `sheet`

## Development

```bash
uv sync --locked --extra dev
uv run pytest
uv run ruff check src tests benchmarks tools
uv run python -m build
```

## Benchmarks

Run all benchmark scripts in `benchmarks/` through the subprocess runner, which
uses `python -P` and a per-script timeout:

```bash
uv run python tools/lib_benchmarks.py
uv run python tools/lib_benchmarks.py --lib math
```

Run one benchmark directly with `-P` so `benchmarks/xml.py` cannot shadow the
standard-library `xml` package:

```bash
uv run python -P benchmarks/math.py
uv run python -P benchmarks/ooxml.py
```

The 13 benchmark scripts cover `cfb.py`, `hyphenation.py`, `math.py`, `msdoc.py`,
`odttf.py`, `ooxml.py`, `ooxml_crypto.py`, `opc.py`, `svg.py`,
`table_formula.py`, `textprep.py`, `unicode_text.py`, and `xml.py`.

- Formula parser specification: [docs/table_formula_spec.md](docs/table_formula_spec.md)
- Data and golden provenance: [docs/provenance.md](docs/provenance.md)
- Third-party data and license notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. Support
channels are in [SUPPORT.md](SUPPORT.md); security reports follow
[SECURITY.md](SECURITY.md); participation is governed by
[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## License

Apache-2.0. See [LICENSE](LICENSE), [NOTICE](NOTICE),
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), and
[STIX-Two-Math-LICENSE.txt](STIX-Two-Math-LICENSE.txt).
