# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for unified_libs.textprep.line_break and line_text.

Sections consumed from the generator (textprep-vectors):
preparedCases (22 cases; 84 walk/raw/count/step/measure results over their
maxWidth sweeps, 206 normalize probes, 76 stepFromChunk probes) and line_text
(8 cases, 106 range probes)."""

from __future__ import annotations

import gc
import json
import weakref
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import pytest

from unified_libs.textprep.analysis import AnalysisChunk, SegmentBreakKind
from unified_libs.textprep.line_break import (
    InternalLayoutLine,
    LineBreakCursor,
    PreparedLineBreakData,
    count_prepared_lines,
    measure_prepared_line_geometry,
    normalize_prepared_line_start,
    step_prepared_line_geometry,
    step_prepared_line_geometry_from_chunk,
    walk_prepared_lines,
    walk_prepared_lines_raw,
)
from unified_libs.textprep.line_text import (
    PreparedTextWithSegments,
    build_line_text_from_range,
    clear_line_text_caches,
    get_line_text_cache,
)

_TESTS = Path(__file__).parent
GOLDEN = json.loads((_TESTS / "golden" / "linebreak_cases.json").read_text(encoding="utf-8"))

CASES: list[dict] = GOLDEN["preparedCases"]
LINE_TEXT_CASES: list[dict] = GOLDEN["lineText"]


def _build_prepared(case: dict) -> PreparedLineBreakData:
    """Rebuild the golden ``PreparedLineBreakData`` from its dump.

    Widths/advances are coerced to ``float`` so every arithmetic step runs in
    IEEE doubles like the layout engine run (JSON ints such as ``widths: [0]`` would
    otherwise start a Python ``int`` chain); the double round-trip is exact."""
    p = case["prepared"]
    return PreparedLineBreakData(
        widths=[float(w) for w in p["widths"]],
        line_end_fit_advances=[float(w) for w in p["lineEndFitAdvances"]],
        line_end_paint_advances=[float(w) for w in p["lineEndPaintAdvances"]],
        kinds=cast("list[SegmentBreakKind]", list(p["kinds"])),
        simple_line_walk_fast_path=p["simpleLineWalkFastPath"],
        breakable_fit_advances=[
            None if a is None else [float(x) for x in a] for a in p["breakableFitAdvances"]
        ],
        letter_spacing=float(p["letterSpacing"]),
        spacing_grapheme_counts=[int(c) for c in p["spacingGraphemeCounts"]],
        discretionary_hyphen_width=float(p["discretionaryHyphenWidth"]),
        tab_stop_advance=float(p["tabStopAdvance"]),
        chunks=[
            AnalysisChunk(
                c["startSegmentIndex"],
                c["endSegmentIndex"],
                c["consumedEndSegmentIndex"],
            )
            for c in p["chunks"]
        ],
    )


_PREPARED: dict[str, PreparedLineBreakData] = {c["name"]: _build_prepared(c) for c in CASES}

#: (case, result) pairs - one per golden maxWidth per case.
_WALK_PARAMS = [(c, r) for c in CASES for r in c["results"]]
_WALK_IDS = [f"{c['name']}@{r['maxWidth']}" for c, r in _WALK_PARAMS]

#: (case, probe) pairs.
_NORM_PARAMS = [(c, p) for c in CASES for p in c["normalizeProbes"]]
_NORM_IDS = [f"{c['name']}#{i}" for c in CASES for i in range(len(c["normalizeProbes"]))]

_CHUNK_PARAMS = [(c, p) for c in CASES for p in c["stepFromChunkProbes"]]
_CHUNK_IDS = [f"{c['name']}#{i}" for c in CASES for i in range(len(c["stepFromChunkProbes"]))]

_LT_PARAMS = [(lt, p) for lt in LINE_TEXT_CASES for p in lt["probes"]]
_LT_IDS = [f"{lt['name']}#{i}" for lt in LINE_TEXT_CASES for i in range(len(lt["probes"]))]


# ---------------------------------------------------------------------------
# Helpers.


def _walk_lines(
    prepared: PreparedLineBreakData, max_width: float
) -> tuple[int, list[InternalLayoutLine]]:
    """walkPreparedLines with a collecting visitor: (return count, lines)."""
    lines: list[InternalLayoutLine] = []
    count = walk_prepared_lines(prepared, max_width, lines.append)
    return count, lines


def _walk_raw(
    prepared: PreparedLineBreakData, max_width: float
) -> tuple[int, list[tuple[float, int, int, int, int]]]:
    """walkPreparedLinesRaw with the 5-arg internal visitor."""
    raw: list[tuple[float, int, int, int, int]] = []

    def on_line(
        width: float, start_segment: int, start_grapheme: int, end_segment: int, end_grapheme: int
    ) -> None:
        raw.append((width, start_segment, start_grapheme, end_segment, end_grapheme))

    return walk_prepared_lines_raw(prepared, max_width, on_line), raw


def _step_lines(prepared: PreparedLineBreakData, max_width: float) -> list[tuple[float, int, int]]:
    """stepPreparedLineGeometry until exhaustion: [(width, cursorSegment, cursorGrapheme)]."""
    cursor = LineBreakCursor(segment_index=0, grapheme_index=0)
    out: list[tuple[float, int, int]] = []
    for _ in range(500):
        width = step_prepared_line_geometry(prepared, cursor, max_width)
        if width is None:
            return out
        out.append((width, cursor.segment_index, cursor.grapheme_index))
    raise AssertionError("runaway step geometry (>500 lines)")


def _line_tuple(line: InternalLayoutLine) -> tuple[float, int, int, int, int]:
    """InternalLayoutLine → comparable tuple in golden field order."""
    return (
        line.width,
        line.start_segment_index,
        line.start_grapheme_index,
        line.end_segment_index,
        line.end_grapheme_index,
    )


def _golden_line_tuple(line: dict) -> tuple[float, int, int, int, int]:
    """Golden line dict → the same comparable tuple (camelCase fields)."""
    return (
        line["width"],
        line["startSegmentIndex"],
        line["startGraphemeIndex"],
        line["endSegmentIndex"],
        line["endGraphemeIndex"],
    )


# ---------------------------------------------------------------------------
# Golden: walk / raw / count / step / measure over every golden maxWidth.


class TestGoldenWalkRawCount:
    @pytest.mark.parametrize(("case", "result"), _WALK_PARAMS, ids=_WALK_IDS)
    def test_walk_raw_and_count_match_golden(self, case: dict, result: dict) -> None:
        """One sweep drives all three count paths and both visitors identically."""
        prepared = _PREPARED[case["name"]]
        max_width = float(result["maxWidth"])

        count, lines = _walk_lines(prepared, max_width)
        assert count == result["count"]
        assert count == len(lines)  # visitor count == emitted lines
        assert [_line_tuple(line) for line in lines] == [
            _golden_line_tuple(line) for line in result["lines"]
        ]

        count_raw, raw_lines = _walk_raw(prepared, max_width)
        assert count_raw == result["countRaw"]
        assert count_raw == count
        assert raw_lines == [_line_tuple(line) for line in lines]

        assert count_prepared_lines(prepared, max_width) == count


class TestGoldenStepGeometry:
    @pytest.mark.parametrize(("case", "result"), _WALK_PARAMS, ids=_WALK_IDS)
    def test_step_sequence_matches_golden_and_adds_up_to_walk(
        self, case: dict, result: dict
    ) -> None:
        """The stepping cursor reproduces the walker's lines exactly, pairwise."""
        prepared = _PREPARED[case["name"]]
        max_width = float(result["maxWidth"])

        steps = _step_lines(prepared, max_width)
        assert [(w, s, g) for w, s, g in steps] == [
            (line["width"], line["cursor"][0], line["cursor"][1])
            for line in result["stepLines"]
        ]

        _, walk_lines = _walk_lines(prepared, max_width)
        assert len(steps) == len(walk_lines)
        for i, (step, line) in enumerate(zip(steps, walk_lines, strict=True)):
            width, segment_index, grapheme_index = step
            assert width == line.width, f"line {i}: step width != walk width"
            assert segment_index == line.end_segment_index, f"line {i}: step cursor segment"
            assert grapheme_index == line.end_grapheme_index, f"line {i}: step cursor grapheme"


class TestGoldenMeasureGeometry:
    @pytest.mark.parametrize(("case", "result"), _WALK_PARAMS, ids=_WALK_IDS)
    def test_measure_matches_golden_and_walk(self, case: dict, result: dict) -> None:
        """measurePreparedLineGeometry == (line count, max line width) of the walk."""
        prepared = _PREPARED[case["name"]]
        max_width = float(result["maxWidth"])

        stats = measure_prepared_line_geometry(prepared, max_width)
        assert stats.line_count == result["measure"]["lineCount"]
        assert stats.max_line_width == result["measure"]["maxLineWidth"]

        _, walk_lines = _walk_lines(prepared, max_width)
        walk_max = max((line.width for line in walk_lines), default=0.0)
        assert stats.line_count == len(walk_lines)
        assert stats.max_line_width == walk_max


class TestGoldenNormalizeLineStart:
    @pytest.mark.parametrize(("case", "probe"), _NORM_PARAMS, ids=_NORM_IDS)
    def test_matches_golden_and_is_idempotent(self, case: dict, probe: dict) -> None:
        """Normalize moves a fresh cursor exactly as recorded - then never again."""
        prepared = _PREPARED[case["name"]]
        cursor = LineBreakCursor(probe["cursor"][0], probe["cursor"][1])

        chunk_index = normalize_prepared_line_start(prepared, cursor)
        assert chunk_index == probe["chunkIndex"]
        after = [cursor.segment_index, cursor.grapheme_index]
        assert after == probe["after"]

        second_chunk = normalize_prepared_line_start(prepared, cursor)
        assert second_chunk == chunk_index
        assert [cursor.segment_index, cursor.grapheme_index] == after


class TestGoldenStepFromChunk:
    @pytest.mark.parametrize(("case", "probe"), _CHUNK_PARAMS, ids=_CHUNK_IDS)
    def test_matches_golden(self, case: dict, probe: dict) -> None:
        """stepPreparedLineGeometryFromChunk per chunk start, exhaustion, mid-segment."""
        prepared = _PREPARED[case["name"]]
        cursor = LineBreakCursor(probe["cursor"][0], probe["cursor"][1])

        width = step_prepared_line_geometry_from_chunk(
            prepared, cursor, probe["chunkIndex"], float(probe["maxWidth"])
        )
        assert width == probe["width"]  # None (exhausted) compares equal to JSON null
        assert [cursor.segment_index, cursor.grapheme_index] == probe["after"]


# ---------------------------------------------------------------------------
# Golden: line-text range reconstruction.


class _Weakrefable:
    """Recipe from line_text.py's docstring: frozen slots dataclasses need this base."""

    __slots__ = ("__weakref__",)


@dataclass(frozen=True, slots=True)
class _PreparedText(_Weakrefable):
    """Minimal structural match of - PreparedTextWithSegments."""

    segments: tuple[str, ...]
    kinds: tuple[SegmentBreakKind, ...]


def _prepared_text(case: dict) -> PreparedTextWithSegments:
    """Build the structural slice line-text reads (``segments``, ``kinds``)."""
    return _PreparedText(
        tuple(case["segments"]),
        cast("tuple[SegmentBreakKind, ...]", tuple(case["kinds"])),
    )


class TestGoldenLineText:
    @pytest.mark.parametrize(("case", "probe"), _LT_PARAMS, ids=_LT_IDS)
    def test_matches_golden(self, case: dict, probe: dict) -> None:
        """buildLineTextFromRange reproduces the visible text exactly.

        Ranges are recorded verbatim by the generator, so this pins the
        invisible-segment rules
        (soft hyphen / hard break skipped, discretionary hyphen materialized
        as "-") and the grapheme-wise partial-segment slicing."""
        prepared = _prepared_text(case)
        cache = get_line_text_cache(prepared)
        assert get_line_text_cache(prepared) is cache

        text = build_line_text_from_range(prepared, cache, *probe["range"])
        assert text == probe["text"]


class TestLineTextCaches:
    def test_cache_is_keyed_by_value_and_stable_per_object(self) -> None:
        """WeakKeyDictionary keys by weakref equality, not identity."""
        clear_line_text_caches()
        first = _prepared_text({"segments": ["ab"], "kinds": ["text"]})
        same_content = _prepared_text({"segments": ["ab"], "kinds": ["text"]})
        other_content = _prepared_text({"segments": ["xy"], "kinds": ["text"]})

        cache = get_line_text_cache(first)
        assert get_line_text_cache(first) is cache  # stable per object
        assert get_line_text_cache(same_content) is cache  # equal content shares
        assert get_line_text_cache(other_content) is not cache  # distinct content splits

        cache[0] = ["a", "b"]
        assert get_line_text_cache(same_content)[0] == ["a", "b"]  # shared data

    def test_cache_entry_dies_with_its_prepared(self) -> None:
        """Cache entry dies with its prepared."""
        prepared = _PreparedText(("ab",), cast("tuple[SegmentBreakKind, ...]", ("text",)))
        cache = get_line_text_cache(prepared)
        cache[0] = ["a", "b"]
        reference = weakref.ref(prepared)
        del prepared
        gc.collect()
        assert reference() is None

    def test_clear_line_text_caches_starts_fresh(self) -> None:
        prepared = _prepared_text({"segments": ["ab"], "kinds": ["text"]})
        cache = get_line_text_cache(prepared)
        cache[0] = ["a", "b"]
        clear_line_text_caches()
        fresh = get_line_text_cache(prepared)
        assert fresh is not cache
        assert fresh == {}

    def test_protocol_exposes_the_structural_slice(self) -> None:
        """The golden-driven stub satisfies exactly what line-text consumes."""
        prepared = _prepared_text({"segments": ["a", " "], "kinds": ["text", "space"]})
        assert list(prepared.segments) == ["a", " "]
        assert list(prepared.kinds) == ["text", "space"]


# ---------------------------------------------------------------------------
# Coverage guards over the golden corpus.


class TestCoverageGuards:
    def test_all_segment_break_kinds_are_walked(self) -> None:
        """Every SegmentBreakKind literal appears in a golden prepared dump."""
        seen = {kind for case in CASES for kind in case["prepared"]["kinds"]}
        assert seen == {
            "text",
            "space",
            "preserved-space",
            "tab",
            "glue",
            "zero-width-break",
            "soft-hyphen",
            "hard-break",
        }

    def test_both_walker_paths_are_exercised(self) -> None:
        """Fast-path (simple) and chunked walkers both appear in the golden."""
        fast = [c["name"] for c in CASES if c["prepared"]["simpleLineWalkFastPath"]]
        chunked = [c["name"] for c in CASES if not c["prepared"]["simpleLineWalkFastPath"]]
        assert "simple-two-words" in fast and "empty" in fast
        assert {"soft-hyphen", "hard-breaks", "tabs", "letter-spacing"} <= set(chunked)

    def test_empty_chunks_emit_zero_width_lines(self) -> None:
        """An empty chunk (start == end) still produces one zero-width line."""
        hard_breaks = next(c for c in CASES if c["name"] == "hard-breaks")
        wide = next(r for r in hard_breaks["results"] if r["maxWidth"] == 1000)
        zero_lines = [line for line in wide["lines"] if line["width"] == 0.0]
        assert zero_lines == [
            {
                "width": 0.0,
                "startSegmentIndex": 4,
                "startGraphemeIndex": 0,
                "endSegmentIndex": 5,
                "endGraphemeIndex": 0,
            }
        ]
        # The empty-chunk pair (start == end == 4, consumedEnd 5) is the source.
        assert [
            (c["startSegmentIndex"], c["endSegmentIndex"], c["consumedEndSegmentIndex"])
            for c in hard_breaks["prepared"]["chunks"]
            if c["startSegmentIndex"] == c["endSegmentIndex"]
        ] == [(4, 4, 5)]

    def test_leading_empty_chunk_yields_leading_zero_width_line(self) -> None:
        """empty-first-chunk: the hard break before any content starts line 1."""
        case = next(c for c in CASES if c["name"] == "empty-first-chunk")
        wide = next(r for r in case["results"] if r["maxWidth"] == 1000)
        assert wide["lines"][0] == {
            "width": 0.0,
            "startSegmentIndex": 0,
            "startGraphemeIndex": 0,
            "endSegmentIndex": 1,
            "endGraphemeIndex": 0,
        }

    def test_normalize_probes_cover_jump_and_exhausted_branches(self) -> None:
        """Probes hit: in-chunk normalize, chunk-boundary jumps, and -1."""
        chunk_indices = {p["chunkIndex"] for c in CASES for p in c["normalizeProbes"]}
        assert -1 in chunk_indices  # exhausted / out-of-range cursor
        assert {1, 2, 3} <= chunk_indices  # jump branch returns chunk_index + 1
        moved = [
            p for c in CASES for p in c["normalizeProbes"] if p["cursor"] != p["after"]
        ]
        assert moved, "some probes must advance over line-start consumers"

    def test_line_text_covers_walk_and_manual_ranges(self) -> None:
        """line_text probes come from real walks at several widths + manual slices."""
        sources = {p["src"] for lt in LINE_TEXT_CASES for p in lt["probes"]}
        assert any(src.startswith("walk@") for src in sources)
        assert "manual" in sources
        assert sum(len(lt["probes"]) for lt in LINE_TEXT_CASES) == 106


# ---------------------------------------------------------------------------
# Epsilon boundaries (golden exact values).


class TestEpsilonBoundaries:
    def test_simple_two_words_fit_limit_sweep(self) -> None:
        """``fit_limit = max_width + line_fit_epsilon`` pinned at both sides.

        "hello world" is 88 wide (16px shim): 87.995 still fits one line,
        87.9 does not; 40 fits "hello" only, 39.99 forces grapheme-level
        breaks of the 40-wide words."""
        prepared = _PREPARED["simple-two-words"]
        expected = [
            (1000.0, 1),
            (88.0, 1),
            (87.995, 1),
            (87.9, 2),
            (40.0, 2),
            (39.99, 4),
            (8.0, 10),
        ]
        for max_width, line_count in expected:
            assert count_prepared_lines(prepared, max_width) == line_count

    def test_tab_remainder_epsilon_inside_vs_outside(self) -> None:
        """``get_tab_advance``: a remainder of at most 1e-6 takes a full stop.

        Letter spacing 5e-8 leaves a remainder of ~4.5e-7 (inside); 5e-6 leaves
        one above 1e-6 (outside); the golden single-line widths are
        136.0000005 vs 136.00000999999997."""
        inside = _PREPARED["tab-epsilon-in"]
        outside = _PREPARED["tab-epsilon-out"]
        wide_in = next(r for r in _case_results("tab-epsilon-in") if r["maxWidth"] == 1000)
        wide_out = next(r for r in _case_results("tab-epsilon-out") if r["maxWidth"] == 1000)

        _, lines_in = _walk_lines(inside, 1000.0)
        _, lines_out = _walk_lines(outside, 1000.0)
        assert [line.width for line in lines_in] == [136.0000005] == [
            line["width"] for line in wide_in["lines"]
        ]
        assert [line.width for line in lines_out] == [136.00000999999997] == [
            line["width"] for line in wide_out["lines"]
        ]


def _case_results(name: str) -> list[dict]:
    """Results array of one golden case, by name."""
    return next(c["results"] for c in CASES if c["name"] == name)


# ---------------------------------------------------------------------------
# Synthetic walking: hand-built prepared data with hand-derived expectations.
#
# The helper fills lineEnd*Advances with the base widths (coherent with how
# the walkers combine them with leading/terminal letter spacing), leaves
# breakableFitAdvances None unless a test needs grapheme splitting, and
# builds the chunks the analysis stage would have produced for these kinds.


def _make_prepared(
    widths: list[float],
    kinds: list[SegmentBreakKind],
    chunks: list[tuple[int, int, int]],
    *,
    simple: bool,
    breakable: list[list[float] | None] | None = None,
    letter_spacing: float = 0.0,
    spacing_counts: list[int] | None = None,
    discretionary_hyphen_width: float = 0.0,
    tab_stop_advance: float = 0.0,
) -> PreparedLineBreakData:
    """Hand-built PreparedLineBreakData for synthetic walker tests."""
    return PreparedLineBreakData(
        widths=widths,
        line_end_fit_advances=list(widths),
        line_end_paint_advances=list(widths),
        kinds=kinds,
        simple_line_walk_fast_path=simple,
        breakable_fit_advances=breakable if breakable is not None else [None] * len(widths),
        letter_spacing=letter_spacing,
        spacing_grapheme_counts=spacing_counts if spacing_counts is not None else [],
        discretionary_hyphen_width=discretionary_hyphen_width,
        tab_stop_advance=tab_stop_advance,
        chunks=[AnalysisChunk(start, end, consumed) for start, end, consumed in chunks],
    )


_SYNTHETIC_RAW: list[tuple[str, PreparedLineBreakData, list[float]]] = [
    (
        "space",
        _make_prepared(
            [40.0, 8.0, 40.0],
            ["text", "space", "text"],
            [(0, 3, 3)],
            simple=True,
        ),
        [8.0, 40.0, 45.0, 88.0, 1000.0],
    ),
    (
        "glue",
        _make_prepared(
            [40.0, 8.0, 40.0],
            ["text", "glue", "text"],
            [(0, 3, 3)],
            simple=True,
        ),
        [8.0, 45.0, 88.0, 1000.0],
    ),
    (
        "cjk-text",
        _make_prepared(
            [40.0, 40.0],
            ["text", "text"],
            [(0, 2, 2)],
            simple=True,
        ),
        [8.0, 40.0, 80.0, 1000.0],
    ),
    (
        "soft-hyphen",
        _make_prepared(
            [16.0, 0.0, 16.0],
            ["text", "soft-hyphen", "text"],
            [(0, 3, 3)],
            simple=False,
            discretionary_hyphen_width=6.0,
        ),
        [8.0, 20.0, 32.0, 1000.0],
    ),
    (
        "hard-break",
        _make_prepared(
            [24.0, 0.0, 24.0],
            ["text", "hard-break", "text"],
            [(0, 1, 2), (2, 3, 3)],
            simple=False,
        ),
        [16.0, 24.0, 1000.0],
    ),
    (
        "empty-chunk",
        _make_prepared(
            [0.0, 40.0],
            ["hard-break", "text"],
            [(0, 0, 1), (1, 2, 2)],
            simple=False,
        ),
        [8.0, 1000.0],
    ),
    (
        "tab-full-stop",
        _make_prepared(
            [40.0000005, 0.0, 8.0],
            ["text", "tab", "text"],
            [(0, 3, 3)],
            simple=False,
            tab_stop_advance=40.0,
        ),
        [40.0, 1000.0],
    ),
    (
        "tab-partial",
        _make_prepared(
            [40.000002, 0.0, 8.0],
            ["text", "tab", "text"],
            [(0, 3, 3)],
            simple=False,
            tab_stop_advance=40.0,
        ),
        [40.0, 1000.0],
    ),
    (
        "letter-spacing",
        _make_prepared(
            [10.0, 10.0],
            ["text", "text"],
            [(0, 2, 2)],
            simple=False,
            letter_spacing=2.0,
            spacing_counts=[1, 1],
        ),
        [21.9, 22.0, 1000.0],
    ),
]

_SYNTHETIC: dict[str, PreparedLineBreakData] = {
    name: prepared for name, prepared, _ in _SYNTHETIC_RAW
}

_SYNTH_PARAMS = [
    (name, prepared, max_width)
    for name, prepared, max_widths in _SYNTHETIC_RAW
    for max_width in max_widths
]
_SYNTH_IDS = [
    f"{name}@{max_width}"
    for name, _, max_widths in _SYNTHETIC_RAW
    for max_width in max_widths
]


class TestOwnSyntheticWalking:
    """Hand-derived line splits for each break behavior."""

    def test_space_break_splits_and_paint_excludes_the_trailing_space(self) -> None:
        """At 45: "hello"-shaped line 1 ends AFTER the space but paints without it."""
        prepared = _SYNTHETIC["space"]
        count, lines = _walk_lines(prepared, 45.0)
        assert count == 2
        assert [_line_tuple(line) for line in lines] == [
            (40.0, 0, 0, 2, 0),  # 40 + 8 appended, painted 48 - 8 = 40
            (40.0, 2, 0, 3, 0),
        ]
        # Whole line fits: no break.
        assert count_prepared_lines(prepared, 88.0) == 1
        _, wide_lines = _walk_lines(prepared, 88.0)
        assert [_line_tuple(line) for line in wide_lines] == [(88.0, 0, 0, 3, 0)]
        # No breakable advances: an overfull word never splits graphemes.
        assert count_prepared_lines(prepared, 8.0) == 2

    def test_glue_offers_no_break_opportunity_where_space_does(self) -> None:
        """Same widths, glue kind: no pending break, so overflow splits elsewhere."""
        prepared = _SYNTHETIC["glue"]
        count, lines = _walk_lines(prepared, 45.0)
        assert count == 3
        assert [_line_tuple(line) for line in lines] == [
            (40.0, 0, 0, 1, 0),  # overflow AT the glue: no break allowed after it
            (8.0, 1, 0, 2, 0),
            (40.0, 2, 0, 3, 0),
        ]
        # The contrast: the space variant breaks in two at the same width.
        assert count_prepared_lines(_SYNTHETIC["space"], 45.0) == 2

    def test_cjk_text_kind_is_neither_consumed_nor_breakable(self) -> None:
        """CJK punctuation lives INSIDE text segments: no line-start consumer,
        no break-after - a line carries its punctuation and splits only when
        overfull, at the segment boundary."""
        prepared = _SYNTHETIC["cjk-text"]
        cursor = LineBreakCursor(0, 0)
        assert normalize_prepared_line_start(prepared, cursor) == 0
        assert (cursor.segment_index, cursor.grapheme_index) == (0, 0)

        count, lines = _walk_lines(prepared, 40.0)
        assert count == 2
        assert [_line_tuple(line) for line in lines] == [
            (40.0, 0, 0, 1, 0),
            (40.0, 1, 0, 2, 0),
        ]
        assert count_prepared_lines(prepared, 80.0) == 1

    def test_soft_hyphen_drops_at_line_start_and_materializes_at_line_end(self) -> None:
        """The SH segment is invisible but its discretionary hyphen widens a
        line that ends right before it (16 + hyphen 6 = 22)."""
        prepared = _SYNTHETIC["soft-hyphen"]
        cursor = LineBreakCursor(1, 0)
        assert normalize_prepared_line_start(prepared, cursor) == 0
        assert (cursor.segment_index, cursor.grapheme_index) == (2, 0)

        count, lines = _walk_lines(prepared, 1000.0)
        assert count == 1
        assert [_line_tuple(line) for line in lines] == [(32.0, 0, 0, 3, 0)]  # 16 + 0 + 16

        count, lines = _walk_lines(prepared, 20.0)
        assert count == 2
        assert [_line_tuple(line) for line in lines] == [
            (22.0, 0, 0, 2, 0),  # 16 + pending discretionary hyphen 6
            (16.0, 2, 0, 3, 0),
        ]

    def test_hard_break_is_consumed_into_the_next_chunk(self) -> None:
        """The break segment folds into the previous line's range (consumedEnd)
        and a cursor left ON the break normalizes forward to the next chunk."""
        prepared = _SYNTHETIC["hard-break"]
        cursor = LineBreakCursor(1, 0)
        assert normalize_prepared_line_start(prepared, cursor) == 1
        assert (cursor.segment_index, cursor.grapheme_index) == (2, 0)

        count, lines = _walk_lines(prepared, 1000.0)
        assert count == 2
        assert [_line_tuple(line) for line in lines] == [
            (24.0, 0, 0, 2, 0),  # range includes the zero-width break segment
            (24.0, 2, 0, 3, 0),
        ]
        # Overfull: the break itself yields (no pending break ahead of it).
        assert count_prepared_lines(prepared, 16.0) == 2

    def test_empty_chunk_emits_a_zero_width_line(self) -> None:
        """A leading hard break (start == end chunk) still produces one line."""
        prepared = _SYNTHETIC["empty-chunk"]
        count, lines = _walk_lines(prepared, 1000.0)
        assert count == 2
        assert [_line_tuple(line) for line in lines] == [
            (0.0, 0, 0, 1, 0),
            (40.0, 1, 0, 2, 0),
        ]

    def test_tab_advance_remainder_epsilon_boundary(self) -> None:
        """Tab advance remainder epsilon boundary."""
        assert abs(40.0000005 % 40.0) <= 1e-6  # the chosen boundary: inside
        assert abs(40.000002 % 40.0) > 1e-6  # ...and outside

        count, lines = _walk_lines(_SYNTHETIC["tab-full-stop"], 1000.0)
        assert count == 1
        assert [_line_tuple(line) for line in lines] == [
            ((40.0000005 + 40.0) + 8.0, 0, 0, 3, 0)  # 40.0000005 -> next stop 80.0000005
        ]

        count, lines = _walk_lines(_SYNTHETIC["tab-partial"], 1000.0)
        assert count == 1
        partial = 40.000002 + (40.0 - (40.000002 % 40.0)) + 8.0
        assert [_line_tuple(line) for line in lines] == [(partial, 0, 0, 3, 0)]
        assert partial != (40.000002 + 40.0) + 8.0  # NOT a full stop

    def test_letter_spacing_paints_one_gap_per_grapheme_and_bounds_fit(self) -> None:
        """letter_spacing 2: line width = base + leading gaps + terminal gap,
        while the FIT calculation counts the terminal gap too."""
        prepared = _SYNTHETIC["letter-spacing"]
        count, lines = _walk_lines(prepared, 1000.0)
        assert count == 1
        # 10 + (2 leading + 10) + 2 terminal = 24
        assert [_line_tuple(line) for line in lines] == [(24.0, 0, 0, 2, 0)]

        # Fit: 10 + (2 + 10) = 22 fits at 22 but not at 21.9.
        assert count_prepared_lines(prepared, 22.0) == 1
        assert count_prepared_lines(prepared, 21.9) == 2
        _, tight_lines = _walk_lines(prepared, 21.9)
        assert [_line_tuple(line) for line in tight_lines] == [
            (12.0, 0, 0, 1, 0),  # 10 + terminal 2
            (12.0, 1, 0, 2, 0),
        ]


class TestOwnSyntheticCrossApi:
    """count == walk == raw, step adds up to walk, measure == walk, idempotency."""

    @pytest.mark.parametrize(("name", "prepared", "max_width"), _SYNTH_PARAMS, ids=_SYNTH_IDS)
    def test_count_walk_raw_step_measure_agree(
        self, name: str, prepared: PreparedLineBreakData, max_width: float
    ) -> None:
        count, lines = _walk_lines(prepared, max_width)
        count_raw, raw_lines = _walk_raw(prepared, max_width)
        assert count == count_raw == len(lines)
        assert count_prepared_lines(prepared, max_width) == count
        assert raw_lines == [_line_tuple(line) for line in lines]

        steps = _step_lines(prepared, max_width)
        assert len(steps) == len(lines)
        for i, (step, line) in enumerate(zip(steps, lines, strict=True)):
            width, segment_index, grapheme_index = step
            assert width == line.width, f"{name}@{max_width} line {i}: step width != walk width"
            assert segment_index == line.end_segment_index, f"{name}@{max_width} line {i}"
            assert grapheme_index == line.end_grapheme_index, f"{name}@{max_width} line {i}"

        stats = measure_prepared_line_geometry(prepared, max_width)
        assert stats.line_count == count
        assert stats.max_line_width == max((line.width for line in lines), default=0.0)

    @pytest.mark.parametrize(("name", "prepared", "max_width"), _SYNTH_PARAMS, ids=_SYNTH_IDS)
    def test_normalize_line_start_is_idempotent(
        self, name: str, prepared: PreparedLineBreakData, max_width: float
    ) -> None:
        """Every (i, 0) / (i, 1) cursor normalizes once and then never again."""
        del max_width  # shared param shape; normalization does not depend on width
        segment_count = len(prepared.widths)
        for segment_index in range(segment_count + 1):
            for grapheme_index in (0, 1):
                cursor = LineBreakCursor(segment_index, grapheme_index)
                first_chunk = normalize_prepared_line_start(prepared, cursor)
                first_after = (cursor.segment_index, cursor.grapheme_index)
                second_chunk = normalize_prepared_line_start(prepared, cursor)
                cursor_now = (cursor.segment_index, cursor.grapheme_index)
                where = f"{name} cursor {(segment_index, grapheme_index)}"
                assert second_chunk == first_chunk, where
                assert cursor_now == first_after
