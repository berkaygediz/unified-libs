# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""UAX #14-style greedy line walking over pre-measured segment widths."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

from .analysis import AnalysisChunk, SegmentBreakKind
from .measurement import get_engine_profile

__all__ = [
    "InternalLayoutLine",
    "LineBreakCursor",
    "LineStats",
    "PreparedLineBreakData",
    "count_prepared_lines",
    "measure_prepared_line_geometry",
    "normalize_prepared_line_start",
    "step_prepared_line_geometry",
    "step_prepared_line_geometry_from_chunk",
    "walk_prepared_lines",
    "walk_prepared_lines_raw",
]


# ---------------------------------------------------------------------------
# Types.
# Types.


@dataclass(slots=True)
class LineBreakCursor:

    segment_index: int
    grapheme_index: int


@dataclass(frozen=True, slots=True)
class PreparedLineBreakData:
    """
    ``line_end_fit_advances`` is the width contribution when a line ends after
    the segment; ``line_end_paint_advances`` the painted contribution before
    terminal line-end letter-spacing; ``breakable_fit_advances`` per-grapheme
    fit advances for breakable segments else ``None``; ``chunks`` the
    precompiled hard-break chunks for line walking.
    """

    widths: list[float]
    line_end_fit_advances: list[float]
    line_end_paint_advances: list[float]
    kinds: list[SegmentBreakKind]
    simple_line_walk_fast_path: bool
    breakable_fit_advances: list[list[float] | None]
    letter_spacing: float
    spacing_grapheme_counts: list[int]
    discretionary_hyphen_width: float
    tab_stop_advance: float
    chunks: list[AnalysisChunk]
    #: ``kw_only``: subclass PreparedText appends positional ``seg_levels``.


@dataclass(frozen=True, slots=True)
class InternalLayoutLine:

    start_segment_index: int
    start_grapheme_index: int
    end_segment_index: int
    end_grapheme_index: int
    width: float


@dataclass(frozen=True, slots=True)
class LineStats:

    line_count: int
    max_line_width: float


InternalLineVisitor = Callable[[float, int, int, int, int], None]


# ---------------------------------------------------------------------------
# Small predicates and contributions.
# Small predicates and contributions.
# getTabTrailingLetterSpacing, getWholeSegmentFitContribution,
# getBreakOpportunityFitContribution, getLineEndPaintContribution,
# getBreakableGraphemeAdvance, getBreakableCandidateFitWidth,
# getTerminalLetterSpacing, finalizeLinePaintWidth).

def _consumes_at_line_start(kind: SegmentBreakKind) -> bool:
    return kind in ("space", "zero-width-break", "soft-hyphen")


def _breaks_after(kind: SegmentBreakKind) -> bool:
    return kind in (
        "space",
        "preserved-space",
        "tab",
        "zero-width-break",
        "soft-hyphen",
    )


def _normalize_line_start_segment_index(
    prepared: PreparedLineBreakData,
    segment_index: int,
    end_segment_index: int | None = None,
) -> int:
    if end_segment_index is None:
        end_segment_index = len(prepared.widths)
    while segment_index < end_segment_index:
        kind = prepared.kinds[segment_index]
        if not _consumes_at_line_start(kind):
            break
        segment_index += 1
    return segment_index


def _get_tab_advance(line_width: float, tab_stop_advance: float) -> float:
    if tab_stop_advance <= 0:
        return 0.0

    remainder = line_width % tab_stop_advance
    if abs(remainder) <= 1e-6:
        return tab_stop_advance
    return tab_stop_advance - remainder


def _get_leading_letter_spacing(
    prepared: PreparedLineBreakData,
    has_content: bool,
    segment_index: int,
) -> float:
    """Short-circuit order preserved: ``spacing_grapheme_counts`` is only indexed
    when ``letter_spacing != 0`` (the array is empty otherwise)."""
    if (
        prepared.letter_spacing != 0
        and has_content
        and prepared.spacing_grapheme_counts[segment_index] > 0
    ):
        return prepared.letter_spacing
    return 0.0


def _get_line_end_contribution(leading_spacing: float, segment_contribution: float) -> float:
    if segment_contribution == 0:
        return 0.0
    return leading_spacing + segment_contribution


def _get_tab_trailing_letter_spacing(
    prepared: PreparedLineBreakData,
    segment_index: int,
) -> float:
    if (
        prepared.letter_spacing != 0
        and prepared.spacing_grapheme_counts[segment_index] > 0
    ):
        return prepared.letter_spacing
    return 0.0


def _get_whole_segment_fit_contribution(
    prepared: PreparedLineBreakData,
    kind: SegmentBreakKind,
    segment_index: int,
    leading_spacing: float,
    segment_width: float,
) -> float:
    if kind == "tab":
        segment_contribution = segment_width + _get_tab_trailing_letter_spacing(
            prepared, segment_index
        )
    else:
        segment_contribution = prepared.line_end_fit_advances[segment_index]
    return _get_line_end_contribution(leading_spacing, segment_contribution)


def _get_break_opportunity_fit_contribution(
    prepared: PreparedLineBreakData,
    kind: SegmentBreakKind,
    segment_index: int,
    leading_spacing: float,
) -> float:
    segment_contribution = 0.0 if kind == "tab" else prepared.line_end_fit_advances[segment_index]
    return _get_line_end_contribution(leading_spacing, segment_contribution)


def _get_line_end_paint_contribution(
    prepared: PreparedLineBreakData,
    kind: SegmentBreakKind,
    segment_index: int,
    leading_spacing: float,
    segment_width: float,
) -> float:
    if kind == "tab":
        segment_contribution = segment_width
    else:
        segment_contribution = prepared.line_end_paint_advances[segment_index]
    return _get_line_end_contribution(leading_spacing, segment_contribution)


def _get_breakable_grapheme_advance(
    prepared: PreparedLineBreakData,
    has_content: bool,
    base_advance: float,
) -> float:
    if prepared.letter_spacing != 0 and has_content:
        return base_advance + prepared.letter_spacing
    return base_advance


def _get_breakable_candidate_fit_width(
    prepared: PreparedLineBreakData,
    candidate_paint_width: float,
) -> float:
    if prepared.letter_spacing == 0:
        return candidate_paint_width
    return candidate_paint_width + prepared.letter_spacing


def _get_terminal_letter_spacing(
    prepared: PreparedLineBreakData,
    start_segment_index: int,
    start_grapheme_index: int,
    end_segment_index: int,
    end_grapheme_index: int,
) -> float:
    if prepared.letter_spacing == 0:
        return 0.0

    if end_grapheme_index > 0:
        if prepared.spacing_grapheme_counts[end_segment_index] > 0:
            return prepared.letter_spacing
        return 0.0

    for i in range(end_segment_index - 1, start_segment_index - 1, -1):
        kind = prepared.kinds[i]
        if kind in ("space", "zero-width-break", "hard-break"):
            continue
        if kind == "soft-hyphen":
            if i == end_segment_index - 1:
                return 0.0
            continue

        if i == start_segment_index and start_grapheme_index > 0:
            return prepared.letter_spacing

        if prepared.spacing_grapheme_counts[i] > 0:
            return prepared.letter_spacing
        return 0.0

    return 0.0


def _finalize_line_paint_width(
    prepared: PreparedLineBreakData,
    width: float,
    start_segment_index: int,
    start_grapheme_index: int,
    end_segment_index: int,
    end_grapheme_index: int,
) -> float:
    return width + _get_terminal_letter_spacing(
        prepared,
        start_segment_index,
        start_grapheme_index,
        end_segment_index,
        end_grapheme_index,
    )


def _require_breakable(advances: list[float] | None) -> list[float]:
    return cast("list[float]", advances)


# ---------------------------------------------------------------------------
# Line-start normalization.
# Line-start normalization.
# normalizeLineStartChunkIndexFromHint).

def _find_chunk_index_for_start(prepared: PreparedLineBreakData, segment_index: int) -> int:
    lo = 0
    hi = len(prepared.chunks)

    while lo < hi:
        mid = (lo + hi) // 2
        if segment_index < prepared.chunks[mid].consumed_end_segment_index:
            hi = mid
        else:
            lo = mid + 1

    return lo if lo < len(prepared.chunks) else -1


def _normalize_line_start_in_chunk(
    prepared: PreparedLineBreakData,
    chunk_index: int,
    cursor: LineBreakCursor,
) -> int:
    segment_index = cursor.segment_index
    if cursor.grapheme_index > 0:
        return chunk_index

    chunk = prepared.chunks[chunk_index]
    if (
        chunk.start_segment_index == chunk.end_segment_index
        and segment_index == chunk.start_segment_index
    ):
        cursor.segment_index = segment_index
        cursor.grapheme_index = 0
        return chunk_index

    if segment_index < chunk.start_segment_index:
        segment_index = chunk.start_segment_index
    segment_index = _normalize_line_start_segment_index(
        prepared, segment_index, chunk.end_segment_index
    )
    if segment_index < chunk.end_segment_index:
        cursor.segment_index = segment_index
        cursor.grapheme_index = 0
        return chunk_index

    if chunk.consumed_end_segment_index >= len(prepared.widths):
        return -1
    cursor.segment_index = chunk.consumed_end_segment_index
    cursor.grapheme_index = 0
    return chunk_index + 1


def normalize_prepared_line_start(
    prepared: PreparedLineBreakData,
    cursor: LineBreakCursor,
) -> int:
    """
    Mutates ``cursor`` to the next renderable line start and returns its chunk
    index (``-1`` when exhausted).
    """
    if cursor.segment_index >= len(prepared.widths):
        return -1

    chunk_index = _find_chunk_index_for_start(prepared, cursor.segment_index)
    if chunk_index < 0:
        return -1
    return _normalize_line_start_in_chunk(prepared, chunk_index, cursor)


def _normalize_line_start_chunk_index_from_hint(
    prepared: PreparedLineBreakData,
    chunk_index: int,
    cursor: LineBreakCursor,
) -> int:
    if cursor.segment_index >= len(prepared.widths):
        return -1

    next_chunk_index = chunk_index
    while (
        next_chunk_index < len(prepared.chunks)
        and cursor.segment_index
        >= prepared.chunks[next_chunk_index].consumed_end_segment_index
    ):
        next_chunk_index += 1
    if next_chunk_index >= len(prepared.chunks):
        return -1
    return _normalize_line_start_in_chunk(prepared, next_chunk_index, cursor)


# ---------------------------------------------------------------------------
# Counting.

def count_prepared_lines(prepared: PreparedLineBreakData, max_width: float) -> int:
    return walk_prepared_lines_raw(prepared, max_width)


# ---------------------------------------------------------------------------
# Simple fast-path walker.

def _walk_prepared_lines_simple(
    prepared: PreparedLineBreakData,
    max_width: float,
    on_line: InternalLineVisitor | None = None,
) -> int:
    widths = prepared.widths
    kinds = prepared.kinds
    breakable_fit_advances = prepared.breakable_fit_advances
    if len(widths) == 0:
        return 0

    engine_profile = get_engine_profile()
    fit_limit = max_width + engine_profile.line_fit_epsilon

    line_count = 0
    line_w = 0.0
    has_content = False
    line_start_segment_index = 0
    line_start_grapheme_index = 0
    line_end_segment_index = 0
    line_end_grapheme_index = 0
    pending_break_segment_index = -1
    pending_break_paint_width = 0.0

    def clear_pending_break() -> None:
        nonlocal pending_break_segment_index, pending_break_paint_width
        pending_break_segment_index = -1
        pending_break_paint_width = 0.0

    def emit_current_line(
        end_segment_index: int | None = None,
        end_grapheme_index: int | None = None,
        width: float | None = None,
    ) -> None:
        nonlocal line_count, line_w, has_content
        # default parameters re-read the live locals at call time.
        e_seg = line_end_segment_index if end_segment_index is None else end_segment_index
        e_gr = line_end_grapheme_index if end_grapheme_index is None else end_grapheme_index
        w = line_w if width is None else width
        line_count += 1
        if on_line is not None:
            on_line(w, line_start_segment_index, line_start_grapheme_index, e_seg, e_gr)
        line_w = 0.0
        has_content = False
        clear_pending_break()

    def start_line_at_segment(segment_index: int, width: float) -> None:
        nonlocal has_content, line_start_segment_index, line_start_grapheme_index
        nonlocal line_end_segment_index, line_end_grapheme_index, line_w
        has_content = True
        line_start_segment_index = segment_index
        line_start_grapheme_index = 0
        line_end_segment_index = segment_index + 1
        line_end_grapheme_index = 0
        line_w = width

    def start_line_at_grapheme(segment_index: int, grapheme_index: int, width: float) -> None:
        nonlocal has_content, line_start_segment_index, line_start_grapheme_index
        nonlocal line_end_segment_index, line_end_grapheme_index, line_w
        has_content = True
        line_start_segment_index = segment_index
        line_start_grapheme_index = grapheme_index
        line_end_segment_index = segment_index
        line_end_grapheme_index = grapheme_index + 1
        line_w = width

    def append_whole_segment(segment_index: int, width: float) -> None:
        nonlocal line_w, line_end_segment_index, line_end_grapheme_index
        if not has_content:
            start_line_at_segment(segment_index, width)
            return
        line_w += width
        line_end_segment_index = segment_index + 1
        line_end_grapheme_index = 0

    def append_breakable_segment_from(segment_index: int, start_grapheme_index: int) -> None:
        nonlocal line_w, has_content, line_end_segment_index, line_end_grapheme_index
        fit_advances = _require_breakable(breakable_fit_advances[segment_index])

        for g in range(start_grapheme_index, len(fit_advances)):
            gw = fit_advances[g]

            if not has_content:
                start_line_at_grapheme(segment_index, g, gw)
            elif line_w + gw > fit_limit:
                emit_current_line()
                start_line_at_grapheme(segment_index, g, gw)
            else:
                line_w += gw
                line_end_segment_index = segment_index
                line_end_grapheme_index = g + 1

        if (
            has_content
            and line_end_segment_index == segment_index
            and line_end_grapheme_index == len(fit_advances)
        ):
            line_end_segment_index = segment_index + 1
            line_end_grapheme_index = 0

    i = 0
    while i < len(widths):
        if not has_content:
            i = _normalize_line_start_segment_index(prepared, i)
            if i >= len(widths):
                break

        w = widths[i]
        kind = kinds[i]
        break_after = _breaks_after(kind)

        if not has_content:
            if w > fit_limit and breakable_fit_advances[i] is not None:
                append_breakable_segment_from(i, 0)
            else:
                start_line_at_segment(i, w)
            if break_after:
                pending_break_segment_index = i + 1
                pending_break_paint_width = line_w - w
            i += 1
            continue

        new_w = line_w + w
        if new_w > fit_limit:
            if break_after:
                append_whole_segment(i, w)
                emit_current_line(i + 1, 0, line_w - w)
                i += 1
                continue

            if pending_break_segment_index >= 0:
                if (
                    line_end_segment_index > pending_break_segment_index
                    or (
                        line_end_segment_index == pending_break_segment_index
                        and line_end_grapheme_index > 0
                    )
                ):
                    emit_current_line()
                    continue
                emit_current_line(pending_break_segment_index, 0, pending_break_paint_width)
                continue

            if w > fit_limit and breakable_fit_advances[i] is not None:
                emit_current_line()
                append_breakable_segment_from(i, 0)
                i += 1
                continue

            emit_current_line()
            continue

        append_whole_segment(i, w)
        if break_after:
            pending_break_segment_index = i + 1
            pending_break_paint_width = line_w - w
        i += 1

    if has_content:
        emit_current_line()
    return line_count


# ---------------------------------------------------------------------------
# Chunked walker.

def walk_prepared_lines_raw(
    prepared: PreparedLineBreakData,
    max_width: float,
    on_line: InternalLineVisitor | None = None,
) -> int:
    if prepared.simple_line_walk_fast_path:
        return _walk_prepared_lines_simple(prepared, max_width, on_line)

    widths = prepared.widths
    kinds = prepared.kinds
    breakable_fit_advances = prepared.breakable_fit_advances
    discretionary_hyphen_width = prepared.discretionary_hyphen_width
    chunks = prepared.chunks
    if len(widths) == 0 or len(chunks) == 0:
        return 0

    engine_profile = get_engine_profile()
    fit_limit = max_width + engine_profile.line_fit_epsilon

    line_count = 0
    line_w = 0.0
    has_content = False
    line_start_segment_index = 0
    line_start_grapheme_index = 0
    line_end_segment_index = 0
    line_end_grapheme_index = 0
    pending_break_segment_index = -1
    pending_break_fit_width = 0.0
    pending_break_paint_width = 0.0
    pending_break_kind: SegmentBreakKind | None = None
    non_hyphen_break_segment_index = -1
    non_hyphen_break_fit_width = 0.0
    non_hyphen_break_paint_width = 0.0

    def clear_pending_break() -> None:
        nonlocal pending_break_segment_index, pending_break_fit_width
        nonlocal pending_break_paint_width, pending_break_kind
        pending_break_segment_index = -1
        pending_break_fit_width = 0.0
        pending_break_paint_width = 0.0
        pending_break_kind = None

    def get_current_line_paint_width() -> float:
        if (
            pending_break_kind == "soft-hyphen"
            and pending_break_segment_index == line_end_segment_index
            and line_end_grapheme_index == 0
        ):
            return pending_break_paint_width
        return line_w

    def emit_current_line(
        end_segment_index: int | None = None,
        end_grapheme_index: int | None = None,
        width: float | None = None,
    ) -> None:
        nonlocal line_count, line_w, has_content
        e_seg = line_end_segment_index if end_segment_index is None else end_segment_index
        e_gr = line_end_grapheme_index if end_grapheme_index is None else end_grapheme_index
        line_count += 1
        if on_line is not None:
            paint_width = line_w if width is None else width
            if width is None:
                paint_width = get_current_line_paint_width()
            on_line(
                _finalize_line_paint_width(
                    prepared,
                    paint_width,
                    line_start_segment_index,
                    line_start_grapheme_index,
                    e_seg,
                    e_gr,
                ),
                line_start_segment_index,
                line_start_grapheme_index,
                e_seg,
                e_gr,
            )
        line_w = 0.0
        has_content = False
        clear_pending_break()

    def start_line_at_segment(segment_index: int, width: float) -> None:
        nonlocal has_content, line_start_segment_index, line_start_grapheme_index
        nonlocal line_end_segment_index, line_end_grapheme_index, line_w
        has_content = True
        line_start_segment_index = segment_index
        line_start_grapheme_index = 0
        line_end_segment_index = segment_index + 1
        line_end_grapheme_index = 0
        line_w = width

    def start_line_at_grapheme(segment_index: int, grapheme_index: int, width: float) -> None:
        nonlocal has_content, line_start_segment_index, line_start_grapheme_index
        nonlocal line_end_segment_index, line_end_grapheme_index, line_w
        has_content = True
        line_start_segment_index = segment_index
        line_start_grapheme_index = grapheme_index
        line_end_segment_index = segment_index
        line_end_grapheme_index = grapheme_index + 1
        line_w = width

    def append_whole_segment(segment_index: int, advance: float) -> None:
        nonlocal line_w, line_end_segment_index, line_end_grapheme_index
        if not has_content:
            start_line_at_segment(segment_index, advance)
            return
        line_w += advance
        line_end_segment_index = segment_index + 1
        line_end_grapheme_index = 0

    def update_pending_break_for_whole_segment(
        kind: SegmentBreakKind,
        break_after: bool,
        segment_index: int,
        segment_width: float,
        leading_spacing: float,
        advance: float,
    ) -> None:
        nonlocal pending_break_segment_index, pending_break_fit_width
        nonlocal pending_break_paint_width, pending_break_kind
        nonlocal non_hyphen_break_segment_index, non_hyphen_break_fit_width
        nonlocal non_hyphen_break_paint_width
        if not break_after:
            return
        fit_advance = _get_break_opportunity_fit_contribution(
            prepared, kind, segment_index, leading_spacing
        )
        paint_advance = _get_line_end_paint_contribution(
            prepared, kind, segment_index, leading_spacing, segment_width
        )
        pending_break_segment_index = segment_index + 1
        pending_break_fit_width = line_w - advance + fit_advance
        pending_break_paint_width = line_w - advance + paint_advance
        pending_break_kind = kind
        if kind != "soft-hyphen":
            non_hyphen_break_segment_index = pending_break_segment_index
            non_hyphen_break_fit_width = pending_break_fit_width
            non_hyphen_break_paint_width = pending_break_paint_width

    def append_breakable_segment_from(segment_index: int, start_grapheme_index: int) -> None:
        nonlocal line_w, has_content, line_end_segment_index, line_end_grapheme_index
        fit_advances = _require_breakable(breakable_fit_advances[segment_index])

        for g in range(start_grapheme_index, len(fit_advances)):
            base_gw = fit_advances[g]

            if not has_content:
                start_line_at_grapheme(segment_index, g, base_gw)
            else:
                gw = _get_breakable_grapheme_advance(prepared, True, base_gw)
                candidate_paint_width = line_w + gw
                if _get_breakable_candidate_fit_width(prepared, candidate_paint_width) > fit_limit:
                    emit_current_line()
                    start_line_at_grapheme(segment_index, g, base_gw)
                else:
                    line_w = candidate_paint_width
                    line_end_segment_index = segment_index
                    line_end_grapheme_index = g + 1

        if (
            has_content
            and line_end_segment_index == segment_index
            and line_end_grapheme_index == len(fit_advances)
        ):
            line_end_segment_index = segment_index + 1
            line_end_grapheme_index = 0

    def emit_empty_chunk(chunk: AnalysisChunk) -> None:
        nonlocal line_count
        line_count += 1
        if on_line is not None:
            on_line(0.0, chunk.start_segment_index, 0, chunk.consumed_end_segment_index, 0)
        clear_pending_break()

    for chunk in chunks:
        if chunk.start_segment_index == chunk.end_segment_index:
            emit_empty_chunk(chunk)
            continue

        has_content = False
        line_w = 0.0
        line_start_segment_index = chunk.start_segment_index
        line_start_grapheme_index = 0
        line_end_segment_index = chunk.start_segment_index
        line_end_grapheme_index = 0
        clear_pending_break()

        i = chunk.start_segment_index
        while i < chunk.end_segment_index:
            if not has_content:
                i = _normalize_line_start_segment_index(prepared, i, chunk.end_segment_index)
                if i >= chunk.end_segment_index:
                    break

            kind = kinds[i]
            break_after = _breaks_after(kind)
            leading_spacing = _get_leading_letter_spacing(prepared, has_content, i)
            w = (
                _get_tab_advance(line_w + leading_spacing, prepared.tab_stop_advance)
                if kind == "tab"
                else widths[i]
            )
            advance = leading_spacing + w
            fit_advance = _get_whole_segment_fit_contribution(
                prepared, kind, i, leading_spacing, w
            )

            if kind == "soft-hyphen":
                if has_content:
                    line_end_segment_index = i + 1
                    line_end_grapheme_index = 0
                    pending_break_segment_index = i + 1
                    pending_break_fit_width = line_w + discretionary_hyphen_width
                    pending_break_paint_width = line_w + discretionary_hyphen_width
                    pending_break_kind = kind
                i += 1
                continue

            if not has_content:
                if fit_advance > fit_limit and breakable_fit_advances[i] is not None:
                    append_breakable_segment_from(i, 0)
                else:
                    start_line_at_segment(i, w)
                update_pending_break_for_whole_segment(
                    kind, break_after, i, w, leading_spacing, advance
                )
                i += 1
                continue

            new_fit_w = line_w + fit_advance
            if new_fit_w > fit_limit:
                current_break_fit_width = line_w + _get_break_opportunity_fit_contribution(
                    prepared, kind, i, leading_spacing
                )
                current_break_paint_width = line_w + _get_line_end_paint_contribution(
                    prepared, kind, i, leading_spacing, w
                )

                if (
                    pending_break_kind == "soft-hyphen"
                    and engine_profile.prefer_early_soft_hyphen_break
                    and pending_break_fit_width <= fit_limit
                ):
                    emit_current_line(pending_break_segment_index, 0, pending_break_paint_width)
                    continue

                if break_after and current_break_fit_width <= fit_limit:
                    append_whole_segment(i, advance)
                    emit_current_line(i + 1, 0, current_break_paint_width)
                    i += 1
                    continue

                if pending_break_segment_index >= 0 and pending_break_fit_width <= fit_limit:
                    if (
                        line_end_segment_index > pending_break_segment_index
                        or (
                            line_end_segment_index == pending_break_segment_index
                            and line_end_grapheme_index > 0
                        )
                    ):
                        emit_current_line()
                        continue
                    next_segment_index = pending_break_segment_index
                    emit_current_line(next_segment_index, 0, pending_break_paint_width)
                    i = next_segment_index
                    continue

                if fit_advance > fit_limit and breakable_fit_advances[i] is not None:
                    emit_current_line()
                    append_breakable_segment_from(i, 0)
                    i += 1
                    continue

                emit_current_line()
                continue

            append_whole_segment(i, advance)
            update_pending_break_for_whole_segment(
                kind, break_after, i, w, leading_spacing, advance
            )
            i += 1

        if has_content:
            final_paint_width = (
                pending_break_paint_width
                if pending_break_segment_index == chunk.consumed_end_segment_index
                else line_w
            )
            emit_current_line(chunk.consumed_end_segment_index, 0, final_paint_width)

    return line_count


# ---------------------------------------------------------------------------
# Visiting walk.

def walk_prepared_lines(
    prepared: PreparedLineBreakData,
    max_width: float,
    on_line: Callable[[InternalLayoutLine], None] | None = None,
) -> int:
    if on_line is None:
        return walk_prepared_lines_raw(prepared, max_width)

    return walk_prepared_lines_raw(
        prepared,
        max_width,
        lambda width, start_segment_index, start_grapheme_index, end_segment_index,
        end_grapheme_index: on_line(
            InternalLayoutLine(
                start_segment_index=start_segment_index,
                start_grapheme_index=start_grapheme_index,
                end_segment_index=end_segment_index,
                end_grapheme_index=end_grapheme_index,
                width=width,
            )
        ),
    )


# ---------------------------------------------------------------------------
# Geometry stepping.
# Geometry stepping.
# stepPreparedLineGeometry, measurePreparedLineGeometry).

def _step_prepared_chunk_line_geometry(
    prepared: PreparedLineBreakData,
    cursor: LineBreakCursor,
    chunk_index: int,
    max_width: float,
    *,
    hyphenation_zone: float | None = None,
    allow_soft_hyphen: bool = True,
) -> float | None:
    chunk = prepared.chunks[chunk_index]
    if chunk.start_segment_index == chunk.end_segment_index:
        cursor.segment_index = chunk.consumed_end_segment_index
        cursor.grapheme_index = 0
        return 0.0

    widths = prepared.widths
    kinds = prepared.kinds
    breakable_fit_advances = prepared.breakable_fit_advances
    discretionary_hyphen_width = prepared.discretionary_hyphen_width
    engine_profile = get_engine_profile()
    fit_limit = max_width + engine_profile.line_fit_epsilon

    line_start_segment_index = cursor.segment_index
    line_start_grapheme_index = cursor.grapheme_index
    line_w = 0.0
    has_content = False
    line_end_segment_index = cursor.segment_index
    line_end_grapheme_index = cursor.grapheme_index
    pending_break_segment_index = -1
    pending_break_fit_width = 0.0
    pending_break_paint_width = 0.0
    pending_break_kind: SegmentBreakKind | None = None
    non_hyphen_break_segment_index = -1
    non_hyphen_break_fit_width = 0.0
    non_hyphen_break_paint_width = 0.0

    def get_current_line_paint_width() -> float:
        if (
            pending_break_kind == "soft-hyphen"
            and pending_break_segment_index == line_end_segment_index
            and line_end_grapheme_index == 0
        ):
            return pending_break_paint_width
        return line_w

    def finish_line(
        end_segment_index: int | None = None,
        end_grapheme_index: int | None = None,
        width: float | None = None,
    ) -> float | None:
        if not has_content:
            return None
        e_seg = line_end_segment_index if end_segment_index is None else end_segment_index
        e_gr = line_end_grapheme_index if end_grapheme_index is None else end_grapheme_index
        # default ``width = getCurrentLinePaintWidth`` re-reads state at call.
        w = get_current_line_paint_width() if width is None else width
        cursor.segment_index = e_seg
        cursor.grapheme_index = e_gr
        return _finalize_line_paint_width(
            prepared,
            w,
            line_start_segment_index,
            line_start_grapheme_index,
            e_seg,
            e_gr,
        )

    def start_line_at_segment(segment_index: int, width: float) -> None:
        nonlocal has_content, line_end_segment_index, line_end_grapheme_index, line_w
        has_content = True
        line_end_segment_index = segment_index + 1
        line_end_grapheme_index = 0
        line_w = width

    def start_line_at_grapheme(segment_index: int, grapheme_index: int, width: float) -> None:
        nonlocal has_content, line_end_segment_index, line_end_grapheme_index, line_w
        has_content = True
        line_end_segment_index = segment_index
        line_end_grapheme_index = grapheme_index + 1
        line_w = width

    def append_whole_segment(segment_index: int, advance: float) -> None:
        nonlocal line_w, line_end_segment_index, line_end_grapheme_index
        if not has_content:
            start_line_at_segment(segment_index, advance)
            return
        line_w += advance
        line_end_segment_index = segment_index + 1
        line_end_grapheme_index = 0

    def update_pending_break_for_whole_segment(
        kind: SegmentBreakKind,
        break_after: bool,
        segment_index: int,
        segment_width: float,
        leading_spacing: float,
        advance: float,
    ) -> None:
        nonlocal pending_break_segment_index, pending_break_fit_width
        nonlocal pending_break_paint_width, pending_break_kind
        nonlocal non_hyphen_break_segment_index, non_hyphen_break_fit_width
        nonlocal non_hyphen_break_paint_width
        if not break_after:
            return
        fit_advance = _get_break_opportunity_fit_contribution(
            prepared, kind, segment_index, leading_spacing
        )
        paint_advance = _get_line_end_paint_contribution(
            prepared, kind, segment_index, leading_spacing, segment_width
        )
        pending_break_segment_index = segment_index + 1
        pending_break_fit_width = line_w - advance + fit_advance
        pending_break_paint_width = line_w - advance + paint_advance
        pending_break_kind = kind
        if kind != "soft-hyphen":
            non_hyphen_break_segment_index = pending_break_segment_index
            non_hyphen_break_fit_width = pending_break_fit_width
            non_hyphen_break_paint_width = pending_break_paint_width

    def append_breakable_segment_from(
        segment_index: int, start_grapheme_index: int
    ) -> float | None:
        nonlocal line_w, has_content, line_end_segment_index, line_end_grapheme_index
        fit_advances = _require_breakable(breakable_fit_advances[segment_index])

        for g in range(start_grapheme_index, len(fit_advances)):
            base_gw = fit_advances[g]

            if not has_content:
                start_line_at_grapheme(segment_index, g, base_gw)
            else:
                gw = _get_breakable_grapheme_advance(prepared, True, base_gw)
                candidate_paint_width = line_w + gw
                if _get_breakable_candidate_fit_width(prepared, candidate_paint_width) > fit_limit:
                    return finish_line()

                line_w = candidate_paint_width
                line_end_segment_index = segment_index
                line_end_grapheme_index = g + 1

        if (
            has_content
            and line_end_segment_index == segment_index
            and line_end_grapheme_index == len(fit_advances)
        ):
            line_end_segment_index = segment_index + 1
            line_end_grapheme_index = 0
        return None

    def maybe_finish_at_soft_hyphen() -> float | None:
        if pending_break_kind != "soft-hyphen" or pending_break_segment_index < 0:
            return None

        if pending_break_fit_width <= fit_limit:
            if (
                hyphenation_zone is not None
                and hyphenation_zone > 0
                and non_hyphen_break_segment_index >= 0
                and non_hyphen_break_fit_width <= fit_limit
                and (max_width - non_hyphen_break_paint_width) <= hyphenation_zone
            ):
                return finish_line(
                    non_hyphen_break_segment_index, 0, non_hyphen_break_paint_width
                )
            return finish_line(pending_break_segment_index, 0, pending_break_paint_width)

        return None

    for i in range(cursor.segment_index, chunk.end_segment_index):
        kind = kinds[i]
        break_after = _breaks_after(kind)
        start_grapheme_index = cursor.grapheme_index if i == cursor.segment_index else 0
        leading_spacing = _get_leading_letter_spacing(prepared, has_content, i)
        w = (
            _get_tab_advance(line_w + leading_spacing, prepared.tab_stop_advance)
            if kind == "tab"
            else widths[i]
        )
        advance = leading_spacing + w
        fit_advance = _get_whole_segment_fit_contribution(
            prepared, kind, i, leading_spacing, w
        )

        if kind == "soft-hyphen" and start_grapheme_index == 0:
            if has_content:
                line_end_segment_index = i + 1
                line_end_grapheme_index = 0
                if allow_soft_hyphen and (
                    line_w + discretionary_hyphen_width <= fit_limit
                    or pending_break_segment_index < 0
                ):
                    pending_break_segment_index = i + 1
                    pending_break_fit_width = line_w + discretionary_hyphen_width
                    pending_break_paint_width = line_w + discretionary_hyphen_width
                    pending_break_kind = kind
            continue

        if not has_content:
            if start_grapheme_index > 0:
                line = append_breakable_segment_from(i, start_grapheme_index)
                if line is not None:
                    return line
            elif fit_advance > fit_limit and breakable_fit_advances[i] is not None:
                line = append_breakable_segment_from(i, 0)
                if line is not None:
                    return line
            else:
                start_line_at_segment(i, w)
            update_pending_break_for_whole_segment(
                kind, break_after, i, w, leading_spacing, advance
            )
            continue

        new_fit_w = line_w + fit_advance
        if new_fit_w > fit_limit:
            current_break_fit_width = line_w + _get_break_opportunity_fit_contribution(
                prepared, kind, i, leading_spacing
            )
            current_break_paint_width = line_w + _get_line_end_paint_contribution(
                prepared, kind, i, leading_spacing, w
            )

            if (
                not allow_soft_hyphen
                and non_hyphen_break_segment_index >= 0
                and non_hyphen_break_fit_width <= fit_limit
            ):
                return finish_line(
                    non_hyphen_break_segment_index, 0, non_hyphen_break_paint_width
                )

            if (
                pending_break_kind == "soft-hyphen"
                and engine_profile.prefer_early_soft_hyphen_break
                and pending_break_fit_width <= fit_limit
            ):
                soft_early = maybe_finish_at_soft_hyphen()
                if soft_early is not None:
                    return soft_early

            soft_break_line = maybe_finish_at_soft_hyphen()
            if soft_break_line is not None:
                return soft_break_line

            if break_after and current_break_fit_width <= fit_limit:
                append_whole_segment(i, advance)
                return finish_line(i + 1, 0, current_break_paint_width)

            if pending_break_segment_index >= 0 and pending_break_fit_width <= fit_limit:
                if (
                    line_end_segment_index > pending_break_segment_index
                    or (
                        line_end_segment_index == pending_break_segment_index
                        and line_end_grapheme_index > 0
                    )
                ):
                    if (
                        hyphenation_zone is not None
                        and hyphenation_zone > 0
                        and non_hyphen_break_segment_index >= 0
                        and non_hyphen_break_fit_width <= fit_limit
                        and (max_width - non_hyphen_break_paint_width) <= hyphenation_zone
                    ):
                        return finish_line(
                            non_hyphen_break_segment_index, 0, non_hyphen_break_paint_width
                        )
                    return finish_line()
                return finish_line(pending_break_segment_index, 0, pending_break_paint_width)

            if fit_advance > fit_limit and breakable_fit_advances[i] is not None:
                current_line = finish_line()
                if current_line is not None:
                    return current_line
                line = append_breakable_segment_from(i, 0)
                if line is not None:
                    return line

            return finish_line()

        append_whole_segment(i, advance)
        update_pending_break_for_whole_segment(
            kind, break_after, i, w, leading_spacing, advance
        )

    if (
        pending_break_segment_index == chunk.consumed_end_segment_index
        and line_end_grapheme_index == 0
    ):
        return finish_line(chunk.consumed_end_segment_index, 0, pending_break_paint_width)

    return finish_line(chunk.consumed_end_segment_index, 0, line_w)


def _step_prepared_simple_line_geometry(
    prepared: PreparedLineBreakData,
    cursor: LineBreakCursor,
    max_width: float,
) -> float | None:
    widths = prepared.widths
    kinds = prepared.kinds
    breakable_fit_advances = prepared.breakable_fit_advances
    engine_profile = get_engine_profile()
    fit_limit = max_width + engine_profile.line_fit_epsilon

    line_w = 0.0
    has_content = False
    line_end_segment_index = cursor.segment_index
    line_end_grapheme_index = cursor.grapheme_index
    pending_break_segment_index = -1
    pending_break_paint_width = 0.0

    for i in range(cursor.segment_index, len(widths)):
        kind = kinds[i]
        break_after = _breaks_after(kind)
        start_grapheme_index = cursor.grapheme_index if i == cursor.segment_index else 0
        breakable_fit_advance = breakable_fit_advances[i]
        w = widths[i]

        if not has_content:
            if start_grapheme_index > 0 or (
                w > fit_limit and breakable_fit_advance is not None
            ):
                fit_advances = _require_breakable(breakable_fit_advance)
                first_grapheme_width = fit_advances[start_grapheme_index]

                has_content = True
                line_w = first_grapheme_width
                line_end_segment_index = i
                line_end_grapheme_index = start_grapheme_index + 1

                for g in range(start_grapheme_index + 1, len(fit_advances)):
                    gw = fit_advances[g]
                    if line_w + gw > fit_limit:
                        cursor.segment_index = line_end_segment_index
                        cursor.grapheme_index = line_end_grapheme_index
                        return line_w
                    line_w += gw
                    line_end_segment_index = i
                    line_end_grapheme_index = g + 1

                if line_end_segment_index == i and line_end_grapheme_index == len(fit_advances):
                    line_end_segment_index = i + 1
                    line_end_grapheme_index = 0
            else:
                has_content = True
                line_w = w
                line_end_segment_index = i + 1
                line_end_grapheme_index = 0
            if break_after:
                pending_break_segment_index = i + 1
                pending_break_paint_width = line_w - w
            continue

        if line_w + w > fit_limit:
            if break_after:
                cursor.segment_index = i + 1
                cursor.grapheme_index = 0
                return line_w

            if pending_break_segment_index >= 0:
                if (
                    line_end_segment_index > pending_break_segment_index
                    or (
                        line_end_segment_index == pending_break_segment_index
                        and line_end_grapheme_index > 0
                    )
                ):
                    cursor.segment_index = line_end_segment_index
                    cursor.grapheme_index = line_end_grapheme_index
                    return line_w
                cursor.segment_index = pending_break_segment_index
                cursor.grapheme_index = 0
                return pending_break_paint_width

            cursor.segment_index = line_end_segment_index
            cursor.grapheme_index = line_end_grapheme_index
            return line_w

        line_w += w
        line_end_segment_index = i + 1
        line_end_grapheme_index = 0
        if break_after:
            pending_break_segment_index = i + 1
            pending_break_paint_width = line_w - w

    if not has_content:
        return None
    cursor.segment_index = line_end_segment_index
    cursor.grapheme_index = line_end_grapheme_index
    return line_w


def step_prepared_line_geometry_from_chunk(
    prepared: PreparedLineBreakData,
    cursor: LineBreakCursor,
    chunk_index: int,
    max_width: float,
    *,
    hyphenation_zone: float | None = None,
    allow_soft_hyphen: bool = True,
) -> float | None:
    """
    Advances ``cursor`` to the end of the next line starting at/after its
    current position and returns that line's width (``None`` when exhausted).
    """
    if prepared.simple_line_walk_fast_path:
        return _step_prepared_simple_line_geometry(prepared, cursor, max_width)

    return _step_prepared_chunk_line_geometry(
        prepared,
        cursor,
        chunk_index,
        max_width,
        hyphenation_zone=hyphenation_zone,
        allow_soft_hyphen=allow_soft_hyphen,
    )


def step_prepared_line_geometry(
    prepared: PreparedLineBreakData,
    cursor: LineBreakCursor,
    max_width: float,
    *,
    hyphenation_zone: float | None = None,
    allow_soft_hyphen: bool = True,
) -> float | None:
    chunk_index = normalize_prepared_line_start(prepared, cursor)
    if chunk_index < 0:
        return None
    return step_prepared_line_geometry_from_chunk(
        prepared,
        cursor,
        chunk_index,
        max_width,
        hyphenation_zone=hyphenation_zone,
        allow_soft_hyphen=allow_soft_hyphen,
    )


def measure_prepared_line_geometry(
    prepared: PreparedLineBreakData,
    max_width: float,
) -> LineStats:
    if len(prepared.widths) == 0:
        return LineStats(line_count=0, max_line_width=0.0)

    cursor = LineBreakCursor(segment_index=0, grapheme_index=0)
    line_count = 0
    max_line_width = 0.0

    if not prepared.simple_line_walk_fast_path:
        chunk_index = normalize_prepared_line_start(prepared, cursor)
        while chunk_index >= 0:
            line_width = _step_prepared_chunk_line_geometry(
                prepared, cursor, chunk_index, max_width
            )
            if line_width is None:
                return LineStats(line_count=line_count, max_line_width=max_line_width)
            line_count += 1
            if line_width > max_line_width:
                max_line_width = line_width
            chunk_index = _normalize_line_start_chunk_index_from_hint(
                prepared, chunk_index, cursor
            )
        return LineStats(line_count=line_count, max_line_width=max_line_width)

    while True:
        line_width = step_prepared_line_geometry(prepared, cursor, max_width)
        if line_width is None:
            return LineStats(line_count=line_count, max_line_width=max_line_width)
        line_count += 1
        if line_width > max_line_width:
            max_line_width = line_width
