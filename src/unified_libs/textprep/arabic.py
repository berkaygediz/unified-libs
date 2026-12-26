# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Arabic / RTL cross-run cursive joining helpers (UAX #9 / ArabicShaping).

When styled text splits a single Arabic/Persian/Urdu word across adjacent runs
(e.g. partial bolding or color), shaping each run independently breaks cursive
connections at the run boundary. These helpers inspect Unicode joining classes
and optionally insert U+200D ZERO WIDTH JOINER (ZWJ) at run boundaries so
downstream shapers pick the correct initial, medial, or final glyph form.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final, Literal

from .char_classes import MARK_RANGES

__all__ = [
    "ArabicJoiningType",
    "ZWJ",
    "arabic_joining_type",
    "arabic_run_join_flags",
    "bridge_arabic_runs",
    "joins_with_following",
    "joins_with_preceding",
]

ArabicJoiningType = Literal["D", "R", "L", "C", "T", "U"]

#: U+200D ZERO WIDTH JOINER.
ZWJ: Final = "\u200d"

# Right-joining Arabic/Persian/Urdu letters (join to preceding only, never following):
# Alef variants, Dal/Thal, Reh/Zain/Jeh, Waw variants, Teh Marbuta, Hamza on Waw, etc.
_RIGHT_JOINING: Final[frozenset[int]] = frozenset(
    {
        0x0622, 0x0623, 0x0624, 0x0625, 0x0627, 0x0629,
        0x062F, 0x0630, 0x0631, 0x0632, 0x0648,
        0x0671, 0x0672, 0x0673, 0x0675, 0x0676, 0x0677,
        0x0688, 0x0689, 0x068A, 0x068B, 0x068C, 0x068D, 0x068E, 0x068F, 0x0690,
        0x0691, 0x0692, 0x0693, 0x0694, 0x0695, 0x0696, 0x0697, 0x0698, 0x0699,
        0x06C0, 0x06C3, 0x06C4, 0x06C5, 0x06C6, 0x06C7, 0x06C8, 0x06C9, 0x06CA,
        0x06CB, 0x06CD, 0x06CF, 0x06D2, 0x06D3, 0x06D5,
        0x06EE, 0x06EF,
        0x0759, 0x075A, 0x075B, 0x076B, 0x076C, 0x0771, 0x0773, 0x0774, 0x0778, 0x0779,
    }
)

# Dual-joining Arabic/Persian/Urdu letter ranges (excluding right-joining & non-joining).
_DUAL_JOINING_RANGES: Final[tuple[tuple[int, int], ...]] = (
    (0x0626, 0x0626),  # Yeh with hamza above
    (0x0628, 0x0628),  # Beh
    (0x062A, 0x062E),  # Teh..Khah
    (0x0633, 0x063F),  # Seen..Farsi Yeh with three dots
    (0x0641, 0x0647),  # Feh..Heh
    (0x0649, 0x064A),  # Alef Maksura, Yeh
    (0x0678, 0x0687),  # Extended Beh/Teh/Jeem family (Persian/Urdu پ چ)
    (0x069A, 0x06BF),  # Extended Seen..Gaf
    (0x06C1, 0x06C2),  # Heh Goal
    (0x06CC, 0x06CC),  # Farsi Yeh (ی)
    (0x06CE, 0x06CE),  # Yeh with small V
    (0x06D0, 0x06D1),  # Yeh with dots
    (0x06FA, 0x06FC),
    (0x06FF, 0x06FF),
    (0x0750, 0x0758),
    (0x075C, 0x076A),
    (0x076D, 0x0770),
    (0x0772, 0x0772),
    (0x0775, 0x0777),
    (0x077A, 0x077F),
)

_JOIN_CAUSING: Final[frozenset[int]] = frozenset({0x0640, 0x200D})  # Tatweel, ZWJ


def _is_transparent(cp: int) -> bool:
    if cp in (0x00AD, 0x061C, 0x200E, 0x200F):
        return True
    if cp < MARK_RANGES[0][0]:
        return False
    for lo, hi in MARK_RANGES:
        if cp < lo:
            return False
        if cp <= hi:
            return True
    return False


def arabic_joining_type(ch: str) -> ArabicJoiningType:
    """Return the Unicode Arabic joining type for a single character ``ch``."""
    if not ch:
        return "U"
    cp = ord(ch[0])
    if cp in _JOIN_CAUSING:
        return "C"
    if _is_transparent(cp):
        return "T"
    if cp in _RIGHT_JOINING:
        return "R"
    if 0x0620 <= cp <= 0x077F:
        for lo, hi in _DUAL_JOINING_RANGES:
            if lo <= cp <= hi:
                return "D"
    return "U"


def joins_with_following(text: str) -> bool:
    """Return ``True`` when the last non-transparent character of ``text`` joins forward."""
    for ch in reversed(text):
        jt = arabic_joining_type(ch)
        if jt == "T":
            continue
        return jt in ("D", "L", "C")
    return False


def joins_with_preceding(text: str) -> bool:
    """Return ``True`` when the first non-transparent character of ``text`` joins backward."""
    for ch in text:
        jt = arabic_joining_type(ch)
        if jt == "T":
            continue
        return jt in ("D", "R", "C")
    return False


def arabic_run_join_flags(runs: Sequence[str]) -> tuple[tuple[bool, bool], ...]:
    """Compute ``(join_left, join_right)`` cursive boundary flags for each run in ``runs``.

    ``join_left`` means the start of the run connects to the preceding run (in
    logical order); ``join_right`` means the end of the run connects to the
    following run.
    """
    n = len(runs)
    if n == 0:
        return ()
    join_left = [False] * n
    join_right = [False] * n
    for i in range(n - 1):
        if runs[i] and runs[i + 1]:
            if joins_with_following(runs[i]) and joins_with_preceding(runs[i + 1]):
                join_right[i] = True
                join_left[i + 1] = True
    return tuple((join_left[i], join_right[i]) for i in range(n))


def bridge_arabic_runs(runs: Sequence[str]) -> tuple[str, ...]:
    """Insert U+200D ZWJ at run boundaries where Arabic cursive joining spans two runs."""
    flags = arabic_run_join_flags(runs)
    out: list[str] = []
    for text, (jl, jr) in zip(runs, flags, strict=True):
        if not jl and not jr:
            out.append(text)
            continue
        prefix = ZWJ if jl and not text.startswith(ZWJ) else ""
        suffix = ZWJ if jr and not text.endswith(ZWJ) else ""
        out.append(f"{prefix}{text}{suffix}")
    return tuple(out)
