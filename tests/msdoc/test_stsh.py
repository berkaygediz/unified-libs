# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""STSH (style sheet) parsing tests."""

from __future__ import annotations

import struct

import pytest

from unified_libs.msdoc.errors import DocError
from unified_libs.msdoc.fib import PAIR_STSHF
from unified_libs.msdoc.sprm import SPRM_CFBOLD, SPRM_CFITALIC, Prl
from unified_libs.msdoc.stsh import StdStyle, primary_name, read_stsh, style_id_for

from ._helpers import make_fib


def _std_normal() -> bytes:
    papx = struct.pack("<H", 0) + struct.pack("<H", SPRM_CFBOLD) + b"\x01"
    chpx = struct.pack("<H", SPRM_CFITALIC) + b"\x01"
    name = "Normal".encode("utf-16-le")
    out = bytearray()
    out += struct.pack("<5H", 0, 1, 2, 40, 0)
    out += struct.pack("<H", 6) + name + b"\x00\x00"
    out += struct.pack("<H", len(papx)) + papx + b"\x00"
    out += struct.pack("<H", len(chpx)) + chpx + b"\x00"
    assert len(out) == 40
    return bytes(out)


def _stsh_table() -> bytes:
    header = struct.pack("<9H", 15, 10, 0, 0, 15, 0, 0, 0, 0)
    body = struct.pack("<H", 18) + header
    std = _std_normal()
    body += struct.pack("<H", len(std)) + std
    body += bytes(2 * 14)
    assert len(body) == 90
    return body


def test_read_stsh_decodes_normal_style() -> None:
    table = _stsh_table()
    fib = make_fib({PAIR_STSHF: (0, len(table))})
    styles = read_stsh(table, fib)
    assert styles == (
        StdStyle(
            istd=0,
            sti=0,
            stk=1,
            istd_base=0,
            istd_next=0,
            grfstd=0,
            name="Normal",
            para_prls=(Prl(SPRM_CFBOLD, b"\x01"),),
            char_prls=(Prl(SPRM_CFITALIC, b"\x01"),),
        ),
    )


def test_read_stsh_absent_or_empty_pair() -> None:
    assert read_stsh(b"", make_fib()) == ()
    fib = make_fib({PAIR_STSHF: (0, 0)})
    assert read_stsh(b"", fib) == ()


@pytest.mark.parametrize(
    "header",
    [
        struct.pack("<9H", 14, 10, 0, 0, 15, 0, 0, 0, 0),
        struct.pack("<9H", 15, 11, 0, 0, 15, 0, 0, 0, 0),
        struct.pack("<9H", 15, 10, 0, 0, 14, 0, 0, 0, 0),
    ],
)
def test_read_stsh_rejects_bad_header_fields(header: bytes) -> None:
    table = struct.pack("<H", 18) + header + bytes(2 * 15)
    fib = make_fib({PAIR_STSHF: (0, len(table))})
    with pytest.raises(DocError):
        read_stsh(table, fib)


def test_read_stsh_rejects_truncated_and_malformed_records() -> None:
    table = _stsh_table()
    fib = make_fib({PAIR_STSHF: (0, len(table))})
    with pytest.raises(DocError):
        read_stsh(table[:-1], make_fib({PAIR_STSHF: (0, len(table) - 1)}))
    with pytest.raises(DocError):
        read_stsh(table, make_fib({PAIR_STSHF: (0, len(table) + 5)}))
    broken = bytearray(table)
    struct.pack_into("<H", broken, 22 + 6, 39)  # bchUpe != cbStd
    with pytest.raises(DocError):
        read_stsh(bytes(broken), fib)
    bad_term = bytearray(table)
    bad_term[20 + 2 + 10 + 2 + 12] = 1
    with pytest.raises(DocError):
        read_stsh(bytes(bad_term), fib)


def test_primary_name_and_style_ids() -> None:
    assert primary_name("Heading 1, Heading 1 Char") == "Heading 1"
    assert style_id_for(1, "Localized", 0) == "Heading1"
    assert style_id_for(105, "Table Normal", 0) == "NormalTable"
    assert style_id_for(0x0FFF, "My Style", 3) == "MyStyle"
    assert style_id_for(0x0FFF, "   ", 7) == "Style7"
    assert style_id_for(0x0FFF, "", 8) == "Style8"


def _make_std(
    name: str,
    *,
    sti: int = 0,
    stk: int = 1,
    istd_base: int = 0,
    istd_next: int = 0,
    upx: tuple[bytes, ...] = (),
    cb_dbif: int = 10,
) -> bytes:
    std = bytearray(cb_dbif)
    struct.pack_into(
        "<3H", std, 0, sti, stk | (istd_base << 4), len(upx) | (istd_next << 4)
    )
    encoded = name.encode("utf-16-le")
    std += struct.pack("<H", len(name)) + encoded + b"\x00\x00"
    for body in upx:
        std += struct.pack("<H", len(body)) + body
        if len(std) % 2:
            std += b"\x00"
    struct.pack_into("<H", std, 6, len(std))
    return bytes(std)


def _stsh_with(*styles: bytes | None, cb_dbif: int = 10) -> bytes:
    header = struct.pack("<9H", 15, cb_dbif, 0, 0, 15, 0, 0, 0, 0)
    out = bytearray(struct.pack("<H", 18) + header)
    for style in styles:
        if style is None:
            out += b"\x00\x00"
        else:
            out += struct.pack("<H", len(style)) + style
            if len(out) % 2:
                out += b"\x00"
    out += b"\x00\x00" * (15 - len(styles))
    return bytes(out)


def _read_stsh_styles(*styles: bytes | None, cb_dbif: int = 10) -> tuple[StdStyle, ...]:
    table = _stsh_with(*styles, cb_dbif=cb_dbif)
    fib = make_fib({PAIR_STSHF: (0, len(table))})
    return read_stsh(table, fib)


def test_read_stsh_decodes_character_table_and_numbering_styles() -> None:
    papx = struct.pack("<H", 0) + struct.pack("<H", SPRM_CFBOLD) + b"\x01"
    chpx = struct.pack("<H", SPRM_CFITALIC) + b"\x01"
    char_style = _read_stsh_styles(_make_std("Emphasis", sti=88, stk=2, upx=(chpx,)))
    assert char_style == (
        StdStyle(
            istd=0,
            sti=88,
            stk=2,
            istd_base=0,
            istd_next=0,
            grfstd=0,
            name="Emphasis",
            para_prls=(),
            char_prls=(Prl(SPRM_CFITALIC, b"\x01"),),
        ),
    )
    table_style = _read_stsh_styles(
        _make_std("Table Grid", stk=3, upx=(b"\x00\x00", papx, chpx))
    )
    assert table_style[0].stk == 3
    assert table_style[0].para_prls == (Prl(SPRM_CFBOLD, b"\x01"),)
    assert table_style[0].char_prls == (Prl(SPRM_CFITALIC, b"\x01"),)
    numbering = _read_stsh_styles(
        None,
        _make_std("List", sti=107, stk=4, upx=(papx,)),
    )
    assert len(numbering) == 1
    assert numbering[0].istd == 1
    assert numbering[0].sti == 107
    assert numbering[0].para_prls == (Prl(SPRM_CFBOLD, b"\x01"),)


def test_read_stsh_accepts_post2000_base_and_drops_unknown_stk() -> None:
    post2000 = _read_stsh_styles(
        _make_std("Post2000", stk=1, cb_dbif=0x12),
        cb_dbif=0x12,
    )
    assert post2000 == (
        StdStyle(
            istd=0,
            sti=0,
            stk=1,
            istd_base=0,
            istd_next=0,
            grfstd=0,
            name="Post2000",
            para_prls=(),
            char_prls=(),
        ),
    )
    dropped = _read_stsh_styles(_make_std("Odd", stk=5, upx=(b"\x01",)))
    assert dropped == ()


def test_read_stsh_rejects_truncated_stshif_header_and_tail() -> None:
    with pytest.raises(DocError):
        read_stsh(struct.pack("<H", 17) + bytes(17), make_fib({PAIR_STSHF: (0, 19)}))
    with pytest.raises(DocError):
        read_stsh(struct.pack("<H", 18) + bytes(10), make_fib({PAIR_STSHF: (0, 12)}))
    table = struct.pack("<H", 100) + struct.pack(
        "<9H", 15, 10, 0, 0, 15, 0, 0, 0, 0
    )
    with pytest.raises(DocError):
        read_stsh(table, make_fib({PAIR_STSHF: (0, len(table))}))


def test_read_stsh_rejects_truncated_lpstd_records() -> None:
    header = struct.pack("<H", 18) + struct.pack(
        "<9H", 15, 10, 0, 0, 15, 0, 0, 0, 0
    )
    with pytest.raises(DocError):
        read_stsh(header + b"\x00", make_fib({PAIR_STSHF: (0, len(header) + 1)}))
    short_body = header + struct.pack("<H", 10) + bytes(5)
    with pytest.raises(DocError):
        read_stsh(short_body, make_fib({PAIR_STSHF: (0, len(short_body))}))
    too_short = header + struct.pack("<H", 5) + bytes(5)
    with pytest.raises(DocError):
        read_stsh(too_short, make_fib({PAIR_STSHF: (0, len(too_short))}))


def test_read_stsh_rejects_post2000_and_xstz_guards() -> None:
    post2000 = _stsh_with(_make_std("X", cb_dbif=10), cb_dbif=0x12)
    with pytest.raises(DocError):
        read_stsh(post2000, make_fib({PAIR_STSHF: (0, len(post2000))}))

    header = struct.pack("<H", 18) + struct.pack(
        "<9H", 15, 10, 0, 0, 15, 0, 0, 0, 0
    )
    raw_std = bytearray(10)
    struct.pack_into("<5H", raw_std, 0, 0, 1, 0, 10, 0)
    xstz_past = header + struct.pack("<H", 10) + bytes(raw_std) + bytes(2 * 14)
    with pytest.raises(DocError):
        read_stsh(xstz_past, make_fib({PAIR_STSHF: (0, len(xstz_past))}))

    bad_name = bytearray(_stsh_with(_make_std("AB")))
    struct.pack_into("<H", bad_name, 22 + 10, 100)
    with pytest.raises(DocError):
        read_stsh(bytes(bad_name), make_fib({PAIR_STSHF: (0, len(bad_name))}))

    bad_term = bytearray(_stsh_with(_make_std("AB")))
    bad_term[22 + 17] = 1
    with pytest.raises(DocError):
        read_stsh(bytes(bad_term), make_fib({PAIR_STSHF: (0, len(bad_term))}))


def test_read_stsh_rejects_upx_and_pad_guards() -> None:
    no_upx = bytearray(_stsh_with(_make_std("X")))
    no_upx[22 + 4] = (no_upx[22 + 4] & 0xF0) | 1  # cupx=1 without a cbUpx word
    with pytest.raises(DocError):
        read_stsh(bytes(no_upx), make_fib({PAIR_STSHF: (0, len(no_upx))}))

    big_upx = bytearray(_stsh_with(_make_std("X", upx=(b"ab",))))
    struct.pack_into("<H", big_upx, 22 + 16, 100)  # cbUpx runs past cbStd
    with pytest.raises(DocError):
        read_stsh(bytes(big_upx), make_fib({PAIR_STSHF: (0, len(big_upx))}))

    bad_pad = bytearray(_stsh_with(_make_std("X", upx=(b"\x01",))))
    bad_pad[22 + 19] = 1  # missing zero pad inside STD
    with pytest.raises(DocError):
        read_stsh(bytes(bad_pad), make_fib({PAIR_STSHF: (0, len(bad_pad))}))

    short_papx = _stsh_with(_make_std("X", stk=1, upx=(b"",)))
    with pytest.raises(DocError):
        read_stsh(short_papx, make_fib({PAIR_STSHF: (0, len(short_papx))}))

    wrong_istd = _stsh_with(_make_std("X", stk=1, upx=(struct.pack("<H", 9),)))
    with pytest.raises(DocError):
        read_stsh(wrong_istd, make_fib({PAIR_STSHF: (0, len(wrong_istd))}))


def test_read_stsh_rejects_trailing_unconsumed_bytes() -> None:
    table = _stsh_with(_make_std("X")) + b"\x00"
    with pytest.raises(DocError):
        read_stsh(table, make_fib({PAIR_STSHF: (0, len(table))}))
