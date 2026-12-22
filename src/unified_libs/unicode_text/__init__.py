# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""unified-libs UTF-16 boundary conversion and UAX #29 text segmentation."""

from __future__ import annotations

from .segmenter import (
    GraphemeSegment,
    GraphemeSegmenter,
    WordSegment,
    WordSegmenter,
    graphemes,
    words,
)
from .utf16 import (
    u16_char_width,
    u16_index,
    u16_len,
    u16_offset,
    u16_slice,
)

__all__ = [
    "GraphemeSegment",
    "GraphemeSegmenter",
    "WordSegment",
    "WordSegmenter",
    "graphemes",
    "u16_char_width",
    "u16_index",
    "u16_len",
    "u16_offset",
    "u16_slice",
    "words",
]
