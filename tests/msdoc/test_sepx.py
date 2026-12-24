# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Section geometry (Sepx) and mirror-margin tests."""

from __future__ import annotations

import struct

from unified_libs.msdoc.fib import PAIR_DOP, PAIR_PLCF_SED
from unified_libs.msdoc.sepx import SectionGeometry, read_geometry, read_mirror_margins

from ._helpers import make_fib


def _sepx_fixture(*, mirror: bool = True) -> tuple[bytes, bytes, object]:
    window = b"".join(
        struct.pack("<Hh", sig, value)
        for sig, value in (
            (0xB01F, 12240),
            (0xB020, 15840),
            (0xB021, 1440),
            (0xB022, 1440),
            (0x9023, -720),
            (0x9024, -720),
            (0xB025, 0),
            (0xB017, 720),
            (0xB018, 720),
        )
    )
    word = bytearray(256)
    struct.pack_into("<H", word, 128, len(window))
    word[130 : 130 + len(window)] = window

    dop = bytearray(10)
    dop[6] = 0x20 if mirror else 0x00
    sed = struct.pack("<Hi", 0, 128) + bytes(6)
    assert len(sed) == 12
    plc = struct.pack("<2I", 0, 10) + sed
    assert len(plc) == 20
    table = bytes(dop) + bytes(6) + plc
    fib = make_fib({PAIR_DOP: (0, len(dop)), PAIR_PLCF_SED: (16, len(plc))})
    return bytes(word), table, fib


def test_read_geometry_decodes_all_sprms() -> None:
    word, table, fib = _sepx_fixture()
    geometry = read_geometry(word, table, fib)
    assert geometry == SectionGeometry(
        page_width_twips=12240,
        page_height_twips=15840,
        margin_top_twips=720,
        margin_right_twips=1440,
        margin_bottom_twips=720,
        margin_left_twips=1440,
        gutter_twips=0,
        header_distance_twips=720,
        footer_distance_twips=720,
    )


def test_read_mirror_margins_reads_dop_flag() -> None:
    word, table, fib = _sepx_fixture(mirror=True)
    assert read_mirror_margins(table, fib) is True
    _, table_off, fib_off = _sepx_fixture(mirror=False)
    assert read_mirror_margins(table_off, fib_off) is False
    assert read_mirror_margins(b"", make_fib()) is False


def test_read_geometry_degrades_on_missing_or_bad_records() -> None:
    assert read_geometry(b"", b"", make_fib()) == SectionGeometry()
    word, table, fib = _sepx_fixture()
    bad_length = make_fib({PAIR_PLCF_SED: (16, 19)})
    assert read_geometry(word, table, bad_length) == SectionGeometry()
    bad_offset = make_fib({PAIR_PLCF_SED: (16, 20)})
    assert read_geometry(word, b"", bad_offset) == SectionGeometry()

    word2 = bytearray(word)
    struct.pack_into("<i", word2, 16 + 8 + 2, -1)
    table2 = bytearray(table)
    table2[16 + 8 + 2 : 16 + 8 + 6] = struct.pack("<i", -1)
    assert read_geometry(bytes(word2), bytes(table2), fib) == SectionGeometry()

    table3 = bytearray(table)
    table3[16 + 8 + 2 : 16 + 8 + 6] = struct.pack("<i", 300)
    assert read_geometry(bytes(word2), bytes(table3), fib) == SectionGeometry()
    table5 = bytearray(table)
    table5[16 + 8 + 2 : 16 + 8 + 6] = struct.pack("<i", 128)
    word4 = bytearray(140)
    struct.pack_into("<H", word4, 128, 50)
    assert read_geometry(bytes(word4), bytes(table5), fib) == SectionGeometry()
