# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from __future__ import annotations

import time

from unified_libs.unicode_text import GraphemeSegmenter, WordSegmenter, u16_len


def main() -> None:
    text = "Hello, 世界! 😀 café " * 20
    graphemes = GraphemeSegmenter()
    words = WordSegmenter()
    start = time.perf_counter()
    for _ in range(500):
        u16_len(text)
        list(graphemes.segment(text))
        list(words.segment(text))
    print(
        f"unicode_text: {time.perf_counter() - start:.4f}s for 500 segment/text passes"
    )


if __name__ == "__main__":
    main()
