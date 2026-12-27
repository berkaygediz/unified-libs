# unified-libs

Standalone, standard-library-only Python libraries. Every library ships in the
base wheel and as an optional extra.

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
pip install dist/unified_libs-2.3.0-py3-none-any.whl
```

The base wheel always includes all 14 libraries. The per-library extras
(`unicode-text`, `xml`, `cfb`, `odttf`, `ooxml-crypto`, `table-formula`,
`hyphenation`, `textprep`, `math`, `metafile`, `msdoc`, `ooxml`, `opc`, `svg`) add no runtime
packages; they exist only so downstream projects can declare the capabilities
they use. `all` is an empty convenience marker for requesting every library;
`dev` installs development tooling (`pytest`, `ruff`, and `build`). Tagged
releases attach the built wheel and source archive to the GitHub release.

## Libraries

| Extra | Import | Purpose |
| --- | --- | --- |
| `unicode-text` | `unified_libs.unicode_text` | UTF-16 code-unit helpers and UAX #29 grapheme/word segmentation (no bidi or line-break tables) |
| `xml` | `unified_libs.xml` | Strict/tolerant XML parsing, node model, emitter/writer helpers, and generic tree queries in `unified_libs.xml.nodes` |
| `cfb` | `unified_libs.cfb` | Read-only Compound File Binary (OLE2) container reader |
| `odttf` | `unified_libs.odttf` | Open XML embedded font obfuscation and deobfuscation |
| `ooxml-crypto` | `unified_libs.ooxml_crypto` | Encrypted OOXML detection and MS-OFFCRYPTO `EncryptionInfo` header inspection |
| `table-formula` | `unified_libs.table_formula` | Table formula parsing, evaluation, and numeric/picture formatting |
| `hyphenation` | `unified_libs.hyphenation` | Moby Hyphenator II break-table lookup and soft-hyphen insertion |
| `textprep` | `unified_libs.textprep` | Text normalization/analysis, bidi levels, line breaking, layout, and measurement helpers |
| `math` | `unified_libs.math` | MathML parsing/serialization, OMML and LaTeX conversion, and math layout helpers |
| `metafile` | `unified_libs.metafile` | Pure-stdlib WMF and EMF vector metafile parsing into geometric primitives |
| `msdoc` | `unified_libs.msdoc` | Legacy binary (MS-DOC) structure parsing helpers for FIB, piece tables, formatting, styles, sections, tables, notes, fonts, and pictures |
| `ooxml` | `unified_libs.ooxml` | OOXML unit conversions, schema order, theme parsing, font embedding, missing sentinels, shape geometry, and WordprocessingML IR/decoders |
| `opc` | `unified_libs.opc` | Open Packaging Conventions archive access, relationships, content types, media packing, and stable ZIP rewrite helpers |
| `svg` | `unified_libs.svg` | Pure-stdlib Scalable Vector Graphics (SVG / SVGZ) path, shape, style, transform, gradient, and text decoder |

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
- `odttf`, `hyphenation`, `table_formula`, `metafile`, and `msdoc` are self-contained.
- `textprep` -> `unicode_text`
- `ooxml_crypto` -> `cfb`
- `ooxml` -> `xml`, `odttf`, `math`
- `opc` -> `xml`

All other libraries are self-contained. Shared primitives live in their owning
lower-level package to avoid duplication.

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

The 12 benchmark scripts are `cfb.py`, `hyphenation.py`, `math.py`, `msdoc.py`,
`odttf.py`, `ooxml.py`, `ooxml_crypto.py`, `opc.py`, `table_formula.py`,
`textprep.py`, `unicode_text.py`, and `xml.py`.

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
