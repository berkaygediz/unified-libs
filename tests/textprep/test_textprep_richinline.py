# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Sections consumed: ``richInline`` - 23 runs / 55 maxWidth walks / 98
fragments from the golden vector suite. Fragments compare
``itemIndex`` + ``text`` + ``gapBefore`` +
``occupiedWidth``; lines compare ``width`` + the ``end`` cursor. The
parametrized stats test re-derives every walk's line count and widest line
through ``measure_rich_inline_stats`` (a separate cursor-stepping path that
never materializes)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from unified_libs.textprep import set_measure_context
from unified_libs.textprep.layout_core import clear_cache
from unified_libs.textprep.line_break import LineBreakCursor
from unified_libs.textprep.measurement import get_measure_context
from unified_libs.textprep.rich_inline import (
    PreparedRichInline,
    RichInlineCursor,
    RichInlineFragmentRange,
    RichInlineItem,
    RichInlineLineRange,
    RichInlineStats,
    layout_next_rich_inline_line_range,
    materialize_rich_inline_line_range,
    measure_rich_inline_stats,
    prepare_rich_inline,
    walk_rich_inline_line_ranges,
)

_TESTS = Path(__file__).parent
GOLDEN = json.loads((_TESTS / "golden" / "textprep_golden.json").read_text(encoding="utf-8"))

#: The 23-run golden richInline table (see module docstring).
RUNS: list[dict] = GOLDEN["richInline"]

#: Deterministic shim font used by every golden run (size 16 -> 8px/grapheme).
FONT = "400 16px Carlito"

_WALK_PARAMS = [(run, walk) for run in RUNS for walk in run["walks"]]
_WALK_IDS = [f"{run['name']}@{walk['maxWidth']}" for run, walk in _WALK_PARAMS]


@pytest.fixture(autouse=True)
def pristine_layout_state() -> Iterator[None]:
    """Pin shared prepare state to the fresh-cache conditions the goldens ran under.

    Font-scoped metric caches, analysis/segmenter caches, and line-text
    caches persist across tests; the golden vector suite computes every walk
    with fresh caches, so clear everything ``prepare_*`` reads before and after
    each test (and pin the measure context like the measurement tests do)."""
    set_measure_context(None)
    get_measure_context().font = "16px sans-serif"
    clear_cache()
    yield
    set_measure_context(None)
    get_measure_context().font = "16px sans-serif"
    clear_cache()


def _item_from(raw: dict) -> RichInlineItem:
    """Item from."""
    return RichInlineItem(
        text=raw["text"],
        font=raw["font"],
        letter_spacing=raw.get("letterSpacing"),
        break_=raw.get("break"),
        extra_width=raw.get("extraWidth"),
    )


def _prepare(run: dict) -> PreparedRichInline:
    return prepare_rich_inline([_item_from(raw) for raw in run["items"]])


def _walk_dicts(
    flow: PreparedRichInline,
    max_width: float,
    start: RichInlineCursor | None = None,
) -> list[dict]:
    """Replicate the golden generator's walk loop, materializing every line.

    First call uses the default start cursor (like the generator), later
    calls resume from the previous line's range ``end``."""
    out: list[dict] = []
    cursor = start
    while True:
        line_range = (
            layout_next_rich_inline_line_range(flow, max_width)
            if cursor is None
            else layout_next_rich_inline_line_range(flow, max_width, cursor)
        )
        if line_range is None:
            return out
        line = materialize_rich_inline_line_range(flow, line_range)
        out.append(
            {
                "fragments": [
                    {
                        "itemIndex": fragment.item_index,
                        "text": fragment.text,
                        "gapBefore": fragment.gap_before,
                        "occupiedWidth": fragment.occupied_width,
                    }
                    for fragment in line.fragments
                ],
                "width": line.width,
                "end": {
                    "itemIndex": line.end.item_index,
                    "segmentIndex": line.end.segment_index,
                    "graphemeIndex": line.end.grapheme_index,
                },
            }
        )
        cursor = line_range.end
        assert len(out) < 1000  # a non-advancing cursor would loop forever


class TestGoldenRichInline:
    """Every golden run walked to completion, exact at line and fragment level."""

    def test_golden_section_shape(self) -> None:
        """Guard the golden table itself: 23 uniquely named runs, all with walks."""
        assert len(RUNS) == 23
        assert len({run["name"] for run in RUNS}) == 23
        assert all(run["walks"] for run in RUNS)

    @pytest.mark.parametrize(("run", "walk"), _WALK_PARAMS, ids=_WALK_IDS)
    def test_materialized_walk_matches_golden_exactly(
        self, run: dict, walk: dict
    ) -> None:
        flow = _prepare(run)
        got = _walk_dicts(flow, walk["maxWidth"])
        want = walk["lines"]
        assert len(got) == len(want), "line count mismatch"
        for index, (got_line, want_line) in enumerate(zip(got, want, strict=False)):
            # Dict equality: exact float == on widths/gaps, int JSON == int fields.
            assert got_line == want_line, (
                f"{run['name']}@{walk['maxWidth']} line {index}"
            )

    @pytest.mark.parametrize(("run", "walk"), _WALK_PARAMS, ids=_WALK_IDS)
    def test_measure_rich_inline_stats_matches_golden_walk(
        self, run: dict, walk: dict
    ) -> None:
        flow = _prepare(run)
        stats = measure_rich_inline_stats(flow, walk["maxWidth"])
        widths = [line["width"] for line in walk["lines"]]
        assert stats.line_count == len(widths)
        assert stats.max_line_width == max(widths, default=0.0)


class TestOwnBoundaryWhitespaceCollapse:

    def test_three_items_collapse_to_a_single_gap(self) -> None:
        flow = prepare_rich_inline(
            [
                RichInlineItem(text="a ", font=FONT),
                RichInlineItem(text="   ", font=FONT),
                RichInlineItem(text=" b", font=FONT),
            ]
        )
        # 'a' = 8px; ONE gap = natural("A A") - natural("AA") = 24 - 16 = 8px;
        # 'b' = 8px. The whitespace-only middle item never becomes a fragment.
        assert _walk_dicts(flow, 1000) == [
            {
                "fragments": [
                    {"itemIndex": 0, "text": "a", "gapBefore": 0.0, "occupiedWidth": 8.0},
                    {"itemIndex": 2, "text": "b", "gapBefore": 8.0, "occupiedWidth": 8.0},
                ],
                "width": 24.0,
                "end": {"itemIndex": 2, "segmentIndex": 0, "graphemeIndex": 0},
            }
        ]

    def test_four_items_still_collapse_to_a_single_gap(self) -> None:
        flow = prepare_rich_inline(
            [
                RichInlineItem(text="a ", font=FONT),
                RichInlineItem(text="", font=FONT),
                RichInlineItem(text="  ", font=FONT),
                RichInlineItem(text=" b", font=FONT),
            ]
        )
        lines = _walk_dicts(flow, 1000)
        assert len(lines) == 1
        assert [fragment["itemIndex"] for fragment in lines[0]["fragments"]] == [0, 3]
        # The pending gap was already 8px, so neither empty item re-added one.
        assert lines[0]["fragments"][1]["gapBefore"] == 8.0
        assert lines[0]["width"] == 24.0


class TestOwnCursorResume:
    """The walk resumes from any cursor, and never mutates the cursor it is given."""

    def test_resuming_from_a_mid_item_cursor_replays_the_remaining_lines(self) -> None:
        flow = prepare_rich_inline([RichInlineItem(text="hello world", font=FONT)])
        full = _walk_dicts(flow, 60)
        assert [line["width"] for line in full] == [40, 40]
        # Line 1 ends INSIDE item 0 (segment 2 starts 'world') - a mid-item cursor.
        assert full[0]["end"] == {
            "itemIndex": 0,
            "segmentIndex": 2,
            "graphemeIndex": 0,
        }
        start = RichInlineCursor(
            full[0]["end"]["itemIndex"],
            full[0]["end"]["segmentIndex"],
            full[0]["end"]["graphemeIndex"],
        )
        resumed = _walk_dicts(flow, 60, start=start)
        assert resumed == full[1:]
        # layoutNextRichInlineLineRange only READS start (it copies into a fresh end).
        assert (start.item_index, start.segment_index, start.grapheme_index) == (
            0,
            2,
            0,
        )

    def test_default_start_cursor_stays_pristine_across_calls(self) -> None:
        flow = prepare_rich_inline([RichInlineItem(text="hello world", font=FONT)])
        first = layout_next_rich_inline_line_range(flow, 60)
        second = layout_next_rich_inline_line_range(flow, 60)
        assert first is not None and second is not None
        assert first == second  # identical copies - the shared default was not consumed
        assert first is not second


class TestOwnAtomicItems:
    """Tests for TestOwnAtomicItems."""

    def test_atomic_item_wider_than_the_line_occupies_its_line_alone(self) -> None:
        # 'mention chip' = 12 chars * 8px = 96 > 50: the overflow guard only
        # fires when line_width > 0, so an atomic overhangs its own line.
        flow = prepare_rich_inline(
            [RichInlineItem(text="mention chip", font=FONT, break_="never")]
        )
        lines = _walk_dicts(flow, 50)
        assert len(lines) == 1
        assert lines[0]["width"] == 96.0
        assert lines[0]["fragments"][0]["text"] == "mention chip"

    def test_atomic_as_a_non_first_item_wraps_to_its_own_line(self) -> None:
        flow = prepare_rich_inline(
            [
                RichInlineItem(text="see ", font=FONT),
                RichInlineItem(text="chip", font=FONT, break_="never", extra_width=60),
            ]
        )
        lines = _walk_dicts(flow, 70)
        # 'see' = 24px takes line 1; the chip (4 * 8px text + 60px chrome = 92px)
        # cannot share it (break 'never' + line_width > 0), so it starts line 2
        # where its stored 8px boundary gap HANGS (fragment gap_before 0).
        shapes = [
            (
                line["width"],
                [(f["text"], f["gapBefore"], f["occupiedWidth"]) for f in line["fragments"]],
            )
            for line in lines
        ]
        assert shapes == [
            (24.0, [("see", 0.0, 24.0)]),
            (92.0, [("chip", 0.0, 92.0)]),
        ]
        assert [line["end"]["itemIndex"] for line in lines] == [1, 2]


class TestOwnLetterSpacing:
    """letterSpacing accumulates per grapheme plus a terminal gap on fit."""

    def test_letter_spacing_accumulates_internal_and_terminal_gaps(self) -> None:
        flow = prepare_rich_inline(
            [RichInlineItem(text="abcd", font=FONT, letter_spacing=4)]
        )
        # 4 graphemes * 8px = 32px ink + 3 internal gaps * 4px = 44px; the

        assert flow.items[0].natural_width == 48.0
        lines = _walk_dicts(flow, 40)
        # 40px holds 8+4+8+4+8 = 32px of run + 4px terminal = 36px ('abc');
        # 'd' wraps alone at 8 + 4 terminal = 12px.
        assert [(line["width"], line["fragments"][0]["text"]) for line in lines] == [
            (36.0, "abc"),
            (12.0, "d"),
        ]
        assert measure_rich_inline_stats(flow, 40).max_line_width == 36.0


class TestOwnExtraWidth:
    """extraWidth reserves chrome per item and can force the wrap before it."""

    def test_extra_width_reserves_chrome_and_can_wrap_before_the_item(self) -> None:
        flow = prepare_rich_inline(
            [
                RichInlineItem(text="ab", font=FONT),
                RichInlineItem(text="cd", font=FONT, extra_width=30),
            ]
        )
        lines = _walk_dicts(flow, 40)
        # 'ab' (16px) takes line 1; the next item's reserved 30px chrome exceeds
        # the 24px left, so it wraps; inside ITS line each grapheme costs 8px
        # text + 30px chrome (chrome is paid, never painted).
        assert [line["width"] for line in lines] == [16.0, 38.0, 38.0]
        assert [[f["text"] for f in line["fragments"]] for line in lines] == [
            ["ab"],
            ["c"],
            ["d"],
        ]
        assert [line["end"] for line in lines] == [
            {"itemIndex": 1, "segmentIndex": 0, "graphemeIndex": 0},
            {"itemIndex": 1, "segmentIndex": 0, "graphemeIndex": 1},
            {"itemIndex": 2, "segmentIndex": 0, "graphemeIndex": 0},
        ]


class TestOwnSingleLongWord:
    def test_single_long_word_breaks_at_grapheme_boundaries(self) -> None:
        # pre-measures grapheme advances (overflow-wrap: break-word):
        # 8px per char; the 50.005px fit limit holds 6 chars (48px), the 7th
        # would take 56px - so 20 chars split 6/6/6/2.
        flow = prepare_rich_inline(
            [RichInlineItem(text="supercalifragilistic", font=FONT)]
        )
        lines = _walk_dicts(flow, 50)
        assert [[f["text"] for f in line["fragments"]] for line in lines] == [
            ["superc"],
            ["alifra"],
            ["gilist"],
            ["ic"],
        ]
        assert [line["width"] for line in lines] == [48.0, 48.0, 48.0, 16.0]
        assert [line["end"] for line in lines] == [
            {"itemIndex": 0, "segmentIndex": 0, "graphemeIndex": 6},
            {"itemIndex": 0, "segmentIndex": 0, "graphemeIndex": 12},
            {"itemIndex": 0, "segmentIndex": 0, "graphemeIndex": 18},
            {"itemIndex": 1, "segmentIndex": 0, "graphemeIndex": 0},
        ]


class TestOwnEmptyFlow:
    def test_empty_and_whitespace_only_items_yield_no_lines(self) -> None:
        flow = prepare_rich_inline(
            [
                RichInlineItem(text="", font=FONT),
                RichInlineItem(text="   ", font=FONT),
                RichInlineItem(text="\t", font=FONT),
            ]
        )
        assert flow.items == ()
        assert _walk_dicts(flow, 1000) == []
        assert layout_next_rich_inline_line_range(flow, 1000) is None
        assert walk_rich_inline_line_ranges(flow, 1000, lambda _line: None) == 0
        assert measure_rich_inline_stats(flow, 1000) == RichInlineStats(0, 0.0)


class TestOwnWalkApis:
    """walk_rich_inline_line_ranges counts what it visits; materialize bridges it."""

    def test_walk_counts_and_visits_every_line(self) -> None:
        flow = prepare_rich_inline([RichInlineItem(text="hello world", font=FONT)])
        seen: list[RichInlineLineRange] = []
        count = walk_rich_inline_line_ranges(flow, 60, seen.append)
        assert count == 2 == len(seen)
        assert [line.width for line in seen] == [40.0, 40.0]
        materialized = [materialize_rich_inline_line_range(flow, line) for line in seen]
        assert [line.width for line in materialized] == [40.0, 40.0]
        # The trailing space paints 0px but stays in the fragment text.
        assert [fragment.text for fragment in materialized[0].fragments] == ["hello "]
        assert [fragment.text for fragment in materialized[1].fragments] == ["world"]


class TestMaterializeMissingItem:
    @pytest.mark.parametrize("item_index", [0, -1, 7])
    def test_materialize_raises_when_the_fragment_source_is_missing(
        self, item_index: int
    ) -> None:
        flow = PreparedRichInline(items=(), items_by_source_item_index=())
        line = RichInlineLineRange(
            fragments=[
                RichInlineFragmentRange(
                    item_index=item_index,
                    gap_before=0.0,
                    occupied_width=8.0,
                    start=LineBreakCursor(0, 0),
                    end=LineBreakCursor(0, 0),
                )
            ],
            width=8.0,
            end=RichInlineCursor(0, 0, 0),
        )
        with pytest.raises(
            ValueError, match="Missing rich-text inline item for fragment"
        ):
            materialize_rich_inline_line_range(flow, line)
