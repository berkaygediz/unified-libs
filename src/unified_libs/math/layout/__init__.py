# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""The six-file Math typesetter."""

from .equation_layout import (
    EQUATION_DISPLAY_PX,
    equation_box,
    scale_box,
)
from .layout_math import (
    MathLayoutCtx,
    MathStyle,
    layout_math_node,
    layout_math_row,
)
from .math_alpha import styled_math_code_point, styled_math_text
from .math_box import (
    MathBox,
    PlacedGlyph,
    PlacedRule,
    box_height,
    empty_box,
    hbox,
    overlay_centered,
    rule_box,
    shift_box,
    space_box,
)
from .math_font import (
    GlyphMetrics,
    MathConstants,
    MathFont,
    create_math_font,
    default_math_constants,
    stix_math_constants,
)
from .stix_constants import STIX_MATH_CONSTANTS, StixMathConstants

__all__ = [
    "EQUATION_DISPLAY_PX",
    "STIX_MATH_CONSTANTS",
    "GlyphMetrics",
    "MathBox",
    "MathConstants",
    "MathFont",
    "MathLayoutCtx",
    "MathStyle",
    "PlacedGlyph",
    "PlacedRule",
    "StixMathConstants",
    "box_height",
    "create_math_font",
    "default_math_constants",
    "empty_box",
    "equation_box",
    "hbox",
    "layout_math_node",
    "layout_math_row",
    "overlay_centered",
    "rule_box",
    "scale_box",
    "shift_box",
    "space_box",
    "styled_math_code_point",
    "styled_math_text",
    "stix_math_constants",
]
