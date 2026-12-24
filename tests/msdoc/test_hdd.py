# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Header/footer story (HDD) extraction tests."""

from __future__ import annotations

import struct

import pytest

from unified_libs.msdoc.errors import DocError
from unified_libs.msdoc.fib import PAIR_CLX, PAIR_PLCF_HDD
from unified_libs.msdoc.hdd import (
    BAND_FIELDS,
    LEAD_MARKERS,
    extract_story,
    read_plcf_hdd,
    section_bands,
)
from unified_libs.msdoc.piece import FComplexUnsupported

from ._helpers import make_fib


def test_hdd_constants() -> None:
    assert BAND_FIELDS == (
        "header_even",
        "header",
        "footer_even",
        "footer",
        "header_first",
        "footer_first",
    )
    assert LEAD_MARKERS == frozenset("\x03\x04\x08")


def test_read_plcf_hdd_returns_intervals() -> None:
    table = struct.pack("<5I", 0, 5, 5, 10, 15)
    fib = make_fib({PAIR_PLCF_HDD: (0, len(table))}, ccp_hdd=15)
    assert read_plcf_hdd(table, fib) == ((0, 5), (5, 5), (5, 10), (10, 15))
    assert read_plcf_hdd(table, make_fib({PAIR_PLCF_HDD: (0, len(table))}, ccp_hdd=0)) == ()
    assert read_plcf_hdd(table, make_fib()) == ()


@pytest.mark.parametrize("lcb", [4, 7, 10])
def test_read_plcf_hdd_rejects_invalid_length(lcb: int) -> None:
    fib = make_fib({PAIR_PLCF_HDD: (0, lcb)}, ccp_hdd=5)
    with pytest.raises(DocError):
        read_plcf_hdd(b"\x00" * 20, fib)


def test_read_plcf_hdd_zero_length_is_absent() -> None:
    fib = make_fib({PAIR_PLCF_HDD: (0, 0)}, ccp_hdd=5)
    assert read_plcf_hdd(b"", fib) == ()


def test_read_plcf_hdd_rejects_out_of_bounds() -> None:
    fib = make_fib({PAIR_PLCF_HDD: (10, 16)}, ccp_hdd=5)
    with pytest.raises(DocError):
        read_plcf_hdd(b"\x00" * 20, fib)


def test_section_bands_prefers_last_non_empty_group() -> None:
    empty = (0, 0)
    group0 = ((0, 1), (1, 2), (2, 2), (2, 2), (2, 2), (2, 2))
    group1 = ((0, 3), (3, 4), (4, 4), (4, 4), (4, 4), (4, 4))
    assert section_bands(()) == ()
    assert section_bands(((0, 1),) * 5) == ()
    assert section_bands(group1) == group1
    assert section_bands(group0) == group0
    assert section_bands(tuple(group0) + (empty,)) == group0
    assert section_bands(tuple(group0) + tuple(group1)) == group1
    assert section_bands((empty,) * 6 + tuple(group1) + (empty,)) == group1
    assert section_bands(tuple(group0) + (empty,) * 6 + (empty,)) == group0
    assert section_bands((empty,) * 13) == (empty,) * 6


def _clx_for_text(length: int) -> bytes:
    plc = struct.pack("<IIHIH", 0, length, 0, 0x40000000, 0)
    return b"\x02" + struct.pack("<I", len(plc)) + plc


def test_extract_story_decodes_ranges_and_rejects_bounds() -> None:
    word = b"Header!"
    clx = _clx_for_text(len(word))
    fib = make_fib({PAIR_CLX: (0, len(clx))}, ccp_text=len(word), ccp_hdd=len(word))
    assert extract_story(word, clx, fib, 0, len(word)) == "Header!"
    assert extract_story(word, clx, fib, 0, 3) == "Hea"
    assert extract_story(word, clx, fib, 4, 6) == "er"
    assert extract_story(word, clx, fib, 3, 3) == ""
    with pytest.raises(DocError):
        extract_story(word, clx, fib, 0, len(word) + 2)
    with pytest.raises(FComplexUnsupported):
        extract_story(word, clx, make_fib(f_complex=True), 0, 2)


def test_extract_story_measures_supplementary_characters_in_cp_units() -> None:
    text = "H\U0001f600!"
    assert len(text) == 3
    word = text.encode("utf-16-le")
    plc = struct.pack("<IIHIH", 0, 4, 0, 0, 0)
    clx = b"\x02" + struct.pack("<I", len(plc)) + plc
    fib = make_fib({PAIR_CLX: (0, len(clx))}, ccp_text=4, ccp_hdd=4)
    assert extract_story(word, clx, fib, 0, 4) == text
    assert extract_story(word, clx, fib, 0, 3) == "H\U0001f600"
    with pytest.raises(DocError):
        extract_story(word, clx, fib, 0, 5)
