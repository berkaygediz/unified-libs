# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from unified_libs.unicode_text import (
    GraphemeSegmenter,
    WordSegmenter,
    graphemes,
    u16_char_width,
    u16_index,
    u16_len,
    u16_offset,
    u16_slice,
)


def test_utf16_roundtrip_and_segmentation() -> None:
    assert u16_len("a😀") == 3
    assert u16_char_width("😀") == 2
    assert u16_slice("a😀b", 1, 3) == "😀"
    assert u16_offset("a😀b", 2) == 3
    assert u16_index("a😀b", 3) == 2
    assert [segment.segment for segment in GraphemeSegmenter().segment("a😀")] == ["a", "😀"]
    assert [segment.segment for segment in graphemes.segment("hi")] == ["h", "i"]
    words = [segment.segment for segment in WordSegmenter().segment("hello world")]
    assert "hello" in words and "world" in words
