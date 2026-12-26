# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Text analysis: whitespace normalization, segmentation merging, kinsoku, chunks."""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass
from typing import Final, Literal

from unified_libs.unicode_text.segmenter import WordSegmenter
from unified_libs.unicode_text.utf16 import u16_char_width, u16_len, u16_slice

from .char_classes import (
    ARABIC_SCRIPT_RANGES,
    DECIMAL_DIGIT_RANGES,
    MARK_RANGES,
)

#: Unicode LINE SEPARATOR normalized as a soft line break marker.
SOFT_LINE_BREAK: Final = "\u2028"

__all__ = [
    "AnalysisChunk",
    "AnalysisProfile",
    "MergedSegmentation",
    "SegmentBreakKind",
    "TextAnalysis",
    "WhiteSpaceMode",
    "WordBreakMode",
    "analyze_text",
    "can_continue_keep_all_text_run",
    "clear_analysis_caches",
    "ends_with_closing_quote",
    "is_cjk",
    "is_numeric_run_segment",
    "kinsoku_end",
    "kinsoku_start",
    "left_sticky_punctuation",
    "normalize_whitespace_normal",
    "set_analysis_locale",
]

# ---------------------------------------------------------------------------
# Types.
# Types.

WhiteSpaceMode = Literal["normal", "pre-wrap"]
WordBreakMode = Literal["normal", "keep-all"]
SegmentBreakKind = Literal[
    "text",
    "space",
    "preserved-space",
    "tab",
    "glue",
    "zero-width-break",
    "soft-hyphen",
    "hard-break",
]


@dataclass(frozen=True, slots=True)
class MergedSegmentation:

    len: int
    texts: tuple[str, ...]
    is_word_like: tuple[bool, ...]
    kinds: tuple[SegmentBreakKind, ...]
    starts: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class AnalysisChunk:

    start_segment_index: int
    end_segment_index: int
    consumed_end_segment_index: int


@dataclass(frozen=True, slots=True)
class TextAnalysis:

    normalized: str
    chunks: tuple[AnalysisChunk, ...]
    len: int
    texts: tuple[str, ...]
    is_word_like: tuple[bool, ...]
    kinds: tuple[SegmentBreakKind, ...]
    starts: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class AnalysisProfile:

    carry_cjk_after_closing_quote: bool
    break_keep_all_after_punctuation: bool
    word_line_break_exceptions: bool = False


@dataclass(frozen=True, slots=True)
class _WhiteSpaceProfile:

    mode: WhiteSpaceMode
    preserve_ordinary_spaces: bool
    preserve_hard_breaks: bool


@dataclass(frozen=True, slots=True)
class _Piece:

    text: str
    is_word_like: bool
    kind: SegmentBreakKind
    start: int


def _merged(
    texts: list[str],
    is_word_like: list[bool],
    kinds: list[SegmentBreakKind],
    starts: list[int],
) -> MergedSegmentation:
    """Freeze the parallel merge-stage lists."""
    return MergedSegmentation(
        len=len(texts),
        texts=tuple(texts),
        is_word_like=tuple(is_word_like),
        kinds=tuple(kinds),
        starts=tuple(starts),
    )


# ---------------------------------------------------------------------------
# Unicode property lookups (baked ranges; module docstring).

_MARK_STARTS: Final[tuple[int, ...]] = tuple(r[0] for r in MARK_RANGES)
_DECIMAL_STARTS: Final[tuple[int, ...]] = tuple(r[0] for r in DECIMAL_DIGIT_RANGES)
_ARABIC_STARTS: Final[tuple[int, ...]] = tuple(r[0] for r in ARABIC_SCRIPT_RANGES)


def _is_mark(ch: str) -> bool:
    cp = ord(ch)
    # ASCII code points sit below the first mark range (0x300), so the common
    # case skips the bisect entirely (same shape as _contains_arabic_script).
    if cp < _MARK_STARTS[0]:
        return False
    i = bisect_right(_MARK_STARTS, cp) - 1
    return cp <= MARK_RANGES[i][1]


def _is_decimal_digit(ch: str) -> bool:
    cp = ord(ch)
    # The only ASCII Nd block is 0x30-0x9, so the overwhelmingly common Latin
    # digit check skips the bisect entirely (every other Nd block starts at
    # 0x660 or above).
    if cp <= 0x7F:
        return 0x30 <= cp <= 0x39
    i = bisect_right(_DECIMAL_STARTS, cp) - 1
    return i >= 0 and cp <= DECIMAL_DIGIT_RANGES[i][1]


def _contains_arabic_script(text: str) -> bool:
    if text.isascii():
        return False
    # Latin/Cyrillic/etc. code points all sit below the first Arabic range, so
    # the common case skips the bisect entirely (is_cjk uses the same shape).
    floor = _ARABIC_STARTS[0]
    for ch in text:
        cp = ord(ch)
        if cp < floor:
            continue
        i = bisect_right(_ARABIC_STARTS, cp) - 1
        if i >= 0 and cp <= ARABIC_SCRIPT_RANGES[i][1]:
            return True
    return False


# ---------------------------------------------------------------------------
# Whitespace.
# Whitespace.

_COLLAPSIBLE_WS_RUN_RE: Final = re.compile(r"[ \t\n\r\f]+")
_NEEDS_WS_NORMALIZATION_RE: Final = re.compile(r"[\t\n\r\f]| {2,}|^ | $")
_HAS_CR_OR_FF_RE: Final = re.compile(r"[\r\f]")
_CRLF_RE: Final = re.compile(r"\r\n")
_CR_OR_FF_RE: Final = re.compile(r"[\r\f]")


def _get_white_space_profile(white_space: WhiteSpaceMode | None = None) -> _WhiteSpaceProfile:
    mode: WhiteSpaceMode = white_space if white_space is not None else "normal"
    if mode == "pre-wrap":
        return _WhiteSpaceProfile(mode, preserve_ordinary_spaces=True, preserve_hard_breaks=True)
    return _WhiteSpaceProfile(mode, preserve_ordinary_spaces=False, preserve_hard_breaks=False)


def normalize_whitespace_normal(text: str) -> str:
    """Collapse each ``[ \\t\\n\\r\\f]+`` run to one space, then strip a leading
    or trailing space."""
    if _NEEDS_WS_NORMALIZATION_RE.search(text) is None:
        return text
    normalized = _COLLAPSIBLE_WS_RUN_RE.sub(" ", text)
    if normalized.startswith(" "):
        normalized = normalized[1:]
    if normalized and normalized[-1] == " ":
        normalized = normalized[:-1]
    return normalized


def _normalize_whitespace_prewrite(text: str) -> str:
    if _HAS_CR_OR_FF_RE.search(text) is None:
        return text
    return _CR_OR_FF_RE.sub("\n", _CRLF_RE.sub("\n", text))


# ---------------------------------------------------------------------------
# Shared word segmenter + locale.
# Shared word segmenter + locale.
# set_analysis_locale).

_SHARED_WORD_SEGMENTER: WordSegmenter | None = None
_SEGMENTER_LOCALE: str | None = None


def _get_shared_word_segmenter() -> WordSegmenter:
    global _SHARED_WORD_SEGMENTER
    if _SHARED_WORD_SEGMENTER is None:
        # Our WordSegmenter is stateless/rule-based (no dictionary data), so
        # construction deliberately ignores the stored locale.
        _SHARED_WORD_SEGMENTER = WordSegmenter()
    return _SHARED_WORD_SEGMENTER


#: Memo for :func:`analyze_text`. The key is exactly that function's signature,
#: and :class:`TextAnalysis` is frozen - so a hit can be handed out as-is. The
#: same run text is re-prepared under every font/option variant, and paying the
#: full segment + merge pipeline again for an identical string is pure waste
#: (thousands of repeats, ~1s, on a large document).
_ANALYSIS_CACHE_MAX = 24576
_analysis_cache: dict[
    tuple[str, AnalysisProfile, WhiteSpaceMode, WordBreakMode], TextAnalysis
] = {}


def clear_analysis_caches() -> None:
    global _SHARED_WORD_SEGMENTER
    _SHARED_WORD_SEGMENTER = None
    _analysis_cache.clear()


def set_analysis_locale(locale: str | None = None) -> None:
    """Store the locale the shared word segmenter was configured with.

    The rule-based segmenter has no dictionary, so the locale only affects
    dictionary-style word breaking in hosts that provide it. Each distinct
    value rebuilds the shared segmenter and clears the analysis cache.
    """
    global _SEGMENTER_LOCALE, _SHARED_WORD_SEGMENTER
    next_locale = locale if locale is not None and len(locale) > 0 else None
    if _SEGMENTER_LOCALE == next_locale:
        return
    _SEGMENTER_LOCALE = next_locale
    _SHARED_WORD_SEGMENTER = None
    # The shared segmenter is part of how an analysis is produced, so a cached
    # result must not outlive it: a later analyze_text must rebuild both.
    _analysis_cache.clear()


# ---------------------------------------------------------------------------
# CJK detection.

def _is_cjk_code_point(code_point: int) -> bool:
    return (
        (0x4E00 <= code_point <= 0x9FFF)
        or (0x3400 <= code_point <= 0x4DBF)
        or (0x20000 <= code_point <= 0x2A6DF)
        or (0x2A700 <= code_point <= 0x2B73F)
        or (0x2B740 <= code_point <= 0x2B81F)
        or (0x2B820 <= code_point <= 0x2CEAF)
        or (0x2CEB0 <= code_point <= 0x2EBEF)
        or (0x2EBF0 <= code_point <= 0x2EE5D)
        or (0x2F800 <= code_point <= 0x2FA1F)
        or (0x30000 <= code_point <= 0x3134F)
        or (0x31350 <= code_point <= 0x323AF)
        or (0x323B0 <= code_point <= 0x33479)
        or (0xF900 <= code_point <= 0xFAFF)
        or (0x3000 <= code_point <= 0x303F)
        or (0x3040 <= code_point <= 0x309F)
        or (0x30A0 <= code_point <= 0x30FF)
        or (0x3130 <= code_point <= 0x318F)
        or (0xAC00 <= code_point <= 0xD7AF)
        or (0xFF00 <= code_point <= 0xFFEF)
    )


def is_cjk(s: str) -> bool:
    if s.isascii():
        return False
    for ch in s:
        cp = ord(ch)
        if cp < 0x3000:
            continue
        if _is_cjk_code_point(cp):
            return True
    return False


# ---------------------------------------------------------------------------
# Punctuation sets.
# Punctuation sets.
# keepAllDashBreakChars, arabicNoSpaceTrailingPunctuation, myanmarMedialGlue,
# closingQuoteChars, numericJoinerChars, noSpacePunctuationChainJoiners).

kinsoku_start: Final = frozenset(
    {
        "\uFF0C",
        "\uFF0E",
        "\uFF01",
        "\uFF1A",
        "\uFF1B",
        "\uFF1F",
        "\u3001",
        "\u3002",
        "\u30FB",
        "\uFF09",
        "\u3015",
        "\u3009",
        "\u300B",
        "\u300D",
        "\u300F",
        "\u3011",
        "\u3017",
        "\u3019",
        "\u301B",
        "\u30FC",
        "\u3005",
        "\u303B",
        "\u309D",
        "\u309E",
        "\u30FD",
        "\u30FE",
    }
)

kinsoku_end: Final = frozenset(
    {
        '"',
        "(",
        "[",
        "{",
        "¡",
        "¿",
        "“",
        "‘",
        "‚",
        "„",
        "«",
        "‹",
        "\u2E18",
        "\uFF08",
        "\u3014",
        "\u3008",
        "\u300A",
        "\u300C",
        "\u300E",
        "\u3010",
        "\u3016",
        "\u3018",
        "\u301A",
    }
)

_forward_sticky_glue: Final = frozenset({"'", "\u2019"})

# XML/markup tag brackets: OOXML never starts a line with the tag name after a
# lone "<", and never ends one with a stray ">" split off its tag name.
_XML_TAG_OPEN: Final = "<"
_XML_TAG_CLOSE: Final = ">"

left_sticky_punctuation: Final = frozenset(
    {
        ".",
        ",",
        "!",
        "?",
        ":",
        ";",
        "\u060C",
        "\u061B",
        "\u061F",
        "\u0964",
        "\u0965",
        "\u104A",
        "\u104B",
        "\u104C",
        "\u104D",
        "\u104F",
        ")",
        "]",
        "}",
        "%",
        '"',
        "\u201D",
        "\u2019",
        "\u00BB",
        "\u203A",
        "\u2026",
    }
)

_ARABIC_NO_SPACE_TRAILING_PUNCTUATION: Final = frozenset({":", ".", "\u060C", "\u061B"})

_MYANMAR_MEDIAL_GLUE: Final = frozenset({"\u104F"})

_CLOSING_QUOTE_CHARS: Final = frozenset(
    {
        "\u201D",
        "\u2019",
        "\u00BB",
        "\u203A",
        "\u300D",
        "\u300F",
        "\u3011",
        "\u300B",
        "\u3009",
        "\u3015",
        "\uFF09",
    }
)

_KEEP_ALL_GLUE_CHARS: Final = frozenset({"\u00A0", "\u202F", "\u2060", "\uFEFF"})

_KEEP_ALL_DASH_BREAK_CHARS: Final = frozenset({"-", "\u2010", "\u2013", "\u2014"})

_NUMERIC_JOINER_CHARS: Final = frozenset(
    {":", "-", "/", "\u00D7", ",", ".", "+", "\u2013", "\u2014"}
)

_NO_SPACE_PUNCTUATION_CHAIN_JOINERS: Final = frozenset({".", ",", ":", ";"})

# All characters that classifySegmentBreakChar maps to a non-'text' kind.
_BREAK_CHARS: Final = frozenset(" \t\n\u00A0\u00AD\u200B\u202F\u2060\uFEFF\u2028")


# ---------------------------------------------------------------------------
# Code-point helpers. Offsets are UTF-16 code units.

def _code_unit_at(text: str, pos: int) -> int:
    """Read one UTF-16 code unit at offset ``pos``."""
    if not (0 <= pos < len(text)):
        return 0  # out of range reads nothing, same as the empty-slice below
    if text.isascii():
        # One code unit per character: the unit IS the code point. Encoding the
        # whole string to read a single unit allocated a byte string per call —
        # and this runs several hundred thousand times per document open.
        return ord(text[pos])
    raw = text.encode("utf-16-le", errors="surrogatepass")
    return int.from_bytes(raw[pos * 2 : pos * 2 + 2], "little")


def _previous_code_point_start(text: str, end: int) -> int:
    last = end - 1
    if last <= 0:
        return max(last, 0)
    last_code_unit = _code_unit_at(text, last)
    if last_code_unit < 0xDC00 or last_code_unit > 0xDFFF:
        return last
    maybe_high = last - 1
    if maybe_high < 0:
        return last
    high_code_unit = _code_unit_at(text, maybe_high)
    return maybe_high if 0xD800 <= high_code_unit <= 0xDBFF else last


#: Latin/ASCII prose with spaces and trailing sentence punctuation - matches
#: full UAX #14 merged segmentation identically while bypassing per-token overhead.
_SIMPLE_PROSE_RE: Final = re.compile(
    r"[A-Za-z\u00C0-\u024F0-9]+[.,;:!?]?(?: [A-Za-z\u00C0-\u024F0-9]+[.,;:!?]?)*"
)


def _get_last_code_point(text: str) -> str | None:
    if not text:
        return None
    last = text[-1]
    if not (0xD800 <= ord(last) <= 0xDFFF):
        return last
    length = u16_len(text)
    if length == 0:
        return None
    return u16_slice(text, _previous_code_point_start(text, length))


def _get_first_significant_code_point(text: str) -> str | None:
    for ch in text:
        if not _is_mark(ch):
            return ch
    return None


def _get_last_significant_code_point(text: str) -> str | None:
    if not text:
        return None
    if max(text) <= "\uffff":
        for ch in reversed(text):
            if not _is_mark(ch):
                return ch
        return None
    end = u16_len(text)
    while end > 0:
        start = _previous_code_point_start(text, end)
        ch = u16_slice(text, start, end)
        if not _is_mark(ch):
            return ch
        end = start
    return None


# ---------------------------------------------------------------------------
# Numeric affix ranges.
# Numeric affix ranges.

# Unicode line-break PR/PO classes from UAX #14, stored as start/end pairs.
_LINE_BREAK_NUMERIC_AFFIX_RANGES: Final[tuple[int, ...]] = (
    0x0024,
    0x0025,
    0x002B,
    0x002B,
    0x005C,
    0x005C,
    0x00A2,
    0x00A5,
    0x00B0,
    0x00B1,
    0x058F,
    0x058F,
    0x0609,
    0x060B,
    0x066A,
    0x066A,
    0x07FE,
    0x07FF,
    0x09F2,
    0x09F3,
    0x09F9,
    0x09FB,
    0x0AF1,
    0x0AF1,
    0x0BF9,
    0x0BF9,
    0x0D79,
    0x0D79,
    0x0E3F,
    0x0E3F,
    0x17DB,
    0x17DB,
    0x2030,
    0x2037,
    0x2057,
    0x2057,
    0x20A0,
    0x20CF,
    0x2103,
    0x2103,
    0x2109,
    0x2109,
    0x2116,
    0x2116,
    0x2212,
    0x2213,
    0xA838,
    0xA838,
    0xFDFC,
    0xFDFC,
    0xFE69,
    0xFE6A,
    0xFF04,
    0xFF05,
    0xFFE0,
    0xFFE1,
    0xFFE5,
    0xFFE6,
    0x11FDD,
    0x11FE0,
    0x1E2FF,
    0x1E2FF,
    0x1ECAC,
    0x1ECAC,
    0x1ECB0,
    0x1ECB0,
)


#: Split views of :data:`_LINE_BREAK_NUMERIC_AFFIX_RANGES` so the membership
#: test below can bisect instead of scanning ~50 flat ranges per character.
_NUMERIC_AFFIX_STARTS: Final[tuple[int, ...]] = _LINE_BREAK_NUMERIC_AFFIX_RANGES[0::2]
_NUMERIC_AFFIX_ENDS: Final[tuple[int, ...]] = _LINE_BREAK_NUMERIC_AFFIX_RANGES[1::2]


def _is_line_break_numeric_affix(ch: str) -> bool:
    if not ch:
        return False
    cp = ord(ch)
    i = bisect_right(_NUMERIC_AFFIX_STARTS, cp) - 1
    return i >= 0 and cp <= _NUMERIC_AFFIX_ENDS[i]


def _ends_with_line_break_numeric_affix(text: str) -> bool:
    last = _get_last_significant_code_point(text)
    return last is not None and _is_line_break_numeric_affix(last)


def _starts_with_decimal_digit(text: str) -> bool:
    first = _get_first_significant_code_point(text)
    return first is not None and _is_decimal_digit(first)


# ---------------------------------------------------------------------------
# Segment predicates.
# Segment predicates.
# canContinueKeepAllTextRun).

def _ends_with_line_start_prohibited_text(text: str) -> bool:
    last = _get_last_code_point(text)
    return last is not None and (last in kinsoku_start or last in left_sticky_punctuation)


def _ends_with_keep_all_glue_text(text: str) -> bool:
    last = _get_last_code_point(text)
    return last is not None and last in _KEEP_ALL_GLUE_CHARS


def _ends_with_keep_all_dash_break_text(text: str) -> bool:
    last = _get_last_code_point(text)
    return last is not None and last in _KEEP_ALL_DASH_BREAK_CHARS


def can_continue_keep_all_text_run(previous_text: str, break_after_punctuation: bool) -> bool:
    """
    A keep-all run continues unless the previous text ends in glue, or
    (when breaking after punctuation) in a line-start-prohibited char or a
    keep-all dash break char.
    """
    if _ends_with_keep_all_glue_text(previous_text):
        return False
    if not break_after_punctuation:
        return True
    if _ends_with_line_start_prohibited_text(previous_text):
        return False
    if _ends_with_keep_all_dash_break_text(previous_text):
        return False
    return True


# ---------------------------------------------------------------------------
# Cluster segment predicates.
# Cluster segment predicates.
# isEscapedQuoteClusterSegment, splitTrailingForwardStickyCluster,
# splitLeadingSpaceAndMarks, endsWithClosingQuote).

def _is_left_sticky_punctuation_segment(segment: str) -> bool:
    if _is_escaped_quote_cluster_segment(segment):
        return True
    saw_punctuation = False
    for ch in segment:
        if ch in left_sticky_punctuation or _is_line_break_numeric_affix(ch):
            saw_punctuation = True
            continue
        if saw_punctuation and _is_mark(ch):
            continue
        return False
    return saw_punctuation


def _is_cjk_line_start_prohibited_segment(segment: str) -> bool:
    for ch in segment:
        if ch not in kinsoku_start and ch not in left_sticky_punctuation:
            return False
    return bool(segment)


def _is_forward_sticky_cluster_segment(segment: str) -> bool:
    if _is_escaped_quote_cluster_segment(segment):
        return True
    for ch in segment:
        if (
            ch not in kinsoku_end
            and ch not in _forward_sticky_glue
            and not _is_mark(ch)
            and not _is_line_break_numeric_affix(ch)
        ):
            return False
    return bool(segment)


def _is_escaped_quote_cluster_segment(segment: str) -> bool:
    saw_quote = False
    for ch in segment:
        if ch == "\\" or _is_mark(ch):
            continue
        if ch in kinsoku_end or ch in left_sticky_punctuation or ch in _forward_sticky_glue:
            saw_quote = True
            continue
        return False
    return saw_quote


def _split_trailing_forward_sticky_cluster(text: str) -> tuple[str, str] | None:
    chars = list(text)
    split_index = len(chars)
    while split_index > 0:
        ch = chars[split_index - 1]
        if _is_mark(ch):
            split_index -= 1
            continue
        if ch in kinsoku_end or ch in _forward_sticky_glue:
            split_index -= 1
            continue
        break
    if split_index <= 0 or split_index == len(chars):
        return None
    return "".join(chars[:split_index]), "".join(chars[split_index:])


def _split_leading_space_and_marks(segment: str) -> tuple[str, str] | None:
    if u16_len(segment) < 2 or not segment.startswith(" "):
        return None
    marks = segment[1:]
    if marks and all(_is_mark(ch) for ch in marks):
        return " ", marks
    return None


def ends_with_closing_quote(text: str) -> bool:
    if text.isascii():
        # One code unit per character: plain backwards indexing replaces the
        # u16_len + surrogate-dance + slice walk (260k calls per open).
        end = len(text)
        while end > 0:
            ch = text[end - 1]
            if ch in _CLOSING_QUOTE_CHARS:
                return True
            if ch not in left_sticky_punctuation:
                return False
            end -= 1
        return False
    end = u16_len(text)
    while end > 0:
        start = _previous_code_point_start(text, end)
        ch = u16_slice(text, start, end)
        if ch in _CLOSING_QUOTE_CHARS:
            return True
        if ch not in left_sticky_punctuation:
            return False
        end = start
    return False


# ---------------------------------------------------------------------------
# Segment splitting.
# Segment splitting.

def _classify_segment_break_char(
    ch: str, white_space_profile: _WhiteSpaceProfile
) -> SegmentBreakKind:
    if ch == SOFT_LINE_BREAK:
        return "hard-break"
    if white_space_profile.preserve_ordinary_spaces or white_space_profile.preserve_hard_breaks:
        if ch == " ":
            return "preserved-space"
        if ch == "\t" or ch == "\x02" or ch == "\x03":
            # "\x02"/"\x03" = w:ptab sentinels; they are consumed by the
            # tabbed-segment split before measurement, but treat any that
            # slip through as tabs rather than tofu glyphs.
            return "tab"
        if white_space_profile.preserve_hard_breaks and ch == "\n":
            return "hard-break"
    if ch == " ":
        return "space"
    if ch in ("\u00A0", "\u202F", "\u2060", "\uFEFF"):
        return "glue"
    if ch == "\u200B":
        return "zero-width-break"
    if ch == "\u00AD":
        return "soft-hyphen"
    return "text"


def _join_text_parts(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else "".join(parts)


def _join_reversed_prefix_parts(prefix_parts: list[str], tail: str) -> str:
    parts = [prefix_parts[i] for i in range(len(prefix_parts) - 1, -1, -1)]
    parts.append(tail)
    return _join_text_parts(parts)


def _split_segment_by_break_kind(
    segment: str,
    is_word_like: bool,
    start: int,
    white_space_profile: _WhiteSpaceProfile,
) -> list[_Piece]:
    # frozenset.intersection(str) scans in C (one pass, no generator frame);
    # the common case is "no break char anywhere" and would cost a Python
    # generator step per character (~260k segments per document open).
    if not _BREAK_CHARS.intersection(segment):
        return [_Piece(segment, is_word_like, "text", start)]

    pieces: list[_Piece] = []
    current_kind: SegmentBreakKind | None = None
    current_text_parts: list[str] = []
    current_start = start
    current_word_like = False
    offset = 0

    for ch in segment:
        kind = _classify_segment_break_char(ch, white_space_profile)
        word_like = kind == "text" and is_word_like

        if current_kind is not None and kind == current_kind and word_like == current_word_like:
            current_text_parts.append(ch)
            offset += u16_char_width(ch)
            continue

        if current_kind is not None:
            pieces.append(
                _Piece(
                    text=_join_text_parts(current_text_parts),
                    is_word_like=current_word_like,
                    kind=current_kind,
                    start=current_start,
                )
            )

        current_kind = kind
        current_text_parts = [ch]
        current_start = start + offset
        current_word_like = word_like
        offset += u16_char_width(ch)

    if current_kind is not None:
        pieces.append(
            _Piece(
                text=_join_text_parts(current_text_parts),
                is_word_like=current_word_like,
                kind=current_kind,
                start=current_start,
            )
        )

    return pieces


def _is_text_run_boundary(kind: SegmentBreakKind) -> bool:
    return kind in ("space", "preserved-space", "zero-width-break", "hard-break")


# ---------------------------------------------------------------------------
# URL merging.
# URL merging.

_URL_SCHEME_SEGMENT_RE: Final = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")


def _is_url_like_run_start(segmentation: MergedSegmentation, index: int) -> bool:
    text = segmentation.texts[index]
    if text.startswith("www."):
        return True
    return (
        _URL_SCHEME_SEGMENT_RE.fullmatch(text) is not None
        and index + 1 < segmentation.len
        and segmentation.kinds[index + 1] == "text"
        and segmentation.texts[index + 1] == "//"
    )


def _is_url_query_boundary_segment(text: str) -> bool:
    return "?" in text and ("://" in text or text.startswith("www."))


def _merge_url_like_runs(segmentation: MergedSegmentation) -> MergedSegmentation:
    texts = list(segmentation.texts)
    is_word_like = list(segmentation.is_word_like)
    kinds = list(segmentation.kinds)
    starts = list(segmentation.starts)
    limit = segmentation.len

    i = 0
    while i < limit:
        if kinds[i] != "text" or not _is_url_like_run_start(segmentation, i):
            i += 1
            continue
        merged_parts = [texts[i]]
        j = i + 1
        while j < limit and not _is_text_run_boundary(kinds[j]):
            merged_parts.append(texts[j])
            is_word_like[i] = True
            ends_query_prefix = "?" in texts[j]
            kinds[j] = "text"
            texts[j] = ""
            j += 1
            if ends_query_prefix:
                break
        texts[i] = _join_text_parts(merged_parts)
        i += 1

    compact_len = 0
    for read in range(limit):
        text = texts[read]
        if not text:
            continue
        if compact_len != read:
            texts[compact_len] = text
            is_word_like[compact_len] = is_word_like[read]
            kinds[compact_len] = kinds[read]
            starts[compact_len] = starts[read]
        compact_len += 1
    return _merged(
        texts[:compact_len],
        is_word_like[:compact_len],
        kinds[:compact_len],
        starts[:compact_len],
    )


def _merge_url_query_runs(segmentation: MergedSegmentation) -> MergedSegmentation:
    texts: list[str] = []
    is_word_like: list[bool] = []
    kinds: list[SegmentBreakKind] = []
    starts: list[int] = []
    limit = segmentation.len
    # A merge collapses runs, so "nothing merged" hands back the input as-is
    # (frozen tuples: sharing is safe and skips the rebuild below).
    merged_any = False

    i = 0
    while i < limit:
        text = segmentation.texts[i]
        texts.append(text)
        is_word_like.append(segmentation.is_word_like[i])
        kinds.append(segmentation.kinds[i])
        starts.append(segmentation.starts[i])

        if not _is_url_query_boundary_segment(text):
            i += 1
            continue

        next_index = i + 1
        if next_index >= limit or _is_text_run_boundary(segmentation.kinds[next_index]):
            i += 1
            continue

        query_parts: list[str] = []
        query_start = segmentation.starts[next_index]
        j = next_index
        while j < limit and not _is_text_run_boundary(segmentation.kinds[j]):
            query_parts.append(segmentation.texts[j])
            j += 1

        if query_parts:
            texts.append(_join_text_parts(query_parts))
            is_word_like.append(True)
            kinds.append("text")
            starts.append(query_start)
            merged_any = True
            i = j
            continue
        i += 1

    if not merged_any:
        return segmentation
    return _merged(texts, is_word_like, kinds, starts)


# ---------------------------------------------------------------------------
# Numeric / chain merging.
# Numeric / chain merging.
# segmentContainsDecimalDigit, isNumericRunSegment, mergeNumericRuns,
# mergeNoSpacePunctuationChains, splitHyphenatedNumericRuns).

def _ends_with_no_space_punctuation_chain_joiner(text: str) -> bool:
    if text.isascii():
        # ASCII fast path (see ends_with_closing_quote): direct backwards
        # indexing; marks never occur below 0x300 so the loop runs once.
        end = len(text)
        while end > 0:
            ch = text[end - 1]
            if _is_mark(ch):
                end -= 1
                continue
            return ch in _NO_SPACE_PUNCTUATION_CHAIN_JOINERS or _is_line_break_numeric_affix(
                ch
            )
        return False
    end = u16_len(text)
    while end > 0:
        start = _previous_code_point_start(text, end)
        ch = u16_slice(text, start, end)
        if _is_mark(ch):
            end = start
            continue
        return ch in _NO_SPACE_PUNCTUATION_CHAIN_JOINERS or _is_line_break_numeric_affix(ch)
    return False


def _is_no_space_punctuation_chain_segment(text: str, word_like: bool) -> bool:
    return word_like and not is_cjk(text)


def _segment_contains_decimal_digit(text: str) -> bool:
    for ch in text:
        if _is_decimal_digit(ch):
            return True
    return False


def is_numeric_run_segment(text: str) -> bool:
    if not text:
        return False
    for ch in text:
        if _is_decimal_digit(ch) or ch in _NUMERIC_JOINER_CHARS:
            continue
        return False
    return True


def _merge_numeric_runs(segmentation: MergedSegmentation) -> MergedSegmentation:
    texts: list[str] = []
    is_word_like: list[bool] = []
    kinds: list[SegmentBreakKind] = []
    starts: list[int] = []
    limit = segmentation.len
    merged_any = False

    i = 0
    while i < limit:
        text = segmentation.texts[i]
        kind = segmentation.kinds[i]

        if (
            kind == "text"
            and is_numeric_run_segment(text)
            and _segment_contains_decimal_digit(text)
        ):
            merged_parts = [text]
            j = i + 1
            while (
                j < limit
                and segmentation.kinds[j] == "text"
                and is_numeric_run_segment(segmentation.texts[j])
            ):
                merged_parts.append(segmentation.texts[j])
                j += 1

            texts.append(_join_text_parts(merged_parts))
            is_word_like.append(True)
            kinds.append("text")
            starts.append(segmentation.starts[i])
            # Even a single-segment visit rewrites is_word_like to True, so
            # the branch itself counts as a change.
            merged_any = True
            i = j
            continue

        texts.append(text)
        is_word_like.append(segmentation.is_word_like[i])
        kinds.append(kind)
        starts.append(segmentation.starts[i])
        i += 1

    if not merged_any:
        return segmentation
    return _merged(texts, is_word_like, kinds, starts)


def _merge_no_space_punctuation_chains(segmentation: MergedSegmentation) -> MergedSegmentation:
    texts: list[str] = []
    is_word_like: list[bool] = []
    kinds: list[SegmentBreakKind] = []
    starts: list[int] = []
    limit = segmentation.len
    merged_any = False

    i = 0
    while i < limit:
        text = segmentation.texts[i]
        kind = segmentation.kinds[i]
        word_like = segmentation.is_word_like[i]

        if (
            kind == "text"
            and _ends_with_no_space_punctuation_chain_joiner(text)
            and (word_like or _ends_with_line_break_numeric_affix(text))
            and not is_cjk(text)
        ):
            merged_parts = [text]
            ends_with_joiners = True
            j = i + 1

            while (
                ends_with_joiners
                and j < limit
                and segmentation.kinds[j] == "text"
                and _is_no_space_punctuation_chain_segment(
                    segmentation.texts[j], segmentation.is_word_like[j]
                )
            ):
                next_text = segmentation.texts[j]
                merged_parts.append(next_text)
                ends_with_joiners = _ends_with_no_space_punctuation_chain_joiner(next_text)
                j += 1

            texts.append(_join_text_parts(merged_parts))
            is_word_like.append(True)
            kinds.append("text")
            starts.append(segmentation.starts[i])
            # The branch may run for an affix-only match with word_like False,
            # which still rewrites the flag to True: treat any visit as change.
            merged_any = True
            i = j
            continue

        texts.append(text)
        is_word_like.append(word_like)
        kinds.append(kind)
        starts.append(segmentation.starts[i])
        i += 1

    if not merged_any:
        return segmentation
    return _merged(texts, is_word_like, kinds, starts)


def _split_hyphenated_numeric_runs(segmentation: MergedSegmentation) -> MergedSegmentation:
    texts: list[str] = []
    is_word_like: list[bool] = []
    kinds: list[SegmentBreakKind] = []
    starts: list[int] = []
    merged_any = False

    for i in range(segmentation.len):
        text = segmentation.texts[i]
        if segmentation.kinds[i] == "text" and "-" in text:
            parts = text.split("-")
            should_split = len(parts) > 1
            for part in parts:
                if not should_split:
                    break
                if (
                    len(part) == 0
                    or not _segment_contains_decimal_digit(part)
                    or not is_numeric_run_segment(part)
                ):
                    should_split = False

            if should_split:
                offset = 0
                for j, part in enumerate(parts):
                    split_text = f"{part}-" if j < len(parts) - 1 else part
                    texts.append(split_text)
                    is_word_like.append(True)
                    kinds.append("text")
                    starts.append(segmentation.starts[i] + offset)
                    offset += u16_len(split_text)
                merged_any = True
                continue

        texts.append(text)
        is_word_like.append(segmentation.is_word_like[i])
        kinds.append(segmentation.kinds[i])
        starts.append(segmentation.starts[i])

    if not merged_any:
        return segmentation
    return _merged(texts, is_word_like, kinds, starts)


# ---------------------------------------------------------------------------
# Glue merging and CJK carry.
# Glue merging and CJK carry.

def _merge_glue_connected_text_runs(segmentation: MergedSegmentation) -> MergedSegmentation:
    texts: list[str] = []
    is_word_like: list[bool] = []
    kinds: list[SegmentBreakKind] = []
    starts: list[int] = []
    limit = segmentation.len

    read = 0
    while read < limit:
        text_parts = [segmentation.texts[read]]
        word_like = segmentation.is_word_like[read]
        kind = segmentation.kinds[read]
        start = segmentation.starts[read]

        if kind == "glue":
            glue_parts = [text_parts[0]]
            glue_start = start
            read += 1
            while read < limit and segmentation.kinds[read] == "glue":
                glue_parts.append(segmentation.texts[read])
                read += 1
            glue_text = _join_text_parts(glue_parts)

            if read < limit and segmentation.kinds[read] == "text":
                text_parts[0] = glue_text
                text_parts.append(segmentation.texts[read])
                word_like = segmentation.is_word_like[read]
                kind = "text"
                start = glue_start
                read += 1
            else:
                texts.append(glue_text)
                is_word_like.append(False)
                kinds.append("glue")
                starts.append(glue_start)
                continue
        else:
            read += 1

        if kind == "text":
            while read < limit and segmentation.kinds[read] == "glue":
                glue_parts = []
                while read < limit and segmentation.kinds[read] == "glue":
                    glue_parts.append(segmentation.texts[read])
                    read += 1
                glue_text = _join_text_parts(glue_parts)

                if read < limit and segmentation.kinds[read] == "text":
                    text_parts.append(glue_text)
                    text_parts.append(segmentation.texts[read])
                    word_like = word_like or segmentation.is_word_like[read]
                    read += 1
                    continue

                text_parts.append(glue_text)

        texts.append(_join_text_parts(text_parts))
        is_word_like.append(word_like)
        kinds.append(kind)
        starts.append(start)

    return _merged(texts, is_word_like, kinds, starts)


def _carry_trailing_forward_sticky_across_cjk_boundary(
    segmentation: MergedSegmentation,
) -> MergedSegmentation:
    texts = list(segmentation.texts)
    is_word_like = list(segmentation.is_word_like)
    kinds = list(segmentation.kinds)
    starts = list(segmentation.starts)
    merged_any = False

    for i in range(len(texts) - 1):
        if kinds[i] != "text" or kinds[i + 1] != "text":
            continue
        if not is_cjk(texts[i]) or not is_cjk(texts[i + 1]):
            continue

        split = _split_trailing_forward_sticky_cluster(texts[i])
        if split is None:
            continue

        head, tail = split
        texts[i] = head
        texts[i + 1] = tail + texts[i + 1]
        starts[i + 1] = starts[i] + u16_len(head)
        merged_any = True

    if not merged_any:
        return segmentation
    return _merged(texts, is_word_like, kinds, starts)


# ---------------------------------------------------------------------------
# First-pass merge.
# First-pass merge.
# endsWithMyanmarMedialGlue, buildMergedSegmentation).

def _get_repeatable_single_char_run_char(
    text: str,
    is_word_like: bool,
    kind: SegmentBreakKind,
) -> str | None:
    if kind == "text" and not is_word_like and u16_len(text) == 1 and text != "-" and text != "—":
        return text
    return None


def _materialize_deferred_single_char_run(
    texts: list[str],
    chars: list[str | None],
    lengths: list[int],
    index: int,
) -> str:
    ch = chars[index]
    text = texts[index]
    if ch is None:
        return text

    length = lengths[index]
    if u16_len(text) == length:
        return text

    materialized = ch * length
    texts[index] = materialized
    return materialized


def _has_arabic_no_space_punctuation(
    contains_arabic: bool,
    last_code_point: str | None,
) -> bool:
    return (
        contains_arabic
        and last_code_point is not None
        and last_code_point in _ARABIC_NO_SPACE_TRAILING_PUNCTUATION
    )


def _ends_with_myanmar_medial_glue(segment: str) -> bool:
    last_code_point = _get_last_code_point(segment)
    return last_code_point is not None and last_code_point in _MYANMAR_MEDIAL_GLUE


#: Classification shared by the segmentation merge pass, keyed on the piece
#: text. Every probe below is a pure function of the text, and a document
#: repeats the same words and punctuation pieces thousands of times, so the
#: memo turns six per-piece predicate calls into one dict lookup.
_PIECE_TRAITS_MEMO: dict[str, tuple[bool, bool, str | None, bool, bool, bool]] = {}
_PIECE_TRAITS_MEMO_MAX: Final = 65536


def _piece_traits(text: str) -> tuple[bool, bool, str | None, bool, bool, bool]:
    """(contains_cjk, contains_arabic, last_code_point, closing_quote,
    myanmar_glue, cjk_line_start_prohibited) for one piece of text."""
    hit = _PIECE_TRAITS_MEMO.get(text)
    if hit is not None:
        return hit
    last_code_point = _get_last_code_point(text)
    traits = (
        is_cjk(text),
        _contains_arabic_script(text),
        last_code_point,
        ends_with_closing_quote(text),
        last_code_point is not None and last_code_point in _MYANMAR_MEDIAL_GLUE,
        _is_cjk_line_start_prohibited_segment(text),
    )
    if len(_PIECE_TRAITS_MEMO) >= _PIECE_TRAITS_MEMO_MAX:
        _PIECE_TRAITS_MEMO.clear()
    _PIECE_TRAITS_MEMO[text] = traits
    return traits


def _build_merged_segmentation(
    normalized: str,
    profile: AnalysisProfile,
    white_space_profile: _WhiteSpaceProfile,
) -> MergedSegmentation:
    if normalized and _SIMPLE_PROSE_RE.fullmatch(normalized) is not None:
        if _SHARED_WORD_SEGMENTER is None:
            _get_shared_word_segmenter()
        space_kind: SegmentBreakKind = (
            "preserved-space" if white_space_profile.preserve_ordinary_spaces else "space"
        )
        words = normalized.split(" ")
        texts: list[str] = []
        is_word_like: list[bool] = []
        kinds: list[SegmentBreakKind] = []
        starts: list[int] = []
        offset = 0
        for idx, word in enumerate(words):
            if idx:
                texts.append(" ")
                is_word_like.append(False)
                kinds.append(space_kind)
                starts.append(offset)
                offset += 1
            texts.append(word)
            is_word_like.append(True)
            kinds.append("text")
            starts.append(offset)
            offset += len(word)
        return _merged(texts, is_word_like, kinds, starts)
    word_segmenter = _get_shared_word_segmenter()
    merged_len = 0
    merged_texts: list[str] = []
    merged_text_parts: list[list[str]] = []
    merged_word_like: list[bool] = []
    merged_kinds: list[SegmentBreakKind] = []
    merged_starts: list[int] = []
    # Track repeatable single-char punctuation runs structurally so identical
    # merges stay O(1) instead of re-scanning the accumulated segment each time.
    merged_single_char_run_chars: list[str | None] = []
    merged_single_char_run_lengths: list[int] = []
    merged_contains_cjk: list[bool] = []
    merged_contains_arabic_script: list[bool] = []
    merged_ends_with_closing_quote: list[bool] = []
    merged_ends_with_myanmar_medial_glue: list[bool] = []
    merged_has_arabic_no_space_punctuation: list[bool] = []

    def append_piece_to_previous(
        prev_index: int,
        piece: _Piece,
        piece_contains_cjk: bool,
        piece_contains_arabic: bool,
        piece_last_code_point: str | None,
        piece_ends_with_closing_quote: bool,
        piece_ends_with_myanmar: bool,
    ) -> None:
        if merged_single_char_run_chars[prev_index] is not None:
            merged_text_parts[prev_index] = [
                _materialize_deferred_single_char_run(
                    merged_texts,
                    merged_single_char_run_chars,
                    merged_single_char_run_lengths,
                    prev_index,
                )
            ]
            merged_single_char_run_chars[prev_index] = None
        merged_text_parts[prev_index].append(piece.text)
        merged_word_like[prev_index] = merged_word_like[prev_index] or piece.is_word_like
        merged_contains_cjk[prev_index] = merged_contains_cjk[prev_index] or piece_contains_cjk
        merged_contains_arabic_script[prev_index] = (
            merged_contains_arabic_script[prev_index] or piece_contains_arabic
        )
        merged_ends_with_closing_quote[prev_index] = piece_ends_with_closing_quote
        merged_ends_with_myanmar_medial_glue[prev_index] = piece_ends_with_myanmar
        merged_has_arabic_no_space_punctuation[prev_index] = _has_arabic_no_space_punctuation(
            merged_contains_arabic_script[prev_index],
            piece_last_code_point,
        )

    for segment in word_segmenter.segment(normalized):
        pieces = _split_segment_by_break_kind(
            segment.segment,
            segment.is_word_like,
            segment.index,
            white_space_profile,
        )
        for piece in pieces:
            is_text = piece.kind == "text"
            repeatable_char = _get_repeatable_single_char_run_char(
                piece.text, piece.is_word_like, piece.kind
            )
            (
                piece_contains_cjk,
                piece_contains_arabic,
                piece_last_code_point,
                piece_ends_with_closing_quote,
                piece_ends_with_myanmar,
                piece_cjk_line_start_prohibited,
            ) = _piece_traits(piece.text)
            prev_index = merged_len - 1

            # First-pass keeps: no-space script-specific joins and punctuation glue
            # that depend on the immediately preceding text run.
            if (
                profile.carry_cjk_after_closing_quote
                and is_text
                and merged_len > 0
                and merged_kinds[prev_index] == "text"
                and piece_contains_cjk
                and merged_contains_cjk[prev_index]
                and merged_ends_with_closing_quote[prev_index]
            ):
                append_piece_to_previous(
                    prev_index,
                    piece,
                    piece_contains_cjk,
                    piece_contains_arabic,
                    piece_last_code_point,
                    piece_ends_with_closing_quote,
                    piece_ends_with_myanmar,
                )
            elif (
                is_text
                and merged_len > 0
                and merged_kinds[prev_index] == "text"
                and piece_cjk_line_start_prohibited
                and merged_contains_cjk[prev_index]
            ):
                append_piece_to_previous(
                    prev_index,
                    piece,
                    piece_contains_cjk,
                    piece_contains_arabic,
                    piece_last_code_point,
                    piece_ends_with_closing_quote,
                    piece_ends_with_myanmar,
                )
            elif (
                is_text
                and merged_len > 0
                and merged_kinds[prev_index] == "text"
                and merged_ends_with_myanmar_medial_glue[prev_index]
            ):
                append_piece_to_previous(
                    prev_index,
                    piece,
                    piece_contains_cjk,
                    piece_contains_arabic,
                    piece_last_code_point,
                    piece_ends_with_closing_quote,
                    piece_ends_with_myanmar,
                )
            elif (
                is_text
                and merged_len > 0
                and merged_kinds[prev_index] == "text"
                and piece.is_word_like
                and piece_contains_arabic
                and merged_has_arabic_no_space_punctuation[prev_index]
            ):
                append_piece_to_previous(
                    prev_index,
                    piece,
                    piece_contains_cjk,
                    piece_contains_arabic,
                    piece_last_code_point,
                    piece_ends_with_closing_quote,
                    piece_ends_with_myanmar,
                )
                merged_word_like[prev_index] = True
            elif (
                repeatable_char is not None
                and merged_len > 0
                and merged_kinds[prev_index] == "text"
                and merged_single_char_run_chars[prev_index] == repeatable_char
            ):
                previous_length = merged_single_char_run_lengths[prev_index]
                merged_single_char_run_lengths[prev_index] = (
                    previous_length if previous_length is not None else 1
                ) + 1
            elif (
                is_text
                and not piece.is_word_like
                and merged_len > 0
                and merged_kinds[prev_index] == "text"
                and not merged_contains_cjk[prev_index]
                and (
                    _is_left_sticky_punctuation_segment(piece.text)
                    or (piece.text == "-" and merged_word_like[prev_index])
                    # OOXML glues a slash to the preceding word so the greedy
                    # break never lands mid-slash (charter p3: "…to" / next
                    # line "assess/mitigate", not "…assess/" + "mitigate").
                    or (piece.text == "/" and merged_word_like[prev_index])
                    # A closing tag bracket belongs to the tag name before it.
                    or piece.text == _XML_TAG_CLOSE
                )
            ):
                append_piece_to_previous(
                    prev_index,
                    piece,
                    piece_contains_cjk,
                    piece_contains_arabic,
                    piece_last_code_point,
                    piece_ends_with_closing_quote,
                    piece_ends_with_myanmar,
                )
            else:
                merged_texts.append(piece.text)
                merged_text_parts.append([piece.text])
                merged_word_like.append(piece.is_word_like)
                merged_kinds.append(piece.kind)
                merged_starts.append(piece.start)
                merged_single_char_run_chars.append(repeatable_char)
                merged_single_char_run_lengths.append(0 if repeatable_char is None else 1)
                merged_contains_cjk.append(piece_contains_cjk)
                merged_contains_arabic_script.append(piece_contains_arabic)
                merged_ends_with_closing_quote.append(piece_ends_with_closing_quote)
                merged_ends_with_myanmar_medial_glue.append(piece_ends_with_myanmar)
                merged_has_arabic_no_space_punctuation.append(
                    _has_arabic_no_space_punctuation(piece_contains_arabic, piece_last_code_point)
                )
                merged_len += 1

    for i in range(merged_len):
        if merged_single_char_run_chars[i] is not None:
            merged_texts[i] = _materialize_deferred_single_char_run(
                merged_texts,
                merged_single_char_run_chars,
                merged_single_char_run_lengths,
                i,
            )
            continue
        merged_texts[i] = _join_text_parts(merged_text_parts[i])

    # Later passes operate on the merged text stream itself: contextual escaped
    # quote glue, forward-sticky carry, compaction, then the broader URL/numeric
    # and Arabic-leading-mark fixes.
    for i in range(1, merged_len):
        if (
            merged_kinds[i] == "text"
            and not merged_word_like[i]
            and _is_escaped_quote_cluster_segment(merged_texts[i])
            and merged_kinds[i - 1] == "text"
            and not merged_contains_cjk[i - 1]
        ):
            merged_texts[i - 1] += merged_texts[i]
            merged_word_like[i - 1] = merged_word_like[i - 1] or merged_word_like[i]
            merged_texts[i] = ""

    # Slash glue continuation: after "word/" joined the left side above, pull
    # the following word-like segment in too so "assess/mitigate" stays a
    # single unbreakable segment (line_break then wraps at the pending space
    # instead of after the "/"). Mirrors OOXML's no-break-at-slash behaviour.
    for i in range(1, merged_len):
        if merged_kinds[i] != "text" or merged_kinds[i - 1] != "text":
            continue
        if merged_contains_cjk[i - 1] or merged_contains_cjk[i]:
            continue
        prev_text = merged_texts[i - 1]
        text = merged_texts[i]
        if not prev_text or not text:
            continue
        if prev_text[-1] == "/" and merged_word_like[i]:
            merged_texts[i - 1] = prev_text + text
            merged_word_like[i - 1] = merged_word_like[i - 1] or merged_word_like[i]
            merged_texts[i] = ""

    forward_sticky_prefix_parts: list[list[str] | None] = [None] * merged_len
    next_live_index = -1

    for i in range(merged_len - 1, -1, -1):
        text = merged_texts[i]
        if not text:
            continue

        if (
            merged_kinds[i] == "text"
            and not merged_word_like[i]
            and next_live_index >= 0
            and merged_kinds[next_live_index] == "text"
            and (
                _is_forward_sticky_cluster_segment(text)
                or (text == "-" and _starts_with_decimal_digit(merged_texts[next_live_index]))
                # A lone opening tag bracket rides with the tag name that
                # follows it, so OOXML never starts a line with "number:number>".
                or text == _XML_TAG_OPEN
            )
        ):
            prefix_parts = forward_sticky_prefix_parts[next_live_index]
            if prefix_parts is None:
                prefix_parts = []
                forward_sticky_prefix_parts[next_live_index] = prefix_parts
            prefix_parts.append(text)
            merged_starts[next_live_index] = merged_starts[i]
            merged_texts[i] = ""
            continue

        next_live_index = i

    for i in range(merged_len):
        prefix_parts = forward_sticky_prefix_parts[i]
        if prefix_parts is None:
            continue
        merged_texts[i] = _join_reversed_prefix_parts(prefix_parts, merged_texts[i])

    compact_len = 0
    for read in range(merged_len):
        text = merged_texts[read]
        if not text:
            continue
        if compact_len != read:
            merged_texts[compact_len] = text
            merged_word_like[compact_len] = merged_word_like[read]
            merged_kinds[compact_len] = merged_kinds[read]
            merged_starts[compact_len] = merged_starts[read]
        compact_len += 1

    compacted = _merged(
        merged_texts[:compact_len],
        merged_word_like[:compact_len],
        merged_kinds[:compact_len],
        merged_starts[:compact_len],
    )
    with_merged_urls = _carry_trailing_forward_sticky_across_cjk_boundary(
        _merge_no_space_punctuation_chains(
            _split_hyphenated_numeric_runs(
                _merge_numeric_runs(
                    _merge_url_query_runs(_merge_url_like_runs(_merge_glue_connected_text_runs(compacted)))
                )
            )
        )
    )

    fix_texts = list(with_merged_urls.texts)
    fix_is_word_like = list(with_merged_urls.is_word_like)
    fix_kinds = list(with_merged_urls.kinds)
    fix_starts = list(with_merged_urls.starts)
    for i in range(len(fix_texts) - 1):
        split = _split_leading_space_and_marks(fix_texts[i])
        if split is None:
            continue
        if (
            fix_kinds[i] not in ("space", "preserved-space")
            or fix_kinds[i + 1] != "text"
            or not _contains_arabic_script(fix_texts[i + 1])
        ):
            continue

        space, marks = split
        fix_texts[i] = space
        fix_is_word_like[i] = False
        fix_kinds[i] = "preserved-space" if fix_kinds[i] == "preserved-space" else "space"
        fix_texts[i + 1] = marks + fix_texts[i + 1]
        fix_starts[i + 1] = fix_starts[i] + u16_len(space)

    return _merged(fix_texts, fix_is_word_like, fix_kinds, fix_starts)


# ---------------------------------------------------------------------------
# Chunks + keep-all + analyze_text.
# Chunks + keep-all + analyze_text.

def _compile_analysis_chunks(
    segmentation: MergedSegmentation,
    white_space_profile: _WhiteSpaceProfile,
) -> tuple[AnalysisChunk, ...]:
    if segmentation.len == 0:
        return ()
    chunks: list[AnalysisChunk] = []
    start_segment_index = 0

    for i in range(segmentation.len):
        if segmentation.kinds[i] != "hard-break":
            continue
        chunks.append(AnalysisChunk(start_segment_index, i, i + 1))
        start_segment_index = i + 1

    if start_segment_index < segmentation.len:
        chunks.append(AnalysisChunk(start_segment_index, segmentation.len, segmentation.len))

    return tuple(chunks)


def _merge_keep_all_text_segments(
    normalized: str,
    segmentation: MergedSegmentation,
    break_after_punctuation: bool,
) -> MergedSegmentation:
    if segmentation.len <= 1:
        return segmentation

    texts: list[str] = []
    is_word_like: list[bool] = []
    kinds: list[SegmentBreakKind] = []
    starts: list[int] = []
    group_start = -1
    group_contains_cjk = False

    def push_original_text(index: int) -> None:
        texts.append(segmentation.texts[index])
        is_word_like.append(segmentation.is_word_like[index])
        kinds.append("text")
        starts.append(segmentation.starts[index])

    def push_merged_text(start: int, end: int) -> None:
        word_like = False
        for i in range(start, end):
            word_like = word_like or segmentation.is_word_like[i]

        source_start = segmentation.starts[start]
        source_end = (
            segmentation.starts[end] if end < segmentation.len else u16_len(normalized)
        )
        texts.append(u16_slice(normalized, source_start, source_end))
        is_word_like.append(word_like)
        kinds.append("text")
        starts.append(source_start)

    def flush_group(end: int) -> None:
        nonlocal group_start, group_contains_cjk
        if group_start < 0:
            return

        if group_contains_cjk:
            if group_start + 1 == end:
                push_original_text(group_start)
            else:
                push_merged_text(group_start, end)
        else:
            for i in range(group_start, end):
                push_original_text(i)

        group_start = -1
        group_contains_cjk = False

    for i in range(segmentation.len):
        text = segmentation.texts[i]
        kind = segmentation.kinds[i]

        if kind == "text":
            if group_start >= 0 and not can_continue_keep_all_text_run(
                segmentation.texts[i - 1], break_after_punctuation
            ):
                flush_group(i)
            if group_start < 0:
                group_start = i
            group_contains_cjk = group_contains_cjk or is_cjk(text)
            continue

        flush_group(i)
        texts.append(text)
        is_word_like.append(segmentation.is_word_like[i])
        kinds.append(kind)
        starts.append(segmentation.starts[i])

    flush_group(segmentation.len)

    return _merged(texts, is_word_like, kinds, starts)


def analyze_text(
    text: str,
    profile: AnalysisProfile,
    white_space: WhiteSpaceMode = "normal",
    word_break: WordBreakMode = "normal",
) -> TextAnalysis:
    """
    Returns the normalized text plus the merged segmentation: ``len`` is the
    segment count, ``starts`` are UTF-16 offsets into ``normalized`` and
    ``texts``/``kinds``/``is_wordLike``/``starts`` index each other. Chunks
    split on hard breaks only in ``pre-wrap`` mode.

    Memoised by exactly these four arguments; see :data:`_analysis_cache`.
    """
    key = (text, profile, white_space, word_break)
    hit = _analysis_cache.get(key)
    if hit is not None:
        return hit
    result = _compute_text_analysis(text, profile, white_space, word_break)
    if len(_analysis_cache) >= _ANALYSIS_CACHE_MAX:
        _analysis_cache.clear()
    _analysis_cache[key] = result
    return result


def _split_after_slash_segments(segmentation: MergedSegmentation) -> MergedSegmentation:
    """Allow line breaks after ``/`` in prose paths while keeping URLs and fractions intact."""
    texts: list[str] = []
    is_word_like: list[bool] = []
    kinds: list[SegmentBreakKind] = []
    starts: list[int] = []
    changed = False

    for i in range(segmentation.len):
        text = segmentation.texts[i]
        kind = segmentation.kinds[i]
        if (
            kind == "text"
            and "/" in text
            and "://" not in text
            and not is_numeric_run_segment(text)
        ):
            parts = text.split("/")
            if len(parts) > 2 or (len(parts) == 2 and parts[0] != "" and parts[1] != ""):
                offset = 0
                for j, part in enumerate(parts):
                    piece = f"{part}/" if j < len(parts) - 1 else part
                    if not piece:
                        continue
                    texts.append(piece)
                    is_word_like.append(segmentation.is_word_like[i])
                    kinds.append("text")
                    starts.append(segmentation.starts[i] + offset)
                    offset += u16_len(piece)
                changed = True
                continue
        texts.append(text)
        is_word_like.append(segmentation.is_word_like[i])
        kinds.append(kind)
        starts.append(segmentation.starts[i])

    return _merged(texts, is_word_like, kinds, starts) if changed else segmentation


def _glue_hyphen_before_digit(segmentation: MergedSegmentation) -> MergedSegmentation:
    """Keep a hyphen attached to a following digit (e.g. ``-123`` or ``-42``)."""
    texts: list[str] = []
    is_word_like: list[bool] = []
    kinds: list[SegmentBreakKind] = []
    starts: list[int] = []
    limit = segmentation.len
    changed = False
    i = 0
    while i < limit:
        text = segmentation.texts[i]
        kind = segmentation.kinds[i]
        if (
            kind == "text"
            and text == "-"
            and i + 1 < limit
            and segmentation.kinds[i + 1] == "text"
            and segmentation.texts[i + 1]
            and _is_decimal_digit(segmentation.texts[i + 1][0])
        ):
            texts.append(text + segmentation.texts[i + 1])
            is_word_like.append(True)
            kinds.append("text")
            starts.append(segmentation.starts[i])
            changed = True
            i += 2
            continue
        texts.append(text)
        is_word_like.append(segmentation.is_word_like[i])
        kinds.append(kind)
        starts.append(segmentation.starts[i])
        i += 1
    return _merged(texts, is_word_like, kinds, starts) if changed else segmentation


def _glue_guillemet_spaces(segmentation: MergedSegmentation) -> MergedSegmentation:
    """Prevent orphan ``«`` at line end or orphan ``»`` at line start across spaces."""
    texts: list[str] = []
    is_word_like: list[bool] = []
    kinds: list[SegmentBreakKind] = []
    starts: list[int] = []
    limit = segmentation.len
    changed = False
    i = 0
    while i < limit:
        text = segmentation.texts[i]
        kind = segmentation.kinds[i]
        # Opening guillemet followed by space and a word: « + space + word -> « word
        if (
            kind == "text"
            and text.endswith("\u00AB")
            and i + 2 < limit
            and segmentation.kinds[i + 1] in ("space", "preserved-space")
            and segmentation.kinds[i + 2] == "text"
        ):
            texts.append(text + segmentation.texts[i + 1] + segmentation.texts[i + 2])
            is_word_like.append(segmentation.is_word_like[i + 2])
            kinds.append("text")
            starts.append(segmentation.starts[i])
            changed = True
            i += 3
            continue
        # OOXML followed by space and closing guillemet: word + space + » -> word »
        if (
            kind == "text"
            and i + 2 < limit
            and segmentation.kinds[i + 1] in ("space", "preserved-space")
            and segmentation.kinds[i + 2] == "text"
            and segmentation.texts[i + 2].startswith("\u00BB")
        ):
            texts.append(text + segmentation.texts[i + 1] + segmentation.texts[i + 2])
            is_word_like.append(segmentation.is_word_like[i])
            kinds.append("text")
            starts.append(segmentation.starts[i])
            changed = True
            i += 3
            continue
        texts.append(text)
        is_word_like.append(segmentation.is_word_like[i])
        kinds.append(kind)
        starts.append(segmentation.starts[i])
        i += 1
    return _merged(texts, is_word_like, kinds, starts) if changed else segmentation


def _apply_word_line_break_exceptions(segmentation: MergedSegmentation) -> MergedSegmentation:
    seg = _split_after_slash_segments(segmentation)
    seg = _glue_hyphen_before_digit(seg)
    seg = _glue_guillemet_spaces(seg)
    return seg


def _compute_text_analysis(
    text: str,
    profile: AnalysisProfile,
    white_space: WhiteSpaceMode = "normal",
    word_break: WordBreakMode = "normal",
) -> TextAnalysis:
    white_space_profile = _get_white_space_profile(white_space)
    normalized = (
        _normalize_whitespace_prewrite(text)
        if white_space_profile.mode == "pre-wrap"
        else normalize_whitespace_normal(text)
    )
    if not normalized:
        return TextAnalysis(
            normalized=normalized,
            chunks=(),
            len=0,
            texts=(),
            is_word_like=(),
            kinds=(),
            starts=(),
        )

    merged_segmentation = _build_merged_segmentation(normalized, profile, white_space_profile)
    if profile.word_line_break_exceptions:
        merged_segmentation = _apply_word_line_break_exceptions(merged_segmentation)
    segmentation = (
        _merge_keep_all_text_segments(
            normalized, merged_segmentation, profile.break_keep_all_after_punctuation
        )
        if word_break == "keep-all"
        else merged_segmentation
    )
    return TextAnalysis(
        normalized=normalized,
        chunks=_compile_analysis_chunks(segmentation, white_space_profile),
        len=segmentation.len,
        texts=segmentation.texts,
        is_word_like=segmentation.is_word_like,
        kinds=segmentation.kinds,
        starts=segmentation.starts,
    )
