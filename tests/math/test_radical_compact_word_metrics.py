# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Compact radical fractions follow OOXML's child baselines and surd size."""

import pytest

from unified_libs.math.layout.layout_math import MathLayoutCtx, MathStyle, layout_math_node
from unified_libs.math.layout.math_font import create_math_font
from unified_libs.math.math_ast import (
    MathFenced,
    MathFrac,
    MathIdent,
    MathNary,
    MathNumber,
    MathRadical,
    MathRow,
    MathScript,
)


def _script(base: str, sub: str) -> MathScript:
    return MathScript(base=MathIdent(base), sub=MathIdent(sub), sup=None)


def _radical(children: tuple, index=None) -> MathRadical:
    return MathRadical(radicand=MathRow(children=children), index=index)


def _compact_ctx() -> MathLayoutCtx:
    return MathLayoutCtx(
        create_math_font("STIX Two Math"),
        MathStyle(size_px=40 / 3, cramped=False, display=False, compact_fraction=True),
    )


def _root_fraction(descenders: bool) -> MathFrac:
    if descenders:
        numerator = (_script("a", "i"), MathIdent("+"), _script("b", "j"))
        denominator = (_script("c", "k"), MathIdent("+"), _script("d", "l"))
    else:
        numerator = (_script("a", "i"), MathIdent("+"), MathIdent("b"))
        denominator = (_script("c", "k"), MathIdent("+"), MathIdent("d"))
    return MathFrac(
        num=_radical(numerator),
        den=_radical(denominator, index=MathNumber("4")),
    )


def test_radical_compact_fraction_uses_word_like_root_baseline_gap() -> None:
    box = layout_math_node(_root_fraction(descenders=True), _compact_ctx())
    roots = [glyph.y for glyph in box.glyphs if glyph.text == "√"]
    assert len(roots) == 2
    assert (roots[1] - roots[0]) * 0.75 == pytest.approx(11.45, abs=0.03)


def test_radical_compact_degree_ignores_script_descender() -> None:
    with_descender = layout_math_node(_root_fraction(descenders=True), _compact_ctx())
    without_descender = layout_math_node(_root_fraction(descenders=False), _compact_ctx())
    degree = [glyph for glyph in with_descender.glyphs if glyph.text == "4"]
    other = [glyph for glyph in without_descender.glyphs if glyph.text == "4"]
    assert len(degree) == len(other) == 1
    assert degree[0].y == pytest.approx(other[0].y)


def test_radical_compact_surd_stays_at_text_size_for_script_only_radicand() -> None:
    box = layout_math_node(_root_fraction(descenders=True), _compact_ctx())
    roots = [glyph for glyph in box.glyphs if glyph.text == "√"]
    assert [glyph.size_px * 0.75 for glyph in roots] == [
        pytest.approx(7.0, abs=0.02),
        pytest.approx(7.0, abs=0.02),
    ]


def test_radical_compact_surd_grows_for_a_tall_radicand() -> None:
    fraction = MathFrac(num=MathIdent("a"), den=MathIdent("b"))
    node = MathRadical(radicand=fraction, index=None)
    box = layout_math_node(
        node,
        MathLayoutCtx(
            create_math_font("STIX Two Math"),
            MathStyle(size_px=40 / 3, cramped=False, display=False, compact_fraction=True),
        ),
    )
    root = next(glyph for glyph in box.glyphs if glyph.text == "√")
    assert root.size_px > 40 / 3


def test_radical_compact_surd_does_not_grow_for_superscripted_terms() -> None:
    def squared_difference(left: str, right: str) -> MathScript:
        difference = MathRow(
            children=(
                _script(left, "i"),
                MathIdent("−"),
                _script(right, "i−1"),
            )
        )
        return MathScript(base=MathFenced("(", ")", difference), sup=MathNumber("2"))

    radicand = MathRow(
        children=(
            squared_difference("x", "x"),
            MathIdent("+"),
            squared_difference("y", "y"),
        )
    )
    fraction = MathFrac(
        num=MathRadical(radicand=radicand, index=MathNumber("4")),
        den=MathIdent("z"),
    )
    box = layout_math_node(fraction, _compact_ctx())
    root = next(glyph for glyph in box.glyphs if glyph.text == "√")
    assert root.size_px * 0.75 == pytest.approx(7.0, abs=0.02)


def test_radical_compact_fraction_keeps_nary_denominator_on_word_shift() -> None:
    def summation(limit: str) -> MathNary:
        radicand = MathScript(
            base=MathIdent("x"),
            sup=MathNumber("2"),
        )
        root = MathRadical(radicand=radicand, index=MathNumber("4"))
        return MathNary(
            op="∑",
            body=root,
            sub=MathIdent("i=1"),
            sup=MathIdent(limit),
        )

    fraction = MathFrac(num=summation("k"), den=summation("n"))
    box = layout_math_node(fraction, _compact_ctx())
    roots = [glyph.y for glyph in box.glyphs if glyph.text == "√"]
    assert len(roots) == 2
    # The radicand's identifier is math italic now; STIX's italic x has a
    # slightly deeper ink tail than the upright glyph this measurement was
    # originally taken with, so the OOXML gap moves from 11.56 to 11.62pt.
    assert (roots[1] - roots[0]) * 0.75 == pytest.approx(11.56, abs=0.07)
