# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Per-prepared line text reconstruction (range → visible string).

The line-text cache is a :class:`weakref.WeakKeyDictionary` keyed by the
prepared object. A prepared type used with :func:`get_line_text_cache` must
therefore be weak-referenceable and hashable. Frozen slots dataclasses need
``weakref_slot=True`` (or a base carrying ``__slots__ = ("__weakref__",)``);
lookup follows the object's ``__hash__``/``__eq__`` semantics, so
identity-hashed prepared objects (``PreparedText``) receive per-object entries
while value-hashed test doubles share entries by value.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from weakref import WeakKeyDictionary

from unified_libs.unicode_text.segmenter import GraphemeSegmenter

from .analysis import SegmentBreakKind

__all__ = [
    "PreparedTextWithSegments",
    "build_line_text_from_range",
    "clear_line_text_caches",
    "get_line_text_cache",
]


class PreparedTextWithSegments(Protocol):
    """
    Read-only property members so any concrete prepared type with compatible
    ``segments`` / ``kinds`` attributes satisfies the protocol covariantly.
    """

    @property
    def segments(self) -> Sequence[str]:
        """Segment text aligned with the parallel arrays."""

    @property
    def kinds(self) -> Sequence[SegmentBreakKind]:
        """Break behavior per segment."""


LineTextCache = dict[int, list[str]]

_shared_grapheme_segmenter: GraphemeSegmenter | None = None
_shared_line_text_caches: WeakKeyDictionary[PreparedTextWithSegments, LineTextCache] = (
    WeakKeyDictionary()
)


def _get_shared_grapheme_segmenter() -> GraphemeSegmenter:
    global _shared_grapheme_segmenter
    if _shared_grapheme_segmenter is None:
        _shared_grapheme_segmenter = GraphemeSegmenter()
    return _shared_grapheme_segmenter


def _get_segment_graphemes(
    segment_index: int,
    segments: Sequence[str],
    cache: LineTextCache,
) -> list[str]:
    graphemes = cache.get(segment_index)
    if graphemes is not None:
        return graphemes

    graphemes = []
    for gs in _get_shared_grapheme_segmenter().segment(segments[segment_index]):
        graphemes.append(gs.segment)
    cache[segment_index] = graphemes
    return graphemes


def _line_has_discretionary_hyphen(
    kinds: Sequence[SegmentBreakKind],
    start_segment_index: int,
    end_segment_index: int,
    end_grapheme_index: int,
) -> bool:
    return (
        end_grapheme_index == 0
        and end_segment_index > start_segment_index
        and kinds[end_segment_index - 1] == "soft-hyphen"
    )


def _append_segment_grapheme_range(
    text: str,
    graphemes: list[str],
    start_grapheme_index: int,
    end_grapheme_index: int,
) -> str:
    for i in range(start_grapheme_index, end_grapheme_index):
        text += graphemes[i]
    return text


def get_line_text_cache(prepared: PreparedTextWithSegments) -> LineTextCache:
    """Return the line-text grapheme cache for ``prepared``.

    The key must be weak-referenceable and hashable; see the module docstring
    for the cache's hash/equality semantics.
    """
    cache = _shared_line_text_caches.get(prepared)
    if cache is not None:
        return cache

    cache = {}
    _shared_line_text_caches[prepared] = cache
    return cache


def build_line_text_from_range(
    prepared: PreparedTextWithSegments,
    cache: LineTextCache,
    start_segment_index: int,
    start_grapheme_index: int,
    end_segment_index: int,
    end_grapheme_index: int,
) -> str:
    """
    Reconstructs the visible text of a line range: soft-hyphen and hard-break
    segments are invisible (the discretionary hyphen is materialized as a
    literal ``-`` only when the line ended exactly before one), and a partial
    start segment is sliced by grapheme index.
    """
    text = ""
    ends_with_discretionary_hyphen = _line_has_discretionary_hyphen(
        prepared.kinds,
        start_segment_index,
        end_segment_index,
        end_grapheme_index,
    )

    for i in range(start_segment_index, end_segment_index):
        if prepared.kinds[i] in ("soft-hyphen", "hard-break"):
            continue
        if i == start_segment_index and start_grapheme_index > 0:
            graphemes = _get_segment_graphemes(i, prepared.segments, cache)
            text = _append_segment_grapheme_range(
                text, graphemes, start_grapheme_index, len(graphemes)
            )
        else:
            text += prepared.segments[i]

    if end_grapheme_index > 0:
        if ends_with_discretionary_hyphen:
            text += "-"
        graphemes = _get_segment_graphemes(end_segment_index, prepared.segments, cache)
        text = _append_segment_grapheme_range(
            text,
            graphemes,
            start_grapheme_index if start_segment_index == end_segment_index else 0,
            end_grapheme_index,
        )
    elif ends_with_discretionary_hyphen:
        text += "-"

    return text


def clear_line_text_caches() -> None:
    """Drop all line-text caches and the shared grapheme segmenter."""
    global _shared_grapheme_segmenter, _shared_line_text_caches
    _shared_line_text_caches = WeakKeyDictionary()
    _shared_grapheme_segmenter = None
