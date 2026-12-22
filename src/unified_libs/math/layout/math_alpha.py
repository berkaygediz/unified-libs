# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Math identifier remapping to Mathematical Alphanumeric Symbols code points."""

from __future__ import annotations

from unified_libs.math.math_ast import MathVariant

__all__ = [
    "styled_math_code_point",
    "styled_math_identifier",
    "styled_math_number",
    "styled_math_text",
]

_A_UPPER = 0x41
_A_LOWER = 0x61

_DIGIT_BASE: dict[MathVariant, int] = {
    "bold": 0x1D7CE,
    "bold-italic": 0x1D7CE,
    "double-struck": 0x1D7D8,
    "sans-serif": 0x1D7E2,
    "sans-serif-italic": 0x1D7E2,
    "bold-sans-serif": 0x1D7EC,
    "sans-serif-bold-italic": 0x1D7EC,
    "monospace": 0x1D7F6,
}


def styled_math_number(text: str, variant: MathVariant | None) -> str:
    """Map digits to the Unicode mathematical alphabet when one exists."""
    base = _DIGIT_BASE.get(variant) if variant is not None else None
    if base is None:
        return text
    return "".join(chr(base + ord(ch) - ord("0")) if "0" <= ch <= "9" else ch for ch in text)


def _is_ascii_upper(cp: int) -> bool:
    return _A_UPPER <= cp <= 0x5A


def _is_ascii_lower(cp: int) -> bool:
    return _A_LOWER <= cp <= 0x7A


_BASE: dict[MathVariant, int] = {
    "bold": 0x1D400,
    "italic": 0x1D434,
    "bold-italic": 0x1D468,
    "script": 0x1D49C,
    "bold-script": 0x1D4D0,
    "fraktur": 0x1D504,
    "double-struck": 0x1D538,
    "bold-fraktur": 0x1D56C,
    "sans-serif": 0x1D5A0,
    "bold-sans-serif": 0x1D5D4,
    "sans-serif-italic": 0x1D608,
    "sans-serif-bold-italic": 0x1D63C,
    "monospace": 0x1D670,
}

_HOLES: dict[MathVariant, dict[str, int]] = {
    "italic": {"h": 0x210E},
    "script": {
        "B": 0x212C,
        "E": 0x2130,
        "F": 0x2131,
        "H": 0x210B,
        "I": 0x2110,
        "L": 0x2112,
        "M": 0x2133,
        "R": 0x211B,
        "e": 0x212F,
        "g": 0x210A,
        "o": 0x2134,
    },
    "fraktur": {"C": 0x212D, "H": 0x210C, "I": 0x2111, "R": 0x211C, "Z": 0x2128},
    "double-struck": {
        "C": 0x2102,
        "H": 0x210D,
        "N": 0x2115,
        "P": 0x2119,
        "Q": 0x211A,
        "R": 0x211D,
        "Z": 0x2124,
    },
}

# The uppercase math block reserves a slot (the theta-symbol variant) exactly
# where Unicode Greek reserves U+03A2 between Ρ and Σ, so the straight
# `cp - GREEK_UPPER` offset stays aligned across the whole range
# (Α 0x391 -> 0x1D6E2 ... Ω 0x3A9 -> 0x1D6FA). Italic is the default;
# bold-italic Greek has its own block, so don't fold it into italic.
_GREEK_UPPER = 0x391
_GREEK_LOWER = 0x3B1
_GREEK_LAST_LOWER = 0x3C9
_GREEK_BASE: dict[MathVariant, tuple[int, int]] = {
    "italic": (0x1D6E2, 0x1D6FC),
    "bold-italic": (0x1D71C, 0x1D736),
    "bold": (0x1D6A8, 0x1D6C2),
}


def styled_math_code_point(ch: str, variant: MathVariant | None) -> int:
    """The code point STIX should render for an identifier char under ``variant``.

    Default variant = italic; ``normal`` and unmapped/non-letters return their
    own code point.
    """
    cp = ord(ch[0]) if ch else 0
    v: MathVariant = variant if variant is not None else "italic"
    if v == "normal":
        return cp

    # ASCII letters.
    if _is_ascii_upper(cp) or _is_ascii_lower(cp):
        hole = _HOLES.get(v, {}).get(ch)
        if hole:  # truthiness: a hole code point is never 0
            return hole
        base = _BASE.get(v)
        if base is None:
            return cp
        if _is_ascii_upper(cp):
            return base + (cp - _A_UPPER)
        return base + 26 + (cp - _A_LOWER)

    # Greek letters - italic / bold-italic / bold (other variants fall back to
    # the literal char, which still renders upright in STIX).
    gb = _GREEK_BASE.get(v)
    if gb is not None:
        if _GREEK_UPPER <= cp <= _GREEK_UPPER + 24:
            return gb[0] + (cp - _GREEK_UPPER)
        if _GREEK_LOWER <= cp <= _GREEK_LAST_LOWER:
            return gb[1] + (cp - _GREEK_LOWER)
    return cp


def styled_math_text(text: str, variant: MathVariant | None) -> str:
    """Styled string for a SINGLE-character identifier (the common case).

    identifiers (function names like "sin"/"log") render upright unchanged.
    """
    if len(text) != 1:  # [...text].length (code points)
        return text
    return chr(styled_math_code_point(text, variant))


def styled_math_identifier(text: str, variant: MathVariant | None) -> str:
    """Styled string for an identifier, mapping every character.

    OMML leaves ``m:sty`` off for ordinary identifiers, which means the whole
    run (``MT``, ``MR``, ``s``) belongs in the math italic alphabet. Function
    names carry ``m:sty="p"`` and therefore keep their upright text through
    :func:`styled_math_text`.
    """
    if variant == "normal":
        return text
    mapped = "".join(chr(styled_math_code_point(ch, variant)) for ch in text)
    return mapped.replace("-", "\u2212")
