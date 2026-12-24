# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Piece table (Clx / PlcPcd) decoding tests."""

from __future__ import annotations

import struct
import time

import pytest

from unified_libs.msdoc.errors import DocError
from unified_libs.msdoc.fib import PAIR_CLX
from unified_libs.msdoc.piece import (
    FComplexUnsupported,
    Piece,
    cp_for_byte,
    extract_range,
    extract_text,
    piece_for_cp,
    read_pieces,
)

from ._helpers import make_fib


def _clx(entries: list[tuple[int, int, int, int, int]]) -> bytes:
    """Build a Pcdt payload from ``(cp_start, cp_end, fc, compressed, prm)``."""
    cps = [entries[0][0]] + [entry[1] for entry in entries]
    pcds = bytearray()
    for _, _, fc, compressed, prm in entries:
        raw_fc = fc | (0x40000000 if compressed else 0)
        pcds += struct.pack("<HIH", 0, raw_fc, prm)
    payload = struct.pack(f"<{len(cps)}I", *cps) + bytes(pcds)
    return b"\x02" + struct.pack("<I", len(payload)) + payload


def test_piece_fc_and_byte_mapping() -> None:
    compressed = Piece(cp_start=0, cp_end=3, fc_base=0, compressed=True)
    assert compressed.fc_of(2) == 4
    assert compressed.byte_of(2) == 2
    unicode_piece = Piece(cp_start=3, cp_end=5, fc_base=16, compressed=False)
    assert unicode_piece.fc_of(4) == 18
    assert unicode_piece.byte_of(4) == 18


def test_read_pieces_and_cp_byte_lookup() -> None:
    clx = _clx([(0, 3, 0, 1, 7), (3, 5, 16, 0, 0)])
    table = b"\x00" * 4 + clx
    fib = make_fib({PAIR_CLX: (4, len(clx))}, ccp_text=5)
    pieces = read_pieces(table, fib)
    assert [(p.cp_start, p.cp_end, p.fc_base, p.compressed, p.prm) for p in pieces] == [
        (0, 3, 0, True, 7),
        (3, 5, 16, False, 0),
    ]
    assert piece_for_cp(pieces, 0) is pieces[0]
    assert piece_for_cp(pieces, 4) is pieces[1]
    assert piece_for_cp(pieces, 5) is None
    assert cp_for_byte(pieces, 2) == 2
    assert cp_for_byte(pieces, 18) == 4
    assert cp_for_byte(pieces, 99) is None


def test_extract_text_mixes_compressed_and_unicode_pieces() -> None:
    clx = _clx([(0, 3, 0, 1, 0), (3, 5, 16, 0, 0)])
    table = clx
    fib = make_fib({PAIR_CLX: (0, len(clx))}, ccp_text=5)
    word = bytearray(32)
    word[:3] = b"ABC"
    word[16:20] = "DE".encode("utf-16-le")
    assert extract_text(bytes(word), table, fib) == "ABCDE"
    assert extract_range(bytes(word), table, fib, 2, 4) == "CD"


def test_extract_text_zero_count_and_empty_range() -> None:
    fib = make_fib(ccp_text=0)
    assert extract_text(b"", b"", fib) == ""
    assert extract_range(b"", b"", fib, 5, 5) == ""


def test_read_pieces_skips_prc_records() -> None:
    pcdt = _clx([(0, 1, 0, 1, 0)])
    table = b"\x00" * 3
    prc = b"\x01" + struct.pack("<i", 2) + b"\x00\x00"
    fib = make_fib({PAIR_CLX: (3, len(prc) + len(pcdt))}, ccp_text=1)
    pieces = read_pieces(table + prc + pcdt, fib)
    assert len(pieces) == 1


def test_read_pieces_rejects_missing_or_malformed_clx() -> None:
    with pytest.raises(DocError):
        read_pieces(b"", make_fib())
    with pytest.raises(FComplexUnsupported):
        read_pieces(b"", make_fib(f_complex=True))
    clx = _clx([(0, 1, 0, 1, 0)])
    fib = make_fib({PAIR_CLX: (0, len(clx))})
    with pytest.raises(DocError):
        read_pieces(clx[:-1], fib)
    bad = b"\x03" + clx
    fib = make_fib({PAIR_CLX: (0, len(bad))})
    with pytest.raises(DocError):
        read_pieces(bad, fib)
    fib = make_fib({PAIR_CLX: (50, len(clx))})
    with pytest.raises(DocError):
        read_pieces(clx, fib)


def test_extract_text_rejects_truncated_piece_bytes() -> None:
    clx = _clx([(0, 4, 0, 1, 0)])
    fib = make_fib({PAIR_CLX: (0, len(clx))}, ccp_text=4)
    with pytest.raises(DocError):
        extract_text(b"AB", clx, fib)
    clx = _clx([(0, 2, 0, 0, 0)])
    fib = make_fib({PAIR_CLX: (0, len(clx))}, ccp_text=2)
    with pytest.raises(DocError):
        extract_text(b"AB", clx, fib)


def test_extract_text_intersects_nonzero_start_pieces_with_main_range() -> None:
    clx = _clx([(5, 20, 0, 1, 0)])
    fib = make_fib({PAIR_CLX: (0, len(clx))}, ccp_text=10)
    word = b"ABCDEFGHIJKLMNOPQRST"
    assert extract_text(word, clx, fib) == "ABCDE"
    clx_later = _clx([(12, 30, 0, 1, 0)])
    fib_later = make_fib({PAIR_CLX: (0, len(clx_later))}, ccp_text=10)
    assert extract_text(word, clx_later, fib_later) == ""


def test_extract_text_unicode_nonzero_start_piece_offsets_bytes() -> None:
    text = "ABCDEFGHIJKLMNO"
    word = b"\x00\x00\x00\x00" + text.encode("utf-16-le")
    clx = _clx([(5, 15, 4, 0, 0)])
    fib = make_fib({PAIR_CLX: (0, len(clx))}, ccp_text=10)
    assert extract_text(word, clx, fib) == "ABCDE"


def _raw_pcdt(cps: list[int], pcds: list[tuple[int, bool]]) -> bytes:
    payload = struct.pack(f"<{len(cps)}I", *cps)
    for fc, compressed in pcds:
        payload += struct.pack(
            "<HIH", 0, fc | (0x40000000 if compressed else 0), 0
        )
    return b"\x02" + struct.pack("<I", len(payload)) + payload


def test_read_pieces_rejects_reversed_and_non_monotonic_cp_ranges() -> None:
    weird = _raw_pcdt([0, 5, 3], [(0, True), (0, True)])
    fib = make_fib({PAIR_CLX: (0, len(weird))})
    with pytest.raises(DocError):
        read_pieces(weird, fib)
    duplicate = _raw_pcdt([0, 5, 5], [(0, True), (0, True)])
    with pytest.raises(DocError):
        read_pieces(duplicate, make_fib({PAIR_CLX: (0, len(duplicate))}))
    reversed_ = _raw_pcdt([5, 0], [(0, True)])
    with pytest.raises(DocError):
        read_pieces(reversed_, make_fib({PAIR_CLX: (0, len(reversed_))}))
    overlapping = _raw_pcdt([0, 10, 5], [(0, True), (0, True)])
    with pytest.raises(DocError):
        read_pieces(overlapping, make_fib({PAIR_CLX: (0, len(overlapping))}))


@pytest.mark.parametrize(
    "clx",
    [
        b"",
        b"\x02\x01",
        b"\x02" + struct.pack("<I", 10) + b"abc",
        b"\x01\x00\x00",
        b"\x01" + struct.pack("<i", -1),
        b"\x01" + struct.pack("<i", 100) + b"\x00",
        b"\x03" + b"\x00" * 8,
    ],
)
def test_read_pieces_rejects_malformed_clx_records(clx: bytes) -> None:
    fib = make_fib({PAIR_CLX: (0, len(clx))})
    with pytest.raises(DocError):
        read_pieces(clx, fib)


def test_read_pieces_rejects_bad_plcpcd_length() -> None:
    for payload in (b"", b"\x00", b"\x00" * 6):
        pcdt = b"\x02" + struct.pack("<I", len(payload)) + payload
        with pytest.raises(DocError):
            read_pieces(pcdt, make_fib({PAIR_CLX: (0, len(pcdt))}))
    valid = _clx([(0, 1, 0, True, 0)])
    with pytest.raises(DocError):
        read_pieces(valid, make_fib({PAIR_CLX: (0, len(valid) + 5)}))


def test_f_complex_is_rejected_by_extractors() -> None:
    fib = make_fib(f_complex=True, ccp_text=2)
    with pytest.raises(FComplexUnsupported):
        extract_text(b"AB", b"", fib)
    with pytest.raises(FComplexUnsupported):
        extract_range(b"AB", b"", fib, 0, 2)


def test_piece_lookup_scales_for_large_piece_tables() -> None:
    count = 30_000
    pieces = tuple(
        Piece(cp_start=i * 2, cp_end=(i + 1) * 2, fc_base=4 * i, compressed=True)
        for i in range(count)
    )
    start = time.perf_counter()
    for i in range(0, count, 10):
        cp = i * 2 + 1
        assert piece_for_cp(pieces, cp) is pieces[i]
        assert cp_for_byte(pieces, i * 2 + 1) == cp
    elapsed = time.perf_counter() - start
    assert piece_for_cp(pieces, -1) is None
    assert piece_for_cp(pieces, count * 2) is None
    assert cp_for_byte(pieces, -1) is None
    assert cp_for_byte(pieces, count * 2) is None
    assert elapsed < 2.0
