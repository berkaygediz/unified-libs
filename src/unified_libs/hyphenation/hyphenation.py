# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Automatic hyphenation: where a word may be broken across two lines.

English (``lang="en"``) break points come from Grady Ward's Moby Hyphenator II
(public domain), committed as :mod:`unified_libs.hyphenation.hyph_data`, with
inflection-stem fallbacks in :data:`_INFLECTIONS`. Other supported languages
(Turkish ``tr``, Azerbaijani ``az``, German ``de``, French ``fr``, Spanish ``es``,
Italian ``it``, Portuguese ``pt``, Polish ``pl``, Russian ``ru``, Dutch ``nl``,
Swedish ``sv``) use pure-stdlib phonetic and cluster syllabification rules in
:mod:`unified_libs.hyphenation.languages`.
"""

from __future__ import annotations

import re
from bisect import bisect_left
from typing import Final

from .languages import (
    SUPPORTED_LANGUAGES,
    is_language_supported,
    language_min_bounds,
    normalize_language,
    rule_break_positions,
    supported_languages,
)

__all__ = [
    "MIN_LEFT",
    "MIN_RIGHT",
    "SOFT_HYPHEN",
    "SUPPORTED_LANGUAGES",
    "break_positions",
    "hyphenate_text",
    "is_language_supported",
    "normalize_language",
    "supported_languages",
    "table_word_count",
]

#: U+00AD, the invisible break opportunity the line breaker understands.
SOFT_HYPHEN: Final = "\u00ad"

#: English default minimum run of letters that stays on either side of a break.
MIN_LEFT: Final = 3
MIN_RIGHT: Final = 3

#: Inflection endings tried when the exact spelling is not in the table, longest
#: first. Break points transfer unchanged from the stem, so no point is invented
#: at the stem/suffix junction - that is where over-hyphenation would come from.
_INFLECTIONS: Final[tuple[tuple[str, str], ...]] = (
    ("ies", "y"),
    ("ied", "y"),
    ("ing", ""),
    ("edly", ""),
    ("est", ""),
    ("ness", ""),
    ("ment", ""),
    ("ally", ""),
    ("tion", ""),
    ("ed", ""),
    ("es", ""),
    ("er", ""),
    ("ly", ""),
    ("al", ""),
    ("s", ""),
)

_ASCII_WORD_RUN: Final = re.compile(r"[A-Za-z\u00ad]+")
_UNICODE_WORD_RUN: Final = re.compile(r"(?:[^\W\d_]|\u00ad)+", re.UNICODE)

_words: list[str] | None = None
_points: list[tuple[int, ...]] = []


def _table() -> tuple[list[str], list[tuple[int, ...]]]:
    """The word list and its break points, decoded on first use.

    The data module is imported here rather than at module scope: its literal is
    large enough that compiling it costs about a second, and a document without
    automatic hyphenation must never pay that.
    """
    global _words, _points
    if _words is None:
        from .hyph_data import decompress

        words: list[str] = []
        points: list[tuple[int, ...]] = []
        for line in decompress().decode("ascii").split("\n"):
            word, _, raw = line.partition("\t")
            if not word:
                continue
            words.append(word)
            points.append(tuple(int(p) for p in raw.split(",")) if raw else ())
        _words = words
        _points = points
    return _words, _points


def table_word_count() -> int:
    """How many words the committed English table holds."""
    from .hyph_data import HYPH_WORD_COUNT

    return HYPH_WORD_COUNT


def _exact(word: str) -> tuple[int, ...] | None:
    words, points = _table()
    index = bisect_left(words, word)
    if index < len(words) and words[index] == word:
        return points[index]
    return None


def _from_stem(word: str) -> tuple[int, ...]:
    """Break points for an inflected form, read off its stem."""
    for suffix, replacement in _INFLECTIONS:
        if not word.endswith(suffix):
            continue
        stem_length = len(word) - len(suffix)
        if stem_length < MIN_LEFT:
            continue
        stem = word[:stem_length] + replacement
        found = _exact(stem)
        if found is not None:
            # Only points that still fall inside the inflected spelling.
            return tuple(p for p in found if p < len(word))
    return ()


def _is_all_caps(word: str) -> bool:
    has_cased = False
    for ch in word:
        if ch.isalpha():
            if not ch.isupper():
                return False
            has_cased = True
    return has_cased


def break_positions(
    word: str,
    *,
    lang: str = "en",
    min_left: int | None = None,
    min_right: int | None = None,
) -> tuple[int, ...]:
    """Offsets in ``word`` where a line break may be taken.

    Defaults to English (``lang="en"``) using the committed Moby Hyphenator II
    table with ``MIN_LEFT = MIN_RIGHT = 3``. Other supported BCP-47 language tags
    (e.g. ``"tr"``, ``"tr-TR"``, ``"de-DE"``, ``"fr"``, ``"es"``, ``"ru"``) use
    pure-stdlib syllabification rules with language-appropriate bounds.
    """
    code = normalize_language(lang)
    default_left, default_right = language_min_bounds(code)
    left = default_left if min_left is None else max(1, min_left)
    right = default_right if min_right is None else max(1, min_right)
    word_len = len(word)
    if word_len < left + right:
        return ()

    if code == "en":
        lower = word.lower()
        found = _exact(lower)
        points = found if found is not None else _from_stem(lower)
    else:
        points = rule_break_positions(word, code)
    return tuple(p for p in points if p >= left and word_len - p >= right)


def hyphenate_text(
    text: str,
    *,
    lang: str = "en",
    min_left: int | None = None,
    min_right: int | None = None,
    skip_all_caps: bool = False,
) -> str:
    """``text`` with a soft hyphen at every allowed break point.

    Returns ``text`` itself when no word in it can be broken, so the common case
    allocates nothing. A word already carrying a soft hyphen is skipped as a
    whole, while other words in the same string are still hyphenated.
    """
    code = normalize_language(lang)
    default_left, default_right = language_min_bounds(code)
    left = default_left if min_left is None else max(1, min_left)
    right = default_right if min_right is None else max(1, min_right)
    if len(text) < left + right:
        return text

    pattern = _ASCII_WORD_RUN if code == "en" else _UNICODE_WORD_RUN
    out: list[str] = []
    cursor = 0
    changed = False
    for match in pattern.finditer(text):
        word = match.group()
        if SOFT_HYPHEN in word:
            continue
        if skip_all_caps and _is_all_caps(word):
            continue
        points = break_positions(word, lang=code, min_left=left, min_right=right)
        if not points:
            continue
        start = match.start()
        out.append(text[cursor:start])
        piece = word
        for offset in reversed(points):
            piece = piece[:offset] + SOFT_HYPHEN + piece[offset:]
        out.append(piece)
        cursor = match.end()
        changed = True
    if not changed:
        return text
    out.append(text[cursor:])
    return "".join(out)
