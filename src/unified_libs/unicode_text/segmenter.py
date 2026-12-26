# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""UAX #29 text segmentation: grapheme clusters and word boundaries."""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Final

from ._segdata import (
    EXTPICT_TABLE,
    GCB_CONTROL,
    GCB_CR,
    GCB_EXTEND,
    GCB_L,
    GCB_LF,
    GCB_LV,
    GCB_LVT,
    GCB_OTHER,
    GCB_PREPEND,
    GCB_RI,
    GCB_SPACINGMARK,
    GCB_T,
    GCB_TABLE,
    GCB_V,
    GCB_ZWJ,
    IDEO_TABLE,
    INCB_CONSONANT,
    INCB_EXTEND,
    INCB_LINKER,
    INCB_NONE,
    INCB_TABLE,
    WB_ALETTER,
    WB_CR,
    WB_DOUBLE_QUOTE,
    WB_EXTEND,
    WB_EXTENDNUMLET,
    WB_FORMAT,
    WB_HEBREW_LETTER,
    WB_KATAKANA,
    WB_LF,
    WB_MIDLETTER,
    WB_MIDNUM,
    WB_MIDNUMLET,
    WB_NEWLINE,
    WB_NUMERIC,
    WB_OTHER,
    WB_RI,
    WB_SINGLE_QUOTE,
    WB_TABLE,
    WB_WSEGSPACE,
    WB_ZWJ,
)
from .utf16 import u16_char_width

__all__ = [
    "GraphemeSegment",
    "WordSegment",
    "GraphemeSegmenter",
    "WordSegmenter",
    "graphemes",
    "words",
]

# ---------------------------------------------------------------------------
# Property lookups (binary search over the generated UCD range tables).

_GCB_START: Final[tuple[int, ...]] = GCB_TABLE[0::3]
_GCB_END: Final[tuple[int, ...]] = GCB_TABLE[1::3]
_GCB_VALUE: Final[tuple[int, ...]] = GCB_TABLE[2::3]
_WB_START: Final[tuple[int, ...]] = WB_TABLE[0::3]
_WB_END: Final[tuple[int, ...]] = WB_TABLE[1::3]
_WB_VALUE: Final[tuple[int, ...]] = WB_TABLE[2::3]
_INCB_START: Final[tuple[int, ...]] = INCB_TABLE[0::3]
_INCB_END: Final[tuple[int, ...]] = INCB_TABLE[1::3]
_INCB_VALUE: Final[tuple[int, ...]] = INCB_TABLE[2::3]
_EXTPICT_START: Final[tuple[int, ...]] = EXTPICT_TABLE[0::2]
_EXTPICT_END: Final[tuple[int, ...]] = EXTPICT_TABLE[1::2]
_IDEO_START: Final[tuple[int, ...]] = IDEO_TABLE[0::2]
_IDEO_END: Final[tuple[int, ...]] = IDEO_TABLE[1::2]


#: Per-character class memos: a document open issues millions of ``_wb`` /
#: ``_gcb`` lookups but only ever touches a few hundred distinct characters, so
#: a dict hit beats the UCD range binary search by an order of magnitude.
#: Wholesale clear at the cap (same contract as the font width cache):
#: entries are immutable pure functions of ``ch``.
_GCB_MEMO: dict[str, int] = {}
_WB_MEMO: dict[str, int] = {}
_INCB_MEMO: dict[str, int] = {}
_CLASS_MEMO_MAX = 8_192


def _gcb(ch: str) -> int:
    """Grapheme_Cluster_Break value of ``ch`` (``GCB_OTHER`` when unlisted)."""
    hit = _GCB_MEMO.get(ch)
    if hit is not None:
        return hit
    cp = ord(ch)
    i = bisect_right(_GCB_START, cp) - 1
    value = _GCB_VALUE[i] if i >= 0 and cp <= _GCB_END[i] else GCB_OTHER
    if len(_GCB_MEMO) >= _CLASS_MEMO_MAX:
        _GCB_MEMO.clear()
    _GCB_MEMO[ch] = value
    return value


def _wb(ch: str) -> int:
    """Word_Break value of ``ch`` (``WB_OTHER`` when unlisted)."""
    hit = _WB_MEMO.get(ch)
    if hit is not None:
        return hit
    cp = ord(ch)
    i = bisect_right(_WB_START, cp) - 1
    value = _WB_VALUE[i] if i >= 0 and cp <= _WB_END[i] else WB_OTHER
    if len(_WB_MEMO) >= _CLASS_MEMO_MAX:
        _WB_MEMO.clear()
    _WB_MEMO[ch] = value
    return value


def _incb(ch: str) -> int:
    """Indic_Conjunct_Break value of ``ch`` (``INCB_NONE`` when unlisted)."""
    hit = _INCB_MEMO.get(ch)
    if hit is not None:
        return hit
    cp = ord(ch)
    i = bisect_right(_INCB_START, cp) - 1
    value = _INCB_VALUE[i] if i >= 0 and cp <= _INCB_END[i] else INCB_NONE
    if len(_INCB_MEMO) >= _CLASS_MEMO_MAX:
        _INCB_MEMO.clear()
    _INCB_MEMO[ch] = value
    return value


def _extpict(ch: str) -> bool:
    """``\\p{Extended_Pictographic}`` membership (GB11 / WB3c)."""
    cp = ord(ch)
    i = bisect_right(_EXTPICT_START, cp) - 1
    return i >= 0 and cp <= _EXTPICT_END[i]


def _is_ideographic(ch: str) -> bool:
    """UCD ``Ideographic`` property (word-like fallback for undictated runs)."""
    cp = ord(ch)
    i = bisect_right(_IDEO_START, cp) - 1
    return i >= 0 and cp <= _IDEO_END[i]


# ---------------------------------------------------------------------------
# Rule macros / class sets (UAX #29 Table 3a and friends).

_WB_IGNORABLE: Final = (WB_EXTEND, WB_FORMAT, WB_ZWJ)  # WB4
_WB_LINEBREAK: Final = (WB_CR, WB_LF, WB_NEWLINE)  # WB3a / WB3b / WB4 exception
_AH_LETTER: Final = (WB_ALETTER, WB_HEBREW_LETTER)  # macro AHLetter
_MID_AH: Final = (WB_MIDLETTER, WB_MIDNUMLET, WB_SINGLE_QUOTE)  # MidLetter | MidNumLetQ
_MID_NUM: Final = (WB_MIDNUM, WB_MIDNUMLET, WB_SINGLE_QUOTE)  # MidNum | MidNumLetQ
_EXTEND_NUM_WORD: Final = (  # WB13a left side
    WB_ALETTER,
    WB_HEBREW_LETTER,
    WB_NUMERIC,
    WB_KATAKANA,
    WB_EXTENDNUMLET,
)
_EXTEND_NUM_AFTER: Final = (WB_ALETTER, WB_HEBREW_LETTER, WB_NUMERIC, WB_KATAKANA)
_WORDLIKE_CLASSES: Final = (WB_ALETTER, WB_HEBREW_LETTER, WB_KATAKANA, WB_NUMERIC)


# ---------------------------------------------------------------------------
# Grapheme cluster boundaries (GB1-GB999).

def _gb9c(text: str, i: int) -> bool:
    """GB9c (Unicode 17): ``Consonant [Extend Linker]* × Consonant``.

    The run immediately before ``text[i]`` must consist of ``InCB=Extend`` /
    ``InCB=Linker`` characters containing at least one ``Linker``, and the base
    before that run must be ``InCB=Consonant``; ``text[i]`` must be a consonant.
    (Unicode 18 draft relaxes this to ``Linker Extend* × Consonant``; this
    segmenter implements the Unicode 17 form.)
    """
    if _incb(text[i]) != INCB_CONSONANT:
        return False
    j = i - 1
    saw_linker = False
    while j >= 0:
        incb = _incb(text[j])
        if incb == INCB_EXTEND:
            j -= 1
            continue
        if incb == INCB_LINKER:
            saw_linker = True
            j -= 1
            continue
        break
    return saw_linker and j >= 0 and _incb(text[j]) == INCB_CONSONANT


def _gb11(text: str, i: int) -> bool:
    """GB11: ``\\p{Extended_Pictographic} Extend* ZWJ × \\p{Extended_Pictographic}``."""
    if _gcb(text[i - 1]) != GCB_ZWJ:
        return False
    j = i - 2
    while j >= 0 and _gcb(text[j]) == GCB_EXTEND:
        j -= 1
    return j >= 0 and _extpict(text[j])


def _gb12_13_odd_ri(text: str, i: int) -> bool:
    """GB12/GB13: odd run of Regional_Indicator immediately before ``i``."""
    count = 0
    j = i - 1
    while j >= 0 and _gcb(text[j]) == GCB_RI:
        count += 1
        j -= 1
    return count % 2 == 1


def _grapheme_break_before(text: str, i: int) -> bool:
    """True when an extended-grapheme-cluster boundary sits before ``text[i]``."""
    ca = _gcb(text[i - 1])
    cb = _gcb(text[i])
    if ca == GCB_CR and cb == GCB_LF:  # GB3
        return False
    if ca in (GCB_CONTROL, GCB_CR, GCB_LF):  # GB4
        return True
    if cb in (GCB_CONTROL, GCB_CR, GCB_LF):  # GB5
        return True
    if ca == GCB_L and cb in (GCB_L, GCB_V, GCB_LV, GCB_LVT):  # GB6
        return False
    if ca in (GCB_LV, GCB_V) and cb in (GCB_V, GCB_T):  # GB7
        return False
    if ca in (GCB_LVT, GCB_T) and cb == GCB_T:  # GB8
        return False
    if cb in (GCB_EXTEND, GCB_ZWJ):  # GB9
        return False
    if cb == GCB_SPACINGMARK:  # GB9a
        return False
    if ca == GCB_PREPEND:  # GB9b
        return False
    if _gb9c(text, i):  # GB9c
        return False
    if _gb11(text, i):  # GB11
        return False
    if cb == GCB_RI and _gb12_13_odd_ri(text, i):  # GB12 / GB13
        return False
    return True  # GB999


# ---------------------------------------------------------------------------
# Word boundaries (WB1-WB999).

_WordUnit = tuple[int, int, int]  # (start cp, end cp exclusive, Word_Break of base)


def _word_units(text: str) -> list[_WordUnit]:
    """Collapse WB4 ignorables (``Extend | Format | ZWJ``) into their base unit.

    The WB4 exception applies: an ignorable directly after sot / CR / LF /
    Newline starts its own unit instead of attaching.
    """
    units: list[_WordUnit] = []
    prev_cls = WB_OTHER
    for pos, ch in enumerate(text):
        cls = _wb(ch)
        attaches = cls in _WB_IGNORABLE and prev_cls not in _WB_LINEBREAK
        if attaches and units:
            start, _end, unit_cls = units[-1]
            units[-1] = (start, pos + 1, unit_cls)
        else:
            units.append((pos, pos + 1, cls))
        prev_cls = cls
    return units


def _word_break_before(text: str, units: list[_WordUnit], k: int) -> bool:
    """True when a word boundary sits before unit ``k`` (WB1-WB999 order)."""
    raw_a = text[units[k][0] - 1]  # raw char before the candidate boundary
    raw_b = text[units[k][0]]
    wa = _wb(raw_a)
    wcb = _wb(raw_b)
    if wa == WB_CR and wcb == WB_LF:  # WB3
        return False
    if wa in _WB_LINEBREAK:  # WB3a
        return True
    if wcb in _WB_LINEBREAK:  # WB3b
        return True
    if wa == WB_ZWJ and _extpict(raw_b):  # WB3c
        return False
    if wa == WB_WSEGSPACE and wcb == WB_WSEGSPACE:  # WB3d
        return False
    if wcb in _WB_IGNORABLE:  # WB4 (exception folded into unit construction)
        return False

    p = units[k - 1][2]
    f = units[k][2]
    # Inlined bounds+index class lookups (was _unit_cls): this pair fires
    # ~1.5M times per open - the call overhead dwarfed the two comparisons.
    prev = units[k - 2][2] if 0 <= k - 2 < len(units) else -1
    nxt = units[k + 1][2] if 0 <= k + 1 < len(units) else -1

    if p in _AH_LETTER and f in _AH_LETTER:  # WB5
        return False
    if p in _AH_LETTER and f in _MID_AH and nxt in _AH_LETTER:  # WB6
        return False
    if p in _MID_AH and prev in _AH_LETTER and f in _AH_LETTER:  # WB7
        return False
    if p == WB_HEBREW_LETTER and f == WB_SINGLE_QUOTE:  # WB7a
        return False
    if p == WB_HEBREW_LETTER and f == WB_DOUBLE_QUOTE and nxt == WB_HEBREW_LETTER:  # WB7b
        return False
    if p == WB_DOUBLE_QUOTE and prev == WB_HEBREW_LETTER and f == WB_HEBREW_LETTER:
        return False  # WB7c
    if p == WB_NUMERIC and f == WB_NUMERIC:  # WB8
        return False
    if p in _AH_LETTER and f == WB_NUMERIC:  # WB9
        return False
    if p == WB_NUMERIC and f in _AH_LETTER:  # WB10
        return False
    if f == WB_NUMERIC and p in _MID_NUM and prev == WB_NUMERIC:  # WB11
        return False
    if p == WB_NUMERIC and f in _MID_NUM and nxt == WB_NUMERIC:  # WB12
        return False
    if p == WB_KATAKANA and f == WB_KATAKANA:  # WB13
        return False
    if p in _EXTEND_NUM_WORD and f == WB_EXTENDNUMLET:  # WB13a
        return False
    if p == WB_EXTENDNUMLET and f in _EXTEND_NUM_AFTER:  # WB13b
        return False
    if f == WB_RI and _odd_ri_units(units, k):  # WB15 / WB16 (RI count over WB4 units)
        return False
    return True  # WB999


def _odd_ri_units(units: list[_WordUnit], k: int) -> bool:
    """True when an odd run of ``Regional_Indicator`` units precedes unit ``k``.

    WB15/WB16 count RIs after the WB4 collapse (ignorables are stripped), so
    ``RI Extend RI`` still pairs - unlike the grapheme GB12/GB13 raw count.
    """
    count = 0
    j = k - 1
    while j >= 0 and units[j][2] == WB_RI:
        count += 1
        j -= 1
    return count % 2 == 1


def _is_word_like(text: str, start: int, end: int) -> bool:
    """OOXML-like rule: letters/digits/kana/ideographs make a word-like run."""
    for pos in range(start, end):
        ch = text[pos]
        if _wb(ch) in _WORDLIKE_CLASSES or _is_ideographic(ch):
            return True
    return False


# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class GraphemeSegment:

    index: int
    segment: str


@dataclass(frozen=True, slots=True)
class WordSegment:

    index: int
    segment: str
    is_word_like: bool


class GraphemeSegmenter:

    __slots__ = ()

    def segment(self, text: str) -> Iterator[GraphemeSegment]:
        """Yield extended-grapheme-cluster segments of ``text`` in order."""
        n = len(text)
        if n == 0:
            return
        # ASCII: one UTF-16 code unit per char, so segment offsets are plain
        # char indices and the per-char width inner loop can be skipped.
        ascii_only = text.isascii()
        seg_start = 0
        seg_start_u16 = 0
        for i in range(1, n):
            if not _grapheme_break_before(text, i):
                continue
            if ascii_only:
                u16 = i
            else:
                u16 = seg_start_u16
                for p in range(seg_start, i):
                    u16 += u16_char_width(text[p])
            yield GraphemeSegment(index=seg_start_u16, segment=text[seg_start:i])
            seg_start = i
            seg_start_u16 = u16
        yield GraphemeSegment(index=seg_start_u16, segment=text[seg_start:])


class WordSegmenter:

    __slots__ = ()

    def segment(self, text: str) -> Iterator[WordSegment]:
        """Yield word-boundary segments of ``text`` in order."""
        units = _word_units(text)
        if not units:
            return
        # ASCII: UTF-16 offsets equal char positions (see GraphemeSegmenter).
        ascii_only = text.isascii()
        seg_start = 0
        seg_start_u16 = 0
        for k in range(1, len(units)):
            cp = units[k][0]
            if not _word_break_before(text, units, k):
                continue
            yield WordSegment(
                index=seg_start_u16,
                segment=text[seg_start:cp],
                is_word_like=_is_word_like(text, seg_start, cp),
            )
            if ascii_only:
                u16 = cp
            else:
                u16 = seg_start_u16
                for p in range(seg_start, cp):
                    u16 += u16_char_width(text[p])
            seg_start = cp
            seg_start_u16 = u16
        yield WordSegment(
            index=seg_start_u16,
            segment=text[seg_start:],
            is_word_like=_is_word_like(text, seg_start, len(text)),
        )


graphemes: Final = GraphemeSegmenter()
words: Final = WordSegmenter()
