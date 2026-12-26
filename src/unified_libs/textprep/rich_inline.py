# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Rich-text inline flow with normalized whitespace."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from .analysis import WhiteSpaceMode
from .layout_core import (
    LayoutCursor,
    PreparedTextWithSegments,
    PrepareOptions,
    _register_cache_clear_hook,
    measure_natural_width,
    prepare_with_segments,
)
from .line_break import LineBreakCursor, step_prepared_line_geometry
from .line_text import build_line_text_from_range, get_line_text_cache
from .measurement import get_engine_profile

__all__ = [
    "PreparedRichInline",
    "PreparedRichInlineItem",
    "RichInlineBreakMode",
    "RichInlineCursor",
    "RichInlineFragment",
    "RichInlineFragmentRange",
    "RichInlineItem",
    "RichInlineLine",
    "RichInlineLineRange",
    "RichInlineStats",
    "layout_next_rich_inline_line_range",
    "materialize_rich_inline_line_range",
    "measure_rich_inline_stats",
    "prepare_rich_inline",
    "walk_rich_inline_line_ranges",
]

RichInlineBreakMode = Literal["normal", "never"]

_COLLAPSIBLE_BOUNDARY_RE = re.compile(r"[ \t\n\f\r]+")
_LEADING_COLLAPSIBLE_BOUNDARY_RE = re.compile(r"^[ \t\n\f\r]+")
_TRAILING_COLLAPSIBLE_BOUNDARY_RE = re.compile(r"[ \t\n\f\r]+$")


@dataclass(frozen=True, slots=True)
class RichInlineItem:
    """One inline item: raw text, font, optional spacing, and break style."""

    # Raw author text, including any leading/trailing collapsible spaces.
    text: str
    # Canvas font shorthand would prepare and measure this item.
    font: str
    letter_spacing: float | None = None
    # ``"never"`` keeps the item atomic, like a pill or mention chip.
    break_: RichInlineBreakMode | None = None
    # Caller-owned horizontal chrome, e.g. padding + border width.
    extra_width: float | None = None


@dataclass(slots=True)
class RichInlineCursor:
    """Cursor into the prepared rich-inline item/segment/grapheme arrays."""

    item_index: int
    segment_index: int
    grapheme_index: int


@dataclass(frozen=True, slots=True)
class RichInlineFragment:
    """Materialized text fragment of one rich-inline item on a line."""

    # Index into the original RichInlineItem array.
    item_index: int
    # Text slice for this fragment.
    text: str
    # Collapsed inter-item gap paid before this fragment on this line.
    gap_before: float
    # Text width plus the item's extraWidth contribution.
    occupied_width: float
    # Start cursor within the item's prepared text.
    start: LayoutCursor
    # End cursor within the item's prepared text.
    end: LayoutCursor


@dataclass(frozen=True, slots=True)
class RichInlineFragmentRange:
    """Cursor-only fragment range before text materialization."""

    # Index into the original RichInlineItem array.
    item_index: int
    # Collapsed inter-item gap paid before this fragment on this line.
    gap_before: float
    # Text width plus the item's extraWidth contribution.
    occupied_width: float
    # Start cursor within the item's prepared text.
    start: LayoutCursor
    # End cursor within the item's prepared text.
    end: LayoutCursor


@dataclass(frozen=True, slots=True)
class RichInlineLine:
    """A materialized line of rich-inline fragments."""

    fragments: list[RichInlineFragment]
    width: float
    end: RichInlineCursor


@dataclass(frozen=True, slots=True)
class RichInlineLineRange:
    """A line of rich-inline fragment ranges before materialization."""

    fragments: list[RichInlineFragmentRange]
    width: float
    end: RichInlineCursor


@dataclass(frozen=True, slots=True)
class RichInlineStats:
    """Aggregate line count and maximum painted line width."""

    line_count: int
    max_line_width: float


@dataclass(frozen=True, slots=True)
class PreparedRichInlineItem:
    """One measured rich-inline item ready for line flow."""

    break_: RichInlineBreakMode
    end_grapheme_index: int
    end_segment_index: int
    extra_width: float
    gap_before: float
    natural_width: float
    prepared: PreparedTextWithSegments
    source_item_index: int


@dataclass(frozen=True, slots=True)
class PreparedRichInline:
    """Measured rich-inline items plus the source-index lookup used to
    materialize fragments. Holes (skipped or whitespace-only source items)
    are ``None`` in ``items_by_source_item_index``.
    """

    items: tuple[PreparedRichInlineItem, ...]
    items_by_source_item_index: tuple[PreparedRichInlineItem | None, ...]


_EMPTY_LAYOUT_CURSOR: LayoutCursor = LayoutCursor(0, 0)
_RICH_INLINE_START_CURSOR = RichInlineCursor(item_index=0, segment_index=0, grapheme_index=0)


def _clone_cursor(cursor: LayoutCursor | RichInlineCursor) -> LayoutCursor:
    return LayoutCursor(cursor.segment_index, cursor.grapheme_index)


def _is_line_start_cursor(cursor: LayoutCursor | RichInlineCursor) -> bool:
    return cursor.segment_index == 0 and cursor.grapheme_index == 0


# Module-level and bounded: a schema document (ODF, OOXML) repeats the
# same handful of fonts thousands of times, and every ``prepare_rich_inline``
# call would throw its memo away, so each one re-prepared "A A" / "AA".
_COLLAPSED_CACHE_MAX = 1024
_collapsed_space_width_cache: dict[str, float] = {}
_register_cache_clear_hook(_collapsed_space_width_cache.clear)


def _get_collapsed_space_width(
    font: str,
    letter_spacing: float,
    cache: dict[str, float],
) -> float:
    """
    Measures the width ONE collapsed boundary space occupies: the natural
    width difference between ``"A A"`` (with its space) and ``"AA"`` (the
    same two graphemes glued), per font + letter-spacing.
    """
    cache_key = f"{font}\x00{letter_spacing}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    options = None if letter_spacing == 0 else PrepareOptions(letter_spacing=letter_spacing)
    joined_width = measure_natural_width(prepare_with_segments("A A", font, options))
    compact_width = measure_natural_width(prepare_with_segments("AA", font, options))
    collapsed_width = max(0, joined_width - compact_width)
    if len(cache) >= _COLLAPSED_CACHE_MAX:
        cache.clear()
    cache[cache_key] = collapsed_width
    return collapsed_width


@dataclass(frozen=True, slots=True)
class _WholeItemLine:

    end_segment_index: int
    end_grapheme_index: int
    width: float


def _prepare_whole_item_line(prepared: PreparedTextWithSegments) -> _WholeItemLine | None:
    if len(prepared.widths) == 0:
        return None
    return _WholeItemLine(
        end_segment_index=len(prepared.widths),
        end_grapheme_index=0,
        width=measure_natural_width(prepared),
    )


_RichInlineFragmentCollector = Callable[
    [PreparedRichInlineItem, float, float, LayoutCursor, LayoutCursor],
    None,
]


def _empty_prepared(font: str) -> PreparedTextWithSegments:
    hit = _EMPTY_PREPARED_CACHE.get(font)
    if hit is None:
        hit = prepare_with_segments("", font)
        if len(_EMPTY_PREPARED_CACHE) >= 64:
            _EMPTY_PREPARED_CACHE.clear()
        _EMPTY_PREPARED_CACHE[font] = hit
    return hit


_EMPTY_PREPARED_CACHE: dict[str, PreparedTextWithSegments] = {}


def _ends_inside_first_segment(segment_index: int, grapheme_index: int) -> bool:
    return segment_index == 0 and grapheme_index > 0


def prepare_rich_inline(
    items: Sequence[RichInlineItem],
    white_space: WhiteSpaceMode | None = None,
    *,
    word_line_break_exceptions: bool = False,
) -> PreparedRichInline:
    prepared_items: list[PreparedRichInlineItem] = []
    items_by_source_item_index: list[PreparedRichInlineItem | None] = [None] * len(items)
    collapsed_space_width_cache: dict[str, float] = _collapsed_space_width_cache
    pending_gap_width = 0.0

    for index, item in enumerate(items):
        letter_spacing = item.letter_spacing if item.letter_spacing is not None else 0
        # The sub calls already answer both "was there leading/trailing
        # whitespace" questions: a no-match sub returns the string unchanged,
        # so an identity-fast content compare flags the trim (saves one search
        # per item over the previous search+sub pair).
        after_lead = _LEADING_COLLAPSIBLE_BOUNDARY_RE.sub("", item.text, count=1)
        trimmed_text = _TRAILING_COLLAPSIBLE_BOUNDARY_RE.sub("", after_lead, count=1)
        has_leading_whitespace = after_lead != item.text
        has_trailing_whitespace = trimmed_text != after_lead

        # Ruby annotations ride an empty run: keep the item atomic and reserve
        # the measured base advance, so layout/paint can place the annotation.
        if not trimmed_text and item.break_ == "never" and item.extra_width:
            prepared_items.append(
                PreparedRichInlineItem(
                    break_="never",
                    end_grapheme_index=0,
                    end_segment_index=0,
                    extra_width=item.extra_width,
                    gap_before=0.0,
                    natural_width=0.0,
                    prepared=_empty_prepared(item.font),
                    source_item_index=index,
                )
            )
            items_by_source_item_index[index] = prepared_items[-1]
            continue
        # The trimmed text is empty (UTF-16 emptiness).
        if not trimmed_text:
            if _COLLAPSIBLE_BOUNDARY_RE.search(item.text) is not None and pending_gap_width == 0:
                pending_gap_width = _get_collapsed_space_width(
                    item.font, letter_spacing, collapsed_space_width_cache
                )
            continue

        gap_before = (
            pending_gap_width
            if pending_gap_width > 0
            else (
                _get_collapsed_space_width(item.font, letter_spacing, collapsed_space_width_cache)
                if has_leading_whitespace
                else 0.0
            )
        )
        prepared = prepare_with_segments(
            trimmed_text,
            item.font,
            PrepareOptions(
                white_space=white_space,
                letter_spacing=letter_spacing if letter_spacing != 0 else None,
                # OOXML wraps over-long punctuation runs (dot fills); the
                # vendored word-like gate would leave them atomic.
                overflow_grapheme_breaks=True,
                # Engine path opts in: trailing preserved-space hangs (0
                # paint advance) like OOXML, matching the blessed renders.
                hang_preserved_space_paint=True,
                word_line_break_exceptions=word_line_break_exceptions,
            ),
        )
        whole_line = _prepare_whole_item_line(prepared)
        if whole_line is None:
            pending_gap_width = (
                _get_collapsed_space_width(item.font, letter_spacing, collapsed_space_width_cache)
                if has_trailing_whitespace
                else 0.0
            )
            continue

        prepared_item = PreparedRichInlineItem(
            break_=item.break_ if item.break_ is not None else "normal",
            end_grapheme_index=whole_line.end_grapheme_index,
            end_segment_index=whole_line.end_segment_index,
            extra_width=item.extra_width if item.extra_width is not None else 0.0,
            gap_before=gap_before,
            natural_width=whole_line.width,
            prepared=prepared,
            source_item_index=index,
        )
        prepared_items.append(prepared_item)
        items_by_source_item_index[index] = prepared_item

        pending_gap_width = (
            _get_collapsed_space_width(item.font, letter_spacing, collapsed_space_width_cache)
            if has_trailing_whitespace
            else 0.0
        )

    return PreparedRichInline(
        items=tuple(prepared_items),
        items_by_source_item_index=tuple(items_by_source_item_index),
    )


def _step_rich_inline_line(
    flow: PreparedRichInline,
    max_width: float,
    cursor: RichInlineCursor,
    collect_fragment: _RichInlineFragmentCollector | None = None,
    *,
    hyphenation_zone: float | None = None,
    allow_soft_hyphen: bool = True,
) -> float | None:
    """Fills ONE line starting at ``cursor``,
    collecting fragments when a collector is given. Returns the line width,
    or ``None`` when there is nothing left to lay out."""
    if len(flow.items) == 0 or cursor.item_index >= len(flow.items):
        return None

    # Same tolerance the step walker uses (``fit_limit = max_width + eps``):
    # profile default, upgraded to the per-clone override when larger.
    base_fit_epsilon = get_engine_profile().line_fit_epsilon

    safe_width = max(1, max_width)
    line_width = 0.0
    remaining_width = safe_width
    item_index = cursor.item_index
    forced_line_break = False

    # `lineLoop:` - every `break lineLoop` is a bare `break` here (no
    # nested loops exist inside the body).
    while item_index < len(flow.items):
        item = flow.items[item_index]
        if (
            not _is_line_start_cursor(cursor)
            and cursor.segment_index == item.end_segment_index
            and cursor.grapheme_index == item.end_grapheme_index
        ):
            # Previous line already consumed this whole item - move on.
            item_index += 1
            cursor.segment_index = 0
            cursor.grapheme_index = 0
            continue

        # Whitespace that HANGS (line_width 0 at line start) never pays a gap.
        gap_before = 0.0 if line_width == 0 else item.gap_before
        at_item_start = _is_line_start_cursor(cursor)

        if item.break_ == "never":
            # Atomic item: placed whole at an item boundary and never split;
            # wraps before itself when it cannot fit after existing content.
            if not at_item_start:
                item_index += 1
                cursor.segment_index = 0
                cursor.grapheme_index = 0
                continue

            occupied_width = item.natural_width + item.extra_width
            total_width = gap_before + occupied_width
            if line_width > 0 and total_width > remaining_width:
                break

            if collect_fragment is not None:
                collect_fragment(
                    item,
                    gap_before,
                    occupied_width,
                    _clone_cursor(_EMPTY_LAYOUT_CURSOR),
                    LayoutCursor(item.end_segment_index, item.end_grapheme_index),
                )
            line_width += total_width
            remaining_width = max(0, safe_width - line_width)
            item_index += 1
            cursor.segment_index = 0
            cursor.grapheme_index = 0
            continue

        reserved_width = gap_before + item.extra_width
        if line_width > 0 and reserved_width >= remaining_width:
            break

        if (
            at_item_start
            and len(item.prepared.chunks) <= 1
            and not any(kind == "hard-break" for kind in item.prepared.kinds)
        ):
            # Whole-item fast path: the item (plus its chrome) fits as-is.
            total_width = reserved_width + item.natural_width
            if total_width <= remaining_width:
                if collect_fragment is not None:
                    collect_fragment(
                        item,
                        gap_before,
                        item.natural_width + item.extra_width,
                        _clone_cursor(_EMPTY_LAYOUT_CURSOR),
                        LayoutCursor(item.end_segment_index, item.end_grapheme_index),
                    )
                line_width += total_width
                remaining_width = max(0, safe_width - line_width)
                item_index += 1
                cursor.segment_index = 0
                cursor.grapheme_index = 0
                continue

        available_width = max(1, remaining_width - reserved_width)
        line_end: LineBreakCursor = LineBreakCursor(cursor.segment_index, cursor.grapheme_index)
        item_allow_hyphen = allow_soft_hyphen and not (
            line_width > 0
            and hyphenation_zone is not None
            and hyphenation_zone > 0
            and remaining_width <= hyphenation_zone
        )
        line_width_for_item = step_prepared_line_geometry(
            item.prepared,
            line_end,
            available_width,
            hyphenation_zone=hyphenation_zone,
            allow_soft_hyphen=item_allow_hyphen,
        )
        if line_width_for_item is None:
            item_index += 1
            cursor.segment_index = 0
            cursor.grapheme_index = 0
            continue
        consumed_hard_break = any(
            kind == "hard-break"
            for kind in item.prepared.kinds[cursor.segment_index : line_end.segment_index]
        )
        forced_line_break = forced_line_break or consumed_hard_break
        if (
            cursor.segment_index == line_end.segment_index
            and cursor.grapheme_index == line_end.grapheme_index
        ):
            # No progress inside this item - skip it rather than loop forever.
            item_index += 1
            cursor.segment_index = 0
            cursor.grapheme_index = 0
            continue

        item_occupied_width = line_width_for_item + item.extra_width
        line_width_contribution = gap_before + item_occupied_width

        # The lower-level walker may force one unit to make progress. If that unit
        # only fits on a fresh line, wrap before this rich item instead. The step
        # walker already treats ``line_fit_epsilon`` as fit (its ``fit_limit`` is
        # ``max_width + eps``), so the same tolerance applies here: a
        # contribution that exceeds the strict remaining width by at most that
        # epsilon still belongs on this line, matching OOXML's greedy wrap.
        # OOXML-compat clone tolerances are deliberately absent: OOXML wraps the
        # charter "Probability" paragraph strictly at the content edge ("…in the"
        # / "duration of the…"), which only a strict fit reproduces.
        if (
            line_width > 0
            and at_item_start
            and line_width_contribution > remaining_width + base_fit_epsilon
        ):
            break

        # If the only thing we can fit after paying the boundary gap is a partial
        # slice of the item's first segment, prefer wrapping before the item so we
        # keep whole-word-style boundaries when they exist. But once the current
        # line can consume a real breakable unit from the item, stay greedy and
        # keep filling the line.
        if (
            line_width > 0
            and at_item_start
            and gap_before > 0
            and _ends_inside_first_segment(line_end.segment_index, line_end.grapheme_index)
        ):
            fresh_line_end: LineBreakCursor = LineBreakCursor(0, 0)
            fresh_line_width = step_prepared_line_geometry(
                item.prepared,
                fresh_line_end,
                max(1, safe_width - item.extra_width),
            )
            if fresh_line_width is not None and (
                fresh_line_end.segment_index > line_end.segment_index
                or (
                    fresh_line_end.segment_index == line_end.segment_index
                    and fresh_line_end.grapheme_index > line_end.grapheme_index
                )
            ):
                break

        if collect_fragment is not None:
            collect_fragment(
                item,
                gap_before,
                item_occupied_width,
                _clone_cursor(cursor),
                LayoutCursor(line_end.segment_index, line_end.grapheme_index),
            )
        line_width += line_width_contribution
        remaining_width = max(0, safe_width - line_width)

        if (
            line_end.segment_index == item.end_segment_index
            and line_end.grapheme_index == item.end_grapheme_index
        ):
            item_index += 1
            cursor.segment_index = 0
            cursor.grapheme_index = 0
            if consumed_hard_break:
                break
            continue

        # Item only partially consumed - park the cursor and end the line.
        cursor.segment_index = line_end.segment_index
        cursor.grapheme_index = line_end.grapheme_index
        break

    if line_width == 0 and not forced_line_break:
        return None

    cursor.item_index = item_index
    return line_width


def layout_next_rich_inline_line_range(
    prepared: PreparedRichInline,
    max_width: float,
    start: RichInlineCursor = _RICH_INLINE_START_CURSOR,
    *,
    hyphenation_zone: float | None = None,
    allow_soft_hyphen: bool = True,
) -> RichInlineLineRange | None:
    """
    Lays out the next line from ``start`` (a FRESH cursor is mutated -
    ``start`` itself is untouched), returning its cursor-only fragments, or
    ``None`` when the flow is exhausted.
    """
    # copies `start` into a fresh `end` before stepping - clone, never mutate.
    end = RichInlineCursor(
        item_index=start.item_index,
        segment_index=start.segment_index,
        grapheme_index=start.grapheme_index,
    )
    fragments: list[RichInlineFragmentRange] = []

    def collect(
        item: PreparedRichInlineItem,
        gap_before: float,
        occupied_width: float,
        fragment_start: LayoutCursor,
        fragment_end: LayoutCursor,
    ) -> None:
        fragments.append(
            RichInlineFragmentRange(
                item_index=item.source_item_index,
                gap_before=gap_before,
                occupied_width=occupied_width,
                start=fragment_start,
                end=fragment_end,
            )
        )

    width = _step_rich_inline_line(
        prepared,
        max_width,
        end,
        collect,
        hyphenation_zone=hyphenation_zone,
        allow_soft_hyphen=allow_soft_hyphen,
    )
    if width is None:
        return None

    return RichInlineLineRange(fragments=fragments, width=width, end=end)


def _materialize_fragment_text(
    item: PreparedRichInlineItem,
    fragment: RichInlineFragmentRange,
) -> str:
    return build_line_text_from_range(
        item.prepared,
        get_line_text_cache(item.prepared),
        fragment.start.segment_index,
        fragment.start.grapheme_index,
        fragment.end.segment_index,
        fragment.end.grapheme_index,
    )


def materialize_rich_inline_line_range(
    prepared: PreparedRichInline,
    line: RichInlineLineRange,
) -> RichInlineLine:
    """Bridge from cheap range walking to full fragment text. Lets callers do
    shrinkwrap/virtualization/probing work first, then only pay for text on
    the lines they actually render."""
    fragments: list[RichInlineFragment] = []

    for fragment in line.fragments:
        source_index = fragment.item_index
        # reads a sparse array: out-of-range AND holes are both "missing".
        item = (
            prepared.items_by_source_item_index[source_index]
            if 0 <= source_index < len(prepared.items_by_source_item_index)
            else None
        )
        if item is None:
            raise ValueError("Missing rich-text inline item for fragment")
        fragments.append(
            RichInlineFragment(
                item_index=fragment.item_index,
                text=_materialize_fragment_text(item, fragment),
                gap_before=fragment.gap_before,
                occupied_width=fragment.occupied_width,
                start=fragment.start,
                end=fragment.end,
            )
        )

    return RichInlineLine(fragments=fragments, width=line.width, end=line.end)


def walk_rich_inline_line_ranges(
    prepared: PreparedRichInline,
    max_width: float,
    on_line: Callable[[RichInlineLineRange], None],
) -> int:
    """
    Returns the number of lines laid out.
    """
    line_count = 0
    # The shared start constant is cloned inside layout_next... - never mutated.
    cursor = _RICH_INLINE_START_CURSOR

    while True:
        line = layout_next_rich_inline_line_range(prepared, max_width, cursor)
        if line is None:
            return line_count
        on_line(line)
        line_count += 1
        cursor = line.end


def measure_rich_inline_stats(
    prepared: PreparedRichInline,
    max_width: float,
) -> RichInlineStats:
    line_count = 0
    max_line_width = 0.0
    cursor = RichInlineCursor(item_index=0, segment_index=0, grapheme_index=0)

    while True:
        line_width = _step_rich_inline_line(prepared, max_width, cursor)
        if line_width is None:
            return RichInlineStats(line_count=line_count, max_line_width=max_line_width)
        line_count += 1
        if line_width > max_line_width:
            max_line_width = line_width
