# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Raster picture record decoding tests."""

from __future__ import annotations

import struct

import pytest

from unified_libs.msdoc.pic import decode_picture

_PNG_SIG = b"\x89PNG\r\n\x1a\n"


def test_decode_png_record() -> None:
    png = (
        _PNG_SIG
        + b"\x00\x00\x00\x0dIHDR"
        + struct.pack(">II", 32, 16)
        + b"\x08\x06\x00\x00\x00"
        + b"IEND\xae\x42\x60\x82"
    )
    record = b"junk" + png + b"tail"
    decoded = decode_picture(record)
    assert decoded == (png, "image/png", 32, 16)


def test_decode_jpeg_record() -> None:
    jpeg = (
        b"\xff\xd8\xff\xc0"
        + struct.pack(">H", 11)
        + b"\x08"
        + struct.pack(">HH", 24, 48)
        + b"\x00\x00\x00\xff\xd9"
    )
    record = b"junk" + jpeg + b"tail"
    decoded = decode_picture(record)
    assert decoded == (jpeg, "image/jpeg", 48, 24)


def test_decode_jpeg_ending_at_frame_header() -> None:
    jpeg = (
        b"\xff\xd8\xff\xc0"
        + struct.pack(">H", 11)
        + b"\x08"
        + struct.pack(">HH", 24, 48)
    )
    assert len(jpeg) == 11
    assert decode_picture(jpeg) == (jpeg, "image/jpeg", 48, 24)


def test_decode_gif_record() -> None:
    gif = b"GIF89a" + struct.pack("<HH", 12, 34) + b"rest"
    decoded = decode_picture(b"junk" + gif)
    assert decoded == (gif, "image/gif", 12, 34)


def test_decode_bmp_record_uses_declared_size() -> None:
    record = bytearray(50)
    record[0:2] = b"ab"
    record[2:4] = b"BM"
    struct.pack_into("<I", record, 4, 30)
    struct.pack_into("<ii", record, 20, 40, -30)
    decoded = decode_picture(bytes(record))
    assert decoded == (bytes(record[2:32]), "image/bmp", 40, 30)


def test_decode_wmf_placeable_record() -> None:
    wmf = (
        b"\xd7\xcd\xc6\x9a"
        + b"\x00\x00"
        + struct.pack("<hhhh", 0, 0, 100, 50)
        + b"wmfdata"
    )
    decoded = decode_picture(b"pp" + wmf)
    assert decoded == (wmf, "image/x-wmf", 100, 50)


def test_decode_picture_rejects_unknown_or_invalid_records() -> None:
    assert decode_picture(b"") is None
    assert decode_picture(b"1234567") is None
    assert decode_picture(b"x" * 64) is None
    bad_png = _PNG_SIG + bytes(8) + struct.pack(">II", 0, 10)
    assert decode_picture(bad_png) is None
    bad_wmf = (
        b"\xd7\xcd\xc6\x9a"
        + b"\x00\x00"
        + struct.pack("<hhhh", 100, 0, 0, 50)
    )
    assert decode_picture(bad_wmf) is None
    bad_gif = b"GIF89a" + struct.pack("<HH", 20_001, 10)
    assert decode_picture(bad_gif) is None


def test_decode_picture_handles_truncated_png_and_missing_iend() -> None:
    assert decode_picture(_PNG_SIG + bytes(8)) is None
    png = (
        _PNG_SIG
        + b"\x00\x00\x00\x0dIHDR"
        + struct.pack(">II", 32, 16)
        + b"\x08\x06\x00\x00\x00"
    )
    assert decode_picture(png) == (png, "image/png", 32, 16)
    with_iend = png + b"IEND\xae\x42\x60\x82"
    assert decode_picture(with_iend) == (with_iend, "image/png", 32, 16)


def test_decode_jpeg_skips_segments_fill_bytes_and_restart_markers() -> None:
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + bytes(14)
    sof = (
        b"\xff\xc0"
        + struct.pack(">H", 11)
        + b"\x08"
        + struct.pack(">HH", 24, 48)
        + b"\x00\x00\x00"
    )
    jpeg = (
        b"\xff\xd8"
        + app0
        + b"\xff\xff"
        + b"\xff\xd0"
        + sof
        + b"tail\xff\xd9"
    )
    record = b"junk" + jpeg + b"trailing"
    decoded = decode_picture(record)
    assert decoded == (jpeg, "image/jpeg", 48, 24)


@pytest.mark.parametrize(
    "record",
    [
        b"\xff\xd8\xff\xe0\x00\x10x",
        b"\xff\xd8\xff\xe0\x00\x01" + bytes(10),
        b"\xff\xd8\xff\xc0\x00",
        b"\xff\xd8\xff\xc0" + struct.pack(">H", 11) + b"\x08"
        + struct.pack(">HH", 0, 10),
    ],
)
def test_decode_jpeg_rejects_malformed_segments_and_frame_headers(record: bytes) -> None:
    assert decode_picture(record) is None


def test_decode_wmf_rejects_truncated_and_zero_size_headers() -> None:
    assert decode_picture(b"\xd7\xcd\xc6\x9a\x00\x00" + b"\x01" * 7) is None
    zero = (
        b"\xd7\xcd\xc6\x9a"
        + b"\x00\x00"
        + struct.pack("<hhhh", 0, 0, 0, 50)
    )
    assert decode_picture(zero) is None
