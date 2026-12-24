# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Synthetic legacy table merge property modifier tests."""

from __future__ import annotations

import struct

import pytest

from unified_libs.msdoc.errors import DocError
from unified_libs.msdoc.sprm import (
    SPRM_TDEFTABLE,
    SPRM_TDELETE,
    SPRM_TINSERT,
    SPRM_TMERGE,
    SPRM_TSPLIT,
    SPRM_TVERTMERGE,
    Prl,
    parse_grpprl,
)
from unified_libs.msdoc.tap import Tap, effective_table_definition, parse_tdef_table


def _definition(flags: tuple[int, ...] = (0, 0, 0)) -> bytes:
    count = len(flags)
    body = bytes([count]) + struct.pack(f"<{count + 1}h", *(i * 1000 for i in range(count + 1)))
    body += b"".join(struct.pack("<HH", value, 1000) + bytes(16) for value in flags)
    return struct.pack("<H", len(body) + 1) + body


def _prls(*modifiers: tuple[int, bytes], flags: tuple[int, ...] = (0, 0, 0)) -> tuple[Prl, ...]:
    data = struct.pack("<H", SPRM_TDEFTABLE) + _definition(flags)
    data += b"".join(struct.pack("<H", code) + operand for code, operand in modifiers)
    return parse_grpprl(data)


def _values(prls: tuple[Prl, ...]) -> tuple[list[int], list[int], bool]:
    tap, uncertain = effective_table_definition(prls)
    assert tap is not None
    horizontal = [int(c.f_first_merged) + 2 * int(c.f_merged) for c in tap.tc80s]
    vertical = [int(c.f_vert_merge) + 2 * int(c.f_vert_restart) for c in tap.tc80s]
    return horizontal, vertical, uncertain


def test_parse_tdef_table_bounds_and_flags() -> None:
    tap = parse_tdef_table(_definition((0x67, 0, 0)))
    assert isinstance(tap, Tap)
    assert tap.itc_mac == 3
    assert tap.rgdxa_center == (0, 1000, 2000, 3000)
    first = tap.tc80s[0]
    assert first.f_first_merged and first.f_merged and first.f_vertical
    assert first.f_vert_merge and first.f_vert_restart
    assert first.vert_align == 0
    assert first.w_width == 1000
    assert len(first.borders) == 16
    assert first.other_flags == 0x04
    with pytest.raises(DocError):
        parse_tdef_table(b"\x00\x00")
    with pytest.raises(DocError):
        parse_tdef_table(b"\x00\x00" + bytes([64]))
    with pytest.raises(DocError):
        parse_tdef_table(struct.pack("<H", 5) + b"\x03\x00")


def test_parse_tdef_table_zero_columns() -> None:
    tap = parse_tdef_table(struct.pack("<H", 4) + b"\x00" + struct.pack("<h", 500))
    assert tap == Tap(itc_mac=0, rgdxa_center=(500,), tc80s=())


def test_parse_tdef_table_rejects_truncated_body_and_accepts_max_columns() -> None:
    with pytest.raises(DocError):
        parse_tdef_table(_definition()[:-1])
    body = bytes([63]) + struct.pack("<64h", *([0] * 64)) + bytes(63 * 20)
    tap = parse_tdef_table(struct.pack("<H", len(body) + 1) + body)
    assert tap.itc_mac == 63
    assert len(tap.tc80s) == 63


@pytest.mark.parametrize("value", range(4))
def test_tcgrf_flags_keep_raw_horizontal_bits(value: int) -> None:
    cell = parse_tdef_table(_definition((value,))).tc80s[0]
    assert cell.f_first_merged == bool(value & 1)
    assert cell.f_merged == bool(value & 2)


def test_merge_modifiers_horizontal_order_and_partial_split() -> None:
    merge = (SPRM_TMERGE, b"\x00\x03")
    split = (SPRM_TSPLIT, b"\x01\x02")
    assert _values(_prls(merge, split)) == ([2, 0, 1], [0, 0, 0], True)
    assert _values(_prls(split, merge)) == ([2, 1, 1], [0, 0, 0], False)
    assert _values(_prls(merge, (SPRM_TSPLIT, b"\x00\x03"))) == ([0, 0, 0], [0, 0, 0], False)
    assert _values(_prls((SPRM_TMERGE, b"\x01\x01"))) == ([0, 0, 0], [0, 0, 0], False)


@pytest.mark.parametrize("value", [0, 1, 3])
def test_merge_modifiers_vertical_values_and_order(value: int) -> None:
    prls = _prls(
        (SPRM_TVERTMERGE, bytes([2, 1, 3])),
        (SPRM_TVERTMERGE, bytes([2, 1, value])),
        flags=(2, 0x20, 0x60),
    )
    assert _values(prls) == ([2, 0, 0], [0, value, 3], False)


@pytest.mark.parametrize(
    "modifier",
    [
        (SPRM_TMERGE, b"\x03\x03"),
        (SPRM_TMERGE, b"\x02\x01"),
        (SPRM_TSPLIT, b"\x00\x04"),
        (SPRM_TVERTMERGE, b"\x02\x03\x01"),
        (SPRM_TVERTMERGE, b"\x02\x00\x02"),
        (SPRM_TVERTMERGE, b"\x01\x00"),
    ],
)
def test_merge_modifiers_invalid_bounds_are_uncertain(modifier: tuple[int, bytes]) -> None:
    assert _values(_prls(modifier, flags=(2, 1, 0))) == ([2, 1, 0], [0, 0, 0], True)


def test_merge_modifiers_missing_definition_and_redefinition() -> None:
    merge = Prl(SPRM_TMERGE, b"\x00\x02")
    assert effective_table_definition((merge,)) == (None, True)
    malformed = Prl(SPRM_TDEFTABLE, b"\x03\x00\x02\x00")
    assert effective_table_definition((malformed, merge)) == (None, True)
    prls = _prls((SPRM_TMERGE, b"\x00\x03")) + (Prl(SPRM_TDEFTABLE, _definition()),)
    assert _values(prls) == ([0, 0, 0], [0, 0, 0], False)
    assert effective_table_definition(_prls(flags=(2, 1, 0)) + (malformed,)) == (None, True)


@pytest.mark.parametrize(
    "modifier",
    [
        (SPRM_TMERGE, b""),
        (SPRM_TMERGE, b"\x00\x01\x02"),
        (SPRM_TSPLIT, b"\x00"),
        (SPRM_TVERTMERGE, b""),
        (SPRM_TVERTMERGE, bytes([1, 0, 1])),
        (SPRM_TVERTMERGE, bytes([2, 0])),
        (SPRM_TVERTMERGE, bytes([2, 3, 1])),
    ],
)
def test_merge_modifier_invalid_operand_shapes_are_uncertain(
    modifier: tuple[int, bytes],
) -> None:
    base = _prls(flags=(2, 1, 0))
    assert _values(base + (Prl(modifier[0], modifier[1]),)) == (
        [2, 1, 0],
        [0, 0, 0],
        True,
    )


def test_merge_modifiers_unhandled_structure_is_uncertain() -> None:
    insert = Prl(SPRM_TINSERT, b"\x00\x01\x00")
    merge = Prl(SPRM_TMERGE, b"\x00\x02")
    assert _values((Prl(SPRM_TDEFTABLE, _definition()), insert, merge))[2]
    delete = Prl(SPRM_TDELETE, b"\x00\x01")
    assert _values((Prl(SPRM_TDEFTABLE, _definition()), delete, merge))[2]
    assert not _values((Prl(SPRM_TDEFTABLE, _definition()), delete))[2]
