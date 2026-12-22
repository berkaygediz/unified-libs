# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Standalone math library: AST, MathML/OMML/LaTeX conversion and layout."""

from __future__ import annotations

from .layout import (
    MathBox,
    MathConstants,
    MathFont,
    MathLayoutCtx,
    MathStyle,
    create_math_font,
    equation_box,
    layout_math_node,
    layout_math_row,
)
from .math_ast import (
    MathEquation,
    MathFrac,
    MathIdent,
    MathMatrix,
    MathNary,
    MathNode,
    MathNumber,
    MathOperator,
    MathRadical,
    MathRow,
    MathScript,
    MathSpace,
    MathText,
    MathVariant,
    empty_math_row,
    is_empty_math_row,
    math_to_plain_text,
    walk_math,
)
from .mathml import (
    latex_to_math,
    math_node_to_mathml,
    math_to_latex,
    mathml_to_omml,
    omml_to_mathml,
    parse_mathml,
    serialize_mathml,
)

__all__ = [
    "MathBox",
    "MathConstants",
    "MathEquation",
    "MathFont",
    "MathFrac",
    "MathIdent",
    "MathLayoutCtx",
    "MathMatrix",
    "MathNary",
    "MathNode",
    "MathNumber",
    "MathOperator",
    "MathRadical",
    "MathRow",
    "MathScript",
    "MathSpace",
    "MathStyle",
    "MathText",
    "MathVariant",
    "create_math_font",
    "empty_math_row",
    "equation_box",
    "is_empty_math_row",
    "latex_to_math",
    "layout_math_node",
    "layout_math_row",
    "math_node_to_mathml",
    "math_to_latex",
    "math_to_plain_text",
    "mathml_to_omml",
    "omml_to_mathml",
    "parse_mathml",
    "serialize_mathml",
    "walk_math",
]
