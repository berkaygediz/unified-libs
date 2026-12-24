# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Annotation (comment) story extraction tests."""

from __future__ import annotations

import struct

import pytest

from unified_libs.msdoc.comments import (
    CommentRef,
    comment_bodies,
    dttm_to_iso,
    read_atrd_extra,
    read_author_names,
    read_plcfand_ref,
    read_plcfand_txt,
)
from unified_libs.msdoc.errors import DocError
from unified_libs.msdoc.fib import (
    PAIR_ATRD_EXTRA,
    PAIR_GRP_XST_ATN_OWNERS,
    PAIR_PLCFAND_REF,
    PAIR_PLCFAND_TXT,
)

from ._helpers import make_fib


def _atrd(cch: int, text: str = "", ibst: int = 0) -> bytes:
    entry = bytearray(30)
    struct.pack_into("<H", entry, 0, cch)
    encoded = text.encode("utf-16-le")[:18]
    entry[2 : 2 + len(encoded)] = encoded
    struct.pack_into("<H", entry, 20, ibst)
    return bytes(entry)


def test_read_plcfand_ref_decodes_initials_and_indices() -> None:
    entries = (
        _atrd(2, "AB", 0),
        _atrd(10, "too-long-name-data", 5),
        _atrd(0, "", 9),
    )
    cps = struct.pack("<4I", 3, 7, 9, 20)
    table = cps + b"".join(entries)
    fib = make_fib({PAIR_PLCFAND_REF: (0, len(table))}, ccp_atn=20)
    assert read_plcfand_ref(table, fib) == (
        CommentRef(3, "AB", 0),
        CommentRef(7, None, 5),
        CommentRef(9, None, 9),
    )
    assert read_plcfand_ref(table, make_fib({PAIR_PLCFAND_REF: (0, len(table))})) == ()
    assert read_plcfand_ref(table, make_fib()) == ()


@pytest.mark.parametrize("lcb", [3, 6, 37])
def test_read_plcfand_ref_rejects_bad_length(lcb: int) -> None:
    fib = make_fib({PAIR_PLCFAND_REF: (0, lcb)}, ccp_atn=5)
    with pytest.raises(DocError):
        read_plcfand_ref(b"\x00" * 80, fib)


def test_read_plcfand_ref_zero_length_is_absent() -> None:
    fib = make_fib({PAIR_PLCFAND_REF: (0, 0)}, ccp_atn=5)
    assert read_plcfand_ref(b"", fib) == ()


def test_read_plcfand_ref_rejects_out_of_bounds() -> None:
    fib = make_fib({PAIR_PLCFAND_REF: (20, 38)}, ccp_atn=5)
    with pytest.raises(DocError):
        read_plcfand_ref(b"\x00" * 40, fib)


def test_comment_bodies_and_read_plcfand_txt() -> None:
    assert comment_bodies(()) == ()
    assert comment_bodies((0, 4, 4, 9)) == ((0, 4), (4, 4))
    table = struct.pack("<4I", 0, 4, 4, 9)
    fib = make_fib({PAIR_PLCFAND_TXT: (0, len(table))}, ccp_atn=9)
    assert read_plcfand_txt(table, fib) == (0, 4, 4, 9)
    assert comment_bodies(read_plcfand_txt(table, fib)) == ((0, 4), (4, 4))
    assert read_plcfand_txt(table, make_fib({PAIR_PLCFAND_TXT: (0, len(table))})) == ()
    with pytest.raises(DocError):
        read_plcfand_txt(b"\x00" * 16, make_fib({PAIR_PLCFAND_TXT: (0, 7)}, ccp_atn=5))
    with pytest.raises(DocError):
        read_plcfand_txt(b"\x00" * 16, make_fib({PAIR_PLCFAND_TXT: (10, 16)}, ccp_atn=5))


def test_read_author_names() -> None:
    ann = struct.pack("<H", 3) + "Ann".encode("utf-16-le")
    bob = struct.pack("<H", 3) + "Bob".encode("utf-16-le")
    table = ann + bob
    fib = make_fib({PAIR_GRP_XST_ATN_OWNERS: (0, len(table))})
    assert read_author_names(table, fib) == ("Ann", "Bob")
    assert read_author_names(b"", make_fib()) == ()
    fib_zero = make_fib({PAIR_GRP_XST_ATN_OWNERS: (0, 0)})
    assert read_author_names(b"", fib_zero) == ()
    with pytest.raises(DocError):
        read_author_names(b"\x00" * 4, make_fib({PAIR_GRP_XST_ATN_OWNERS: (0, 12)}))
    with pytest.raises(DocError):
        read_author_names(b"\x05\x00" + b"\x00" * 4, make_fib({PAIR_GRP_XST_ATN_OWNERS: (0, 6)}))


def test_read_atrd_extra() -> None:
    table = struct.pack("<3I", 11, 22, 33) + bytes(6)
    assert len(table) == 18
    fib = make_fib({PAIR_ATRD_EXTRA: (0, len(table))})
    assert read_atrd_extra(table, fib) == (11,)
    two = struct.pack("<I", 11) + bytes(14) + struct.pack("<I", 22) + bytes(14)
    assert len(two) == 36
    assert read_atrd_extra(two, make_fib({PAIR_ATRD_EXTRA: (0, len(two))})) == (11, 22)
    assert read_atrd_extra(b"", make_fib()) == ()
    assert read_atrd_extra(b"", make_fib({PAIR_ATRD_EXTRA: (0, 8)})) == ()
    with pytest.raises(DocError):
        read_atrd_extra(b"\x00" * 19, make_fib({PAIR_ATRD_EXTRA: (0, 19)}))
    with pytest.raises(DocError):
        read_atrd_extra(b"\x00" * 18, make_fib({PAIR_ATRD_EXTRA: (10, 18)}))


def _dttm(year: int, month: int, day: int, hour: int, minute: int) -> int:
    return (
        (minute & 0x3F)
        | ((hour & 0x1F) << 6)
        | ((day & 0x1F) << 11)
        | ((month & 0x0F) << 16)
        | (((year - 1900) & 0x1FF) << 20)
    )


def test_dttm_to_iso() -> None:
    assert dttm_to_iso(_dttm(2024, 3, 15, 14, 5)) == "2024-03-15T14:05:00Z"
    assert dttm_to_iso(_dttm(2024, 12, 31, 23, 59)) == "2024-12-31T23:59:00Z"
    assert dttm_to_iso(0x0001FFFF) is None
    assert dttm_to_iso(_dttm(2024, 0, 1, 0, 0)) is None
    assert dttm_to_iso(_dttm(2024, 1, 0, 0, 0)) is None
    assert dttm_to_iso(_dttm(2024, 13, 1, 0, 0)) is None
    assert dttm_to_iso(_dttm(2024, 1, 32, 0, 0)) is None
    assert dttm_to_iso(_dttm(2024, 1, 1, 24, 0)) is None
    assert dttm_to_iso(_dttm(2024, 1, 1, 0, 60)) is None
