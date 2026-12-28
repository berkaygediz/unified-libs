# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Sections consumed from the golden vector suite:

- ``preparedCases`` (22 cases): every parallel array plus the case-level ``segments`` of
``prepare_with_segments`` - font ``400 16px Carlito`` with each case's ``whiteSpace`` /
``wordBreak`` / ``letterSpacing`` options; - those 22 cases' 84 ``results`` (one per
maxWidth): ``count``/``lines``/ ``measure`` against ``layout``, ``layout_with_lines``,
``walk_line_ranges``, ``measure_line_stats``, and the ``layout_next_line`` /
``layout_next_line_range`` cursor sequence (materialized line == materialized range,
"""

from __future__ import annotations

import gc
import json
import weakref
from collections.abc import Iterator
from pathlib import Path

import pytest

from unified_libs.textprep import set_measure_context
from unified_libs.textprep.layout_core import (
    LayoutCursor,
    LayoutLineRange,
    PreparedTextWithSegments,
    PrepareOptions,
    clear_cache,
    layout,
    layout_next_line,
    layout_next_line_range,
    layout_with_lines,
    materialize_line_range,
    measure_line_stats,
    measure_natural_width,
    prepare,
    prepare_with_segments,
    set_locale,
    walk_line_ranges,
)
from unified_libs.textprep.line_break import LineBreakCursor
from unified_libs.textprep.line_text import get_line_text_cache
from unified_libs.textprep.measurement import get_measure_context

_TESTS = Path(__file__).parent
GOLDEN = json.loads((_TESTS / "golden" / "linebreak_cases.json").read_text(encoding="utf-8"))

#: The 22 golden prepare dumps.
CASES: list[dict] = GOLDEN["preparedCases"]
#: 84 per-maxWidth walk/count/measure golden observations.
_RESULTS = [(case, result) for case in CASES for result in case["results"]]
_RESULT_IDS = [f"{case['name']}@{result['maxWidth']}" for case, result in _RESULTS]
#: The 8 golden range→text cases with 106 probes.
TEXT_CASES: list[dict] = GOLDEN["lineText"]
_PROBES = [
    (case, index, probe)
    for case in TEXT_CASES
    for index, probe in enumerate(case["probes"])
]
_PROBE_IDS = [f"{case['name']}#{index}" for case, index, _probe in _PROBES]

#: Deterministic shim font used by the golden vector suite (16px -> 8px/grapheme).
FONT = "400 16px Carlito"

#: Arbitrary non-integral line height: ``height == line_count * line_height``
#: must hold exactly for any value.
_LINE_HEIGHT = 12.5


@pytest.fixture(autouse=True)
def pristine_layout_state() -> Iterator[None]:
    """Pin shared prepare state to the fresh-cache conditions the goldens ran under.

    Font-scoped metric caches, analysis/segmenter caches, and line-text
    caches persist across tests; the ``preparedCases`` dumps were computed
    with empty caches in a a fresh process, so clear everything
    ``prepare*`` reads before and after each test (and pin the measure
    context like the measurement tests do)."""
    set_measure_context(None)
    get_measure_context().font = "16px sans-serif"
    clear_cache()
    yield
    set_measure_context(None)
    get_measure_context().font = "16px sans-serif"
    clear_cache()


def _options(case: dict) -> PrepareOptions | None:
    """Options."""
    raw = case.get("options") or {}
    if not raw:
        return None
    return PrepareOptions(
        white_space=raw.get("whiteSpace"),
        word_break=raw.get("wordBreak"),
        letter_spacing=raw.get("letterSpacing"),
    )


def _prepare(case: dict) -> PreparedTextWithSegments:
    return prepare_with_segments(case["text"], FONT, _options(case))


class TestGoldenPrepare:
    """Tests for TestGoldenPrepare."""

    @pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
    def test_prepare_with_segments_matches_golden_arrays(self, case: dict) -> None:
        prepared = _prepare(case)
        want = case["prepared"]

        # Float arrays: JSON ints compare equal to the exact same Python floats.
        assert [float(w) for w in prepared.widths] == [float(w) for w in want["widths"]]
        assert [float(w) for w in prepared.line_end_fit_advances] == [
            float(w) for w in want["lineEndFitAdvances"]
        ]
        assert [float(w) for w in prepared.line_end_paint_advances] == [
            float(w) for w in want["lineEndPaintAdvances"]
        ]
        # Parallel metadata arrays.
        assert list(prepared.kinds) == list(want["kinds"])
        assert prepared.simple_line_walk_fast_path is want["simpleLineWalkFastPath"]
        assert list(prepared.spacing_grapheme_counts) == list(
            want["spacingGraphemeCounts"]
        )
        assert list(prepared.segments) == list(case["segments"])
        # Scalars.
        assert float(prepared.letter_spacing) == float(want["letterSpacing"])
        assert float(prepared.discretionary_hyphen_width) == float(
            want["discretionaryHyphenWidth"]
        )
        assert float(prepared.tab_stop_advance) == float(want["tabStopAdvance"])
        # breakableFitAdvances: list[list[float] | None], elementwise.
        got_breakable = prepared.breakable_fit_advances
        want_breakable = want["breakableFitAdvances"]
        assert len(got_breakable) == len(want_breakable)
        for got_inner, want_inner in zip(got_breakable, want_breakable, strict=False):
            if want_inner is None:
                assert got_inner is None
            else:
                assert got_inner is not None
                assert [float(w) for w in got_inner] == [float(w) for w in want_inner]
        # Chunks: {startSegmentIndex, endSegmentIndex, consumedEndSegmentIndex}.
        assert [
            {
                "startSegmentIndex": chunk.start_segment_index,
                "endSegmentIndex": chunk.end_segment_index,
                "consumedEndSegmentIndex": chunk.consumed_end_segment_index,
            }
            for chunk in prepared.chunks
        ] == want["chunks"]


class TestGoldenLayoutApi:
    """Every layout entry point reproduces the golden walk observations."""

    @pytest.mark.parametrize(("case", "result"), _RESULTS, ids=_RESULT_IDS)
    def test_layout_entry_points_all_reproduce_golden_walk(
        self, case: dict, result: dict
    ) -> None:
        prepared = _prepare(case)
        max_width = result["maxWidth"]
        want_count = result["count"]
        want_lines = result["lines"]

        # layout() - resize hot path: count + height only.
        counted = layout(prepared, max_width, _LINE_HEIGHT)
        assert counted.line_count == want_count
        assert counted.height == want_count * _LINE_HEIGHT

        # layout_with_lines() - the materialized walk.
        with_lines = layout_with_lines(prepared, max_width, _LINE_HEIGHT)
        assert with_lines.line_count == want_count
        assert with_lines.height == want_count * _LINE_HEIGHT
        assert len(with_lines.lines) == len(want_lines)

        # walk_line_ranges() - the cursor-only counterpart, same ranges.
        ranges: list[LayoutLineRange] = []
        range_count = walk_line_ranges(prepared, max_width, ranges.append)
        assert range_count == want_count == len(ranges)

        # measure_line_stats() - count + widest line.
        stats = measure_line_stats(prepared, max_width)
        assert stats.line_count == result["measure"]["lineCount"]
        assert stats.max_line_width == result["measure"]["maxLineWidth"]

        # layoutNextLine* - the cursor-driven sequence against the golden walk.
        cursor = LayoutCursor(0, 0)
        visited = 0
        while True:
            line = layout_next_line(prepared, cursor, max_width)
            line_range = layout_next_line_range(prepared, cursor, max_width)
            if line is None:
                assert line_range is None
                break
            assert line_range is not None
            assert visited < len(want_lines), "walked past the golden line count"
            want = want_lines[visited]
            assert line.width == want["width"]
            assert (line.start.segment_index, line.start.grapheme_index) == (
                want["startSegmentIndex"],
                want["startGraphemeIndex"],
            )
            assert (line.end.segment_index, line.end.grapheme_index) == (
                want["endSegmentIndex"],
                want["endGraphemeIndex"],
            )
            # The range variant is cursor-identical and materializes to the

            assert line_range.width == line.width
            assert line_range.start == line.start
            assert line_range.end == line.end
            assert materialize_line_range(prepared, line_range) == line
            # Both batch walkers agree line-for-line with the cursor sequence.
            assert with_lines.lines[visited] == line
            assert ranges[visited].width == line.width
            assert ranges[visited].start == line.start
            assert ranges[visited].end == line.end
            cursor = line.end
            visited += 1
        assert visited == len(want_lines)


class TestGoldenLineText:
    """line_text probes: materialize_line_range text + walk@W layout line ranges."""

    @pytest.mark.parametrize(
        "case", TEXT_CASES, ids=[case["name"] for case in TEXT_CASES]
    )
    def test_prepare_segments_and_kinds_match_case_dump(self, case: dict) -> None:
        prepared = _prepare(case)
        assert list(prepared.segments) == list(case["segments"])
        assert list(prepared.kinds) == list(case["kinds"])

    @pytest.mark.parametrize(("case", "index", "probe"), _PROBES, ids=_PROBE_IDS)
    def test_materialize_line_range_rebuilds_probe_text(
        self, case: dict, index: int, probe: dict
    ) -> None:
        del index  # only used for the parametrize id
        prepared = _prepare(case)
        start_segment, start_grapheme, end_segment, end_grapheme = probe["range"]
        line = LayoutLineRange(
            width=0.0,
            start=LayoutCursor(start_segment, start_grapheme),
            end=LayoutCursor(end_segment, end_grapheme),
        )
        assert materialize_line_range(prepared, line).text == probe["text"]

    @pytest.mark.parametrize(
        "case", TEXT_CASES, ids=[case["name"] for case in TEXT_CASES]
    )
    def test_walk_probe_ranges_match_layout_lines(self, case: dict) -> None:
        """walk@W probes are the complete sequential line walk at W."""
        prepared = _prepare(case)
        groups: dict[str, list[dict]] = {}
        for probe in case["probes"]:
            if probe["src"].startswith("walk@"):
                groups.setdefault(probe["src"], []).append(probe)
        assert groups, f"{case['name']}: no walk probes"
        for src, probes in groups.items():
            max_width = int(src.split("@", 1)[1])
            lines = layout_with_lines(prepared, max_width, _LINE_HEIGHT).lines
            assert len(lines) == len(probes), f"{case['name']} {src}: probe count"
            for line, probe in zip(lines, probes, strict=False):
                assert (line.start.segment_index, line.start.grapheme_index) == tuple(
                    probe["range"][:2]
                ), f"{case['name']} {src} start"
                assert (line.end.segment_index, line.end.grapheme_index) == tuple(
                    probe["range"][2:]
                ), f"{case['name']} {src} end"
                assert line.text == probe["text"], f"{case['name']} {src} text"


class TestOwnPrepareShape:
    """Tests for TestOwnPrepareShape."""

    @pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
    def test_prepare_omits_segments_and_matches_the_rich_variant(
        self, case: dict
    ) -> None:
        plain = prepare(case["text"], FONT, _options(case))
        rich = _prepare(case)

        assert not hasattr(plain, "segments")
        assert plain.widths == rich.widths
        assert list(plain.kinds) == list(rich.kinds)
        assert plain.chunks == rich.chunks
        assert plain.seg_levels == rich.seg_levels
        assert plain.breakable_fit_advances == rich.breakable_fit_advances

    def test_letter_spacing_option_flows_into_measurement(self) -> None:
        prepared = prepare_with_segments(
            "abcd", FONT, PrepareOptions(letter_spacing=4)
        )
        # 4 graphemes * 8px + 3 internal gaps * 4px = 44px of ink; the fit

        # paint stays at 44px; every grapheme renders with spacing.
        assert prepared.widths == [44.0]
        assert prepared.line_end_fit_advances == [48.0]
        assert prepared.line_end_paint_advances == [44.0]
        assert prepared.spacing_grapheme_counts == [4]
        assert prepared.letter_spacing == 4

    def test_white_space_option_flows_into_analysis(self) -> None:
        # white-space: normal collapses '\n' into a space (one 24px line);
        # pre-wrap keeps it as a hard break (two forced 8px lines - the
        # widest forced line is what measure_natural_width returns).
        collapsed = prepare_with_segments("a\nb", FONT)
        assert list(collapsed.kinds) == ["text", "space", "text"]
        assert measure_natural_width(collapsed) == 24.0
        preserved = prepare_with_segments(
            "a\nb", FONT, PrepareOptions(white_space="pre-wrap")
        )
        assert list(preserved.kinds) == ["text", "hard-break", "text"]
        assert measure_natural_width(preserved) == 8.0

    def test_empty_text_prepares_empty_structures(self) -> None:
        plain = prepare("", FONT)
        rich = prepare_with_segments("", FONT)
        assert not hasattr(plain, "segments")
        for prepared in (plain, rich):
            assert prepared.widths == []
            assert list(prepared.kinds) == []
            assert prepared.chunks == []
            assert prepared.simple_line_walk_fast_path is True
            assert prepared.letter_spacing == 0  
            assert prepared.seg_levels is None
        assert measure_natural_width(rich) == 0.0
        assert layout(rich, 60.0, _LINE_HEIGHT).line_count == 0
        assert layout_with_lines(rich, 60.0, _LINE_HEIGHT).lines == []
        assert walk_line_ranges(rich, 60.0, lambda _line: None) == 0
        assert measure_line_stats(rich, 60.0).line_count == 0
        assert layout_next_line(rich, LayoutCursor(0, 0), 60.0) is None


class TestOwnSegLevelsMetadata:
    """returns None when the text holds no RTL-relevant content."""

    def test_prepare_returns_none_and_rich_variant_follows_bidi(self) -> None:
        assert prepare("hello world", FONT).seg_levels is None
        assert prepare_with_segments("hello", FONT).seg_levels is None
        hebrew = prepare_with_segments("שלום hello", FONT)
        levels = hebrew.seg_levels
        assert levels is not None
        assert len(levels) == len(hebrew.segments)
        # First strong character is RTL -> paragraph base level 1 (Bidi Rule).
        assert levels[0] == 1


class TestOwnMeasureNaturalWidth:
    def test_collapsed_space_components(self) -> None:
        # The collapsed-boundary gap rich_inline measures is exactly
        # naturalWidth("A A") - naturalWidth("AA") = 24 - 16 = 8px.
        assert measure_natural_width(prepare_with_segments("A A", FONT)) == 24.0
        assert measure_natural_width(prepare_with_segments("AA", FONT)) == 16.0

    def test_single_grapheme_and_hard_break_lines(self) -> None:
        assert measure_natural_width(prepare_with_segments("a", FONT)) == 8.0
        # pre-wrap: '\n' forces its own line, so 'a\\nb' never sums to 16.
        with_break = prepare_with_segments(
            "a\nb", FONT, PrepareOptions(white_space="pre-wrap")
        )
        assert measure_natural_width(with_break) == 8.0


class TestOwnLineTextCacheIdentity:
    """Tests for TestOwnLineTextCacheIdentity."""

    def test_cache_is_stable_per_object_and_dies_with_it(self) -> None:
        prepared = prepare_with_segments("hello", FONT)
        first = get_line_text_cache(prepared)
        assert get_line_text_cache(prepared) is first  # stable per object
        twin = prepare_with_segments("hello", FONT)
        assert get_line_text_cache(twin) is not first  # identity, not value, keys it
        reference = weakref.ref(prepared)
        del prepared, first
        gc.collect()
        assert reference() is None  # nothing keeps the entry's key alive
        del twin


class TestOwnCachesAndLocale:
    def test_clear_cache_rebuilds_identical_preparation(self) -> None:
        first = prepare_with_segments("hello 世界", FONT)
        clear_cache()
        second = prepare_with_segments("hello 世界", FONT)
        assert list(second.segments) == list(first.segments)
        assert list(second.widths) == list(first.widths)
        assert list(second.kinds) == list(first.kinds)
        assert second.chunks == first.chunks

    def test_set_locale_none_keeps_deterministic_widths(self) -> None:
        set_locale(None)
        prepared = prepare_with_segments("hello", FONT)
        assert measure_natural_width(prepared) == 40.0  # 5 chars * 8px


class TestOwnTypeAliases:
    def test_layout_cursor_aliases_the_line_break_cursor(self) -> None:
        """Layout cursor aliases the line break cursor."""
        assert LayoutCursor is LineBreakCursor


class TestOwnOverflowGraphemeBreaks:
    """The engine flag wraps OOXML's over-long dot fills.

    The default preparation earns breakable advances only for word-like runs,
    so a form's 255x U+2026 fill stays one atomic run, segment and overflows
    the canvas (measured on one private example file). OOXML wraps any over-long
    unbroken run at a character boundary; the engine opts in via
    ``overflow_grapheme_breaks`` while the default prepare path stays exact.
    """

    def test_a_default_prepare_keeps_a_punctuation_run_atomic(self) -> None:
        prepared = prepare_with_segments("\u2026" * 255, FONT, None)
        assert prepared.breakable_fit_advances[0] is None

    def test_the_engine_flag_splits_an_oversized_run_within_the_line(self) -> None:
        prepared = prepare_with_segments(
            "\u2026" * 255, FONT, PrepareOptions(overflow_grapheme_breaks=True)
        )
        assert prepared.breakable_fit_advances[0] is not None
        half = prepared.widths[0] / 2
        stats = measure_line_stats(prepared, half)
        assert stats.line_count >= 2
        assert stats.max_line_width <= half + 1e-6
