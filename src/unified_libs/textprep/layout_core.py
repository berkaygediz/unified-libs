# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Two-phase text measurement and layout: prepare once, walk at any width."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, overload

from unified_libs.unicode_text.segmenter import GraphemeSegmenter
from unified_libs.unicode_text.utf16 import u16_len, u16_slice

from .analysis import (
    AnalysisChunk,
    AnalysisProfile,
    SegmentBreakKind,
    TextAnalysis,
    WhiteSpaceMode,
    WordBreakMode,
    analyze_text,
    can_continue_keep_all_text_run,
    clear_analysis_caches,
    ends_with_closing_quote,
    is_cjk,
    is_numeric_run_segment,
    kinsoku_end,
    kinsoku_start,
    left_sticky_punctuation,
    set_analysis_locale,
)
from .bidi import compute_segment_levels
from .line_break import (
    LineBreakCursor,
    LineStats,
    PreparedLineBreakData,
    count_prepared_lines,
    measure_prepared_line_geometry,
    normalize_prepared_line_start,
    step_prepared_line_geometry_from_chunk,
    walk_prepared_lines_raw,
)
from .line_text import (
    LineTextCache,
    build_line_text_from_range,
    clear_line_text_caches,
    get_line_text_cache,
)
from .measurement import (
    BreakableFitMode,
    EngineProfile,
    clear_measurement_caches,
    get_corrected_segment_width,
    get_engine_profile,
    get_font_measurement_state,
    get_measure_context,
    get_segment_breakable_fit_advances,
    get_segment_metrics,
    text_may_contain_emoji,
)

__all__ = [
    "LayoutCursor",
    "LayoutLine",
    "LayoutLineRange",
    "LayoutLinesResult",
    "LayoutResult",
    "PrepareOptions",
    "PreparedText",
    "PreparedTextWithSegments",
    "clear_cache",
    "layout",
    "layout_next_line",
    "layout_next_line_range",
    "layout_with_lines",
    "materialize_line_range",
    "measure_line_stats",
    "measure_natural_width",
    "prepare",
    "prepare_with_segments",
    "set_cache_scope_provider",
    "set_locale",
    "walk_line_ranges",
]

# ---------------------------------------------------------------------------
# Types.
# Types.
# LayoutLineRange, LayoutLinesResult, PreparedLineChunk, MeasuredTextUnit).

LayoutCursor = LineBreakCursor


@dataclass(frozen=True, slots=True)
class PrepareOptions:

    white_space: WhiteSpaceMode | None = None
    word_break: WordBreakMode | None = None
    letter_spacing: float | None = None
    #: Let non-word-like multi-code-unit segments (dot/ellipsis fills,
    #: "####" rules) earn per-grapheme breakable advances the way word-like
    #: runs do. The default keeps golden prepare cases exact; the canvas engine
    #: opts in because Word wraps any over-long unbroken run at a character
    #: boundary.
    overflow_grapheme_breaks: bool = False
    #: A preserved space contributes zero line-end paint advance as well as
    #: zero fit advance, so right, center and justified lines do not shift
    #: left by one space. The default keeps golden prepare cases exact; the
    #: canvas engine opts in for pixel parity with the render goldens.
    hang_preserved_space_paint: bool = False
    #: Opt into Word 2024 line-break exceptions (break after '/', glue '-'
    #: before digits, and keep spaced guillemets attached to their words).
    word_line_break_exceptions: bool = False


@dataclass(frozen=True, slots=True, weakref_slot=True)
class PreparedText(PreparedLineBreakData):
    """Inherits the ``PreparedLineBreakData`` parallel arrays and carries
    identity-keyed metadata for custom renderers that ``layout()`` never
    mutates."""

    seg_levels: list[int] | None

    def __hash__(self) -> int:
        return id(self)


@dataclass(frozen=True, slots=True)
class PreparedTextWithSegments(PreparedText):
    """
    The "full" prepared type: parallel arrays + the segment texts aligned
    with them (e.g. ``['hello', ' ', 'world']``), consumed by the range /
    cursor APIs and custom rendering. Satisfies line_text's structural
    :class:`unified_libs.textprep.line_text.PreparedTextWithSegments` protocol.
    """

    segments: list[str]

    def __hash__(self) -> int:
        return id(self)


@dataclass(frozen=True, slots=True)
class LayoutResult:

    line_count: int
    height: float


@dataclass(frozen=True, slots=True)
class LayoutLine:

    text: str
    width: float
    start: LayoutCursor
    end: LayoutCursor


@dataclass(frozen=True, slots=True)
class LayoutLineRange:

    width: float
    start: LayoutCursor
    end: LayoutCursor


@dataclass(frozen=True, slots=True)
class LayoutLinesResult(LayoutResult):

    lines: list[LayoutLine]


@dataclass(frozen=True, slots=True)
class MeasuredTextUnit:

    text: str
    start: int


_shared_grapheme_segmenter: GraphemeSegmenter | None = None


def _get_shared_grapheme_segmenter() -> GraphemeSegmenter:
    global _shared_grapheme_segmenter
    if _shared_grapheme_segmenter is None:
        _shared_grapheme_segmenter = GraphemeSegmenter()
    return _shared_grapheme_segmenter


# ---------------------------------------------------------------------------
# CJK unit building and keep-all merging.
# CJK unit building and keep-all merging.

def _build_base_cjk_units(
    seg_text: str,
    engine_profile: EngineProfile,
) -> list[MeasuredTextUnit]:
    """
    Walks the segment's graphemes and groups them into measurement units:
    runs of non-CJK text stay together, CJK text splits per grapheme
    (per-character line breaks), while kinsoku-end graphemes, kinsoku-start
    graphemes, and left-sticky punctuation glue onto their neighbor.
    """
    carry = engine_profile.carry_cjk_after_closing_quote
    units: list[MeasuredTextUnit] = []
    unit_parts: list[str] = []
    unit_start = 0
    unit_contains_cjk = False
    unit_ends_with_closing_quote = False
    unit_is_single_kinsoku_end = False

    def push_unit() -> None:
        nonlocal unit_parts, unit_start, unit_contains_cjk
        nonlocal unit_ends_with_closing_quote, unit_is_single_kinsoku_end
        if len(unit_parts) == 0:
            return
        units.append(
            MeasuredTextUnit(
                text=unit_parts[0] if len(unit_parts) == 1 else "".join(unit_parts),
                start=unit_start,
            )
        )
        unit_parts = []
        unit_contains_cjk = False
        unit_ends_with_closing_quote = False
        unit_is_single_kinsoku_end = False

    def start_unit(grapheme: str, start: int, grapheme_contains_cjk: bool) -> None:
        nonlocal unit_parts, unit_start, unit_contains_cjk
        nonlocal unit_ends_with_closing_quote, unit_is_single_kinsoku_end
        unit_parts = [grapheme]
        unit_start = start
        unit_contains_cjk = grapheme_contains_cjk
        unit_ends_with_closing_quote = ends_with_closing_quote(grapheme)
        unit_is_single_kinsoku_end = grapheme in kinsoku_end

    def append_to_unit(grapheme: str, grapheme_contains_cjk: bool) -> None:
        nonlocal unit_parts, unit_contains_cjk, unit_ends_with_closing_quote
        nonlocal unit_is_single_kinsoku_end
        unit_parts.append(grapheme)
        unit_contains_cjk = unit_contains_cjk or grapheme_contains_cjk
        grapheme_ends_with_closing_quote = ends_with_closing_quote(grapheme)
        if u16_len(grapheme) == 1 and grapheme in left_sticky_punctuation:
            unit_ends_with_closing_quote = (
                unit_ends_with_closing_quote or grapheme_ends_with_closing_quote
            )
        else:
            unit_ends_with_closing_quote = grapheme_ends_with_closing_quote
        unit_is_single_kinsoku_end = False

    for gs in _get_shared_grapheme_segmenter().segment(seg_text):
        grapheme = gs.segment
        grapheme_contains_cjk = is_cjk(grapheme)

        if len(unit_parts) == 0:
            start_unit(grapheme, gs.index, grapheme_contains_cjk)
            continue

        if (
            unit_is_single_kinsoku_end
            or grapheme in kinsoku_start
            or grapheme in left_sticky_punctuation
            or (carry and grapheme_contains_cjk and unit_ends_with_closing_quote)
        ):
            append_to_unit(grapheme, grapheme_contains_cjk)
            continue

        if not unit_contains_cjk and not grapheme_contains_cjk:
            append_to_unit(grapheme, grapheme_contains_cjk)
            continue

        push_unit()
        start_unit(grapheme, gs.index, grapheme_contains_cjk)

    push_unit()
    return units


def _merge_keep_all_text_units(
    seg_text: str,
    units: list[MeasuredTextUnit],
    break_after_punctuation: bool,
) -> list[MeasuredTextUnit]:
    """
    ``word-break: keep-all`` glues consecutive CJK units into one run (so
    CJK never breaks mid-run); non-CJK units pass through one by one, split
    wherever the previous unit cannot continue a keep-all run.
    """
    if len(units) <= 1:
        return units

    merged: list[MeasuredTextUnit] = []
    group_start = -1
    group_contains_cjk = False

    def push_merged_unit(start: int, end: int) -> None:
        source_start = units[start].start
        source_end = units[end].start if end < len(units) else u16_len(seg_text)
        merged.append(
            MeasuredTextUnit(text=u16_slice(seg_text, source_start, source_end), start=source_start)
        )

    def flush_group(end: int) -> None:
        nonlocal group_start, group_contains_cjk
        if group_start < 0:
            return

        if group_contains_cjk:
            if group_start + 1 == end:
                merged.append(units[group_start])
            else:
                push_merged_unit(group_start, end)
        else:
            for i in range(group_start, end):
                merged.append(units[i])

        group_start = -1
        group_contains_cjk = False

    for i in range(len(units)):
        unit = units[i]
        if group_start >= 0 and not can_continue_keep_all_text_run(
            units[i - 1].text, break_after_punctuation
        ):
            flush_group(i)
        if group_start < 0:
            group_start = i
        group_contains_cjk = group_contains_cjk or is_cjk(unit.text)

    flush_group(len(units))
    return merged


# ---------------------------------------------------------------------------
# Letter-spacing contributions.
# Letter-spacing contributions.

def _count_rendered_spacing_graphemes(text: str, kind: SegmentBreakKind) -> int:
    """
    Graphemes that render on the line own letter-spacing gaps: invisible
    segments own none, a tab renders as one stop, everything else counts its
    graphemes.
    """
    if kind in ("zero-width-break", "soft-hyphen", "hard-break"):
        return 0

    if kind == "tab":
        return 1

    count = 0
    for _ in _get_shared_grapheme_segmenter().segment(text):
        count += 1
    return count


def _add_internal_letter_spacing(width: float, grapheme_count: int, letter_spacing: float) -> float:
    if grapheme_count > 1:
        return width + (grapheme_count - 1) * letter_spacing
    return width


# ---------------------------------------------------------------------------
# Measurement.

def _measure_analysis(
    analysis: TextAnalysis,
    font: str,
    include_segments: bool,
    word_break: WordBreakMode,
    letter_spacing: float,
    overflow_grapheme_breaks: bool = False,
    hang_preserved_space_paint: bool = False,
) -> PreparedText | PreparedTextWithSegments:
    engine_profile = get_engine_profile()
    state = get_font_measurement_state(font, text_may_contain_emoji(analysis.normalized))
    cache = state.cache
    emoji_correction = state.emoji_correction
    discretionary_hyphen_width = get_corrected_segment_width(
        "-", get_segment_metrics("-", cache), emoji_correction
    ) + (0 if letter_spacing == 0 else letter_spacing * 2)
    space_width = get_corrected_segment_width(
        " ", get_segment_metrics(" ", cache), emoji_correction
    )
    tab_stop_advance = space_width * 8
    has_letter_spacing = letter_spacing != 0

    if analysis.len == 0:
        return _create_empty_prepared(include_segments)

    widths: list[float] = []
    line_end_fit_advances: list[float] = []
    line_end_paint_advances: list[float] = []
    kinds: list[SegmentBreakKind] = []
    simple_line_walk_fast_path = len(analysis.chunks) <= 1 and not has_letter_spacing
    seg_starts: list[int] | None = [] if include_segments else None
    breakable_fit_advances: list[list[float] | None] = []
    spacing_grapheme_counts: list[int] = []
    segments: list[str] | None = [] if include_segments else None
    # Array.from({ length: analysis.len }) - every slot is overwritten in
    # the loop below before mapAnalysisChunksToPreparedChunks reads it.
    prepared_start_by_analysis_index = [0] * analysis.len

    def push_measured_segment(
        text: str,
        width: float,
        line_end_fit_advance: float,
        line_end_paint_advance: float,
        kind: SegmentBreakKind,
        start: int,
        breakable_fit_advance: list[float] | None,
        spacing_grapheme_count: int,
    ) -> None:
        nonlocal simple_line_walk_fast_path
        if kind not in ("text", "space", "zero-width-break"):
            simple_line_walk_fast_path = False
        widths.append(width)
        line_end_fit_advances.append(line_end_fit_advance)
        line_end_paint_advances.append(line_end_paint_advance)
        kinds.append(kind)
        if seg_starts is not None:
            seg_starts.append(start)
        breakable_fit_advances.append(breakable_fit_advance)
        if has_letter_spacing:
            spacing_grapheme_counts.append(spacing_grapheme_count)
        if segments is not None:
            segments.append(text)

    def push_measured_text_segment(
        text: str,
        kind: SegmentBreakKind,
        start: int,
        word_like: bool,
        allow_overflow_breaks: bool,
    ) -> None:
        text_metrics = get_segment_metrics(text, cache)
        spacing_grapheme_count = (
            _count_rendered_spacing_graphemes(text, kind) if has_letter_spacing else 0
        )
        width = _add_internal_letter_spacing(
            get_corrected_segment_width(text, text_metrics, emoji_correction),
            spacing_grapheme_count,
            letter_spacing,
        )
        base_line_end_fit_advance = (
            0
            if kind in ("space", "preserved-space", "zero-width-break")
            else width
        )
        line_end_fit_advance = (
            0
            if base_line_end_fit_advance == 0
            else base_line_end_fit_advance + (letter_spacing if spacing_grapheme_count > 0 else 0)
        )
        line_end_paint_advance = (
            0
            if kind in ("space", "zero-width-break")
            or (kind == "preserved-space" and hang_preserved_space_paint)
            else width
        )

        # Word wraps an over-long unbroken run at a character boundary when
        # it alone exceeds the line; dot and ellipsis fills in forms are the
        # classic case. The default grants breakable advances only to
        # word-like runs, leaving punctuation atomic and potentially wider
        # than the canvas. The engine opts into ``overflow_grapheme_breaks``
        # while the golden prepare cases stay exact on the default. The walk
        # splits only on a miss, so short clusters pay nothing at render time.
        if allow_overflow_breaks and (word_like or overflow_grapheme_breaks) and u16_len(text) > 1:
            fit_mode: BreakableFitMode = "sum-graphemes"
            if letter_spacing != 0:
                fit_mode = "segment-prefixes"
            elif is_numeric_run_segment(text):
                fit_mode = "pair-context"
            elif engine_profile.prefer_prefix_widths_for_breakable_runs:
                fit_mode = "segment-prefixes"
            fit_advances = get_segment_breakable_fit_advances(
                text, text_metrics, cache, emoji_correction, fit_mode
            )
            push_measured_segment(
                text,
                width,
                line_end_fit_advance,
                line_end_paint_advance,
                kind,
                start,
                fit_advances,
                spacing_grapheme_count,
            )
            return

        push_measured_segment(
            text,
            width,
            line_end_fit_advance,
            line_end_paint_advance,
            kind,
            start,
            None,
            spacing_grapheme_count,
        )

    for mi in range(analysis.len):
        prepared_start_by_analysis_index[mi] = len(widths)
        seg_text = analysis.texts[mi]
        seg_word_like = analysis.is_word_like[mi]
        seg_kind = analysis.kinds[mi]
        seg_start = analysis.starts[mi]

        if seg_kind == "soft-hyphen":
            push_measured_segment(
                seg_text,
                0,
                discretionary_hyphen_width,
                discretionary_hyphen_width,
                seg_kind,
                seg_start,
                None,
                0,
            )
            continue

        if seg_kind == "hard-break":
            push_measured_segment(seg_text, 0, 0, 0, seg_kind, seg_start, None, 0)
            continue

        if seg_kind == "tab":
            push_measured_segment(
                seg_text,
                0,
                0,
                0,
                seg_kind,
                seg_start,
                None,
                _count_rendered_spacing_graphemes(seg_text, seg_kind)
                if has_letter_spacing
                else 0,
            )
            continue

        seg_metrics = get_segment_metrics(seg_text, cache)

        if seg_kind == "text" and seg_metrics.contains_cjk:
            base_units = _build_base_cjk_units(seg_text, engine_profile)
            measured_units = (
                _merge_keep_all_text_units(
                    seg_text, base_units, engine_profile.break_keep_all_after_punctuation
                )
                if word_break == "keep-all"
                else base_units
            )

            for unit in measured_units:
                push_measured_text_segment(
                    unit.text,
                    "text",
                    seg_start + unit.start,
                    seg_word_like,
                    word_break == "keep-all" or not is_cjk(unit.text),
                )
            continue

        push_measured_text_segment(seg_text, seg_kind, seg_start, seg_word_like, True)

    chunks = _map_analysis_chunks_to_prepared_chunks(
        analysis.chunks, prepared_start_by_analysis_index, len(widths)
    )
    seg_levels = (
        None if seg_starts is None else compute_segment_levels(analysis.normalized, seg_starts)
    )
    if segments is not None:
        return PreparedTextWithSegments(
            widths=widths,
            line_end_fit_advances=line_end_fit_advances,
            line_end_paint_advances=line_end_paint_advances,
            kinds=kinds,
            simple_line_walk_fast_path=simple_line_walk_fast_path,
            breakable_fit_advances=breakable_fit_advances,
            letter_spacing=letter_spacing,
            spacing_grapheme_counts=spacing_grapheme_counts,
            discretionary_hyphen_width=discretionary_hyphen_width,
            tab_stop_advance=tab_stop_advance,
            chunks=chunks,
            seg_levels=seg_levels,
            segments=segments,
        )
    return PreparedText(
        widths=widths,
        line_end_fit_advances=line_end_fit_advances,
        line_end_paint_advances=line_end_paint_advances,
        kinds=kinds,
        simple_line_walk_fast_path=simple_line_walk_fast_path,
        breakable_fit_advances=breakable_fit_advances,
        letter_spacing=letter_spacing,
        spacing_grapheme_counts=spacing_grapheme_counts,
        discretionary_hyphen_width=discretionary_hyphen_width,
        tab_stop_advance=tab_stop_advance,
        chunks=chunks,
        seg_levels=seg_levels,
    )


def _create_empty_prepared(include_segments: bool) -> PreparedText | PreparedTextWithSegments:
    if include_segments:
        return PreparedTextWithSegments(
            widths=[],
            line_end_fit_advances=[],
            line_end_paint_advances=[],
            kinds=[],
            simple_line_walk_fast_path=True,
            breakable_fit_advances=[],
            letter_spacing=0,
            spacing_grapheme_counts=[],
            discretionary_hyphen_width=0,
            tab_stop_advance=0,
            chunks=[],
            seg_levels=None,
            segments=[],
        )
    return PreparedText(
        widths=[],
        line_end_fit_advances=[],
        line_end_paint_advances=[],
        kinds=[],
        simple_line_walk_fast_path=True,
        breakable_fit_advances=[],
        letter_spacing=0,
        spacing_grapheme_counts=[],
        discretionary_hyphen_width=0,
        tab_stop_advance=0,
        chunks=[],
        seg_levels=None,
    )


def _map_analysis_chunks_to_prepared_chunks(
    chunks: tuple[AnalysisChunk, ...],
    prepared_start_by_analysis_index: list[int],
    prepared_end_segment_index: int,
) -> list[AnalysisChunk]:
    """Analysis segment indices become prepared segment indices (CJK units may
    split one analysis segment into several prepared ones); an index past the"""
    prepared_chunks: list[AnalysisChunk] = []
    table_length = len(prepared_start_by_analysis_index)
    for chunk in chunks:
        start_segment_index = (
            prepared_start_by_analysis_index[chunk.start_segment_index]
            if chunk.start_segment_index < table_length
            else prepared_end_segment_index
        )
        end_segment_index = (
            prepared_start_by_analysis_index[chunk.end_segment_index]
            if chunk.end_segment_index < table_length
            else prepared_end_segment_index
        )
        consumed_end_segment_index = (
            prepared_start_by_analysis_index[chunk.consumed_end_segment_index]
            if chunk.consumed_end_segment_index < table_length
            else prepared_end_segment_index
        )
        prepared_chunks.append(
            AnalysisChunk(
                start_segment_index=start_segment_index,
                end_segment_index=end_segment_index,
                consumed_end_segment_index=consumed_end_segment_index,
            )
        )
    return prepared_chunks


#: Memo for the ``(text, font, includeSegments, options, profile)`` -> prepared step.
#: Schema-style documents repeat the same short runs thousands of times (a schema sample run
#: ``"The "`` alone appears 7,376x), and prepare is ~95% of a full layout pass, so
#: value-keying it by input collapses ~85% of the work. Values are NOT handed out as-is: each
#: call gets a fresh shell sharing the parity), so two prepares of the same input must still
#: be two objects - while the arrays themselves are never mutated (the prepared objects are
#: ``frozen`` and nothing appends to ``segments`` / ``seg_levels``), so sharing them is safe.
#: Flushed by :func:`clear_cache` because the advances inside come from ``measure_text``,
_PREPARED_CACHE_MAX = 32768
_prepared_cache: dict[
    tuple[object, ...],
    PreparedText | PreparedTextWithSegments,
] = {}

#: Slot-name tuples per prepared class (MRO-flattened), so the identity-fresh
#: shell below is a plain ``object.__new__`` + slot copy loop instead of
#: ``dataclasses.replace``'s per-call field discovery, kwargs dict build and
#: ``__init__`` re-entry (~120k clones per document open).
_FRESH_SHELL_SLOTS: dict[type, tuple[str, ...]] = {}


def _fresh_shell(master: PreparedText | PreparedTextWithSegments):
    """Identity-fresh shallow clone of ``master`` (shared arrays, new object).

    Same contract as the ``dataclasses.replace(master)`` this replaces: the
    frozen prepared types have no ``__post_init__`` and the shell copies every
    slot verbatim - only object identity changes (the line-text cache keys on
    identity, so a cached master's entry dies with it once nothing else holds
    the clone). ``__weakref__`` is not a data slot to copy.
    """
    cls = type(master)
    names = _FRESH_SHELL_SLOTS.get(cls)
    if names is None:
        names = tuple(
            slot
            for base in reversed(cls.__mro__)
            for slot in getattr(base, "__slots__", ())
            if isinstance(slot, str) and not slot.startswith("_")
        )
        _FRESH_SHELL_SLOTS[cls] = names
    shell = object.__new__(cls)
    for name in names:
        object.__setattr__(shell, name, getattr(master, name))
    return shell


@overload
def _prepare_internal(
    text: str,
    font: str,
    include_segments: Literal[False],
    options: PrepareOptions | None = None,
) -> PreparedText: ...


@overload
def _prepare_internal(
    text: str,
    font: str,
    include_segments: Literal[True],
    options: PrepareOptions | None = None,
) -> PreparedTextWithSegments: ...


def _prepare_internal(
    text: str,
    font: str,
    include_segments: bool,
    options: PrepareOptions | None = None,
) -> PreparedText | PreparedTextWithSegments:
    if options is None:
        white_space: WhiteSpaceMode = "normal"
        word_break: WordBreakMode = "normal"
        letter_spacing: float = 0
        overflow_grapheme_breaks = False
        hang_preserved_space_paint = False
        word_line_break_exceptions = False
    else:
        white_space = options.white_space if options.white_space is not None else "normal"
        word_break = options.word_break if options.word_break is not None else "normal"
        letter_spacing = options.letter_spacing if options.letter_spacing is not None else 0
        overflow_grapheme_breaks = options.overflow_grapheme_breaks
        hang_preserved_space_paint = options.hang_preserved_space_paint
        word_line_break_exceptions = options.word_line_break_exceptions

    # passes get_engine_profile straight into analyze_text; Python's
    # analyze_text wants the two-field AnalysisProfile (module docstring).
    engine_profile = get_engine_profile()
    profile = AnalysisProfile(
        carry_cjk_after_closing_quote=engine_profile.carry_cjk_after_closing_quote,
        break_keep_all_after_punctuation=engine_profile.break_keep_all_after_punctuation,
        word_line_break_exceptions=word_line_break_exceptions,
    )
    # Host cache scope (registry state, locale, fallback families) is supplied
    # through a callback; the standalone library never imports app modules.
    host_scope = _cache_scope_provider() if _cache_scope_provider is not None else None
    key = (
        text,
        font,
        include_segments,
        options,
        profile,
        id(get_measure_context()),
        host_scope,
    )
    hit = _prepared_cache.get(key)
    if hit is not None:
        # Fresh shell over the cached arrays: identity stays per-call (the
        # line-text cache is identity-keyed and a dead prepared object's entry
        # must die with it), the work is still shared. The cached master is
        # never handed out on either path, so nothing pins it alive.
        return _fresh_shell(hit)
    analysis = analyze_text(text, profile, white_space, word_break)
    prepared = _measure_analysis(
        analysis,
        font,
        include_segments,
        word_break,
        letter_spacing,
        overflow_grapheme_breaks,
        hang_preserved_space_paint,
    )
    if len(_prepared_cache) >= _PREPARED_CACHE_MAX:
        _prepared_cache.clear()
    _prepared_cache[key] = prepared
    return _fresh_shell(prepared)


def prepare(text: str, font: str, options: PrepareOptions | None = None) -> PreparedText:
    """Segments the text, measures each segment through the measure context,
    and caches the widths so any maxWidth can be laid out later with pure
    arithmetic. Steps:
    1. Normalize collapsible whitespace
    2. Segment via the segmenter (handles CJK, Thai, etc.)
    3. Merge punctuation into the preceding word ("better." as one unit)
    4. Split CJK words into individual graphemes (per-character line breaks)
    5. Measure each segment through the paint surface, cache by (segment, font)
    6. Pre-measure graphemes of long words
    7. Correct emoji inflation (auto-detected per font size)
    8. Optionally compute rich-path bidi metadata for custom renderers"""
    return _prepare_internal(text, font, False, options)


def prepare_with_segments(
    text: str, font: str, options: PrepareOptions | None = None
) -> PreparedTextWithSegments:
    """
    Used by callers that render the laid-out lines themselves (range/cursor
    APIs, custom rendering, and :mod:`unified_libs.textprep.rich_inline`).
    """
    return _prepare_internal(text, font, True, options)


# ---------------------------------------------------------------------------
# Line materialization.
# Line materialization.

def _create_layout_line(
    prepared: PreparedTextWithSegments,
    cache: LineTextCache,
    width: float,
    start_segment_index: int,
    start_grapheme_index: int,
    end_segment_index: int,
    end_grapheme_index: int,
) -> LayoutLine:
    return LayoutLine(
        text=build_line_text_from_range(
            prepared,
            cache,
            start_segment_index,
            start_grapheme_index,
            end_segment_index,
            end_grapheme_index,
        ),
        width=width,
        start=LayoutCursor(start_segment_index, start_grapheme_index),
        end=LayoutCursor(end_segment_index, end_grapheme_index),
    )


def _create_layout_line_range(
    width: float,
    start_segment_index: int,
    start_grapheme_index: int,
    end_segment_index: int,
    end_grapheme_index: int,
) -> LayoutLineRange:
    return LayoutLineRange(
        width=width,
        start=LayoutCursor(start_segment_index, start_grapheme_index),
        end=LayoutCursor(end_segment_index, end_grapheme_index),
    )


def materialize_line_range(
    prepared: PreparedTextWithSegments,
    line: LayoutLineRange,
) -> LayoutLine:
    return _create_layout_line(
        prepared,
        get_line_text_cache(prepared),
        line.width,
        line.start.segment_index,
        line.start.grapheme_index,
        line.end.segment_index,
        line.end.grapheme_index,
    )


# ---------------------------------------------------------------------------
# Aggregate walks.
# Aggregate walks.

def walk_line_ranges(
    prepared: PreparedTextWithSegments,
    max_width: float,
    on_line: Callable[[LayoutLineRange], None],
) -> int:
    if len(prepared.widths) == 0:
        return 0

    def visit(
        width: float,
        start_segment_index: int,
        start_grapheme_index: int,
        end_segment_index: int,
        end_grapheme_index: int,
    ) -> None:
        on_line(
            _create_layout_line_range(
                width,
                start_segment_index,
                start_grapheme_index,
                end_segment_index,
                end_grapheme_index,
            )
        )

    return walk_prepared_lines_raw(prepared, max_width, visit)


def measure_line_stats(prepared: PreparedTextWithSegments, max_width: float) -> LineStats:
    return measure_prepared_line_geometry(prepared, max_width)


def measure_natural_width(prepared: PreparedTextWithSegments) -> float:
    """"How wide is the prepared text when container width is not the thing
    forcing wraps?" Explicit hard breaks still count, so this returns the
    widest forced line."""
    max_width = 0.0

    def visit(
        width: float,
        _start_segment_index: int,
        _start_grapheme_index: int,
        _end_segment_index: int,
        _end_grapheme_index: int,
    ) -> None:
        nonlocal max_width
        if width > max_width:
            max_width = width

    walk_prepared_lines_raw(prepared, math.inf, visit)
    return max_width


# ---------------------------------------------------------------------------
# Cursor-driven line APIs.
# Cursor-driven line APIs.

def layout_next_line(
    prepared: PreparedTextWithSegments,
    start: LayoutCursor,
    max_width: float,
) -> LayoutLine | None:
    end = LayoutCursor(start.segment_index, start.grapheme_index)
    chunk_index = normalize_prepared_line_start(prepared, end)
    if chunk_index < 0:
        return None

    line_start_segment_index = end.segment_index
    line_start_grapheme_index = end.grapheme_index
    width = step_prepared_line_geometry_from_chunk(prepared, end, chunk_index, max_width)
    if width is None:
        return None

    return _create_layout_line(
        prepared,
        get_line_text_cache(prepared),
        width,
        line_start_segment_index,
        line_start_grapheme_index,
        end.segment_index,
        end.grapheme_index,
    )


def layout_next_line_range(
    prepared: PreparedTextWithSegments,
    start: LayoutCursor,
    max_width: float,
) -> LayoutLineRange | None:
    end = LayoutCursor(start.segment_index, start.grapheme_index)
    chunk_index = normalize_prepared_line_start(prepared, end)
    if chunk_index < 0:
        return None

    line_start_segment_index = end.segment_index
    line_start_grapheme_index = end.grapheme_index
    width = step_prepared_line_geometry_from_chunk(prepared, end, chunk_index, max_width)
    if width is None:
        return None

    return _create_layout_line_range(
        width,
        line_start_segment_index,
        line_start_grapheme_index,
        end.segment_index,
        end.grapheme_index,
    )


# ---------------------------------------------------------------------------
# Layout entry points.

def layout(prepared: PreparedText, max_width: float, line_height: float) -> LayoutResult:
    # Keep the resize hot path specialized. layout_with_lines() shares the
    # same break semantics but also tracks line ranges; the extra
    # bookkeeping is too expensive to pay on every hot-path layout() call.
    line_count = count_prepared_lines(prepared, max_width)
    return LayoutResult(line_count=line_count, height=line_count * line_height)


def layout_with_lines(
    prepared: PreparedTextWithSegments,
    max_width: float,
    line_height: float,
) -> LayoutLinesResult:
    """Rich layout for callers that want the actual line contents and widths.

    The caller still supplies ``line_height`` at layout time. It follows the
    break decisions of ``layout()`` but keeps extra per-line bookkeeping, so it
    should stay off the resize hot path.
    """
    lines: list[LayoutLine] = []
    if len(prepared.widths) == 0:
        return LayoutLinesResult(line_count=0, height=0, lines=lines)

    grapheme_cache = get_line_text_cache(prepared)

    def visit(
        width: float,
        start_segment_index: int,
        start_grapheme_index: int,
        end_segment_index: int,
        end_grapheme_index: int,
    ) -> None:
        lines.append(
            _create_layout_line(
                prepared,
                grapheme_cache,
                width,
                start_segment_index,
                start_grapheme_index,
                end_segment_index,
                end_grapheme_index,
            )
        )

    line_count = walk_prepared_lines_raw(prepared, max_width, visit)
    return LayoutLinesResult(line_count=line_count, height=line_count * line_height, lines=lines)


# ---------------------------------------------------------------------------
# Caches.

_cache_clear_hooks: list[Callable[[], None]] = []


def _register_cache_clear_hook(hook: Callable[[], None]) -> None:
    """Register a callback invoked by :func:`clear_cache`."""
    _cache_clear_hooks.append(hook)


_cache_scope_provider: Callable[[], object] | None = None


def set_cache_scope_provider(provider: Callable[[], object] | None) -> None:
    """Install a host callback returning extra prepared-cache key material.

    The callback runs whenever ``prepare`` / ``prepare_with_segments`` builds a
    cache key; its returned value joins the key so changes in host scope
    (registry state, locale, fallback families) cannot reuse stale prepared
    data. The returned value must be hashable. Pass ``None`` to remove the
    provider. Changing the provider does not itself clear existing prepared
    entries; call :func:`clear_cache` when the old scope should be discarded
    immediately.
    """
    global _cache_scope_provider
    _cache_scope_provider = provider


def clear_cache(*, preserve_prepared: bool = False) -> None:
    """Clear cached analysis, line-text, and measurement state.

    ``preserve_prepared=True`` keeps the prepared-text memo warm across the
    clear while still dropping analysis, line-text, measurement, and registered
    hook caches. The default clears the prepared memo as well.
    """
    clear_analysis_caches()
    global _shared_grapheme_segmenter
    _shared_grapheme_segmenter = None
    clear_line_text_caches()
    clear_measurement_caches()
    if not preserve_prepared:
        _prepared_cache.clear()
    # ``rich_inline``'s collapsed-space memo also comes from ``measure_text``
    # ("A A" minus "AA" under the live context). If left standing, a swap to a
    # real font-backed context would write real space widths that a later
    # deterministic run reads back as gap_before (rich-inline goldens saw
    # 3.617px instead of the shim's 8px). ``rich_inline`` registers its clear
    # callback at import time so this module never imports it.
    for clear_hook in _cache_clear_hooks:
        clear_hook()


def set_locale(locale: str | None = None) -> None:
    set_analysis_locale(locale)
    clear_cache()
