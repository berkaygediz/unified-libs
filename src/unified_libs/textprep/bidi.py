# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Simplified UAX #9 bidi helper: embedding levels for prepared segments."""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence
from typing import Final, Literal

from unified_libs.unicode_text.utf16 import u16_char_width, u16_len

from .bidi_data import LATIN1_BIDI_TYPES, NON_LATIN1_BIDI_RANGES

__all__ = ["compute_segment_levels"]

_RANGE_STARTS: Final[tuple[int, ...]] = tuple(r[0] for r in NON_LATIN1_BIDI_RANGES)

_BIDI_RE: Final = ("R", "AL", "AN")


def _classify_code_point(code_point: int) -> str:
    if code_point <= 0x00FF:
        return LATIN1_BIDI_TYPES[code_point]
    i = bisect_right(_RANGE_STARTS, code_point) - 1
    if i >= 0 and code_point <= NON_LATIN1_BIDI_RANGES[i][1]:
        return NON_LATIN1_BIDI_RANGES[i][2]
    return "L"


def _compute_bidi_levels(text: str, base_level: int | None) -> list[int] | None:
    # No ASCII code point resolves to R/AL/AN (all such ranges start at
    # U+0600+), so a pure-ASCII run can never see a "real" bidi char and the
    # caller returns None below - skip the per-character classify walk
    # entirely (20k+ calls per open on Latin documents).
    if text.isascii():
        return None
    length = u16_len(text)
    if length == 0:
        return None

    # Keep the resolved bidi classes aligned to UTF-16 code-unit offsets,
    # because the rich prepared segments index back into the normalized string
    types: list[str] = []
    saw_bidi = False
    for ch in text:
        t = _classify_code_point(ord(ch))
        if t in _BIDI_RE:
            saw_bidi = True
        types.append(t)
        if u16_char_width(ch) == 2:
            types.append(t)

    if not saw_bidi:
        return None

    # An explicit base level wins over first-strong detection, mirroring
    # OOXML's w:bidi behavior. Otherwise the first strong character decides
    # (the common UBA P2/P3 paragraph rule). Rich-path bidi metadata is only
    # an approximation.
    if base_level in (0, 1):
        start_level: int = base_level
    else:
        start_level = 0
        for t in types:
            if t == "L":
                start_level = 0
                break
            if t in ("R", "AL"):
                start_level = 1
                break
    levels = [start_level] * length

    e: str = "R" if (start_level & 1) else "L"
    sor = e

    # W1: NSM -> previous type; an NSM at the start takes the separator type.
    last_type = sor
    for i in range(length):
        if types[i] == "NSM":
            types[i] = last_type
        else:
            last_type = types[i]

    # W2: EN after AL becomes AN (scan resolves in order).
    last_type = sor
    for i in range(length):
        t = types[i]
        if t == "EN":
            types[i] = "AN" if last_type == "AL" else "EN"
        elif t in ("R", "L", "AL"):
            last_type = t

    # W3: AL -> R.
    for i in range(length):
        if types[i] == "AL":
            types[i] = "R"

    # W4: single separators between like numbers join them (interior only).
    for i in range(1, length - 1):
        if types[i] == "ES" and types[i - 1] == "EN" and types[i + 1] == "EN":
            types[i] = "EN"
        if (
            types[i] == "CS"
            and types[i - 1] in ("EN", "AN")
            and types[i + 1] == types[i - 1]
        ):
            types[i] = types[i - 1]

    # W5: a run of ET adjacent to EN becomes EN.
    for i in range(length):
        if types[i] != "EN":
            continue
        j = i - 1
        while j >= 0 and types[j] == "ET":
            types[j] = "EN"
            j -= 1
        j = i + 1
        while j < length and types[j] == "ET":
            types[j] = "EN"
            j += 1

    # W6: remaining separators become ON.
    for i in range(length):
        if types[i] in ("WS", "ES", "ET", "CS"):
            types[i] = "ON"

    # W7: EN after L becomes L.
    last_type = sor
    for i in range(length):
        t = types[i]
        if t == "EN":
            types[i] = "L" if last_type == "L" else "EN"
        elif t in ("R", "L"):
            last_type = t

    # N1-N2: runs of ON take the surrounding direction, else the embedding
    # direction (N2).
    i = 0
    while i < length:
        if types[i] != "ON":
            i += 1
            continue
        end = i + 1
        while end < length and types[end] == "ON":
            end += 1
        before = types[i - 1] if i > 0 else sor
        after = types[end] if end < length else sor
        b_dir = "R" if before != "L" else "L"
        a_dir = "R" if after != "L" else "L"
        if b_dir == a_dir:
            for j in range(i, end):
                types[j] = b_dir
        i = end

    for i in range(length):
        if types[i] == "ON":
            types[i] = e

    # I1-I2: adjust the (uniform) embedding level per resolved class.
    for i in range(length):
        t = types[i]
        if (levels[i] & 1) == 0:
            if t == "R":
                levels[i] += 1
            elif t in ("AN", "EN"):
                levels[i] += 2
        elif t in ("L", "AN", "EN"):
            levels[i] += 1

    return levels


def compute_segment_levels(
    normalized: str,
    seg_starts: Sequence[int],
    base_level: Literal[0, 1] | None = None,
) -> list[int] | None:
    bidi_levels = _compute_bidi_levels(normalized, base_level)
    if bidi_levels is None:
        return None
    length = len(bidi_levels)
    # A missing bidi level reads as 0 in the paragraph index.
    return [bidi_levels[s] if 0 <= s < length else 0 for s in seg_starts]
