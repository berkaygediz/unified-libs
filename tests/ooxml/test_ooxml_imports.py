# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Import-isolation and lazy root-export smoke tests for the OOXML package."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pytest

import unified_libs


def _imported_modules(code: str) -> set[str]:
    package_root = pathlib.Path(unified_libs.__file__).resolve().parent.parent
    script = (
        "import json, sys\n"
        f"sys.path.insert(0, {str(package_root)!r})\n"
        f"{code}\n"
        "print(json.dumps(sorted(m for m in sys.modules "
        "if m.startswith('unified_libs'))))\n"
    )
    completed = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return set(json.loads(completed.stdout))


def test_ooxml_units_import_does_not_pull_heavy_subpackages() -> None:
    modules = _imported_modules("import unified_libs.ooxml.units")
    assert "unified_libs.ooxml.units" in modules
    assert "unified_libs.ooxml.wml" not in modules
    assert "unified_libs.math" not in modules
    assert "unified_libs.odttf" not in modules
    assert "unified_libs.xml" not in modules
    assert not any(m.startswith("unified_libs.math.") for m in modules)


def test_wml_import_does_not_pull_math_eagerly() -> None:
    modules = _imported_modules("import unified_libs.ooxml.wml")
    assert "unified_libs.ooxml.wml" in modules
    assert "unified_libs.math" not in modules
    assert not any(m.startswith("unified_libs.math.") for m in modules)
    assert "unified_libs.odttf" not in modules


def test_root_exports_are_lazy_and_all_is_narrow() -> None:
    import unified_libs.ooxml as ooxml
    import unified_libs.ooxml.units as units
    import unified_libs.ooxml.wml as wml

    assert "twips_to_px" in ooxml.__all__
    assert "ODTTF_CONTENT_TYPE" in ooxml.__all__
    assert "parse_styles_xml" not in ooxml.__all__
    assert "IRRunProps" not in ooxml.__all__
    assert ooxml.IRRunProps is wml.IRRunProps
    assert ooxml.parse_styles_xml is wml.parse_styles_xml
    assert ooxml.twips_to_px is units.twips_to_px
    assert set(ooxml.__all__) <= set(dir(ooxml))
    with pytest.raises(AttributeError):
        _ = ooxml.no_such_export

    namespace: dict[str, object] = {}
    exec(
        "from unified_libs.ooxml import IRRunProps, parse_wml_xml",
        namespace,
    )
    assert namespace["IRRunProps"] is wml.IRRunProps
    assert namespace["parse_wml_xml"] is wml.parse_wml_xml
