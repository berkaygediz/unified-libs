# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Sprm / grpprl parsing tests."""

from __future__ import annotations

import struct

import pytest

from unified_libs.msdoc.errors import DocError
from unified_libs.msdoc.sprm import (
    SGC_CHAR,
    SGC_PARA,
    SGC_TABLE,
    SPRM_CFBOLD,
    SPRM_CHPS,
    SPRM_CPICLOCATION,
    SPRM_PJC80,
    SPRM_TDEFTABLE,
    SPRM_TDELETE,
    SPRM_TINSERT,
    Prl,
    find_prl,
    parse_grpprl,
)

from ._helpers import make_fib


def test_parse_grpprl_fixed_width_operands() -> None:
    raw = (
        struct.pack("<H", SPRM_CFBOLD) + b"\x01"
        + struct.pack("<H", SPRM_CHPS) + struct.pack("<H", 24)
        + struct.pack("<H", SPRM_CPICLOCATION) + struct.pack("<i", -1)
    )
    prls = parse_grpprl(raw)
    assert [(prl.sprm, prl.operand) for prl in prls] == [
        (SPRM_CFBOLD, b"\x01"),
        (SPRM_CHPS, struct.pack("<H", 24)),
        (SPRM_CPICLOCATION, struct.pack("<i", -1)),
    ]
    assert prls[0].sgc == SGC_CHAR
    assert prls[0].ispmd == 0x35
    assert prls[0].f_spec is False
    assert prls[0].spra == 0
    assert find_prl(prls, SGC_CHAR, 0x35) is prls[0]
    assert find_prl(prls, SGC_PARA, 0x35) is None


def test_parse_grpprl_one_byte_variable_sprm() -> None:
    sprm = (6 << 13) | (SGC_CHAR << 10) | 0x10
    prls = parse_grpprl(struct.pack("<H", sprm) + b"\x02ab")
    assert prls == (Prl(sprm=sprm, operand=b"\x02ab"),)


def test_parse_grpprl_extended_sprm_prefers_two_byte_size() -> None:
    sprm = 0xD9FF
    prls = parse_grpprl(struct.pack("<H", sprm) + b"\x03\x00abc")
    assert prls == (Prl(sprm=sprm, operand=b"\x03\x00abc"),)
    fallback = parse_grpprl(struct.pack("<H", sprm) + b"\x02ab")
    assert fallback == (Prl(sprm=sprm, operand=b"\x02ab"),)


def test_parse_grpprl_paragraph_compat_and_table_structure_sprms() -> None:
    raw = (
        struct.pack("<H", SPRM_PJC80)
        + b"\x01"
        + struct.pack("<HI", SPRM_TINSERT, 0)
        + struct.pack("<HH", SPRM_TDELETE, 0)
    )
    prls = parse_grpprl(raw)
    assert [prl.sprm for prl in prls] == [SPRM_PJC80, SPRM_TINSERT, SPRM_TDELETE]
    assert prls[0].sgc == SGC_PARA
    assert prls[0].operand == b"\x01"
    assert prls[1].operand == struct.pack("<I", 0)
    assert prls[2].operand == struct.pack("<H", 0)


def test_parse_grpprl_tdef_table_size_prefix() -> None:
    body = bytes([1]) + struct.pack("<2h", 0, 1000) + struct.pack("<HH", 0, 1000) + bytes(16)
    operand = struct.pack("<H", len(body) + 1) + body
    prls = parse_grpprl(struct.pack("<H", SPRM_TDEFTABLE) + operand)
    assert len(prls) == 1
    assert prls[0].sgc == SGC_TABLE
    assert prls[0].operand == operand


def test_parse_grpprl_offset_and_size_window() -> None:
    raw = b"\xff" + struct.pack("<H", SPRM_CFBOLD) + b"\x01" + b"\xff"
    prls = parse_grpprl(raw, 1, 3)
    assert prls == (Prl(SPRM_CFBOLD, b"\x01"),)
    assert parse_grpprl(b"", 0, 0) == ()


@pytest.mark.parametrize(
    ("data", "offset", "size"),
    [
        (b"\x01", 0, None),
        (struct.pack("<H", SPRM_CFBOLD), 0, None),
        (struct.pack("<H", SPRM_TDEFTABLE) + b"\x05\x00ab", 0, None),
        (b"", 0, 1),
        (b"ab", 2, 1),
        (b"ab", 0, 3),
    ],
)
def test_parse_grpprl_rejects_truncated_input(
    data: bytes, offset: int, size: int | None
) -> None:
    with pytest.raises(DocError):
        parse_grpprl(data, offset, size)


def test_parse_grpprl_truncated_variable_size() -> None:
    with pytest.raises(DocError):
        parse_grpprl(struct.pack("<H", 0xD9FF) + b"\x01")
    with pytest.raises(DocError):
        parse_grpprl(struct.pack("<H", (6 << 13) | (SGC_CHAR << 10) | 0x10))


def test_make_fib_pair_window() -> None:
    fib = make_fib({1: (4, 8)}, ccp_text=4)
    assert fib.pair(1) == (4, 8)
