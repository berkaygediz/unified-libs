# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Matrix column pitch follows the OOXML-measured gap and narrow rule padding."""

import pytest

from unified_libs.math.layout.layout_math import MathLayoutCtx, MathStyle, layout_math_node
from unified_libs.math.layout.math_font import (
    GlyphMetrics,
    create_math_font,
    default_math_constants,
)
from unified_libs.math.math_ast import MathFrac, MathIdent, MathMatrix


class _HalfEmFont:
    """Deterministic metric stub: every character advances half an em."""

    family = "stub"

    def measure(self, text: str, size_px: float, italic: bool, bold: bool) -> GlyphMetrics:
        return GlyphMetrics(
            width=0.5 * size_px * len(text),
            ascent=0.75 * size_px,
            descent=0.25 * size_px,
            italic_correction=0.0,
        )

    def constants(self, size_px: float):
        return default_math_constants(size_px)


def _matrix(*rows):
    return MathMatrix(tuple(tuple(row) for row in rows))


def test_matrix_column_spacing_plain_pitch_uses_measured_word_gap() -> None:
    ctx = MathLayoutCtx(_HalfEmFont(), MathStyle(40 / 3, False, False, True))
    box = layout_math_node(_matrix([MathIdent("a"), MathIdent("b")]), ctx)
    first = next(glyph.x for glyph in box.glyphs if glyph.text == "𝑎")
    second = next(glyph.x for glyph in box.glyphs if glyph.text == "𝑏")
    assert (second - first) * 0.75 == pytest.approx(15.60, abs=0.02)


def test_matrix_column_spacing_fraction_cell_uses_rule_padding_in_matrix_only() -> None:
    ctx = MathLayoutCtx(
        create_math_font("STIX Two Math"), MathStyle(40 / 3, False, False, True)
    )
    fraction = MathFrac(MathIdent("a"), MathIdent("b"))
    normal = layout_math_node(fraction, ctx)
    matrix = layout_math_node(fraction, MathLayoutCtx(ctx.font, ctx.style, True))
    constants = ctx.font.constants(40 / 3)
    assert normal.width - matrix.width == pytest.approx(
        2 * constants.thin_space - constants.rule_thickness
    )
    assert matrix.width < normal.width


def test_matrix_column_spacing_fraction_pitch_includes_narrower_cell() -> None:
    ctx = MathLayoutCtx(_HalfEmFont(), MathStyle(40 / 3, False, False, True))
    box = layout_math_node(
        _matrix(
            [MathFrac(MathIdent("a"), MathIdent("b")), MathFrac(MathIdent("c"), MathIdent("d"))]
        ),
        ctx,
    )
    first = next(glyph.x for glyph in box.glyphs if glyph.text == "𝑎")
    second = next(glyph.x for glyph in box.glyphs if glyph.text == "𝑐")
    assert (second - first) * 0.75 == pytest.approx(14.50, abs=0.02)
