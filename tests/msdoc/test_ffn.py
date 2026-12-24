# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""SttbfFfn (font name table) tests."""

from __future__ import annotations

import struct

import pytest

from unified_libs.msdoc.errors import DocError
from unified_libs.msdoc.ffn import read_font_names
from unified_libs.msdoc.fib import PAIR_STTB_FFN

from ._helpers import make_fib


def _entry(name: str) -> bytes:
    encoded = name.encode("utf-16-le") + b"\x00\x00"
    entry = bytearray(40 + len(encoded) + 4)
    entry[0] = len(entry) - 1
    entry[40 : 40 + len(encoded)] = encoded
    return bytes(entry)


def test_read_font_names_in_table_order() -> None:
    blob = struct.pack("<I", 2) + _entry("Calibri") + _entry("Arial")
    fib = make_fib({PAIR_STTB_FFN: (0, len(blob))})
    assert read_font_names(blob, fib) == ("Calibri", "Arial")
    table = b"\x00" * 4 + blob
    fib = make_fib({PAIR_STTB_FFN: (4, len(blob))})
    assert read_font_names(table, fib) == ("Calibri", "Arial")


def test_read_font_names_missing_or_short() -> None:
    assert read_font_names(b"", make_fib()) == ()
    fib = make_fib({PAIR_STTB_FFN: (0, 2)})
    assert read_font_names(b"\x00\x00", fib) == ()


def test_read_font_names_truncated_table_raises() -> None:
    fib = make_fib({PAIR_STTB_FFN: (0, 20)})
    with pytest.raises(DocError):
        read_font_names(b"\x00" * 4, fib)


def test_read_font_names_stops_on_truncated_entries() -> None:
    blob = struct.pack("<I", 3) + _entry("Calibri")
    fib = make_fib({PAIR_STTB_FFN: (0, len(blob))})
    assert read_font_names(blob, fib) == ("Calibri",)


def test_read_font_names_does_not_read_past_entry_boundary() -> None:
    first = bytearray(44)
    first[0] = len(first) - 1
    first[40:44] = "AB".encode("utf-16-le")
    blob = struct.pack("<I", 2) + bytes(first) + _entry("CD")
    fib = make_fib({PAIR_STTB_FFN: (0, len(blob))})
    assert read_font_names(blob, fib) == ("AB", "CD")
