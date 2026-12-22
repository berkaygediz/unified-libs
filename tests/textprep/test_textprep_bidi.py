# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for unified_libs.textprep.bidi (the UAX#9 segmenter)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from unified_libs.textprep.bidi import compute_segment_levels
from unified_libs.textprep.bidi_data import (
    LATIN1_BIDI_TYPES,
    NON_LATIN1_BIDI_RANGES,
    UNICODE_BIDI_DATA_VERSION,
)

GOLDEN_PATH = Path(__file__).parent / "golden" / "textprep_golden.json"
GOLDEN = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))

#: Rule-edge cases derived from UAX #9 expectations (see module docstring).
EDGE_CASES: list[tuple[str, str, list[int], int | None, list[int] | None]] = [
    (
        "nsm-after-r",
        "שלוםָ",
        [0, 1, 2, 3, 4],
        None,
        [1, 1, 1, 1, 1],
    ),
    (
        "nsm-at-start-rtl-base",
        "́שלום",
        [0, 1, 2, 3, 4],
        None,
        [1, 1, 1, 1, 1],
    ),
    (
        "nsm-at-start-base0",
        "́שלום",
        [0, 1, 2, 3, 4],
        0,
        [0, 1, 1, 1, 1],
    ),
    (
        "es-between-en-rtl",
        "שלום 1+2 עולם",
        [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
        None,
        [1, 1, 1, 1, 1, 2, 2, 2, 1, 1, 1, 1, 1],
    ),
    (
        "cs-between-an",
        "مرحبا 12,34 مرحبا",
        [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16],
        None,
        [1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 1, 1, 1, 1, 1, 1],
    ),
    (
        "et-around-en",
        "שלום 12$ עולם",
        [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
        None,
        [1, 1, 1, 1, 1, 2, 2, 2, 1, 1, 1, 1, 1],
    ),
    (
        "en-after-al",
        "abc مرحبا 123",
        [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
        None,
        [0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 2, 2, 2],
    ),
    (
        "surrogate-inside-starts",
        "hi \U0001f600 שלום",
        [0, 3, 4, 5, 6, 7, 8, 9, 10],
        None,
        [0, 0, 0, 0, 1, 1, 1, 1, 0],
    ),
    (
        "lone-high-surrogate",
        "שלום\ud83d",
        [0, 1, 2, 3, 4],
        None,
        [1, 1, 1, 1, 2],
    ),
    (
        "out-of-range-start",
        "שלום",
        [0, 1, 2, 3, 99],
        None,
        [1, 1, 1, 1, 0],
    ),
    (
        "negative-start",
        "שלום",
        [-1, 0],
        None,
        [0, 1],
    ),
    (
        "base0-punct-first",
        ", שלום",
        [0, 1, 2, 3, 4, 5],
        0,
        [0, 0, 1, 1, 1, 1],
    ),
]

GOLDEN_IDS = [case["name"] for case in GOLDEN["computeSegmentLevels"]]
EDGE_IDS = [case[0] for case in EDGE_CASES]


class TestGoldenComputeSegmentLevels:
    @pytest.mark.parametrize("case", GOLDEN["computeSegmentLevels"], ids=GOLDEN_IDS)
    def test_matches_golden(self, case: dict) -> None:
        got = compute_segment_levels(case["text"], case["segStarts"], case["baseLevel"])
        assert got == case["levels"]


class TestOwnRuleEdges:
    """Tests for TestOwnRuleEdges."""

    @pytest.mark.parametrize(
        ("text", "seg_starts", "base_level", "expected"),
        [(c[1], c[2], c[3], c[4]) for c in EDGE_CASES],
        ids=EDGE_IDS,
    )
    def test_edge_cases(
        self,
        text: str,
        seg_starts: list[int],
        base_level: int | None,
        expected: list[int] | None,
    ) -> None:
        assert compute_segment_levels(text, seg_starts, base_level) == expected

    def test_pure_ltr_returns_none_fast_path(self) -> None:
        assert compute_segment_levels("hello world", [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]) is None

    def test_empty_text_returns_none(self) -> None:
        assert compute_segment_levels("", []) is None

    def test_result_has_one_level_per_segment_start(self) -> None:
        starts = [0, 2, 4, 6, 8]
        levels = compute_segment_levels("שלום עולם", starts)
        assert levels is not None
        assert len(levels) == len(starts)

    def test_surrogate_pair_shares_one_class_over_two_units(self) -> None:
        # "hi 😀 שלום": units 3-4 are the emoji pair; both get the same level.
        levels = compute_segment_levels("hi \U0001f600 שלום", [3, 4])
        assert levels == [0, 0]

    def test_base_level_overrides_first_strong_resolution(self) -> None:
        # An explicit 0/1 base level wins over first-strong detection (P2/P3).
        # ", שלום": first-strong resolves base 1, explicit base 0 must win.
        starts = [0, 1, 2, 3, 4, 5]
        assert compute_segment_levels(", שלום", starts) == [1, 1, 1, 1, 1, 1]  # P2/P3
        assert compute_segment_levels(", שלום", starts, 0) == [0, 0, 1, 1, 1, 1]  # override
        assert compute_segment_levels(", שלום", starts, 1) == [1, 1, 1, 1, 1, 1]


class TestBidiDataTable:
    """bidi_data.py must hold the generated Unicode 17.0.0 table."""

    def test_version_is_pinned(self) -> None:
        # The table is a committed baseline; the version stays pinned here.
        assert UNICODE_BIDI_DATA_VERSION == "17.0.0"

    def test_latin1_table_covers_0x00_to_0xff(self) -> None:
        assert len(LATIN1_BIDI_TYPES) == 256
        # Spot checks straight from DerivedBidiClass: digits EN, + ES, $ ET, , CS.
        assert LATIN1_BIDI_TYPES[0x30] == "EN"
        assert LATIN1_BIDI_TYPES[ord("+")] == "ES"
        assert LATIN1_BIDI_TYPES[ord("$")] == "ET"
        assert LATIN1_BIDI_TYPES[ord(",")] == "CS"
        assert LATIN1_BIDI_TYPES[ord("a")] == "L"
        assert LATIN1_BIDI_TYPES[0x00] == "BN"  # formatting controls projected to BN

    def test_ranges_are_sorted_and_cover_known_scripts(self) -> None:
        starts = [r[0] for r in NON_LATIN1_BIDI_RANGES]
        assert starts == sorted(starts)
        assert NON_LATIN1_BIDI_RANGES[0][0] == 0x2B9  # first non-latin1 entry
        assert NON_LATIN1_BIDI_RANGES[-1] == (0x10FFFE, 0x10FFFF, "BN")

        def class_of(code_point: int) -> str:
            for lo, hi, cls in NON_LATIN1_BIDI_RANGES:
                if lo <= code_point <= hi:
                    return cls
            return "L"

        assert class_of(0x05D0) == "R"  # Hebrew alef
        assert class_of(0x0627) == "AL"  # Arabic alef
        assert class_of(0x0660) == "AN"  # Arabic-Indic digit zero
        assert class_of(0x4E00) == "L"  # CJK ideograph outside every range -> default L
