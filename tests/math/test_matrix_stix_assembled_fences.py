# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tall matrix fences use the bundled math font's assembly pieces."""

import pytest

from unified_libs.math.layout.layout_math import MathLayoutCtx, MathStyle, layout_math_node
from unified_libs.math.layout.math_font import (
    MATH_FONT_FAMILY,
    GlyphMetrics,
    MathConstants,
    default_math_constants,
)
from unified_libs.math.math_ast import MathFenced, MathMatrix, MathNumber, MathRow


class _Font:
    def __init__(self, family: str) -> None:
        self.family = family

    def measure(self, text: str, size_px: float, italic: bool, bold: bool) -> GlyphMetrics:
        return GlyphMetrics(len(text) * size_px * 0.5, size_px * 0.8, size_px * 0.2, 0)

    def constants(self, size_px: float) -> MathConstants:
        return default_math_constants(size_px)


@pytest.mark.parametrize("size", [10.0, 16.0, 22.0])
@pytest.mark.parametrize("left,right,top,bottom", [
    ("[", "]", "⎡", "⎣"),
    ("(", ")", "⎛", "⎝"),
])
def test_matrix_stix_assembled_fences_cover_rows(
    size: float, left: str, right: str, top: str, bottom: str
) -> None:
    ctx = MathLayoutCtx(_Font(MATH_FONT_FAMILY), MathStyle(size, False))
    matrix = MathMatrix(tuple((MathNumber(str(i)),) for i in range(8)))
    child = layout_math_node(matrix, ctx)
    box = layout_math_node(MathFenced(left, right, MathRow((matrix,))), ctx)
    upper = next(g for g in box.glyphs if g.text == top)
    lower = next(g for g in box.glyphs if g.text == bottom)
    cap_em = 1.274 if left == "[" else 1.272
    assert upper.y - cap_em * size == pytest.approx(-child.ascent)
    assert lower.y == pytest.approx(child.descent)
    assert upper.size_px == lower.size_px == size
    assert len(box.glyphs) > len(child.glyphs) + 4
    assert box.width < child.width + size * 1.1


def test_matrix_stix_assembled_fences_leave_other_fonts_unchanged() -> None:
    ctx = MathLayoutCtx(_Font("other"), MathStyle(20, False))
    matrix = MathMatrix(tuple((MathNumber(str(i)),) for i in range(8)))
    box = layout_math_node(MathFenced("[", "]", matrix), ctx)
    assert any(g.text == "[" for g in box.glyphs)
    assert not any(g.text == "⎡" for g in box.glyphs)
