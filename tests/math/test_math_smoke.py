# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from unified_libs.math import (
    MathEquation,
    MathLayoutCtx,
    MathStyle,
    create_math_font,
    layout_math_row,
    math_to_latex,
    parse_mathml,
    serialize_mathml,
)


def test_math_public_behavior() -> None:
    equation = parse_mathml("<math><mfrac><mn>1</mn><mn>2</mn></mfrac></math>")
    assert isinstance(equation, MathEquation)
    xml = serialize_mathml(equation)
    assert "<mfrac>" in xml
    assert "\\frac{1}{2}" in math_to_latex(equation.root)
    font = create_math_font("STIX Two Math")
    ctx = MathLayoutCtx(font=font, style=MathStyle(size_px=16.0, cramped=False))
    box = layout_math_row(equation.root.children, ctx)
    assert box.width > 0
