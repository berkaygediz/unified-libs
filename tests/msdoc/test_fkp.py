# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""FKP (CHPX / PAPX) reader tests."""

from __future__ import annotations

import struct

import pytest

from unified_libs.msdoc.errors import DocError
from unified_libs.msdoc.fib import PAIR_PLCF_BTE_CHPX, PAIR_PLCF_BTE_PAPX
from unified_libs.msdoc.fkp import ChpxRun, PapxRun, read_chpx_fkp, read_papx_fkp
from unified_libs.msdoc.sprm import SPRM_CFBOLD, SPRM_CPICLOCATION, Prl

from ._helpers import make_fib


def _chpx_fixture() -> tuple[bytes, bytes, bytes]:
    word = bytearray(2048)
    page = memoryview(word)[512:1024]
    struct.pack_into("<3I", page, 0, 0, 5, 10)
    page[12] = 0
    page[13] = 10
    page[20] = 3
    page[21:24] = struct.pack("<H", SPRM_CFBOLD) + b"\x01"
    page[511] = 2
    table = struct.pack("<III", 0, 5, 1)
    fib = make_fib({PAIR_PLCF_BTE_CHPX: (0, len(table))})
    return bytes(word), table, fib


def _papx_fixture() -> tuple[bytes, bytes, bytes]:
    word = bytearray(2048)
    page = memoryview(word)[1536:2048]
    struct.pack_into("<3I", page, 0, 0, 5, 10)
    page[12] = 0
    page[12 + 13] = 100
    page[200] = 3
    struct.pack_into("<H", page, 201, 5)
    page[203:206] = struct.pack("<H", SPRM_CFBOLD) + b"\x01"
    page[511] = 2
    table = struct.pack("<III", 0, 5, 3)
    fib = make_fib({PAIR_PLCF_BTE_PAPX: (0, len(table))})
    return bytes(word), table, fib


def test_read_chpx_fkp_decodes_runs() -> None:
    word, table, fib = _chpx_fixture()
    assert read_chpx_fkp(word, table, fib) == (
        ChpxRun(0, 5, ()),
        ChpxRun(5, 10, (Prl(SPRM_CFBOLD, b"\x01"),)),
    )


def test_read_papx_fkp_decodes_default_and_explicit_runs() -> None:
    word, table, fib = _papx_fixture()
    assert read_papx_fkp(word, table, fib) == (
        PapxRun(0, 5, 0, ()),
        PapxRun(5, 10, 5, (Prl(SPRM_CFBOLD, b"\x01"),)),
    )


def test_fkp_readers_skip_empty_pages() -> None:
    word = bytearray(2048)
    table = struct.pack("<III", 0, 5, 2)
    fib = make_fib({PAIR_PLCF_BTE_CHPX: (0, len(table)), PAIR_PLCF_BTE_PAPX: (0, len(table))})
    assert read_chpx_fkp(bytes(word), table, fib) == ()
    assert read_papx_fkp(bytes(word), table, fib) == ()


def test_fkp_readers_require_index_pairs() -> None:
    fib = make_fib()
    with pytest.raises(DocError):
        read_chpx_fkp(b"", b"", fib)
    with pytest.raises(DocError):
        read_papx_fkp(b"", b"", fib)


@pytest.mark.parametrize("lcb", [0, 3, 5, 7])
def test_fkp_plc_bte_rejects_invalid_length(lcb: int) -> None:
    fib = make_fib({PAIR_PLCF_BTE_CHPX: (0, lcb)})
    with pytest.raises(DocError):
        read_chpx_fkp(b"", b"\x00" * 16, fib)


def test_chpx_fkp_rejects_out_of_bounds_page_and_counts() -> None:
    table = struct.pack("<III", 0, 5, 10)
    fib = make_fib({PAIR_PLCF_BTE_CHPX: (0, len(table))})
    with pytest.raises(DocError):
        read_chpx_fkp(b"", table, fib)
    word = bytearray(1024)
    word[512 + 511] = 0x66
    with pytest.raises(DocError):
        read_chpx_fkp(bytes(word), table, fib)


def test_chpx_fkp_grpprl_cannot_consume_crun_byte() -> None:
    word = bytearray(1024)
    page = memoryview(word)[512:1024]
    struct.pack_into("<2I", page, 0, 0, 5)
    page[8] = 254  # bOffset 254 -> Chpx starts at byte 508
    page[508] = 3  # cb includes the trailing crun byte at 511
    page[509:511] = struct.pack("<H", SPRM_CFBOLD)
    page[511] = 1  # crun, not grpprl operand data
    table = struct.pack("<III", 0, 5, 1)
    fib = make_fib({PAIR_PLCF_BTE_CHPX: (0, len(table))})
    with pytest.raises(DocError):
        read_chpx_fkp(bytes(word), table, fib)


def test_papx_fkp_decodes_cb_prime_and_rejects_zero() -> None:
    word = bytearray(2048)
    page = memoryview(word)[1536:2048]
    struct.pack_into("<2I", page, 0, 0, 5)
    page[8] = 100  # BxPap bOffset 100 -> Papx starts at byte 200
    page[200] = 0  # cb == 0: cb' form
    page[201] = 4  # cb' = 4 words -> 8-byte GrpPrlAndIstd
    struct.pack_into("<H", page, 202, 5)
    page[204:206] = struct.pack("<H", SPRM_CPICLOCATION)
    page[206:210] = struct.pack("<i", -7)
    page[511] = 1  # cpara
    table = struct.pack("<III", 0, 5, 3)
    fib = make_fib({PAIR_PLCF_BTE_PAPX: (0, len(table))})
    assert read_papx_fkp(bytes(word), table, fib) == (
        PapxRun(0, 5, 5, (Prl(SPRM_CPICLOCATION, struct.pack("<i", -7)),)),
    )
    page[201] = 0
    with pytest.raises(DocError):
        read_papx_fkp(bytes(word), table, fib)


def test_papx_fkp_rejects_out_of_bounds_structures() -> None:
    word, table, fib = _papx_fixture()
    broken = bytearray(word)
    broken[1536 + 200] = 0
    broken[1536 + 201] = 0
    with pytest.raises(DocError):
        read_papx_fkp(bytes(broken), table, fib)
    word2, table2, fib2 = _papx_fixture()
    bad = bytearray(word2)
    bad[1536 + 12 + 13] = 250
    with pytest.raises(DocError):
        read_papx_fkp(bytes(bad), table2, fib2)
    bad[1536 + 12 + 13] = 255
    with pytest.raises(DocError):
        read_papx_fkp(bytes(bad), table2, fib2)
    overfull = bytearray(2048)
    overfull[1536 + 511] = 0x1E
    fib3 = make_fib({PAIR_PLCF_BTE_PAPX: (0, len(table2))})
    with pytest.raises(DocError):
        read_papx_fkp(bytes(overfull), table2, fib3)


@pytest.mark.parametrize("pair", [(0, 3), (0, 10), (10, 16), (0, 20)])
def test_fkp_plc_bte_rejects_bad_lengths_and_bounds(pair: tuple[int, int]) -> None:
    fib = make_fib({PAIR_PLCF_BTE_CHPX: pair})
    with pytest.raises(DocError):
        read_chpx_fkp(b"", b"\x00" * 16, fib)


def test_fkp_empty_plc_bte_returns_no_runs() -> None:
    table = b"\x00" * 4
    fib = make_fib({PAIR_PLCF_BTE_CHPX: (0, 4), PAIR_PLCF_BTE_PAPX: (0, 4)})
    assert read_chpx_fkp(b"", table, fib) == ()
    assert read_papx_fkp(b"", table, fib) == ()


def test_fkp_rejects_truncated_pages_and_chpx_boundaries() -> None:
    table = struct.pack("<3I", 0, 5, 0)
    fib = make_fib({PAIR_PLCF_BTE_CHPX: (0, len(table))})
    with pytest.raises(DocError):
        read_chpx_fkp(b"\x00" * 511, table, fib)

    word = bytearray(2048)
    page = memoryview(word)[512:1024]
    struct.pack_into("<2I", page, 0, 0, 5)
    page[8] = 250  # bOffset 250 -> Chpx at byte 500
    page[500] = 20  # cb runs past the FKP page
    page[511] = 1
    table2 = struct.pack("<3I", 0, 5, 1)
    fib2 = make_fib({PAIR_PLCF_BTE_CHPX: (0, len(table2))})
    with pytest.raises(DocError):
        read_chpx_fkp(bytes(word), table2, fib2)


def test_papx_fkp_rejects_truncated_and_short_papx_records() -> None:
    word, table, fib = _papx_fixture()
    over = bytearray(word)
    over[1536 + 200] = 255  # cb=255 makes GrpPrlAndIstd run past the page
    with pytest.raises(DocError):
        read_papx_fkp(bytes(over), table, fib)
    short = bytearray(word)
    short[1536 + 200] = 1  # cb=1 gives a one-byte GrpPrlAndIstd
    with pytest.raises(DocError):
        read_papx_fkp(bytes(short), table, fib)
