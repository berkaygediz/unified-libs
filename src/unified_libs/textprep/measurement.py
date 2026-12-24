# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Segment measurement: cache, emoji correction, engine profile, fit advances."""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass
from typing import Final, Literal, Protocol, runtime_checkable

from unified_libs.unicode_text.segmenter import GraphemeSegmenter
from unified_libs.unicode_text.utf16 import u16_len

from .analysis import is_cjk
from .char_classes import (
    EMOJI_PRESENTATION_RANGES,
    EXTENDED_PICTOGRAPHIC_RANGES,
    REGIONAL_INDICATOR_RANGES,
)


@runtime_checkable
class TextMetrics(Protocol):
    """Width and vertical boxes returned by a measurement context."""

    width: float
    font_bounding_box_ascent: float
    font_bounding_box_descent: float


@runtime_checkable
class MeasureContext(Protocol):
    """Host-injectable text measurement seam."""

    @property
    def font(self) -> str: ...

    @font.setter
    def font(self, value: str) -> None: ...

    def measure_text(self, text: str) -> TextMetrics: ...


class _SimpleMetrics:
    __slots__ = ("width", "font_bounding_box_ascent", "font_bounding_box_descent")

    def __init__(self, width: float, ascent: float, descent: float) -> None:
        self.width = width
        self.font_bounding_box_ascent = ascent
        self.font_bounding_box_descent = descent


class _DeterministicContext:
    __slots__ = ("_font",)

    def __init__(self) -> None:
        self._font = "16px sans-serif"

    @property
    def font(self) -> str:
        return self._font

    @font.setter
    def font(self, value: str) -> None:
        self._font = value

    def measure_text(self, text: str) -> _SimpleMetrics:
        size_match = _DEFAULT_SIZE_RE.search(self._font)
        size = float(size_match.group(1)) if size_match else 16.0
        return _SimpleMetrics(u16_len(text) * size * 0.5, size * 0.8, size * 0.2)


_DEFAULT_SIZE_RE: Final = re.compile(r"(\d+(?:\.\d+)?)px")
_injected_context: MeasureContext | None = None
_DEFAULT_CONTEXT: MeasureContext = _DeterministicContext()


def set_measure_context(context: MeasureContext | None) -> None:
    """Install a host measurement context; ``None`` restores the deterministic shim."""
    global _injected_context
    _injected_context = context
    clear_measurement_caches()


def deterministic_context() -> MeasureContext:
    """Return the built-in deterministic text measurement context."""
    return _DEFAULT_CONTEXT


__all__ = [
    "MAX_PREFIX_FIT_GRAPHEMES",
    "MAX_RETAINED_SEGMENT_METRIC_ENTRIES",
    "BreakableFitMode",
    "EngineProfile",
    "FontMeasurementState",
    "MeasureContext",
    "TextMetrics",
    "SegmentMetricCache",
    "SegmentMetrics",
    "clear_measurement_caches",
    "clear_measurement_caches_if_oversized",
    "deterministic_context",
    "get_corrected_segment_width",
    "get_engine_profile",
    "get_font_measurement_state",
    "get_measure_context",
    "get_segment_breakable_fit_advances",
    "get_segment_grapheme_widths",
    "get_segment_metric_cache",
    "get_segment_metrics",
    "parse_font_size",
    "set_measure_context",
    "text_may_contain_emoji",
]

# ---------------------------------------------------------------------------
# Types.

BreakableFitMode = Literal["sum-graphemes", "segment-prefixes", "pair-context"]


@dataclass(slots=True)
class SegmentMetrics:
    """Mutable by design (module docstring): ``emoji_count`` /
    ``breakable_fit_mode`` / ``breakable_fit_advances`` are lazily written
    ``null`` in the golden JSON)."""

    width: float
    contains_cjk: bool
    emoji_count: int | None = None
    breakable_fit_mode: BreakableFitMode | None = None
    breakable_fit_advances: list[float] | None = None


SegmentMetricCache = dict[str, SegmentMetrics]


@dataclass(frozen=True, slots=True)
class EngineProfile:
    """Tunable wrapping-profile switches used by layout and prepare."""

    line_fit_epsilon: float
    carry_cjk_after_closing_quote: bool
    break_keep_all_after_punctuation: bool
    prefer_prefix_widths_for_breakable_runs: bool
    prefer_early_soft_hyphen_break: bool


@dataclass(frozen=True, slots=True)
class FontMeasurementState:
    """Font-scoped metric cache, parsed size, and emoji correction."""

    cache: SegmentMetricCache
    font_size: float
    emoji_correction: float


# A prefix-fit policy is useful for ordinary word-sized runs, but letting it
# measure every growing prefix of a giant segment recreates a pathological
# superlinear prepare-time path. Past this size, switch to the cheaper
# pair-context model and keep the public behavior linear.

MAX_PREFIX_FIT_GRAPHEMES: Final = 96

# Keep small-document measurements warm across replacements, but avoid retaining
# several large documents' segment keys in the process-global font caches.
MAX_RETAINED_SEGMENT_METRIC_ENTRIES: Final = 16_384

# ---------------------------------------------------------------------------
# Unicode property lookups (baked ranges; module docstring).

_EMOJI_PRESENTATION_STARTS: Final[tuple[int, ...]] = tuple(r[0] for r in EMOJI_PRESENTATION_RANGES)
_EXT_PICT_STARTS: Final[tuple[int, ...]] = tuple(r[0] for r in EXTENDED_PICTOGRAPHIC_RANGES)
_REGIONAL_INDICATOR_STARTS: Final[tuple[int, ...]] = tuple(
    r[0] for r in REGIONAL_INDICATOR_RANGES
)


def _in_ranges(cp: int, ranges: tuple[tuple[int, int], ...], starts: tuple[int, ...]) -> bool:
    i = bisect_right(starts, cp) - 1
    return i >= 0 and cp <= ranges[i][1]


def _is_emoji_presentation(cp: int) -> bool:
    return _in_ranges(cp, EMOJI_PRESENTATION_RANGES, _EMOJI_PRESENTATION_STARTS)


def _is_maybe_emoji(cp: int) -> bool:
    """
    ``[\\p{Emoji_Presentation}\\p{Extended_Pictographic}\\p{Regional_Indicator}\\uFE0F\\u20E3]``.
    """
    if cp == 0xFE0F or cp == 0x20E3:
        return True
    if _in_ranges(cp, EXTENDED_PICTOGRAPHIC_RANGES, _EXT_PICT_STARTS):
        return True
    if _in_ranges(cp, REGIONAL_INDICATOR_RANGES, _REGIONAL_INDICATOR_STARTS):
        return True
    return _is_emoji_presentation(cp)


# ---------------------------------------------------------------------------
# Measure context and caches.
# Measure context and caches.

_segment_metric_caches: dict[str, SegmentMetricCache] = {}
_emoji_correction_cache: dict[str, float] = {}
_shared_grapheme_segmenter: GraphemeSegmenter | None = None


def get_measure_context() -> MeasureContext:
    """Return the injected host context or the deterministic default shim."""
    return _injected_context if _injected_context is not None else _DEFAULT_CONTEXT


def get_segment_metric_cache(font: str) -> SegmentMetricCache:
    """Return the mutable segment-metrics cache bucket for ``font``."""
    cache = _segment_metric_caches.get(font)
    if cache is None:
        cache = {}
        _segment_metric_caches[font] = cache
    return cache


def get_segment_metrics(seg: str, cache: SegmentMetricCache) -> SegmentMetrics:
    """Deliberately measures WITHOUT assigning ``ctx.font``: callers
    are expected to have primed the context through
    :func:`get_font_measurement_state` first, and the golden run observed the
    context default ``"16px sans-serif"``."""
    metrics = cache.get(seg)
    if metrics is None:
        ctx = get_measure_context()
        metrics = SegmentMetrics(width=ctx.measure_text(seg).width, contains_cjk=is_cjk(seg))
        cache[seg] = metrics
    return metrics


# ---------------------------------------------------------------------------
# Engine profile.

_cached_engine_profile: EngineProfile | None = None


def get_engine_profile() -> EngineProfile:
    global _cached_engine_profile
    if _cached_engine_profile is None:
        _cached_engine_profile = EngineProfile(
            line_fit_epsilon=0.005,
            carry_cjk_after_closing_quote=False,
            break_keep_all_after_punctuation=True,
            prefer_prefix_widths_for_breakable_runs=False,
            prefer_early_soft_hyphen_break=False,
        )
    return _cached_engine_profile


# ---------------------------------------------------------------------------
# Font size + emoji.
# Font size + emoji.
# getEmojiCount).

_FONT_SIZE_RE: Final = re.compile(r"(\d+(?:\.\d+)?)\s*px")


def parse_font_size(font: str) -> float:
    m = _FONT_SIZE_RE.search(font)
    return float(m.group(1)) if m else 16.0


def _get_shared_grapheme_segmenter() -> GraphemeSegmenter:
    global _shared_grapheme_segmenter
    if _shared_grapheme_segmenter is None:
        _shared_grapheme_segmenter = GraphemeSegmenter()
    return _shared_grapheme_segmenter


def _is_emoji_grapheme(g: str) -> bool:
    for ch in g:
        if _is_emoji_presentation(ord(ch)):
            return True
    return "\uFE0F" in g


def _codepoint_class(ranges: tuple[tuple[int, int], ...]) -> str:
    """Render baked Unicode ranges as a regex character-class fragment."""
    parts = []
    for lo, hi in ranges:
        a = f"\\u{lo:04X}" if lo <= 0xFFFF else f"\\U{lo:08X}"
        if hi == lo:
            parts.append(a)
        else:
            b = f"\\u{hi:04X}" if hi <= 0xFFFF else f"\\U{hi:08X}"
            parts.append(f"{a}-{b}")
    return "".join(parts)


# Union of the three baked properties + the two literal membership tests,
# i.e. exactly `_is_maybe_emoji`'s decision, precompiled so the per-text scan
# runs at C speed: measured 0.277 -> 0.116 us/char on 30,000 real scan inputs
# (30,000/30,000 equal) = -0.160s per schema sample mount (5.42s wall, load x1.03).
_MAYBE_EMOJI_RE: Final = re.compile(
    "["
    + _codepoint_class(EXTENDED_PICTOGRAPHIC_RANGES)
    + _codepoint_class(REGIONAL_INDICATOR_RANGES)
    + _codepoint_class(EMOJI_PRESENTATION_RANGES)
    + "\\uFE0F\\u20E3"
    + "]"
)


def text_may_contain_emoji(text: str) -> bool:
    """True when any codepoint satisfies ``_is_maybe_emoji`` (regex union)."""
    return _MAYBE_EMOJI_RE.search(text) is not None


def _get_emoji_correction(font: str, font_size: float) -> float:
    correction = _emoji_correction_cache.get(font)
    if correction is not None:
        return correction
    correction = 0.0
    _emoji_correction_cache[font] = correction
    return correction


def _count_emoji_graphemes(text: str) -> int:
    count = 0
    for g in _get_shared_grapheme_segmenter().segment(text):
        if _is_emoji_grapheme(g.segment):
            count += 1
    return count


def _get_emoji_count(seg: str, metrics: SegmentMetrics) -> int:
    if metrics.emoji_count is None:
        metrics.emoji_count = _count_emoji_graphemes(seg)
    return metrics.emoji_count


# ---------------------------------------------------------------------------
# Corrected widths and breakable fit advances.
# Corrected widths and breakable fit advances.
# getSegmentBreakableFitAdvances).

def get_corrected_segment_width(
    seg: str, metrics: SegmentMetrics, emoji_correction: float
) -> float:
    if emoji_correction == 0:
        return metrics.width
    return metrics.width - _get_emoji_count(seg, metrics) * emoji_correction


def get_segment_grapheme_widths(
    seg: str,
    cache: SegmentMetricCache,
    emoji_correction: float,
) -> list[float] | None:
    widths: list[float] = []
    for gs in _get_shared_grapheme_segmenter().segment(seg):
        grapheme_metrics = get_segment_metrics(gs.segment, cache)
        widths.append(get_corrected_segment_width(gs.segment, grapheme_metrics, emoji_correction))

    return widths if len(widths) > 1 else None


def get_segment_breakable_fit_advances(
    seg: str,
    metrics: SegmentMetrics,
    cache: SegmentMetricCache,
    emoji_correction: float,
    mode: BreakableFitMode,
) -> list[float] | None:
    """Three advance models: ``sum-graphemes`` (kerning-free add-up),
    ``segment-prefixes`` (growing-prefix widths), and
    ``pair-context`` (previous-grapheme context; also the linear-time fallback
    for segments past :data:`MAX_PREFIX_FIT_GRAPHEMES`). The result is memoized
    when the advances exist and ``breakable_fit_mode == mode``. The mode is
    written exactly when the advances are, so this is equivalent (never
    computed ⇒ ``None`` ⇒ cache miss)."""
    if metrics.breakable_fit_mode == mode:
        return metrics.breakable_fit_advances
    metrics.breakable_fit_mode = mode

    graphemes: list[str] = []
    for gs in _get_shared_grapheme_segmenter().segment(seg):
        graphemes.append(gs.segment)
    if len(graphemes) <= 1:
        metrics.breakable_fit_advances = None
        return metrics.breakable_fit_advances

    if mode == "sum-graphemes":
        advances: list[float] = []
        for grapheme in graphemes:
            grapheme_metrics = get_segment_metrics(grapheme, cache)
            advances.append(
                get_corrected_segment_width(grapheme, grapheme_metrics, emoji_correction)
            )
        metrics.breakable_fit_advances = advances
        return metrics.breakable_fit_advances

    if mode == "pair-context" or len(graphemes) > MAX_PREFIX_FIT_GRAPHEMES:
        advances = []
        previous_grapheme: str | None = None
        previous_width = 0.0

        for grapheme in graphemes:
            grapheme_metrics = get_segment_metrics(grapheme, cache)
            current_width = get_corrected_segment_width(
                grapheme, grapheme_metrics, emoji_correction
            )

            if previous_grapheme is None:
                advances.append(current_width)
            else:
                pair = previous_grapheme + grapheme
                pair_metrics = get_segment_metrics(pair, cache)
                advances.append(
                    get_corrected_segment_width(pair, pair_metrics, emoji_correction)
                    - previous_width
                )

            previous_grapheme = grapheme
            previous_width = current_width

        metrics.breakable_fit_advances = advances
        return metrics.breakable_fit_advances

    advances = []
    prefix = ""
    prefix_width = 0.0

    for grapheme in graphemes:
        prefix += grapheme
        prefix_metrics = get_segment_metrics(prefix, cache)
        next_prefix_width = get_corrected_segment_width(prefix, prefix_metrics, emoji_correction)
        advances.append(next_prefix_width - prefix_width)
        prefix_width = next_prefix_width

    metrics.breakable_fit_advances = advances
    return metrics.breakable_fit_advances


# ---------------------------------------------------------------------------
# Font state.
# Font state.

def get_font_measurement_state(
    font: str, needs_emoji_correction: bool
) -> FontMeasurementState:
    """Prime the measure context for ``font`` and return its cache/state."""
    ctx = get_measure_context()
    ctx.font = font
    cache = get_segment_metric_cache(font)
    font_size = parse_font_size(font)
    emoji_correction = _get_emoji_correction(font, font_size) if needs_emoji_correction else 0.0
    return FontMeasurementState(
        cache=cache, font_size=font_size, emoji_correction=emoji_correction
    )


def clear_measurement_caches() -> None:
    """Drop per-font segment metrics, emoji corrections, and the segmenter."""
    global _shared_grapheme_segmenter
    _segment_metric_caches.clear()
    _emoji_correction_cache.clear()
    _shared_grapheme_segmenter = None


def clear_measurement_caches_if_oversized() -> bool:
    """Drop measurement entries after replacement when their aggregate is large.

    The font caches are process-global and keyed by segment text, not document.
    Retaining them is useful for ordinary replacements, but large, unrelated
    documents would otherwise accumulate their segment keys indefinitely.
    """
    entry_count = sum(len(cache) for cache in _segment_metric_caches.values())
    if entry_count <= MAX_RETAINED_SEGMENT_METRIC_ENTRIES:
        return False
    clear_measurement_caches()
    return True
