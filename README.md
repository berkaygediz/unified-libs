# unified-libs

A collection of standalone, standard-library-only Python libraries. Each
library is included in the base wheel and can also be selected through an
optional extra so downstream projects can declare the capabilities they use.

## Install

The package is distributed from the repository and is not published to PyPI.
Install it directly from Git or build a wheel locally:

```bash
# Install straight from the repository (extras work the same way)
pip install "unified-libs @ git+https://github.com/berkaygediz/unified-libs.git"
pip install "unified-libs[unicode-text] @ git+https://github.com/berkaygediz/unified-libs.git"

# Or build the wheel locally and install it
git clone https://github.com/berkaygediz/unified-libs.git
cd unified-libs
uv build
pip install dist/unified_libs-2.0.0-py3-none-any.whl
```

All libraries are included in the base wheel. The extras exist so downstream
projects can declare the capabilities they use; they do not pull additional
packages. Tagged releases attach the built wheel and source archive to the
GitHub release.

## Libraries

| Extra | Import | Purpose |
| --- | --- | --- |
| `unicode-text` | `unified_libs.unicode_text` | UTF-16 helpers, Unicode segmentation, bidi and line-break tables |
| `xml` | `unified_libs.xml` | Lightweight XML reading, writing and escaping helpers |
| `cfb` | `unified_libs.cfb` | Compound File Binary container reader and writer |
| `odttf` | `unified_libs.odttf` | Open XML embedded font obfuscation and deobfuscation |
| `ooxml-crypto` | `unified_libs.ooxml_crypto` | Agile encryption helpers for OOXML packages |
| `table-formula` | `unified_libs.table_formula` | Spreadsheet formula parsing and dependency analysis |
| `hyphenation` | `unified_libs.hyphenation` | Hyphenation dictionaries and pattern matching |
| `textprep` | `unified_libs.textprep` | Text preparation, normalization and line-break helpers |
| `math` | `unified_libs.math` | MathML parsing, OMML conversion and math layout helpers |

```python
from unified_libs.unicode_text import utf16_length
from unified_libs.xml import parse_xml
```

## Requirements

- Python 3.12 or newer.
- No third-party runtime dependencies. Every library uses only the Python
  standard library. Internal imports stay within the owning package; libraries
  do not import each other unless explicitly documented.

## Development

```bash
uv sync --extra dev
uv run pytest
uv run ruff check src tests benchmarks tools
uv run python -m build
```

The formula parser specification lives in
[docs/table_formula_spec.md](docs/table_formula_spec.md). Third-party data and
license notices are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. Support
channels are listed in [SUPPORT.md](SUPPORT.md), security reports follow
[SECURITY.md](SECURITY.md), and participation is governed by
[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## License

Apache-2.0. See [LICENSE](LICENSE), [NOTICE](NOTICE), and
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
