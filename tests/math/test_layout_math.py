# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for ``unified_libs.math.layout.layout_math`` - typesetter geometry.

DETERMINISTIC stub font (no paint surface / no real metrics), so the assertions
pin layout rules rather than glyph shapes: fractions stack a bar between a raised
numerator and a lowered denominator, scripts sit above/below the baseline,
radicals draw a vinculum, etc. The cases cover six groups in thirteen tests.

Also covers the ``equation_box`` memo bridge: repeated
calls return the SAME box object (cache hit), and the default deterministic
measure context means no host install is needed."""

from __future__ import annotations

import pytest

from unified_libs.math.layout import equation_layout
from unified_libs.math.layout.equation_layout import EQUATION_DISPLAY_PX, equation_box
from unified_libs.math.layout.layout_math import (
    MathLayoutCtx,
    MathStyle,
    layout_math_node,
    layout_math_row,
)
from unified_libs.math.layout.math_alpha import styled_math_text
from unified_libs.math.layout.math_box import MathBox, PlacedGlyph, box_height
from unified_libs.math.layout.math_font import GlyphMetrics, MathConstants, default_math_constants
from unified_libs.math.math_ast import MathEquation, MathIdent, MathLimit, MathOperator, MathRow
from unified_libs.math.mathml.parse import parse_mathml

SIZE = 20.0


def _mi(ch: str) -> str:
    return styled_math_text(ch, None)


class _StubFont:
    """Deterministic font: every glyph 0.5em wide, 0.7em up, 0.2em down.


    units) so a single astral math-italic glyph counts as one, like a real
    font - Python's ``len(text)`` counts code points too.
    """

    family = "stub"

    def measure(self, text: str, size_px: float, italic: bool, bold: bool) -> GlyphMetrics:
        return GlyphMetrics(
            width=len(text) * size_px * 0.5,
            ascent=size_px * 0.7,
            descent=size_px * 0.2,
            italic_correction=0.0,
        )

    def constants(self, size_px: float) -> MathConstants:
        return default_math_constants(size_px)


class _ZeroAdvanceAccentFont(_StubFont):
    """Stub the real STIX metric: the combining vector mark has no advance."""

    def measure(self, text: str, size_px: float, italic: bool, bold: bool) -> GlyphMetrics:
        if text == "\u20d7":
            return GlyphMetrics(
                width=0.0,
                ascent=size_px * 0.7,
                descent=size_px * 0.2,
                italic_correction=0.0,
            )
        return super().measure(text, size_px, italic, bold)


_STUB = _StubFont()
_CTX = MathLayoutCtx(font=_STUB, style=MathStyle(size_px=SIZE, cramped=False))
_DCTX = MathLayoutCtx(font=_STUB, style=MathStyle(size_px=SIZE, cramped=False, display=True))


def layout(mathml: str, ctx: MathLayoutCtx = _CTX) -> MathBox:
    return layout_math_row(parse_mathml(mathml).root.children, ctx)


def glyph(box: MathBox, text: str) -> PlacedGlyph | None:
    return next((g for g in box.glyphs if g.text == text), None)


class TestAtomsAndRows:

    def test_lays_a_single_identifier_as_one_glyph(self) -> None:
        b = layout("<math><mi>x</mi></math>")
        assert len(b.glyphs) == 1
        # Remapped to U+1D465 MATHEMATICAL ITALIC SMALL X, drawn upright.
        assert b.glyphs[0].text == _mi("x")
        assert b.glyphs[0].italic is False
        assert _mi("x") == chr(0x1D465)

    def test_inserts_spacing_around_a_binary_operator(self) -> None:
        tight = layout("<math><mi>x</mi><mi>y</mi></math>").width
        spaced = layout("<math><mi>x</mi><mo>+</mo><mi>y</mi></math>").width
        # x + y is wider than the bare glyph advances (medium space both sides).
        assert spaced > tight + SIZE * 0.5

    def test_treats_a_leading_minus_as_unary(self) -> None:
        unary = layout("<math><mo>-</mo><mi>x</mi></math>")
        minus = glyph(unary, "\u2212")
        assert minus is not None
        assert minus.x == pytest.approx(0.0, abs=1e-9)

    def test_maps_a_multi_character_identifier_per_character(self) -> None:
        b = layout("<math><mi>MT</mi></math>")
        assert len(b.glyphs) == 1
        assert b.glyphs[0].text == chr(0x1D440) + chr(0x1D447)

    def test_stretches_a_vector_accent_across_its_base(self) -> None:
        box = layout_math_node(
            MathLimit(
                base=MathRow((MathIdent("MT"),)),
                over=MathOperator("\u20d7"),
                accent=True,
            ),
            _CTX,
        )
        arrow = glyph(box, "\u20d7")
        assert arrow is not None
        assert arrow.scale_x == pytest.approx(20.0 / 7.0, abs=1e-6)

    def test_stretches_zero_advance_vector_accent_over_and_under_without_changing_raw_mark(
        self,
    ) -> None:
        ctx = MathLayoutCtx(
            font=_ZeroAdvanceAccentFont(),
            style=MathStyle(size_px=SIZE, cramped=False),
        )
        raw = layout_math_node(MathOperator("\u20d7"), ctx)
        raw_mark = glyph(raw, "\u20d7")
        assert raw_mark is not None
        assert raw.width == 0.0
        assert raw_mark.scale_x == 1.0

        base = MathIdent("MT")
        over = layout_math_node(
            MathLimit(
                base=base,
                over=MathOperator("\u20d7"),
                accent=True,
            ),
            ctx,
        )
        over_arrow = glyph(over, "\u20d7")
        assert over_arrow is not None
        assert over_arrow.scale_x > 1.0

        under = layout_math_node(
            MathLimit(
                base=base,
                under=MathOperator("\u20d7"),
                accent_under=True,
            ),
            ctx,
        )
        under_arrow = glyph(under, "\u20d7")
        assert under_arrow is not None
        assert under_arrow.scale_x > 1.0


class TestFractions:

    def test_stacks_raised_num_over_lowered_den_with_a_bar(self) -> None:
        b = layout("<math><mfrac><mn>1</mn><mn>2</mn></mfrac></math>")
        one, two = glyph(b, "1"), glyph(b, "2")
        assert one is not None and two is not None
        assert one.y < 0  # numerator above baseline
        assert two.y > 0  # denominator below baseline
        assert len(b.rules) >= 1  # the fraction bar
        assert box_height(b) > SIZE  # taller than a single glyph

    def test_omits_the_bar_when_thickness_is_zero(self) -> None:
        b = layout('<math><mfrac linethickness="0"><mn>1</mn><mn>2</mn></mfrac></math>')
        assert len(b.rules) == 0


class TestScripts:

    def test_raises_a_superscript_and_shrinks_it(self) -> None:
        b = layout("<math><msup><mi>x</mi><mn>2</mn></msup></math>")
        two = glyph(b, "2")
        assert two is not None
        assert two.y < 0
        assert two.size_px < SIZE  # script size reduction

    def test_lowers_a_subscript_below_the_baseline(self) -> None:
        b = layout("<math><msub><mi>a</mi><mi>n</mi></msub></math>")
        n = glyph(b, _mi("n"))
        assert n is not None
        assert n.y > 0

    def test_places_both_scripts_on_a_sub_sup(self) -> None:
        b = layout("<math><msubsup><mi>x</mi><mn>0</mn><mn>1</mn></msubsup></math>")
        zero, one = glyph(b, "0"), glyph(b, "1")
        assert zero is not None and one is not None
        assert zero.y > 0
        assert one.y < 0

    def test_display_style_limits_vs_scripts(self) -> None:
        intg = layout(
            "<math><msubsup><mo>∫</mo><mn>0</mn><mn>1</mn></msubsup></math>", _DCTX
        )
        sum_ = layout(
            "<math><msubsup><mo>∑</mo><mn>0</mn><mn>1</mn></msubsup></math>", _DCTX
        )
        # The integral's lower bound stays a subscript (to the RIGHT of the
        # operator); the sum's lower bound is a limit, centered under it (further left).
        int_zero, sum_zero = glyph(intg, "0"), glyph(sum_, "0")
        assert int_zero is not None and sum_zero is not None
        assert int_zero.x > sum_zero.x


class TestStretchyFences:

    def test_grows_the_delimiter_glyphs_to_match_tall_content(self) -> None:
        small = layout("<math><mfenced open='(' close=')'><mi>x</mi></mfenced></math>")
        tall = layout(
            "<math><mfenced open='(' close=')'>"
            "<mfrac><mn>1</mn><mn>2</mn></mfrac></mfenced></math>"
        )
        small_paren, tall_paren = glyph(small, "("), glyph(tall, "(")
        assert small_paren is not None and tall_paren is not None
        # The fraction is taller than a single glyph, so its parens grow.
        assert tall_paren.size_px > small_paren.size_px

    def test_keeps_delimiters_at_base_size_around_scripted_terms(self) -> None:
        b = layout(
            "<math><mfenced open='(' close=')'><mrow>"
            "<msub><mi>x</mi><mn>0</mn></msub><mo>,</mo>"
            "<msub><mi>y</mi><mn>1</mn></msub>"
            "</mrow></mfenced></math>"
        )
        open_paren, close_paren = glyph(b, "("), glyph(b, ")")
        assert open_paren is not None and close_paren is not None
        assert open_paren.size_px == pytest.approx(SIZE)
        assert close_paren.size_px == pytest.approx(SIZE)


class TestRadicals:

    def test_draws_a_surd_and_a_vinculum_over_the_radicand(self) -> None:
        b = layout("<math><msqrt><mrow><mi>x</mi><mo>+</mo><mn>1</mn></mrow></msqrt></math>")
        assert glyph(b, "√") is not None
        assert len(b.rules) >= 1  # vinculum
        # radicand glyphs are shifted right of the surd
        x = glyph(b, _mi("x"))
        assert x is not None
        assert x.x > 0


class TestCompositeRobustness:

    def test_lays_out_the_quadratic_formula(self) -> None:
        quad = (
            "<math><mi>x</mi><mo>=</mo><mfrac>"
            "<mrow><mo>-</mo><mi>b</mi><mo>±</mo><msqrt><mrow><msup><mi>b</mi><mn>2</mn></msup>"
            "<mo>-</mo><mn>4</mn><mi>a</mi><mi>c</mi></mrow></msqrt></mrow>"
            "<mrow><mn>2</mn><mi>a</mi></mrow></mfrac></math>"
        )
        b = layout(quad)
        assert b.width > 0
        assert box_height(b) > SIZE
        assert glyph(b, "√") is not None

    def test_handles_an_n_ary_sum(self) -> None:
        b = layout(
            "<math><mrow><munderover><mo>∑</mo>"
            "<mrow><mi>i</mi><mo>=</mo><mn>1</mn></mrow><mi>n</mi></munderover><mi>i</mi></mrow></math>"
        )
        assert glyph(b, "∑") is not None
        assert b.width > 0


def test_math_caret_stops_track_source_paths_and_text_offsets() -> None:
    box = layout(
        "<math><mfrac><mi>a</mi><mi>bc</mi></mfrac>"
        "<msup><mi>x</mi><mi>n</mi></msup></math>"
    )

    stops = {(stop.path, stop.offset): stop for stop in box.caret_stops}

    assert ((0, 0), 0) in stops
    assert ((0, 0), 1) in stops
    assert ((0, 1), 0) in stops
    assert ((0, 1), 2) in stops
    assert ((1, 0), 0) in stops
    assert ((1, 1), 1) in stops
    assert stops[((0, 0), 0)].y < stops[((0, 1), 0)].y
    assert stops[((1, 1), 0)].y < stops[((1, 0), 0)].y


def test_math_caret_stops_follow_fraction_and_script_transforms() -> None:
    box = layout(
        "<math><mfrac><mi>ab</mi><mi>c</mi></mfrac>"
        "<msubsup><mi>x</mi><mi>i</mi><mi>j</mi></msubsup></math>"
    )
    scaled = equation_layout.scale_box(box, 0.5)

    original = {(stop.path, stop.offset): stop for stop in box.caret_stops}
    transformed = {(stop.path, stop.offset): stop for stop in scaled.caret_stops}
    assert original.keys() == transformed.keys()
    for key, stop in original.items():
        scaled_stop = transformed[key]
        assert scaled_stop.x == pytest.approx(stop.x * 0.5)
        assert scaled_stop.y == pytest.approx(stop.y * 0.5)
        assert scaled_stop.ascent == pytest.approx(stop.ascent * 0.5)
        assert scaled_stop.descent == pytest.approx(stop.descent * 0.5)


class TestEquationBox:

    def test_display_px_constant(self) -> None:
        assert EQUATION_DISPLAY_PX == 22.0

    def test_repeated_layouts_return_the_same_box(self) -> None:
        eq = MathEquation(root=MathRow(children=(MathIdent(text="x"),)), display=True)
        first = equation_box(eq, "serif", 20.0)
        second = equation_box(eq, "serif", 20.0)
        assert first is second  # cache hit
        # A different (family, size) key misses the memo and lays out afresh.
        other = equation_box(eq, "serif", 16.0)
        assert other is not first
        assert other.width != first.width  # smaller size, narrower box
        equation_layout._BOX_CACHE.pop(eq, None)

    def test_memo_key_is_per_equation(self) -> None:
        a = MathEquation(root=MathRow(children=(MathIdent(text="x"),)), display=False)
        b = MathEquation(root=MathRow(children=(MathIdent(text="y"),)), display=False)
        box_a = equation_box(a, "serif", 18.0)
        box_b = equation_box(b, "serif", 18.0)
        assert box_a is not box_b
        assert equation_box(a, "serif", 18.0) is box_a
        # The caches are module state; drop our keys so later runs stay hermetic.
        equation_layout._BOX_CACHE.pop(a, None)
        equation_layout._BOX_CACHE.pop(b, None)
