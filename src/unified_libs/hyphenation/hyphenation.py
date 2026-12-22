# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Automatic hyphenation: where a word may be broken across two lines.

The break points come from Grady Ward's Moby Hyphenator II (public domain), committed as
:mod:`unified_libs.hyphenation.hyph_data`. A word that is not in the table gets no
points, which matches Word: Word hyphenates only words its dictionary knows, so an unknown
word moves to the next line whole.
"""

from __future__ import annotations

import re
from bisect import bisect_left
from typing import Final

__all__ = [
    "SOFT_HYPHEN",
    "break_positions",
    "hyphenate_text",
    "table_word_count",
]

#: U+00AD, the invisible break opportunity the line breaker understands.
SOFT_HYPHEN: Final = "\u00ad"

#: Word's minimum run of letters that stays on either side of a break.
MIN_LEFT: Final = 3
MIN_RIGHT: Final = 3

#: Inflection endings tried when the exact spelling is not in the table, longest
#: first.  Break points transfer unchanged from the stem, so no point is invented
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

_WORD_RUN: Final = re.compile(r"[A-Za-z]+")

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
    """How many words the committed table holds."""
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
        if found:
            # Only points that still fall inside the inflected spelling.
            return tuple(p for p in found if p < len(word))
    return ()


def break_positions(word: str) -> tuple[int, ...]:
    """Offsets in ``word`` where a line break may be taken.

    Offsets already honour Word's three-letters-on-each-side minimum; the table
    itself also lists shorter runs, so they are filtered here rather than trusted.
    """
    if len(word) < MIN_LEFT + MIN_RIGHT:
        return ()
    found = _exact(word.lower())
    points = found if found is not None else _from_stem(word.lower())
    return tuple(p for p in points if p >= MIN_LEFT and len(word) - p >= MIN_RIGHT)

def hyphenate_text(text: str) -> str:
    """``text`` with a soft hyphen at every allowed break point.

    Returns ``text`` itself when no word in it can be broken, so the common case
    allocates nothing.  Words already carrying a soft hyphen are left alone, and
    anything that is not a plain run of ASCII letters (numbers, tags, paths) is
    never split here - the line breaker's own rules handle those characters.
    """
    if len(text) < MIN_LEFT + MIN_RIGHT or SOFT_HYPHEN in text:
        return text
    out: list[str] = []
    cursor = 0
    changed = False
    for match in _WORD_RUN.finditer(text):
        word = match.group()
        points = break_positions(word)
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
