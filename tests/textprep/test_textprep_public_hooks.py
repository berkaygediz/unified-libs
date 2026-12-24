# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Public textprep exports, cache hooks, and line-text edge cases."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

import unified_libs.textprep as textprep
from unified_libs.textprep import (
    clear_cache,
    clear_measurement_caches_if_oversized,
    deterministic_context,
    get_measure_context,
    layout_core,
    measurement,
    prepare_with_segments,
    rich_inline,
    set_cache_scope_provider,
    set_measure_context,
)
from unified_libs.textprep.analysis import SegmentBreakKind
from unified_libs.textprep.line_text import (
    build_line_text_from_range,
    clear_line_text_caches,
    get_line_text_cache,
)
from unified_libs.textprep.measurement import (
    get_segment_metric_cache,
    get_segment_metrics,
    text_may_contain_emoji,
)

FONT = "16px sans-serif"


class _Metrics:
    __slots__ = ("width", "font_bounding_box_ascent", "font_bounding_box_descent")

    def __init__(self, width: float) -> None:
        self.width = width
        self.font_bounding_box_ascent = 12.0
        self.font_bounding_box_descent = 3.0


class _FakeContext:
    def __init__(self) -> None:
        self.font = "16px fake"

    def measure_text(self, text: str) -> _Metrics:
        return _Metrics(len(text) * 10.0)


@pytest.fixture(autouse=True)
def _restore_textprep_state() -> Iterator[None]:
    set_measure_context(None)
    set_cache_scope_provider(None)
    clear_cache()
    clear_line_text_caches()
    yield
    set_measure_context(None)
    set_cache_scope_provider(None)
    clear_cache()
    clear_line_text_caches()


def test_public_package_and_module_exports_are_coherent() -> None:
    for name in (
        "deterministic_context",
        "clear_measurement_caches_if_oversized",
        "set_cache_scope_provider",
        "get_measure_context",
    ):
        assert name in textprep.__all__
        assert hasattr(textprep, name)
    assert "deterministic_context" in measurement.__all__
    assert "clear_measurement_caches_if_oversized" in measurement.__all__
    assert "set_cache_scope_provider" in layout_core.__all__
    assert "PreparedRichInlineItem" in rich_inline.__all__
    assert hasattr(rich_inline, "PreparedRichInlineItem")


def test_deterministic_context_is_stable_and_independent_of_injected_context() -> None:
    default = deterministic_context()
    assert get_measure_context() is default
    assert default.measure_text("ab").width == 16.0

    fake = _FakeContext()
    set_measure_context(fake)
    assert get_measure_context() is fake
    assert deterministic_context() is default
    assert deterministic_context() is not fake


def test_clear_measurement_caches_if_oversized_threshold(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(measurement, "MAX_RETAINED_SEGMENT_METRIC_ENTRIES", 2)
    cache = get_segment_metric_cache("oversize-font")
    for segment in ("a", "bb", "ccc"):
        get_segment_metrics(segment, cache)
    assert len(cache) == 3
    assert clear_measurement_caches_if_oversized() is True
    fresh = get_segment_metric_cache("oversize-font")
    assert fresh is not cache
    assert fresh == {}

    get_segment_metrics("a", fresh)
    get_segment_metrics("bb", fresh)
    assert clear_measurement_caches_if_oversized() is False
    assert get_segment_metric_cache("oversize-font") is fresh
    assert set(fresh) == {"a", "bb"}


def test_set_cache_scope_provider_participates_in_prepared_cache_key() -> None:
    scope = {"value": "scope-a"}
    calls: list[str] = []

    def provider() -> str:
        calls.append(scope["value"])
        return scope["value"]

    set_cache_scope_provider(provider)
    first = prepare_with_segments("hello", FONT)
    second = prepare_with_segments("hello", FONT)
    assert calls == ["scope-a", "scope-a"]
    assert first is not second  # fresh shells
    assert first.widths is second.widths  # shared cached arrays
    assert len(layout_core._prepared_cache) == 1

    scope["value"] = "scope-b"
    third = prepare_with_segments("hello", FONT)
    assert calls[-1] == "scope-b"
    assert third.widths is not first.widths
    assert len(layout_core._prepared_cache) == 2
    assert {key[-1] for key in layout_core._prepared_cache} == {
        "scope-a",
        "scope-b",
    }

    set_cache_scope_provider(None)
    plain = prepare_with_segments("hello", FONT)
    assert len(layout_core._prepared_cache) == 3
    assert any(key[-1] is None for key in layout_core._prepared_cache)
    assert plain.widths == first.widths


def test_clear_cache_preserve_prepared_keeps_prepared_memo_only() -> None:
    prepared = prepare_with_segments("hello", FONT)
    prepared_cache_size = len(layout_core._prepared_cache)
    assert prepared_cache_size == 1
    metrics_cache = get_segment_metric_cache(FONT)
    get_segment_metrics("hello", metrics_cache)
    line_cache = get_line_text_cache(prepared)
    line_cache[0] = ["x"]

    clear_cache(preserve_prepared=True)
    assert len(layout_core._prepared_cache) == prepared_cache_size
    assert get_segment_metric_cache(FONT) is not metrics_cache
    assert get_segment_metric_cache(FONT) == {}
    fresh_line_cache = get_line_text_cache(prepared)
    assert fresh_line_cache is not line_cache
    assert fresh_line_cache == {}

    again = prepare_with_segments("hello", FONT)
    assert again.widths is prepared.widths  # served from the preserved master

    clear_cache()
    assert not layout_core._prepared_cache


@pytest.mark.parametrize(
    ("codepoint", "expected"),
    [
        (0xFE0F, True),  # variation selector literal branch
        (0x20E3, True),  # combining enclosing keycap literal branch
        (0x00A9, True),  # Extended_Pictographic only
        (0x1F1E6, True),  # Regional_Indicator branch
        (0x1F3FB, True),  # Emoji_Presentation-only branch
        (0x1F600, True),  # emoji presentation + extended pictographic
        (ord("A"), False),
        (0x10FFFF, False),
    ],
)
def test_is_maybe_emoji_branches(codepoint: int, expected: bool) -> None:
    assert measurement._is_maybe_emoji(codepoint) is expected
    assert text_may_contain_emoji(chr(codepoint)) is expected


@dataclass(frozen=True, slots=True, weakref_slot=True)
class _Prepared:
    segments: tuple[str, ...]
    kinds: tuple[SegmentBreakKind, ...]


def _prepared(
    segments: tuple[str, ...], kinds: tuple[SegmentBreakKind, ...]
) -> _Prepared:
    return _Prepared(segments, kinds)


def test_line_text_discretionary_hyphens_and_invisible_segments() -> None:
    prepared = _prepared(
        ("co", "\u00ad", "operate"),
        ("text", "soft-hyphen", "text"),
    )
    cache = get_line_text_cache(prepared)

    assert build_line_text_from_range(prepared, cache, 0, 0, 2, 0) == "co-"
    # A line that continues past the soft hyphen must not insert a hyphen.
    assert build_line_text_from_range(prepared, cache, 0, 0, 2, 3) == "coope"
    assert build_line_text_from_range(prepared, cache, 0, 0, 3, 0) == "cooperate"
    assert build_line_text_from_range(prepared, cache, 2, 0, 3, 0) == "operate"
    assert build_line_text_from_range(prepared, cache, 2, 2, 3, 0) == "erate"
    # Ending before the soft-hyphen segment itself takes no discretionary hyphen.
    assert build_line_text_from_range(prepared, cache, 0, 0, 1, 0) == "co"

    hard = _prepared(("a", "\n", "b"), ("text", "hard-break", "text"))
    hard_cache = get_line_text_cache(hard)
    assert build_line_text_from_range(hard, hard_cache, 0, 0, 3, 0) == "ab"


def test_line_text_slices_partial_segments_by_grapheme() -> None:
    prepared = _prepared(("e\u0301x",), ("text",))
    cache = get_line_text_cache(prepared)
    assert build_line_text_from_range(prepared, cache, 0, 0, 0, 1) == "e\u0301"
    assert build_line_text_from_range(prepared, cache, 0, 1, 0, 2) == "x"

    two = _prepared(("e\u0301", "xy"), ("text", "text"))
    two_cache = get_line_text_cache(two)
    assert build_line_text_from_range(two, two_cache, 0, 1, 1, 1) == "x"
