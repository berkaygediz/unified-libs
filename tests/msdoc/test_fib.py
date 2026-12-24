# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""FIB header parsing tests."""

from __future__ import annotations

import pytest

from unified_libs.msdoc.errors import DocError
from unified_libs.msdoc.fib import Fib, parse_fib

from ._helpers import build_fib_bytes


def test_parse_fib_reads_story_counts_and_pairs() -> None:
    longs = [0] * 11
    longs[3] = 11
    longs[4] = 12
    longs[5] = 13
    longs[6] = 0
    longs[7] = 14
    longs[8] = 15
    longs[9] = 16
    longs[10] = 17
    raw = build_fib_bytes(
        flags=0x0004 | 0x0100 | 0x0200,
        longs=longs,
        pairs={1: (100, 20), 33: (240, 0)},
    )
    fib = parse_fib(raw)
    assert fib.nFib == 0xC1
    assert fib.lid == 0x0409
    assert fib.f_encrypted is True
    assert fib.f_complex is True
    assert fib.table_stream == "1Table"
    assert fib.ccp_text == 11
    assert fib.ccp_ftn == 12
    assert fib.ccp_hdd == 13
    assert fib.reserved3 == 0
    assert fib.ccp_atn == 14
    assert fib.ccp_edn == 15
    assert fib.ccp_txbx == 16
    assert fib.ccp_hdr_txbx == 17
    assert fib.pair(1) == (100, 20)
    assert fib.pair(33) is None
    assert fib.pair(34) is None


def test_fib_pair_out_of_range_is_none() -> None:
    raw = build_fib_bytes(pairs={1: (10, 20)})
    fib = parse_fib(raw)
    assert fib.pair(0) is None
    assert fib.pair(1) == (10, 20)
    assert fib.pair(2) is None
    assert fib.pair(-1) is None
    assert isinstance(fib, Fib)


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"\xec\xa5" + bytes(0x20),
        build_fib_bytes(n_fib=192),
    ],
)
def test_parse_fib_rejects_short_or_pre_word97_headers(raw: bytes) -> None:
    with pytest.raises(DocError):
        parse_fib(raw)


def test_parse_fib_rejects_truncated_variable_tail() -> None:
    valid = build_fib_bytes(longs=[0] * 11)
    with pytest.raises(DocError):
        parse_fib(valid[:-4])
    with pytest.raises(DocError):
        parse_fib(valid[:0x24])
    short_longs = bytearray(valid)
    short_longs[0x22:0x24] = b"\x03\x00"
    with pytest.raises(DocError):
        parse_fib(bytes(short_longs))


def test_parse_fib_rejects_bad_csw_bounds() -> None:
    raw = bytearray(build_fib_bytes(longs=[0] * 11))
    raw[0x20:0x22] = b"\xff\x00"
    with pytest.raises(DocError):
        parse_fib(bytes(raw))


@pytest.mark.parametrize("index", [3, 4, 5, 7, 8, 9, 10])
def test_parse_fib_rejects_negative_story_counts(index: int) -> None:
    longs = [0] * 11
    longs[index] = -1
    with pytest.raises(DocError):
        parse_fib(build_fib_bytes(longs=longs))
