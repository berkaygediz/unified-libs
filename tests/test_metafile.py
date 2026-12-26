# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for pure-stdlib WMF and EMF metafile decoding."""

from __future__ import annotations

import struct

from unified_libs.metafile import (
    MetaEllipse,
    MetaImage,
    MetaPath,
    MetaPolygon,
    MetaPolyline,
    MetaRect,
    MetaText,
    dib_to_bmp,
    parse_emf,
    parse_metafile,
    parse_wmf,
)


def _wmf_rec(fn: int, params: bytes = b"") -> bytes:
    if len(params) & 1:
        params += b"\x00"
    words = 3 + len(params) // 2
    return struct.pack("<IH", words, fn) + params


def _build_placeable_wmf() -> bytes:
    recs = (
        _wmf_rec(0x020B, struct.pack("<hh", 0, 0))  # SETWINDOWORG (0,0)
        + _wmf_rec(0x020C, struct.pack("<hh", 100, 200))  # SETWINDOWEXT (200x100)
        + _wmf_rec(0x02FA, struct.pack("<HhhI", 0, 2, 0, 0x000000FF))  # red pen
        + _wmf_rec(0x012D, struct.pack("<H", 0))
        + _wmf_rec(0x02FC, struct.pack("<HIH", 0, 0x00FF0000, 0))  # blue brush
        + _wmf_rec(0x012D, struct.pack("<H", 1))
        + _wmf_rec(0x041B, struct.pack("<hhhh", 80, 150, 10, 20))  # RECTANGLE (20,10)-(150,80)
        + _wmf_rec(0x0418, struct.pack("<hhhh", 90, 180, 40, 100))  # ELLIPSE
        + _wmf_rec(0x0325, struct.pack("<Hhhhh", 2, 0, 0, 200, 100))  # POLYLINE
        + _wmf_rec(0x0521, struct.pack("<H", 4) + b"Test" + struct.pack("<hh", 25, 30))  # TEXTOUT
        + _wmf_rec(0x0000)  # EOF
    )
    std_hdr = struct.pack("<HHHIHIH", 1, 9, 0x0300, (18 + len(recs)) // 2, 2, 16, 0)
    # Aldus placeable header (22 bytes: key(I), hmf(H), bbox(4h), inch(H), res(I), cksum(H))
    placeable = struct.pack("<IHhhhhHIH", 0x9AC6CDD7, 0, 0, 0, 200, 100, 96, 0, 0)
    return placeable + std_hdr + recs


def _emf_rec(rec_type: int, body: bytes = b"") -> bytes:
    pad = (-len(body)) % 4
    body = body + b"\x00" * pad
    return struct.pack("<II", rec_type, 8 + len(body)) + body


def _build_emf() -> bytes:
    hdr_body = (
        struct.pack("<iiii", 0, 0, 300, 150)  # rclBounds
        + struct.pack("<iiii", 0, 0, 3000, 1500)  # rclFrame
        + b" EMF"  # dSignature at +40
        + struct.pack("<I", 0x00010000)
        + struct.pack("<II", 0, 0)  # nBytes, nRecords (patched below)
        + struct.pack("<HH", 4, 0)  # nHandles
        + b"\x00" * 28
    )
    recs = (
        _emf_rec(38, struct.pack("<IIiiI", 1, 0, 2, 0, 0x0000AA00))  # CREATEPEN green
        + _emf_rec(37, struct.pack("<I", 1))  # SELECTOBJECT
        + _emf_rec(39, struct.pack("<IIII", 2, 0, 0x00112233, 0))  # CREATEBRUSHINDIRECT
        + _emf_rec(37, struct.pack("<I", 2))
        + _emf_rec(43, struct.pack("<iiii", 10, 20, 200, 120))  # RECTANGLE
        + _emf_rec(
            86,  # POLYGON16
            struct.pack("<iiiiIhhh", 0, 0, 100, 100, 3, 0, 0, 100) + struct.pack("<hhh", 0, 50, 80),
        )
        + _emf_rec(59)  # BEGINPATH
        + _emf_rec(27, struct.pack("<ii", 5, 5))  # MOVETOEX
        + _emf_rec(54, struct.pack("<ii", 50, 50))  # LINETO
        + _emf_rec(61)  # CLOSEFIGURE
        + _emf_rec(60)  # ENDPATH
        + _emf_rec(63)  # STROKEANDFILLPATH
        + _emf_rec(14, struct.pack("<III", 0, 16, 20))  # EOF
    )
    hdr = _emf_rec(1, hdr_body)
    return hdr + recs


def test_parse_placeable_wmf_primitives() -> None:
    wmf = _build_placeable_wmf()
    drawing = parse_metafile(wmf)
    assert drawing is not None
    assert drawing.format == "wmf"
    assert (drawing.width, drawing.height) == (200.0, 100.0)
    assert any(isinstance(p, MetaRect) and p.fill == "#0000ff" for p in drawing.primitives)
    assert any(isinstance(p, MetaEllipse) for p in drawing.primitives)
    assert any(
        isinstance(p, MetaPolyline) and p.stroke.color == "#ff0000" for p in drawing.primitives
    )
    assert any(isinstance(p, MetaText) and p.text == "Test" for p in drawing.primitives)
    # Raw WMF (without 22-byte placeable header) also decodes.
    raw = parse_wmf(wmf[22:])
    assert raw is not None and len(raw.primitives) == len(drawing.primitives)


def test_parse_emf_primitives_and_paths() -> None:
    emf = _build_emf()
    drawing = parse_metafile(emf)
    assert drawing is not None
    assert drawing.format == "emf"
    assert (drawing.width, drawing.height) == (300.0, 150.0)
    assert any(isinstance(p, MetaRect) and p.fill == "#332211" for p in drawing.primitives)
    assert any(isinstance(p, MetaPolygon) for p in drawing.primitives)
    assert any(isinstance(p, MetaPath) and len(p.ops) == 3 for p in drawing.primitives)
    assert parse_emf(b"not an emf") is None


def test_dib_to_bmp_wraps_valid_header() -> None:
    dib = struct.pack("<IiiHHIIIIII", 40, 2, 2, 1, 24, 0, 16, 2835, 2835, 0, 0) + b"\x00" * 16
    bmp = dib_to_bmp(dib)
    assert bmp is not None and bmp[:2] == b"BM"
    assert len(bmp) == 14 + len(dib)
    assert isinstance(MetaImage(0, 0, 2, 2, bmp), MetaImage)
