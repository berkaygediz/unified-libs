# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Text box story and shape anchor tests."""

from __future__ import annotations

import struct
import time

import pytest

from unified_libs.msdoc.errors import DocError
from unified_libs.msdoc.txbx import (
    SpaAnchor,
    TxbxBox,
    pair_boxes,
    read_spa,
    read_txbx_boxes,
)

from ._helpers import make_fib


def _spa(
    lid: int,
    *,
    bx: int = 2,
    by: int = 2,
    wr: int = 3,
    below: bool = False,
) -> bytes:
    b20 = (bx << 1) | (by << 3) | ((wr & 0x07) << 5)
    b21 = (1 << 5 if below else 0) | ((wr >> 3) & 0x01)
    return struct.pack("<iiiiiBB4s", lid, 1440, 720, 4320, 2160, b20, b21, bytes(4))


def _anchor(
    cp: int, lid: int, *, wrap: bool = False, rel_h: str = "column", rel_v: str = "paragraph"
) -> SpaAnchor:
    return SpaAnchor(
        cp=cp,
        lid=lid,
        left=0,
        top=0,
        right=0,
        bottom=0,
        wrap_square=wrap,
        rel_from_h=rel_h,
        rel_from_v=rel_v,
        below_text=False,
    )


def test_read_spa_decodes_bits_and_position() -> None:
    cps = struct.pack("<2I", 10, 20)
    table = cps + _spa(7, bx=1, by=2, wr=3, below=True)
    fib = make_fib({40: (0, len(table))})
    anchors = read_spa(table, fib, 40)
    assert len(anchors) == 1
    anchor = anchors[0]
    assert anchor.cp == 10
    assert anchor.lid == 7
    assert anchor.left == 1440
    assert anchor.top == 720
    assert anchor.right == 4320
    assert anchor.bottom == 2160
    assert anchor.rel_from_h == "page"
    assert anchor.rel_from_v == "paragraph"
    assert anchor.below_text is True
    assert anchor.wrap_square is False


@pytest.mark.parametrize(
    ("bx", "by", "rel_h", "rel_v"),
    [
        (0, 0, "margin", "margin"),
        (1, 1, "page", "page"),
        (2, 2, "column", "paragraph"),
        (3, 3, "character", "line"),
    ],
)
def test_read_spa_relative_axes(bx: int, by: int, rel_h: str, rel_v: str) -> None:
    table = struct.pack("<2I", 1, 2) + _spa(3, bx=bx, by=by)
    fib = make_fib({40: (0, len(table))})
    anchor = read_spa(table, fib, 40)[0]
    assert (anchor.rel_from_h, anchor.rel_from_v) == (rel_h, rel_v)


@pytest.mark.parametrize(
    ("wr", "wraps"),
    [(0, True), (1, False), (2, True), (3, False), (4, True), (5, True), (6, False), (8, False)],
)
def test_read_spa_wrap_square_wr_values(wr: int, wraps: bool) -> None:
    table = struct.pack("<2I", 1, 2) + _spa(3, wr=wr)
    fib = make_fib({40: (0, len(table))})
    assert read_spa(table, fib, 40)[0].wrap_square is wraps


def test_read_spa_absent_or_malformed() -> None:
    assert read_spa(b"", make_fib(), 40) == ()
    fib = make_fib({40: (0, 5)})
    with pytest.raises(DocError):
        read_spa(b"\x00" * 8, fib, 40)
    fib = make_fib({40: (10, 34)})
    with pytest.raises(DocError):
        read_spa(b"\x00" * 8, fib, 40)
    bad_len = make_fib({40: (0, 40)})
    with pytest.raises(DocError):
        read_spa(b"\x00" * 40, bad_len, 40)


def test_read_txbx_boxes_drops_trailing_range() -> None:
    cps = struct.pack("<4I", 0, 5, 10, 15)
    boxes = bytearray()
    for lid in (7, 8, 9):
        box = bytearray(22)
        struct.pack_into("<i", box, 14, lid)
        boxes += box
    table = cps + boxes
    fib = make_fib({56: (0, len(table))})
    assert read_txbx_boxes(table, fib, 56, 100) == (
        TxbxBox(100, 105, 7),
        TxbxBox(105, 110, 8),
    )


def test_read_txbx_boxes_absent_or_malformed() -> None:
    assert read_txbx_boxes(b"", make_fib(), 56, 0) == ()
    fib = make_fib({56: (0, 10)})
    with pytest.raises(DocError):
        read_txbx_boxes(b"\x00" * 20, fib, 56, 0)
    fib = make_fib({56: (0, 50)})
    with pytest.raises(DocError):
        read_txbx_boxes(b"\x00" * 10, fib, 56, 0)


def test_pair_boxes_matches_lids_and_reuses_anchor() -> None:
    box_a = TxbxBox(100, 105, 1)
    box_b = TxbxBox(105, 110, 2)
    spa_a = _anchor(10, 1, wrap=True)
    spa_b = _anchor(20, 2, rel_h="page")
    spa_extra = _anchor(30, 3, rel_v="line")
    assert pair_boxes((), (spa_a,)) == ()
    assert pair_boxes((box_a,), ()) == ()
    assert pair_boxes((box_a, box_b), (spa_b, spa_a)) == ((box_a, spa_a), (box_b, spa_b))
    assert pair_boxes((box_a, box_b), (spa_b,)) == ((box_b, spa_b),)  # type: ignore[comparison-overlap]
    assert pair_boxes((box_a,), (spa_b,)) == ((box_a, spa_b),)
    unmatched = TxbxBox(0, 5, 9)
    other = TxbxBox(5, 9, 9)
    assert pair_boxes((unmatched,), (spa_a, spa_b)) == ((unmatched, spa_a),)
    assert pair_boxes((unmatched, other), (spa_a,)) == (
        (unmatched, spa_a),
        (other, spa_a),
    )
    assert pair_boxes((unmatched, box_b), (spa_a, spa_extra)) == (
        (unmatched, spa_a),
        (box_b, spa_extra),
    )


def test_pair_boxes_scales_linearly_for_large_unmatched_tables() -> None:
    count = 15_000
    boxes = tuple(
        TxbxBox(cp_a=i * 5, cp_b=(i + 1) * 5, lid=100_000 + i)
        for i in range(count)
    )
    spas = tuple(_anchor(i, i + 1) for i in range(count))
    start = time.perf_counter()
    paired = pair_boxes(boxes, spas)
    elapsed = time.perf_counter() - start
    assert len(paired) == count
    assert paired[0][1].lid == 1
    assert paired[-1][1].lid == count
    assert elapsed < 2.0
