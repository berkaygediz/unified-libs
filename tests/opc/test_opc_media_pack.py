# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for image signature sniffing and media naming."""

from __future__ import annotations

import pytest

from unified_libs.opc import MediaManager, sniff_image_type


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"\x89PNG\r\n\x1a\n", ("png", "image/png")),
        (b"\xff\xd8\xff\xe0", ("jpeg", "image/jpeg")),
        (b"GIF89a", ("gif", "image/gif")),
        (b"BM" + b"\0" * 16, ("bmp", "image/bmp")),
        (b"II\x2a\x00" + b"\0" * 16, ("tiff", "image/tiff")),
        (b"MM\x00\x2a" + b"\0" * 16, ("tiff", "image/tiff")),
        (b"RIFF\x10\x00\x00\x00WEBP" + b"\0" * 8, ("webp", "image/webp")),
        (b"<svg xmlns='http://www.w3.org/2000/svg'/>", ("svg", "image/svg+xml")),
        (
            b'  <?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg"/>',
            ("svg", "image/svg+xml"),
        ),
        (b"not an image", ("png", "image/png")),
    ],
)
def test_sniff_image_type(data: bytes, expected: tuple[str, str]) -> None:
    assert sniff_image_type(data) == expected


def test_media_manager_names_dedups_and_tracks_extensions() -> None:
    png = b"\x89PNG data"
    manager = MediaManager({"a": png})
    assert manager.resolve("missing") is None
    assert manager.resolve("a") == "media/image1.png"
    assert manager.resolve("a") == "media/image1.png"
    assert manager.resolve("a", svg=True) == "media/image2.svg"
    assert manager.resolve("a", svg=True) == "media/image2.svg"
    assert manager.parts() == [
        ("media/image1.png", png),
        ("media/image2.svg", png),
    ]
    assert manager.extensions() == [
        ("png", "image/png"),
        ("svg", "image/svg+xml"),
    ]


def test_media_manager_assigns_numbers_in_first_resolution_order() -> None:
    manager = MediaManager({"a": b"\x89PNG a", "b": b"GIF89a b"})
    assert manager.resolve("b") == "media/image1.gif"
    assert manager.resolve("a") == "media/image2.png"
    assert [ext for ext, _ in manager.extensions()] == ["gif", "png"]


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"", ("png", "image/png")),
        (b"GIFnot-real", ("png", "image/png")),
        (b"<svgfoo/>", ("png", "image/png")),
        (
            b'\xef\xbb\xbf<!-- lead --><?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"/>',
            ("svg", "image/svg+xml"),
        ),
    ],
)
def test_sniff_image_type_edge_cases(data: bytes, expected: tuple[str, str]) -> None:
    assert sniff_image_type(data) == expected


def test_media_manager_keeps_a_snapshot_and_sniffs_svg_without_override() -> None:
    images = {"a": b"<svg xmlns='http://www.w3.org/2000/svg'/>"}
    manager = MediaManager(images)
    images["b"] = b"\x89PNG\r\n\x1a\n"
    assert manager.resolve("b") is None
    assert manager.resolve("a") == "media/image1.svg"
    assert manager.extensions() == [("svg", "image/svg+xml")]
