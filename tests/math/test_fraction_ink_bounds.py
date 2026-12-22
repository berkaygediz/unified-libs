# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Fraction ink measurements remain local to the bundled math font."""

import pytest

from unified_libs.math.layout.layout_math import MathLayoutCtx, MathStyle, layout_math_node
from unified_libs.math.layout.math_font import create_math_font, fraction_ink_font
from unified_libs.math.math_ast import MathFrac, MathIdent, MathMatrix, MathScript


def test_fraction_ink_bounds_use_generated_stix_data_and_safe_fallback() -> None:
    font = create_math_font("STIX Two Math")
    ink = fraction_ink_font(font)
    measured = ink.measure("𝑖", 10, False, False)
    assert measured.ascent == pytest.approx(6.65)
    assert measured.descent == pytest.approx(0.09)
    assert measured.width == font.measure("𝑖", 10, False, False).width
    assert ink.measure("\U0010ffff", 10, False, False) == font.measure(
        "\U0010ffff", 10, False, False
    )
    assert ink.measure("x", 10, True, False) == font.measure("x", 10, True, False)
    assert ink.measure("x\u0301", 10, False, False) == font.measure("x\u0301", 10, False, False)
    assert fraction_ink_font(ink) is ink


def test_fraction_ink_bounds_compact_script_baseline() -> None:
    font = create_math_font("STIX Two Math")
    ctx = MathLayoutCtx(font, MathStyle(40 / 3, False, False, True))
    node = MathFrac(
        num=MathScript(base=MathIdent("C"), sub=MathIdent("i"), sup=None),
        den=MathScript(base=MathIdent("D"), sub=MathIdent("i"), sup=None),
    )
    box = layout_math_node(node, ctx)
    glyphs = {glyph.text: glyph for glyph in box.glyphs if glyph.text in ("𝐶", "𝐷")}
    assert (glyphs["𝐷"].y - glyphs["𝐶"].y) * 0.75 == pytest.approx(10.88, abs=0.03)


def test_fraction_ink_bounds_do_not_change_unrelated_matrix_or_bevelled_fraction() -> None:
    font = create_math_font("STIX Two Math")
    ctx = MathLayoutCtx(font, MathStyle(40 / 3, False))
    matrix = MathMatrix(rows=((MathIdent("x"),), (MathIdent("y"),)))
    before = layout_math_node(matrix, ctx)
    layout_math_node(MathFrac(num=MathIdent("x"), den=MathIdent("y")), ctx)
    assert layout_math_node(matrix, ctx) == before
    fraction = MathFrac(num=MathIdent("x"), den=MathIdent("y"), bevelled=True)
    box = layout_math_node(fraction, ctx)
    assert all(glyph.y == 0 for glyph in box.glyphs)
