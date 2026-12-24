# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Collect embedded image bytes into package media parts."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

__all__ = ["MediaManager", "sniff_image_type"]

_SVG_ROOT = re.compile(rb"<svg(?=[\s/>])")
_WHITESPACE = b" \t\r\n"


@dataclass(frozen=True, slots=True)
class _MediaEntry:
    """One resolved image source and its assigned package media path."""

    path: str  # e.g. "media/image1.png"
    bytes: bytes
    ext: str


def _looks_like_svg(data: bytes) -> bool:
    """Return True when a bounded prefix starts with a real SVG root element."""
    probe = data[:4096]
    if probe.startswith(b"\xef\xbb\xbf"):
        probe = probe[3:]
    index = 0
    length = len(probe)

    def skip_space(pos: int) -> int:
        """Advance ``pos`` past XML whitespace bytes."""
        while pos < length and probe[pos] in _WHITESPACE:
            pos += 1
        return pos

    index = skip_space(index)
    if probe.startswith(b"<?xml", index):
        end = probe.find(b"?>", index + 5)
        if end < 0:
            return False
        index = skip_space(end + 2)
    while index < length:
        if probe.startswith(b"<!--", index):
            end = probe.find(b"-->", index + 4)
            if end < 0:
                return False
            index = skip_space(end + 3)
            continue
        if probe.startswith(b"<?", index):
            end = probe.find(b"?>", index + 2)
            if end < 0:
                return False
            index = skip_space(end + 2)
            continue
        break
    return _SVG_ROOT.match(probe, index) is not None


def sniff_image_type(data: bytes) -> tuple[str, str]:
    """Identify supported image formats by signature, falling back to PNG.

    Returns an ``(extension, content_type)`` pair. SVG detection accepts a
    UTF-8 BOM, XML declaration, whitespace, comments, and processing
    instructions before the root element, but requires a real ``<svg>`` tag.
    """
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png", "image/png"
    if len(data) >= 2 and data[0] == 0xFF and data[1] == 0xD8:
        return "jpeg", "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "gif", "image/gif"
    if data.startswith(b"BM"):
        return "bmp", "image/bmp"
    if data.startswith((b"II\x2a\x00", b"MM\x00\x2a")):
        return "tiff", "image/tiff"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "image/webp"
    # SVG is a legal OOXML media part type (Word 2016+).
    if _looks_like_svg(data):
        return "svg", "image/svg+xml"
    return "png", "image/png"  # best-effort default


_sniff = sniff_image_type


class MediaManager:
    """Assign stable ``media/imageN.<ext>`` names to embedded image sources."""

    def __init__(self, images: Mapping[str, bytes]) -> None:
        """Keep a shallow snapshot of the source-to-bytes mapping."""
        self._images = dict(images)
        self._by_src: dict[tuple[str, bool], _MediaEntry] = {}
        self._exts: dict[str, str] = {}  # ext -> contentType
        self._n = 0

    def resolve(self, src: str, *, svg: bool = False) -> str | None:
        """Return the package media path for ``src``, or ``None`` when absent."""
        key = (src, svg)
        hit = self._by_src.get(key)
        if hit is not None:
            return hit.path
        data = self._images.get(src)
        if data is None:
            return None
        ext, content_type = ("svg", "image/svg+xml") if svg else sniff_image_type(data)
        self._n += 1
        path = f"media/image{self._n}.{ext}"
        self._by_src[key] = _MediaEntry(path=path, bytes=data, ext=ext)
        self._exts[ext] = content_type
        return path

    def parts(self) -> list[tuple[str, bytes]]:
        """Return media parts as ``(path, bytes)`` pairs in resolution order."""
        return [(e.path, e.bytes) for e in self._by_src.values()]

    def extensions(self) -> list[tuple[str, str]]:
        """Return ``(extension, content type)`` pairs for ``[Content_Types].xml``."""
        return list(self._exts.items())
