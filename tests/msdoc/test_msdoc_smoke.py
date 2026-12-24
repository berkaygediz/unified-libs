# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Smoke tests for the unified_libs.msdoc package surface."""

from __future__ import annotations

import importlib
import pkgutil

import unified_libs.msdoc as msdoc
from unified_libs.msdoc import DocError, EncryptedDocError, parse_fib


def test_msdoc_exports_document_errors() -> None:
    assert issubclass(EncryptedDocError, DocError)
    assert msdoc.Fib.__name__ == "Fib"
    assert callable(msdoc.extract_text)


def test_msdoc_module_all_tables_are_complete_and_sorted() -> None:
    assert list(msdoc.__all__) == sorted(msdoc.__all__)
    for name in msdoc.__all__:
        assert hasattr(msdoc, name), name
    for module_info in pkgutil.iter_modules(msdoc.__path__):
        module = importlib.import_module(f"{msdoc.__name__}.{module_info.name}")
        exported = getattr(module, "__all__", None)
        assert exported is not None, module.__name__
        assert list(exported) == sorted(exported), module.__name__
        for name in exported:
            assert hasattr(module, name), (module.__name__, name)


def test_msdoc_parse_fib_flags_and_language() -> None:
    from ._helpers import build_fib_bytes

    longs = [0] * 11
    longs[3] = 12
    raw = build_fib_bytes(lid=0x041F, flags=0x0200, longs=longs)
    fib = parse_fib(raw)
    assert fib.lid == 0x041F
    assert fib.table_stream == "1Table"
    assert fib.f_encrypted is False
    assert fib.ccp_text == 12
    assert fib.pair(0) is None


def test_msdoc_parse_fib_rejects_non_word_signature() -> None:
    from ._helpers import build_fib_bytes

    raw = build_fib_bytes(w_ident=0x1234)
    try:
        parse_fib(raw)
    except DocError as exc:
        assert "wIdent" in str(exc)
    else:
        raise AssertionError("parse_fib accepted a non-Word signature")
