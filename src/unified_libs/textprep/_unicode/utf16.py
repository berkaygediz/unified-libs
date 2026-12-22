# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""UTF-16 code-unit helpers."""

from __future__ import annotations

__all__ = [
    "u16_len",
    "u16_slice",
    "u16_index",
    "u16_offset",
    "u16_char_width",
]


def _is_bmp(s: str) -> bool:
    """True when every code point fits in a single UTF-16 code unit (<= U+FFFF)."""
    return not s or max(s) <= "\uffff"


def u16_char_width(ch: str) -> int:
    """UTF-16 code-unit width of a single character (1 or 2)."""
    return 2 if ord(ch) > 0xFFFF else 1


def u16_len(s: str) -> int:
    # ASCII is exactly one UTF-16 code unit per character, so the encode below
    # would only build a byte string we then throw away. This helper sits on the
    # segmentation hot path (millions of calls per document open) and ASCII is
    # what the overwhelming majority of that traffic is.
    if _is_bmp(s):
        return len(s)
    return len(s.encode("utf-16-le", errors="surrogatepass")) // 2


def u16_slice(s: str, start: int, end: int | None = None) -> str:
    if _is_bmp(s):
        # One code unit per character: the UTF-16 offsets ARE Python indices, so
        # a plain slice is the whole job - no encode/slice/decode round trip.
        n = len(s)
        start = _norm(start, n)
        end = n if end is None else _norm(end, n)
        if start > end:
            start = end
        return s[start:end]
    units = s.encode("utf-16-le", errors="surrogatepass")
    n = len(units) // 2
    start = _norm(start, n)
    end = n if end is None else _norm(end, n)
    if start > end:
        start = end
    return units[start * 2 : end * 2].decode("utf-16-le", errors="surrogatepass")


def _norm(off: int, n: int) -> int:
    if off < 0:
        off += n
    if off < 0:
        return 0
    return n if off > n else off


def u16_index(s: str, offset: int) -> int:
    """UTF-16 code-unit ``offset`` → Python code-point index.
    If ``offset`` lands *inside* a surrogate pair, returns the index of the
    >>> u16_index("a\U0001F600b", 2)   # offset 2 = low surrogate → char index 1
    1"""
    if offset <= 0:
        return 0
    if _is_bmp(s):
        # One code unit per character: the offset is already the char index.
        n = len(s)
        return n if offset > n else offset
    units = 0
    for i, ch in enumerate(s):
        w = u16_char_width(ch)
        if offset < units + w:
            return i
        units += w
        if units == offset:
            return i + 1
    return len(s)


def u16_offset(s: str, cp_index: int) -> int:
    """Python code-point index → UTF-16 code-unit offset (inverse of :func:`u16_index`).

    >>> u16_offset("a\U0001F600b", 2)
    3
    """
    if cp_index <= 0:
        return 0
    if _is_bmp(s):
        # One code unit per character: the char index is already the offset.
        n = len(s)
        return n if cp_index > n else cp_index
    total = 0
    for i, ch in enumerate(s):
        if i >= cp_index:
            break
        total += u16_char_width(ch)
    return total
