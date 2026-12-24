# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Behavior and table-integrity tests for automatic hyphenation."""

from __future__ import annotations

import pytest

from unified_libs.hyphenation import (
    SOFT_HYPHEN,
    break_positions,
    hyphenate_text,
    table_word_count,
)
from unified_libs.hyphenation import hyphenation as hyph


@pytest.mark.parametrize(
    ("word", "expected"),
    [
        ("teachers", (5,)),
        ("computers", (3, 6)),
        ("happened", (3,)),
        ("Teachers", (5,)),
        ("COMPUTERS", (3, 6)),
    ],
)
def test_inflected_forms_fall_back_to_their_stem_points(
    word: str, expected: tuple[int, ...]
) -> None:
    assert break_positions(word) == expected


def test_hyphenate_text_handles_inflected_words() -> None:
    assert hyphenate_text("teachers") == f"teach{SOFT_HYPHEN}ers"
    assert hyphenate_text("computers") == (
        f"com{SOFT_HYPHEN}put{SOFT_HYPHEN}ers"
    )
    assert hyphenate_text("happened") == f"hap{SOFT_HYPHEN}pened"


def test_from_stem_stops_at_a_known_empty_exact_match(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def fake_exact(word: str) -> tuple[int, ...] | None:
        calls.append(word)
        if word == "fix":
            return ()
        if word == "fixed":
            return (3,)
        return None

    monkeypatch.setattr(hyph, "_exact", fake_exact)
    assert hyph._from_stem("fixedly") == ()
    # The empty tuple is a known table hit, not a miss to retry with "ly".
    assert calls == ["fix"]


def test_hyphenate_text_skips_only_words_carrying_a_soft_hyphen() -> None:
    existing = f"po{SOFT_HYPHEN}sition"
    text = f"position {existing} teachers"
    assert hyphenate_text(text) == (
        f"posi{SOFT_HYPHEN}tion {existing} teach{SOFT_HYPHEN}ers"
    )
    assert hyphenate_text(existing) == existing
    assert hyphenate_text(f"a{SOFT_HYPHEN}b") == f"a{SOFT_HYPHEN}b"


def test_hyphenate_text_multiple_uppercase_short_and_unknown_words() -> None:
    assert hyphenate_text("POSITION") == f"POSI{SOFT_HYPHEN}TION"
    assert hyphenate_text("Teacher position") == (
        f"Teacher posi{SOFT_HYPHEN}tion"
    )
    assert break_positions("cat") == ()
    assert break_positions("zzqxjv") == ()
    unchanged = "zzqxjv qqq"
    assert hyphenate_text(unchanged) == unchanged


def test_hyphenation_table_is_sorted_unique_and_well_formed() -> None:
    words, points = hyph._table()
    assert len(words) == len(points) == table_word_count()
    assert words == sorted(words)
    assert len(set(words)) == len(words)
    for word, offsets in zip(words, points, strict=True):
        assert word.isascii() and word.isalpha() and word.islower()
        assert list(offsets) == sorted(set(offsets))
        assert all(0 < offset < len(word) for offset in offsets)
