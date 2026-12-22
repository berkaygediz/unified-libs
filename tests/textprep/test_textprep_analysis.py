# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Profile keys: "default" = {carryCJKAfterClosingQuote: true,
breakKeepAllAfterPunctuation: true} - the profile the golden
generator (textprep-vectors) uses."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from unified_libs.textprep import analysis as analysis_module
from unified_libs.textprep._unicode.utf16 import u16_len
from unified_libs.textprep.analysis import (
    AnalysisProfile,
    TextAnalysis,
    analyze_text,
    can_continue_keep_all_text_run,
    clear_analysis_caches,
    ends_with_closing_quote,
    is_cjk,
    is_numeric_run_segment,
    kinsoku_end,
    kinsoku_start,
    left_sticky_punctuation,
    normalize_whitespace_normal,
    set_analysis_locale,
)

GOLDEN = json.loads(
    (Path(__file__).parent / "golden" / "textprep_golden.json").read_text(encoding="utf-8")
)

PROFILES: dict[str, AnalysisProfile] = {
    "default": AnalysisProfile(
        carry_cjk_after_closing_quote=True, break_keep_all_after_punctuation=True
    ),
    "no-carry": AnalysisProfile(
        carry_cjk_after_closing_quote=False, break_keep_all_after_punctuation=True
    ),
    "no-break": AnalysisProfile(
        carry_cjk_after_closing_quote=True, break_keep_all_after_punctuation=False
    ),
}

# ---------------------------------------------------------------------------
# analyze_text golden (30 cases). Expectations are the rule-based
# UAX #29 behavior recorded by textprep-vectors; the legacy
# dictionary-derived xfail expectations are not part of the corpus.


def analyze_golden_params() -> list:
    return [
        pytest.param(case, id=f"{i}:{ascii(case['text'])}")
        for i, case in enumerate(GOLDEN["analyzeText"])
    ]


def analysis_to_dict(a: TextAnalysis) -> dict:
    """Shape a TextAnalysis into the golden JSON's camelCase record."""
    return {
        "normalized": a.normalized,
        "len": a.len,
        "texts": list(a.texts),
        "isWordLike": list(a.is_word_like),
        "kinds": list(a.kinds),
        "starts": list(a.starts),
        "chunks": [
            {
                "startSegmentIndex": c.start_segment_index,
                "endSegmentIndex": c.end_segment_index,
                "consumedEndSegmentIndex": c.consumed_end_segment_index,
            }
            for c in a.chunks
        ],
    }


# ---------------------------------------------------------------------------
# Own edge cases covering pre-wrap/keep-all/profile/empty behavior (name, text, profile key,
# whiteSpace, wordBreak, len, texts, isWordLike, kinds, starts, chunks as
# (start, end, consumedEnd) triples, normalized).
ANALYZE_EDGE: list[tuple[object, ...]] = [
    (
        "empty",
        "",
        "default",
        "normal",
        "normal",
        0,
        [],
        [],
        [],
        [],
        [],
        "",
    ),
    (
        "only-spaces",
        "   ",
        "default",
        "normal",
        "normal",
        0,
        [],
        [],
        [],
        [],
        [],
        "",
    ),
    (
        "crlf",
        "a\r\nb",
        "default",
        "normal",
        "normal",
        3,
        ["a", " ", "b"],
        [True, False, True],
        ["text", "space", "text"],
        [0, 1, 2],
        [(0, 3, 3)],
        "a b",
    ),
    (
        "keep-all-cjk",
        "中文 中文",
        "default",
        "normal",
        "keep-all",
        3,
        ["中文", " ", "中文"],
        [True, False, True],
        ["text", "space", "text"],
        [0, 2, 3],
        [(0, 3, 3)],
        "中文 中文",
    ),
    (
        "keep-all-mixed",
        "hello 世界 world",
        "default",
        "normal",
        "keep-all",
        5,
        ["hello", " ", "世界", " ", "world"],
        [True, False, True, False, True],
        ["text", "space", "text", "space", "text"],
        [0, 5, 6, 8, 9],
        [(0, 5, 5)],
        "hello 世界 world",
    ),
    (
        "keep-all-punct-break-true",
        "你好。世界",
        "default",
        "normal",
        "keep-all",
        2,
        ["你好。", "世界"],
        [True, True],
        ["text", "text"],
        [0, 3],
        [(0, 2, 2)],
        "你好。世界",
    ),
    (
        "keep-all-punct-break-false",
        "你好。世界",
        "no-break",
        "normal",
        "keep-all",
        1,
        ["你好。世界"],
        [True],
        ["text"],
        [0],
        [(0, 1, 1)],
        "你好。世界",
    ),
    (
        "keep-all-glue",
        "中文 中文",
        "default",
        "normal",
        "keep-all",
        1,
        ["中文 中文"],
        [True],
        ["text"],
        [0],
        [(0, 1, 1)],
        "中文 中文",
    ),
    (
        "pre-wrap-spaces",
        "a  b\tc\nd",
        "default",
        "pre-wrap",
        "normal",
        7,
        ["a", "  ", "b", "\t", "c", "\n", "d"],
        [True, False, True, False, True, False, True],
        ["text", "preserved-space", "text", "tab", "text", "hard-break", "text"],
        [0, 1, 3, 4, 5, 6, 7],
        [(0, 5, 6), (6, 7, 7)],
        "a  b\tc\nd",
    ),
    (
        "pre-wrap-trailing",
        "a  ",
        "default",
        "pre-wrap",
        "normal",
        2,
        ["a", "  "],
        [True, False],
        ["text", "preserved-space"],
        [0, 1],
        [(0, 2, 2)],
        "a  ",
    ),
    (
        "pre-wrap-crlf",
        "a\r\nb",
        "default",
        "pre-wrap",
        "normal",
        3,
        ["a", "\n", "b"],
        [True, False, True],
        ["text", "hard-break", "text"],
        [0, 1, 2],
        [(0, 1, 2), (2, 3, 3)],
        "a\nb",
    ),
    (
        "no-carry-profile",
        "end.”quoted",
        "no-carry",
        "normal",
        "normal",
        2,
        ["end.”", "quoted"],
        [True, True],
        ["text", "text"],
        [0, 5],
        [(0, 2, 2)],
        "end.”quoted",
    ),
    (
        "nbsp-glue-run",
        "a b",
        "default",
        "normal",
        "normal",
        1,
        ["a b"],
        [True],
        ["text"],
        [0],
        [(0, 1, 1)],
        "a b",
    ),
    (
        "tabs-preserved-normal",
        "one\ttwo\tthree",
        "default",
        "normal",
        "normal",
        5,
        ["one", " ", "two", " ", "three"],
        [True, False, True, False, True],
        ["text", "space", "text", "space", "text"],
        [0, 3, 4, 7, 8],
        [(0, 5, 5)],
        "one two three",
    ),
]

NORMALIZE_EDGE = [
    ("a\r\nb", "a b"),
    (" a ", " a "),
    (" a ", " a "),
    (" a ", " a "),
    ("a   \t\n  b", "a   b"),  # NBSP kept; ASCII run collapses to one space
]
CJK_EDGE = [
    ("\U00020000", True),
    ("\U00020000", True),
    ("\U0001f600", False),
    ("a一b", True),
    ("", False),
    ("、", True),
    ("　", True),
    ("ᄀ", False),
    ("ᄀa", False),
    ("￯", True),
]
EWCQ_EDGE = [
    ("end.”,", True),
    ("end.”…", True),
    ("、”", True),
    ("“", False),
    ("”", True),
    ("end. ”", True),
    ("a'b", False),
    ("\U0001f600”", True),
    ("\U00020000”", True),
]
INRS_EDGE = [
    ("١٢٣", True),
    ("12:30", True),
    ("12/05", True),
    ("12×3", True),
    ("1.000.000", True),
    ("-5", True),
    ("12a", False),
    ("+", True),
    (",", True),
    ("12−3", False),
]
CCK_EDGE = [
    ("a ", False, False),
    ("a ", True, False),
    ("a-", True, False),
    ("a—", True, False),
    ("a-", False, True),
    ("a、", True, False),
    ("a、", False, True),
    ("a.b", True, True),
    ("”，", True, False),
]
# set_analysis_locale("zh") then analyze: dictionary-free text, output identical.
LOCALE_CASE = (
    9,
    ["one", " ", "two", " ", "naïve", " ", "12.5", " ", "tokens"],
    [0, 3, 4, 7, 8, 13, 14, 18, 19],
)


class TestGoldenNormalizeWhitespaceNormal:
    @pytest.mark.parametrize(
        "case",
        GOLDEN["normalizeWhitespaceNormal"],
        ids=[ascii(c["text"]) for c in GOLDEN["normalizeWhitespaceNormal"]],
    )
    def test_matches_golden(self, case: dict) -> None:
        assert normalize_whitespace_normal(case["text"]) == case["normalized"]

    @pytest.mark.parametrize(("text", "expected"), NORMALIZE_EDGE)
    def test_rule_edges(self, text: str, expected: str) -> None:
        assert normalize_whitespace_normal(text) == expected

    def test_fast_path_returns_text_unchanged(self) -> None:

        assert normalize_whitespace_normal("plain text") == "plain text"


class TestGoldenIsCJK:
    @pytest.mark.parametrize(
        "case",
        GOLDEN["isCJK"],
        ids=[ascii(c["s"]) for c in GOLDEN["isCJK"]],
    )
    def test_matches_golden(self, case: dict) -> None:
        assert is_cjk(case["s"]) == case["isCJK"]

    @pytest.mark.parametrize(("text", "expected"), CJK_EDGE)
    def test_rule_edges(self, text: str, expected: bool) -> None:
        assert is_cjk(text) == expected

    def test_astral_ideograph_is_cjk(self) -> None:
        # CJK Ext-B U+20000: 2 UTF-16 units, scanned as one code point.
        assert is_cjk("\U00020000") is True


class TestGoldenKinsoku:
    def test_kinsoku_start(self) -> None:
        assert sorted(kinsoku_start) == GOLDEN["kinsoku"]["start"]

    def test_kinsoku_end(self) -> None:
        assert sorted(kinsoku_end) == GOLDEN["kinsoku"]["end"]

    def test_left_sticky_punctuation(self) -> None:
        assert sorted(left_sticky_punctuation) == GOLDEN["kinsoku"]["leftSticky"]


class TestGoldenEndsWithClosingQuote:
    @pytest.mark.parametrize(
        "case",
        GOLDEN["endsWithClosingQuote"],
        ids=[ascii(c["t"]) for c in GOLDEN["endsWithClosingQuote"]],
    )
    def test_matches_golden(self, case: dict) -> None:
        assert ends_with_closing_quote(case["t"]) == case["r"]

    @pytest.mark.parametrize(("text", "expected"), EWCQ_EDGE)
    def test_rule_edges(self, text: str, expected: bool) -> None:
        assert ends_with_closing_quote(text) == expected


class TestGoldenIsNumericRunSegment:
    @pytest.mark.parametrize(
        "case",
        GOLDEN["isNumericRunSegment"],
        ids=[ascii(c["t"]) for c in GOLDEN["isNumericRunSegment"]],
    )
    def test_matches_golden(self, case: dict) -> None:
        assert is_numeric_run_segment(case["t"]) == case["r"]

    @pytest.mark.parametrize(("text", "expected"), INRS_EDGE)
    def test_rule_edges(self, text: str, expected: bool) -> None:
        assert is_numeric_run_segment(text) == expected


class TestGoldenCanContinueKeepAll:
    @pytest.mark.parametrize(
        "case",
        GOLDEN["canContinueKeepAll"],
        ids=[
            f"{ascii(c['prev'])}:{c['breakAfterPunctuation']}"
            for c in GOLDEN["canContinueKeepAll"]
        ],
    )
    def test_matches_golden(self, case: dict) -> None:
        got = can_continue_keep_all_text_run(case["prev"], case["breakAfterPunctuation"])
        assert got == case["r"]

    @pytest.mark.parametrize(("prev", "break_after", "expected"), CCK_EDGE)
    def test_rule_edges(self, prev: str, break_after: bool, expected: bool) -> None:
        assert can_continue_keep_all_text_run(prev, break_after) == expected


class TestGoldenAnalyzeText:
    @pytest.mark.parametrize("case", analyze_golden_params())
    def test_matches_golden(self, case: dict) -> None:
        got = analyze_text(
            case["text"],
            PROFILES["default"],
            white_space="normal",
            word_break="normal",
        )
        assert analysis_to_dict(got) == {
            "normalized": case["normalized"],
            "len": case["len"],
            "texts": case["texts"],
            "isWordLike": case["isWordLike"],
            "kinds": case["kinds"],
            "starts": case["starts"],
            "chunks": case["chunks"],
        }


class TestOwnAnalyzeEdges:
    """pre-wrap / keep-all / profile / empty coverage the golden file lacks."""

    @pytest.mark.parametrize(
        ("name", "text", "profile_key", "white_space", "word_break", "length",
         "texts", "is_word_like", "kinds", "starts", "chunks", "normalized"),
        ANALYZE_EDGE,
        ids=[str(c[0]) for c in ANALYZE_EDGE],
    )
    def test_edge_cases(
        self,
        name: str,
        text: str,
        profile_key: str,
        white_space: str,
        word_break: str,
        length: int,
        texts: list[str],
        is_word_like: list[bool],
        kinds: list[str],
        starts: list[int],
        chunks: list[tuple[int, int, int]],
        normalized: str,
    ) -> None:
        got = analyze_text(
            text,
            PROFILES[profile_key],
            white_space=white_space,  # type: ignore[arg-type]
            word_break=word_break,  # type: ignore[arg-type]
        )
        assert got.len == length
        assert list(got.texts) == texts
        assert list(got.is_word_like) == is_word_like
        assert list(got.kinds) == kinds
        assert list(got.starts) == starts
        assert [
            (c.start_segment_index, c.end_segment_index, c.consumed_end_segment_index)
            for c in got.chunks
        ] == chunks
        assert got.normalized == normalized

    def test_keeps_an_xml_tag_name_with_its_brackets(self) -> None:
        """A lone "<" never ends a line and a ">" never starts one."""
        got = analyze_text(
            "the following element: <number:number> 16.29.3.", PROFILES["default"]
        )
        assert "<number:number>" in got.texts
        assert "<" not in got.texts
        # A spaced comparison is not a tag and keeps its loose brackets.
        loose = analyze_text("a < b and c > d", PROFILES["default"])
        assert "<" in loose.texts and ">" in loose.texts

    def test_piece_classification_matches_the_predicates_it_replaces(self) -> None:
        """The memoised piece traits answer exactly what the probes answer."""
        from unified_libs.textprep.analysis import _piece_traits

        for text in (
            "",
            "word",
            "punctuation...",
            "closing" + "\u201d",
            "\u3001",  # kinsoku start
            "中文文字",
            "خط عربي",
            "\u1000\u103a",  # Myanmar medial glue
            "-",
        ):
            (
                contains_cjk,
                contains_arabic,
                last,
                closing_quote,
                myanmar,
                cjk_prohibited,
            ) = _piece_traits(text)
            assert contains_cjk is is_cjk(text)
            assert contains_arabic is analysis_module._contains_arabic_script(text)  # noqa: SLF001
            assert closing_quote is ends_with_closing_quote(text)
            assert last == (text[-1] if text else None)
            assert myanmar is analysis_module._ends_with_myanmar_medial_glue(text)  # noqa: SLF001
            assert cjk_prohibited is analysis_module._is_cjk_line_start_prohibited_segment(  # noqa: SLF001
                text
            )
            # A repeat question is answered from the memo and stays equal.
            assert _piece_traits(text) == (
                contains_cjk,
                contains_arabic,
                last,
                closing_quote,
                myanmar,
                cjk_prohibited,
            )


class TestAnalyzeInvariants:
    """Structural properties that hold for every golden + edge input."""

    def _all_inputs(self) -> list[tuple[str, AnalysisProfile, str, str]]:
        inputs = [
            (c["text"], PROFILES["default"], "normal", "normal")
            for c in GOLDEN["analyzeText"]
        ]
        inputs += [
            (str(c[1]), PROFILES[str(c[2])], str(c[3]), str(c[4])) for c in ANALYZE_EDGE
        ]
        return inputs

    def test_texts_partition_normalized(self) -> None:
        for text, profile, ws, wb in self._all_inputs():
            got = analyze_text(text, profile, white_space=ws, word_break=wb)  # type: ignore[arg-type]
            assert "".join(got.texts) == got.normalized, ascii(text)

    def test_starts_are_utf16_offsets_and_strictly_increasing(self) -> None:
        for text, profile, ws, wb in self._all_inputs():
            got = analyze_text(text, profile, white_space=ws, word_break=wb)  # type: ignore[arg-type]
            assert list(got.starts) == sorted(set(got.starts)), ascii(text)
            if got.len:
                assert got.starts[0] == 0, ascii(text)
            for start in got.starts:
                assert 0 <= start <= u16_len(got.normalized), ascii(text)

    def test_chunks_cover_the_segment_range(self) -> None:
        for text, profile, ws, wb in self._all_inputs():
            got = analyze_text(text, profile, white_space=ws, word_break=wb)  # type: ignore[arg-type]
            if got.len == 0:
                assert got.chunks == ()
                continue
            assert got.chunks[0].start_segment_index == 0, ascii(text)
            assert got.chunks[-1].end_segment_index == got.len, ascii(text)
            for prev, nxt in zip(got.chunks, got.chunks[1:], strict=False):
                assert prev.consumed_end_segment_index == nxt.start_segment_index, ascii(
                    text
                )

    def test_normal_mode_has_exactly_one_chunk(self) -> None:
        # Hard breaks only exist in pre-wrap (classifySegmentBreakChar), so
        # normalized "normal" text can never split into two chunks.
        for text, profile, _ws, _wb in self._all_inputs():
            got = analyze_text(text, profile, white_space="normal")
            assert len(got.chunks) <= 1, ascii(text)

    def test_parallel_arrays_are_same_length(self) -> None:
        for text, profile, ws, wb in self._all_inputs():
            got = analyze_text(text, profile, white_space=ws, word_break=wb)  # type: ignore[arg-type]
            assert got.len == len(got.texts) == len(got.is_word_like)
            assert got.len == len(got.kinds) == len(got.starts), ascii(text)

    def test_empty_input_returns_empty_result(self) -> None:
        got = analyze_text("", PROFILES["default"])
        assert got == TextAnalysis(
            normalized="", chunks=(), len=0, texts=(), is_word_like=(), kinds=(), starts=()
        )


class TestSegmenterCachesAndLocale:
    def test_locale_change_does_not_change_output(self) -> None:
        text = "one\ttwo naïve 12.5 tokens"
        before = analyze_text(text, PROFILES["default"])
        set_analysis_locale("zh")
        try:
            after = analyze_text(text, PROFILES["default"])
        finally:
            set_analysis_locale(None)
        assert (after.len, list(after.texts), list(after.starts)) == LOCALE_CASE[:1] + (
            LOCALE_CASE[1],
            LOCALE_CASE[2],
        )
        assert (before.len, list(before.texts), list(before.starts)) == (
            after.len,
            list(after.texts),
            list(after.starts),
        )

    def test_set_analysis_locale_is_idempotent_for_same_value(self) -> None:
        set_analysis_locale("zh")
        try:
            analyze_text("warmup", PROFILES["default"])
            segmenter = analysis_module._SHARED_WORD_SEGMENTER
            assert segmenter is not None
            set_analysis_locale("zh")  # same value -> early return, no clear
            assert analysis_module._SHARED_WORD_SEGMENTER is segmenter
            set_analysis_locale("ja")  
            assert analysis_module._SHARED_WORD_SEGMENTER is None
        finally:
            set_analysis_locale(None)

    def test_clear_analysis_caches_drops_shared_segmenter(self) -> None:
        analyze_text("warmup", PROFILES["default"])
        assert analysis_module._SHARED_WORD_SEGMENTER is not None
        clear_analysis_caches()
        assert analysis_module._SHARED_WORD_SEGMENTER is None
