# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Bridge from a stored:class:`MathEquation` (model) to a typeset box (geometry)."""

from __future__ import annotations

from unified_libs.math.math_ast import MathEquation

from .layout_math import MathLayoutCtx, MathStyle, layout_math_row
from .math_box import (
    MathBox,
    MathCaretStop,
    PlacedGlyph,
    PlacedRule,
)
from .math_font import MathFont, create_math_font

__all__ = [
    "EQUATION_DISPLAY_PX",
    "equation_box",
    "scale_box",
]

#: Display equations lay out a touch larger than body text for prominence.
EQUATION_DISPLAY_PX: float = 22.0

_FONT_CACHE: dict[str, MathFont] = {}
_BOX_CACHE: dict[MathEquation, dict[str, MathBox]] = {}


def _font_for(family: str) -> MathFont:
    """Memoized ``createMathFont(family)``.

    """
    f = _FONT_CACHE.get(family)
    if f is None:
        f = create_math_font(family)
        _FONT_CACHE[family] = f
    return f


def equation_box(
    eq: MathEquation, family: str, size_px: float, *, compact_fraction: bool = False
) -> MathBox:
    """Typeset an equation to a positioned box.

    A measurement context must be installed first; callers use
    :func:`unified_libs.math._measure.set_measure_context`. Inline and display
    equations differ only in the ``size_px`` chosen by the caller.
    """
    key = f"{family}|{size_px}|{compact_fraction}"
    by_key = _BOX_CACHE.get(eq)
    if by_key is not None:
        hit = by_key.get(key)
        if hit is not None:
            return hit
    else:
        by_key = {}
        _BOX_CACHE[eq] = by_key
    box = layout_math_row(
        eq.root.children,
        MathLayoutCtx(
            font=_font_for(family),
            style=MathStyle(
                size_px=size_px, cramped=False, display=eq.display,
                compact_fraction=compact_fraction,
            ),
        ),
    )
    by_key[key] = box
    return box


def scale_box(box: MathBox, factor: float) -> MathBox:
    """Uniformly scale a typeset box (engine-only helper).

    Word shrinks an over-wide inline object down to the text column (the rule
    its inline pictures follow); painting the formula at natural size would
    push its tail into the margin, and our painter has no content-box clip, so
    the BOX itself scales instead. Every geometry field - glyphs, rules,
    metrics, the italic correction - multiplies by the same factor, keeping
    the formula's proportions exactly.
    """
    return MathBox(
        width=box.width * factor,
        ascent=box.ascent * factor,
        descent=box.descent * factor,
        glyphs=tuple(
            PlacedGlyph(
                x=g.x * factor,
                y=g.y * factor,
                text=g.text,
                size_px=g.size_px * factor,
                italic=g.italic,
                bold=g.bold,
            )
            for g in box.glyphs
        ),
        rules=tuple(
            PlacedRule(
                x=r.x * factor,
                y=r.y * factor,
                w=r.w * factor,
                h=r.h * factor,
            )
            for r in box.rules
        ),
        italic_correction=box.italic_correction * factor,
        caret_stops=tuple(
            MathCaretStop(
                path=stop.path,
                offset=stop.offset,
                x=stop.x * factor,
                y=stop.y * factor,
                ascent=stop.ascent * factor,
                descent=stop.descent * factor,
            )
            for stop in box.caret_stops
        ),
    )
