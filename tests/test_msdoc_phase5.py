# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for msdoc PlfLst/PlfLfo list parsing and OfficeArt shape/BLIP decoding."""

from __future__ import annotations

import struct
import zlib

from unified_libs.msdoc.fib import Fib
from unified_libs.msdoc.lists import read_plf_lfo, read_plf_lst
from unified_libs.msdoc.officeart import (
    extract_officeart_blip,
    parse_inline_officeart_shape,
)


def _make_fib_with_pairs(pairs: dict[int, tuple[int, int]]) -> Fib:
    n_pairs = max(pairs) + 1
    blob = bytearray(n_pairs * 8)
    for idx, (fc, lcb) in pairs.items():
        struct.pack_into("<II", blob, idx * 8, fc, lcb)
    return Fib(
        nFib=193,
        lid=0x0409,
        f_encrypted=False,
        f_complex=False,
        table_stream="1Table",
        ccp_text=10,
        ccp_ftn=0,
        ccp_hdd=0,
        reserved3=0,
        ccp_atn=0,
        ccp_edn=0,
        ccp_txbx=0,
        ccp_hdr_txbx=0,
        _data=bytes(blob),
        _blob_off=0,
        _pairs=n_pairs,
    )


def test_read_plf_lst_and_lfo_roundtrip() -> None:
    # Build 1 simple list (lsid=42) with 1 decimal level "%1." + indent 720, hanging 360.
    lstf = struct.pack("<ii", 42, 100) + b"\x00" * 18 + bytes([0x01, 0x00])
    papx = struct.pack("<HhHh", 0x845E, 720, 0x8460, -360)
    xst = "\x00.".encode("utf-16-le")
    lvlf = (
        struct.pack("<iBB", 1, 0, 0)
        + b"\x00" * 9
        + bytes([0])
        + struct.pack("<ii", 0, 0)
        + bytes([0, len(papx), 0, 0])
    )
    plf_lst = struct.pack("<H", 1) + lstf + lvlf + papx + struct.pack("<H", 2) + xst

    # Build 1 LFO pointing to lsid=42 with no overrides.
    lfo_off = len(plf_lst)
    lfo_entry = struct.pack("<iII", 42, 0, 0) + bytes([0, 0, 0, 0])
    plf_lfo = struct.pack("<I", 1) + lfo_entry + struct.pack("<i", -1)
    table = plf_lst + plf_lfo

    fib = _make_fib_with_pairs({73: (0, 2 + 28), 74: (lfo_off, len(plf_lfo))})
    lsts = read_plf_lst(table, fib)
    lfos = read_plf_lfo(table, fib)
    assert 42 in lsts
    assert lsts[42].simple is True
    lvl0 = lsts[42].levels[0]
    assert lvl0.format == "decimal"
    assert lvl0.text == "%1."
    assert lvl0.indent_left_twips == 720
    assert lvl0.hanging_twips == 360
    assert len(lfos) == 1 and lfos[0].lsid == 42


def test_parse_inline_officeart_shape_and_compressed_emf_blip() -> None:
    # Build PICF (68B) + SpContainer with msospt=1 (rect) + fillColor=#aca899.
    sp = struct.pack("<HHIII", (1 << 4) | 2, 0xF00A, 8, 1025, 0xA00)
    opt = struct.pack("<HHIHI", (1 << 4) | 3, 0xF00B, 6, 0x0181, 0x0099A8AC)
    sp_c = struct.pack("<HHI", 0x000F, 0xF004, len(sp) + len(opt)) + sp + opt
    shape = parse_inline_officeart_shape(b"\x00" * 68 + sp_c)
    assert shape is not None
    assert shape.preset == "rect"
    assert shape.fill_color == "#aca899"

    # Compressed EMF BLIP (0xF01A)
    fake_emf = b"\x01\x00\x00\x00" + b"\x00" * 36 + b" EMF" + b"\x00" * 44
    zdata = zlib.compress(fake_emf)
    meta_hdr = struct.pack(
        "<IiiiiiiIBB", len(fake_emf), 0, 0, 100, 50, 1000, 500, len(zdata), 0, 254
    )
    blip_body = b"\x11" * 16 + meta_hdr + zdata
    blip_rec = struct.pack("<HHI", (0x3D4 << 4), 0xF01A, len(blip_body)) + blip_body
    blip = extract_officeart_blip(blip_rec, 0)
    assert blip is not None
    assert blip.mime == "image/x-emf"
    assert blip.payload == fake_emf
    assert (blip.width, blip.height) == (100, 50)
