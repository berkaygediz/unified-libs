# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""All comparisons are EXACT: the deterministic shim computes
``u16_len(text) * size * 0.5`` and the golden widths use the
canvas default font ``16px sans-serif`` (getSegmentMetrics deliberately never
assigns ``ctx.font``). The autouse fixture below pins the shared context and
caches to that state around every test."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from unified_libs.textprep import set_measure_context
from unified_libs.textprep.measurement import (
    BreakableFitMode,
    EngineProfile,
    FontMeasurementState,
    SegmentMetrics,
    clear_measurement_caches,
    get_corrected_segment_width,
    get_engine_profile,
    get_font_measurement_state,
    get_measure_context,
    get_segment_breakable_fit_advances,
    get_segment_grapheme_widths,
    get_segment_metric_cache,
    get_segment_metrics,
    parse_font_size,
    text_may_contain_emoji,
)
from unified_libs.unicode_text.utf16 import u16_len

_TESTS = Path(__file__).parent
GOLDEN = json.loads((_TESTS / "golden" / "textprep_golden.json").read_text(encoding="utf-8"))
LINEBREAK_GOLDEN = json.loads(
    (_TESTS / "golden" / "linebreak_cases.json").read_text(encoding="utf-8")
)

#: Synthetic cache keys used by the golden vector suite's measurement section.
#: Reusing the same keys mirrors the layout run bucket-for-bucket (the values do
#: not depend on the key - but the cacheKeys assertions reproduce them).
ROW_FONT = "16px sans-serif"


@pytest.fixture(autouse=True)
def pristine_measure_context() -> Iterator[None]:
    """Pin the shared measure context + caches to the golden run's state."""
    set_measure_context(None)
    get_measure_context().font = "16px sans-serif"
    clear_measurement_caches()
    yield
    set_measure_context(None)
    get_measure_context().font = "16px sans-serif"
    clear_measurement_caches()


def _utf16_sorted(keys: list[str] | dict[str, object]) -> list[str]:
    """Sort in UTF-16 code-unit order.

    ``encode("utf-16-be")`` big-endian bytes order identically to code units,
    so a plain Python ``sorted()`` (code-point order) is NOT equivalent for
    astral-vs-U+E000..U+FFFF mixes."""
    return sorted(keys, key=lambda k: k.encode("utf-16-be"))


class TestGoldenParseFontSize:
    @pytest.mark.parametrize(
        "case",
        GOLDEN["parseFontSize"],
        ids=[ascii(c["f"]) for c in GOLDEN["parseFontSize"]],
    )
    def test_matches_golden(self, case: dict) -> None:
        assert parse_font_size(case["f"]) == case["size"]

    @pytest.mark.parametrize(
        ("font", "expected"),
        [
            ("", 16.0),  
            ("12", 16.0),
            ("12.5", 16.0),  # number without a px unit is not a match
            (" 12.5px  ", 12.5),  # match anywhere in the string, whitespace-tolerant
            ("0px", 0.0),  # 0 is falsy in the `m ? parse_float : 16` rule - but m is truthy
            ("-3px", 3.0),  
            ("16PX", 16.0),  
            ("1.5.5px", 5.5),  # leftmost position where the whole pattern matches
            ("px", 16.0),
        ],
    )
    def test_rule_edges(self, font: str, expected: float) -> None:
        assert parse_font_size(font) == expected


class TestGoldenGetSegmentMetrics:
    @pytest.mark.parametrize(
        "row",
        GOLDEN["getSegmentMetrics"],
        ids=[f"{i}:{ascii(r['seg'])}" for i, r in enumerate(GOLDEN["getSegmentMetrics"])],
    )
    def test_matches_golden(self, row: dict) -> None:
        cache = get_segment_metric_cache(row["font"])
        m = get_segment_metrics(row["seg"], cache)
        assert m.width == row["width"]
        assert m.contains_cjk is row["containsCJK"]

        assert m.emoji_count == row["emojiCount"]
        assert m.breakable_fit_mode == row["breakableFitMode"]
        assert m.breakable_fit_advances == row["breakableFitAdvances"]


class TestSegmentMetricCaching:
    def test_cache_is_per_font_and_identity_stable(self) -> None:
        a = get_segment_metric_cache("font-a")
        b = get_segment_metric_cache("font-a")
        c = get_segment_metric_cache("font-b")
        assert a is b
        assert a is not c

    def test_metrics_object_is_cached_per_segment(self) -> None:
        cache = get_segment_metric_cache("400 16px Carlito")
        first = get_segment_metrics("cached-sentinel", cache)
        second = get_segment_metrics("cached-sentinel", cache)
        assert isinstance(first, SegmentMetrics)
        assert first is second
        assert cache["cached-sentinel"] is first

    def test_get_segment_metrics_never_assigns_ctx_font(self) -> None:

        # font; only getFontMeasurementState assigns ctx.font.
        ctx = get_measure_context()
        ctx.font = "16px sans-serif"
        get_segment_metrics("fontless", get_segment_metric_cache("some-font"))
        assert ctx.font == "16px sans-serif"

    def test_clear_measurement_caches_drops_font_scoped_caches(self) -> None:
        before = get_segment_metric_cache("clear-me")
        get_segment_metrics("s", before)
        clear_measurement_caches()
        after = get_segment_metric_cache("clear-me")
        assert after is not before
        assert "s" not in after


class TestGoldenEngineProfile:
    def test_matches_golden(self) -> None:
        expected = LINEBREAK_GOLDEN["engineProfile"]
        assert get_engine_profile() == EngineProfile(
            line_fit_epsilon=expected["lineFitEpsilon"],
            carry_cjk_after_closing_quote=expected["carryCJKAfterClosingQuote"],
            break_keep_all_after_punctuation=expected["breakKeepAllAfterPunctuation"],
            prefer_prefix_widths_for_breakable_runs=expected[
                "preferPrefixWidthsForBreakableRuns"
            ],
            prefer_early_soft_hyphen_break=expected["preferEarlySoftHyphenBreak"],
        )

    def test_profile_is_cached(self) -> None:
        assert get_engine_profile() is get_engine_profile()


class TestGoldenFontMeasurementState:
    @pytest.mark.parametrize(
        "row",
        LINEBREAK_GOLDEN["fontMeasurementState"],
        ids=[
            f"{ascii(r['font'])}:needs={r['needs']}"
            for r in LINEBREAK_GOLDEN["fontMeasurementState"]
        ],
    )
    def test_matches_golden(self, row: dict) -> None:
        state = get_font_measurement_state(row["font"], row["needs"])
        assert isinstance(state, FontMeasurementState)
        assert state.font_size == row["fontSize"]
        assert state.emoji_correction == row["emojiCorrection"]

        # getSegmentMetrics calls, and the cache is the font-scoped one.
        assert state.cache is get_segment_metric_cache(row["font"])
        assert get_measure_context().font == row["font"]


class TestGoldenTextMayContainEmoji:
    @pytest.mark.parametrize(
        "case",
        LINEBREAK_GOLDEN["textMayContainEmoji"],
        ids=[ascii(c["t"]) for c in LINEBREAK_GOLDEN["textMayContainEmoji"]],
    )
    def test_matches_golden(self, case: dict) -> None:
        # The baked ranges in char_classes.py against the golden text (see
        # measurement.py module docstring).
        assert text_may_contain_emoji(case["t"]) is case["r"]


class TestGoldenSegmentGraphemeWidths:
    @pytest.mark.parametrize(
        "case",
        LINEBREAK_GOLDEN["segmentGraphemeWidths"],
        ids=[ascii(c["s"]) for c in LINEBREAK_GOLDEN["segmentGraphemeWidths"]],
    )
    def test_matches_golden(self, case: dict) -> None:
        # The golden vectors use the shared "16px sans-serif" measurement
        # context; a fresh cache per row is value-equivalent because the
        # context font is pinned by the fixture.
        state = get_font_measurement_state(ROW_FONT, False)
        widths = get_segment_grapheme_widths(case["s"], state.cache, 0.0)
        assert widths == case["widths"]


class TestGoldenCorrectedSegmentWidths:
    @pytest.mark.parametrize(
        "row",
        LINEBREAK_GOLDEN["correctedSegmentWidths"],
        ids=[
            f"{i}:{ascii(r['seg'])}@{r['correction']}"
            for i, r in enumerate(LINEBREAK_GOLDEN["correctedSegmentWidths"])
        ],
    )
    def test_matches_golden(self, row: dict) -> None:
        cache = get_segment_metric_cache(f"corrected:{row['seg']}:{row['correction']}")
        m = get_segment_metrics(row["seg"], cache)
        got = get_corrected_segment_width(row["seg"], m, row["correction"])
        assert got == row["width"]
        if row["correction"] != 0:
            # Nonzero correction is the only path that memoizes emojiCount on
            # the cached metrics object.
            assert m.emoji_count is not None


class TestGoldenBreakableFitAdvances:
    @pytest.mark.parametrize(
        "index",
        range(len(LINEBREAK_GOLDEN["breakableFitAdvances"])),
        ids=[
            f"{i}-{r['mode']}-len{len(r['seg'])}"
            for i, r in enumerate(LINEBREAK_GOLDEN["breakableFitAdvances"])
        ],
    )
    def test_matches_golden(self, index: int) -> None:
        row = LINEBREAK_GOLDEN["breakableFitAdvances"][index]
        cache = get_segment_metric_cache(f"fit:{index}")
        m = get_segment_metrics(row["seg"], cache)
        advances = get_segment_breakable_fit_advances(
            row["seg"], m, cache, 0.0, row["mode"]
        )
        assert advances == row["advances"]
        assert m.breakable_fit_mode == row["mode"]
        assert m.breakable_fit_advances == row["advances"]
        # Observed cache contents: pins which sub-keys the mode computed
        # (prefix vs pair vs per-grapheme) - UTF-16 order to match the UTF-16 sort.
        assert _utf16_sorted(cache) == row["cacheKeys"]


class TestBreakableFitModeCaching:
    def _metrics(self, seg: str, bucket: str) -> tuple[SegmentMetrics, dict[str, SegmentMetrics]]:
        cache = get_segment_metric_cache(bucket)
        return get_segment_metrics(seg, cache), cache

    def test_same_mode_returns_same_object_until_mode_changes(self) -> None:
        m, cache = self._metrics("abcdef", "mode-cache-test")
        first = get_segment_breakable_fit_advances("abcdef", m, cache, 0.0, "sum-graphemes")
        assert first == [8.0] * 6
        again = get_segment_breakable_fit_advances("abcdef", m, cache, 0.0, "sum-graphemes")
        assert again is first
        assert m.breakable_fit_mode == "sum-graphemes"
        switched = get_segment_breakable_fit_advances("abcdef", m, cache, 0.0, "pair-context")
        assert switched is not first  # mode mismatch recomputes onto the object
        assert switched == [8.0] * 6
        assert m.breakable_fit_mode == "pair-context"
        assert m.breakable_fit_advances is switched

    def test_single_grapheme_advances_are_none(self) -> None:
        m, cache = self._metrics("x", "single-grapheme-test")
        assert get_segment_breakable_fit_advances("x", m, cache, 0.0, "sum-graphemes") is None

        # short-circuits a repeat call with the same mode.
        assert m.breakable_fit_advances is None
        assert m.breakable_fit_mode == "sum-graphemes"
        assert get_segment_breakable_fit_advances("x", m, cache, 0.0, "sum-graphemes") is None

    @pytest.mark.parametrize("mode", ["sum-graphemes", "segment-prefixes", "pair-context"])
    def test_empty_segment_advances_are_none(self, mode: BreakableFitMode) -> None:
        m, cache = self._metrics("", f"empty-segment-{mode}")
        assert get_segment_breakable_fit_advances("", m, cache, 0.0, mode) is None

    def test_corrections_zero_returns_metrics_width_unchanged(self) -> None:
        cache = get_segment_metric_cache(ROW_FONT)
        m = get_segment_metrics("abc", cache)
        assert get_corrected_segment_width("abc", m, 0.0) == m.width

    def test_nonzero_correction_subtracts_emoji_overhang(self) -> None:
        cache = get_segment_metric_cache("correction-synthetic")
        m = get_segment_metrics("a\U0001F600b", cache)  # u16 len 4 -> 32 at 16px
        assert m.width == 32
        assert get_corrected_segment_width("a\U0001F600b", m, 5.0) == 27
        assert m.emoji_count == 1
        # Second call: memoized emoji_count, same result.
        assert get_corrected_segment_width("a\U0001F600b", m, 5.0) == 27


class TestPrefixFitBranch:
    def test_cache_keys_pin_the_96_vs_97_grapheme_branch(self) -> None:
        """The golden rows show the branch structure: 'segment-prefixes'
        on 96 graphemes stores one growing prefix per grapheme (96 keys); on
        97 it falls back to the pair-context model (segment + 25 single
        graphemes + 25 pairs = 51 keys). The parametrized golden test above
        reproduces both key sets exactly."""
        by_key = {(len(r["seg"]), r["mode"]): r for r in LINEBREAK_GOLDEN["breakableFitAdvances"]}
        prefix96 = by_key[(96, "segment-prefixes")]
        prefix97 = by_key[(97, "segment-prefixes")]
        assert len(prefix96["advances"]) == 96
        assert len(prefix96["cacheKeys"]) == 96
        assert len(prefix97["advances"]) == 97
        assert len(prefix97["cacheKeys"]) == 51


class _FakeTextMetrics:
    """Minimal TextMetrics stand-in (width + font boxes)."""

    __slots__ = ("width", "font_bounding_box_ascent", "font_bounding_box_descent")

    def __init__(self, width: float, ascent: float, descent: float) -> None:
        self.width = width
        self.font_bounding_box_ascent = ascent
        self.font_bounding_box_descent = descent


class _FakeMeasureContext:
    """Injected MeasureContext with its own font state (same measure formula)."""

    __slots__ = ("font",)

    def __init__(self) -> None:
        self.font = "16px fake"

    def measure_text(self, text: str) -> _FakeTextMetrics:
        m = re.search(r"(\d+(?:\.\d+)?)px", self.font)
        size = float(m.group(1)) if m else 16.0
        return _FakeTextMetrics(u16_len(text) * size * 0.5, size * 0.8, size * 0.2)


class TestMeasureContextSwap:
    def test_get_measure_context_follows_set_measure_context(self) -> None:
        # Port decision (measurement.py): get_measure_context routes through
        # metrics' current-context seam instead of caching a context, so a
        # Qt host or test shim installed later is honored live.
        fake = _FakeMeasureContext()
        set_measure_context(fake)
        try:
            assert get_measure_context() is fake
            clear_measurement_caches()
            state = get_font_measurement_state("7px fake-font", False)
            assert fake.font == "7px fake-font"  
            m = get_segment_metrics("abc", state.cache)
            assert m.width == u16_len("abc") * 7 * 0.5
        finally:
            set_measure_context(None)
