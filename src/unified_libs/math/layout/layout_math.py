# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""The math typesetter: a MathML AST node -> a positioned MathBox."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from math import ceil
from typing import Literal

from unified_libs.math.math_ast import (
    MathFenced,
    MathFrac,
    MathIdent,
    MathLimit,
    MathMatrix,
    MathNary,
    MathNode,
    MathNumber,
    MathOperator,
    MathPhantom,
    MathRadical,
    MathRow,
    MathScript,
    MathSpace,
    MathText,
    MathUnknown,
)

from .math_alpha import (
    styled_math_identifier,
    styled_math_number,
)
from .math_box import (
    MathBox,
    MathCaretStop,
    PlacedGlyph,
    box_height,
    empty_box,
    hbox,
    overlay_centered,
    rule_box,
    shift_box,
    space_box,
)
from .math_font import (
    MATH_FONT_FAMILY,
    MathConstants,
    MathFont,
    fraction_ink_font,
    stix_ink_extents,
)

__all__ = [
    "MathLayoutCtx",
    "MathStyle",
    "box_height",
    "layout_math_node",
    "layout_math_row",
]


@dataclass(frozen=True, slots=True)
class MathStyle:
    """Layout style for one node's subtree.

    ``cramped`` (denominators, under-radicals) suppresses superscript raise;
    ``display`` (block equations) enlarges big operators and takes over/under
    limits, while inline (text) style keeps them small with scripts.
    """

    size_px: float
    cramped: bool
    display: bool = False
    compact_fraction: bool = False


@dataclass(frozen=True, slots=True)
class MathLayoutCtx:
    """Font provider + style handed down the recursion.

    ``matrix_cell`` marks a direct matrix cell so its first-level scripts use
    the measured subscript shift instead of the font-wide base descent.
    Nested containers build a fresh context and therefore clear it.
    """

    font: MathFont
    style: MathStyle
    matrix_cell: bool = False
    path: tuple[int, ...] = ()

    def child(self, slot: int) -> MathLayoutCtx:
        """Return a context for one structural child in ``math_slots`` order."""
        return replace(self, path=(*self.path, slot))


AtomClass = Literal["ord", "op", "bin", "rel", "punct", "open", "close"]


@dataclass(frozen=True, slots=True)
class _Face:
    """A font face selection (italic x bold).

    """

    italic: bool
    bold: bool


_UPRIGHT = _Face(italic=False, bold=False)


def layout_math_row(children: Sequence[MathNode], ctx: MathLayoutCtx) -> MathBox:
    """Lay out an equation root's children as a single horizontal box.

    """
    return row_box(children, ctx)


def layout_math_node(n: MathNode, ctx: MathLayoutCtx) -> MathBox:
    """Lay out one node.

    """
    match n:
        case MathRow():
            return row_box(n.children, ctx)
        case MathIdent():
            # Remap to the Mathematical Alphanumeric block so STIX renders true
            # italic/bold/blackboard glyphs (upright face - the codepoint
            # carries the style). Identifiers map per character; only function
            # names marked upright stay literal.
            return text_atom(
                n.text,
                styled_math_identifier(n.text, n.variant),
                ctx,
            )
        case MathNumber():
            return text_atom(
                n.text,
                styled_math_number(n.text, n.variant),
                ctx,
            )
        case MathText():
            return text_atom(n.text, n.text, ctx)
        case MathOperator():
            rendered = "\u2212" if n.text == "-" else n.text
            return with_text_carets(op_atom(n.text, ctx), n.text, ctx, rendered)
        case MathSpace():
            width_em = n.width_em if n.width_em is not None else 0.0
            box = space_box(width_em * ctx.style.size_px)
            caret_height = ctx.style.size_px * 0.9
            return replace(
                box,
                caret_stops=(
                    MathCaretStop(
                        ctx.path,
                        0,
                        0.0,
                        0.0,
                        caret_height * 0.78,
                        caret_height * 0.22,
                    ),
                    MathCaretStop(
                        ctx.path,
                        1,
                        box.width,
                        0.0,
                        caret_height * 0.78,
                        caret_height * 0.22,
                    ),
                ),
            )
        case MathFrac():
            if n.linear:
                return hbox(
                    [
                        layout_math_node(n.num, ctx.child(0)),
                        atom("⁄", _UPRIGHT, ctx),
                        layout_math_node(n.den, ctx.child(1)),
                    ]
                )
            return frac_box(
                n.num,
                n.den,
                ctx,
                n.thickness == "0",
                n.bevelled is True,
            )
        case MathScript():
            # Scripts on a limit-style operator in display style sit UNDER/OVER
            # (∑_{i=1}^{n}); integrals keep sub/superscripts (LIMITS_OPS, not
            # BIG_OPS - matching nary_box), everywhere else they're true
            # sub/superscripts.
            if ctx.style.display and isinstance(n.base, MathOperator):
                if n.base.text in _LIMITS_OPS:
                    return limit_box(
                        n.base,
                        n.sub,
                        n.sup,
                        ctx,
                        base_ctx=ctx.child(0),
                        under_ctx=ctx.child(1) if n.sub is not None else None,
                        over_ctx=(
                            ctx.child(2 if n.sub is not None else 1)
                            if n.sup is not None
                            else None
                        ),
                    )
            return script_box(n.base, n.sub, n.sup, ctx)
        case MathRadical():
            return radical_box(n.radicand, n.index, ctx)
        case MathFenced():
            return fenced_box(n.open, n.close, n.child, ctx)
        case MathLimit():
            return limit_box(
                n.base,
                n.under,
                n.over,
                ctx,
                accent=bool(n.accent),
                accent_under=bool(n.accent_under),
                base_ctx=ctx.child(0),
                under_ctx=ctx.child(1) if n.under is not None else None,
                over_ctx=(
                    ctx.child(2 if n.under is not None else 1)
                    if n.over is not None
                    else None
                ),
            )
        case MathNary():
            return nary_box(n, ctx)
        case MathMatrix():
            return matrix_box(n.rows, ctx)
        case MathPhantom():
            b = layout_math_node(n.child, ctx.child(0))
            return replace(
                empty_box(),
                width=b.width,
                ascent=b.ascent,
                descent=b.descent,
                italic_correction=b.italic_correction,
                caret_stops=b.caret_stops,
            )
        case MathUnknown():
            return with_text_carets(atom("▯", _UPRIGHT, ctx), "", ctx)
        case _:  # pragma: no cover - MathNode union is exhaustive
            raise AssertionError(f"unhandled MathNode: {n!r}")


# --- Atoms -------------------------------------------------------------------


def atom(text: str, face: _Face, ctx: MathLayoutCtx) -> MathBox:
    """One measured text run as a single-glyph box.

    """
    if text == "":
        return empty_box()
    m = ctx.font.measure(text, ctx.style.size_px, face.italic, face.bold)
    return MathBox(
        width=m.width,
        ascent=m.ascent,
        descent=m.descent,
        italic_correction=m.italic_correction,
        glyphs=(
            PlacedGlyph(
                x=0.0,
                y=0.0,
                text=text,
                size_px=ctx.style.size_px,
                italic=face.italic,
                bold=face.bold,
            ),
        ),
        rules=(),
    )


def text_atom(
    source_text: str,
    rendered_text: str,
    ctx: MathLayoutCtx,
) -> MathBox:
    """Lay out an editable text leaf and attach insertion points to its source."""
    if not source_text:
        return placeholder_slot(ctx)
    return with_text_carets(
        atom(rendered_text, _UPRIGHT, ctx),
        source_text,
        ctx,
        rendered_text,
    )


def with_text_carets(
    box: MathBox,
    source_text: str,
    ctx: MathLayoutCtx,
    rendered_text: str | None = None,
) -> MathBox:
    """Attach measured caret stops at each Python-index boundary of a text leaf."""
    display_text = source_text if rendered_text is None else rendered_text
    glyph = box.glyphs[0] if box.glyphs else None
    baseline = glyph.y if glyph is not None else 0.0
    size_px = glyph.size_px if glyph is not None else ctx.style.size_px
    italic = glyph.italic if glyph is not None else False
    bold = glyph.bold if glyph is not None else False
    stops: list[MathCaretStop] = []
    for offset in range(len(source_text) + 1):
        prefix = display_text[:offset]
        x = (
            ctx.font.measure(prefix, size_px, italic, bold).width
            if prefix
            else 0.0
        )
        stops.append(
            MathCaretStop(
                path=ctx.path,
                offset=offset,
                x=x,
                y=baseline,
                ascent=box.ascent,
                descent=box.descent,
            )
        )
    return replace(box, caret_stops=tuple(stops))


# --- Rows + spacing ----------------------------------------------------------

_REL = frozenset("=≠<>≤≥≈≡∈∉⊂⊆⊃⊇⊄→←↔⇒⇐⇔⟺∼≅∝")
_BIN = frozenset("+−-±∓×÷·∗⋅∪∩∨∧⊕⊗∖")
_PUNCT = frozenset(",;")
_OPEN = frozenset("([{⟨")
_CLOSE = frozenset(")]}⟩")


def class_of(n: MathNode) -> AtomClass:
    """TeX atom class of a node (spacing driver).

    """
    if isinstance(n, MathOperator):
        t = n.text
        if t and all(char in _REL for char in t):
            return "rel"
        if t and all(char in _BIN for char in t):
            return "bin"
        if t in _PUNCT:
            return "punct"
        if t in _OPEN:
            return "open"
        if t in _CLOSE:
            return "close"
    if isinstance(n, MathFenced):
        return "close"  # already self-delimited
    return "ord"


def gap_between(prev: MathNode, cur: MathNode, c: MathConstants) -> float:
    """Inter-atom space (px).

    operator next to a non-operand acts unary.
    """
    a = class_of(prev)
    b = class_of(cur)
    # Unary context: a leading/operator-preceded bin/rel collapses to ordinary.
    operand_before = a == "ord" or a == "close" or a == "punct"
    bb: AtomClass = "ord" if (b == "bin" and not operand_before) else b
    if a == "bin" and b not in ("ord", "close"):
        a = "ord"
    if a == "rel" or bb == "rel":
        return c.thick_space
    if a == "bin" or bb == "bin":
        return c.med_space
    if a == "op" or bb == "op":
        return c.thin_space
    if a == "punct":
        return c.thin_space
    return 0.0


def row_box(children: Sequence[MathNode], ctx: MathLayoutCtx) -> MathBox:
    """Children side-by-side with inter-atom spacing.

    """
    if not children:
        return placeholder_slot(ctx)
    c = ctx.font.constants(ctx.style.size_px)
    boxes = [layout_math_node(ch, ctx.child(i)) for i, ch in enumerate(children)]
    gaps: list[float] = [0.0]
    for i in range(1, len(children)):
        gaps.append(gap_between(children[i - 1], children[i], c))
    return hbox(boxes, gaps)


def placeholder_slot(ctx: MathLayoutCtx) -> MathBox:
    """An empty editable slot's box (the painter draws its dotted outline).

    an em-ish empty box; no ink is emitted here.
    """
    s = ctx.style.size_px
    return MathBox(
        width=0.5 * s,
        ascent=0.7 * s,
        descent=0.0,
        glyphs=(),
        rules=(),
        italic_correction=0.0,
        caret_stops=(
            MathCaretStop(
                path=ctx.path,
                offset=0,
                x=0.0,
                y=0.0,
                ascent=0.7 * s,
                descent=0.0,
            ),
        ),
    )


# --- Scripts (sub / sup / subsup) --------------------------------------------


def script_ctx(ctx: MathLayoutCtx, cramped: bool | None = None) -> MathLayoutCtx:
    """Smaller, optionally cramped context for script content.

    never display style.
    """
    c = ctx.font.constants(ctx.style.size_px)
    return replace(
        ctx,
        matrix_cell=False,
        style=MathStyle(
            size_px=(
                min(ctx.style.size_px, max(8.0, ctx.style.size_px * c.script_percent))
                if ctx.style.compact_fraction
                else max(6.0, ctx.style.size_px * c.script_percent)
            ),
            cramped=ctx.style.cramped if cramped is None else cramped,
            display=False,
            compact_fraction=ctx.style.compact_fraction,
        ),
    )


# Big operators: ∑ ∏ … take over/under limits in display; ∫ ∮ keep sub/sup bounds.
_LIMITS_OPS = frozenset("∑∏∐⋀⋁⋂⋃⨀⨁⨂⨄⨆⨅")
_BIG_OP_CHARS = "\u222b\u222c\u222d\u222e\u222f\u2230\u2231\u2232\u2233\u2a0b\u2a0d\u2a0e\u2a0f"
_BIG_OPS = _LIMITS_OPS | frozenset(_BIG_OP_CHARS)


def axis_centered_glyph(
    ch: str, size: float, ctx: MathLayoutCtx, c: MathConstants
) -> MathBox:
    """A glyph rendered at ``size`` and vertically centered on the math axis.

    enlarged big operators and stretched delimiters).
    """
    m = ctx.font.measure(ch, size, False, False)
    dy = (m.ascent - m.descent) / 2 - c.axis_height
    return MathBox(
        width=m.width,
        ascent=m.ascent - dy,
        descent=m.descent + dy,
        italic_correction=0.0,
        glyphs=(
            PlacedGlyph(x=0.0, y=dy, text=ch, size_px=size, italic=False, bold=False),
        ),
        rules=(),
    )


def op_atom(text: str, ctx: MathLayoutCtx) -> MathBox:
    """Operator atom - enlarges a big operator (axis-centered) in display style.

    An ASCII hyphen-minus is painted as the mathematical minus so the operator
    keeps OOXML's wider glyph; ``MathText`` runs stay literal.
    """
    if text == "-":
        text = "\u2212"
    if ctx.style.display and text in _BIG_OPS:
        c = ctx.font.constants(ctx.style.size_px)
        return axis_centered_glyph(text, c.display_operator_min_height / 0.62, ctx, c)
    return atom(text, _UPRIGHT, ctx)


def script_box(
    base: MathNode,
    sub: MathNode | None,
    sup: MathNode | None,
    ctx: MathLayoutCtx,
    *,
    base_ctx: MathLayoutCtx | None = None,
    sub_ctx: MathLayoutCtx | None = None,
    sup_ctx: MathLayoutCtx | None = None,
) -> MathBox:
    """Base with true sub/superscripts; keeps a minimum gap between the two.

    """
    c = ctx.font.constants(ctx.style.size_px)
    source_base_ctx = base_ctx if base_ctx is not None else ctx.child(0)
    source_sub_ctx = (
        sub_ctx
        if sub_ctx is not None
        else ctx.child(1) if sub is not None else None
    )
    source_sup_ctx = (
        sup_ctx
        if sup_ctx is not None
        else ctx.child(2 if sub is not None else 1) if sup is not None else None
    )
    base_box = layout_math_node(base, source_base_ctx)
    sctx = script_ctx(ctx)
    sup_box = (
        layout_math_node(sup, script_ctx(source_sup_ctx, True))
        if sup is not None and source_sup_ctx is not None
        else None
    )
    sub_box = (
        layout_math_node(sub, script_ctx(source_sub_ctx))
        if sub is not None and source_sub_ctx is not None
        else None
    )

    parts: list[MathBox] = [base_box]
    script_width = 0.0

    if sup_box is not None:
        raise_ = max(c.sup_shift_up, base_box.ascent - 0.25 * sctx.style.size_px)
        parts.append(
            shift_box(slide_x(sup_box, base_box.width + base_box.italic_correction), 0.0, -raise_)
        )
        script_width = max(script_width, base_box.italic_correction + sup_box.width)
    if sub_box is not None:
        drop = (
            c.sub_shift_down
            if ctx.matrix_cell
            else max(c.sub_shift_down, base_box.descent + 0.2 * sctx.style.size_px)
        )
        if sup_box is not None:
            # Keep a minimum gap between the two scripts.
            sup_bottom = (
                -max(c.sup_shift_up, base_box.ascent - 0.25 * sctx.style.size_px)
                + sup_box.descent
            )
            sub_top = drop - sub_box.ascent
            if sub_top - sup_bottom < c.sup_sub_gap_min:
                drop = sup_bottom + c.sup_sub_gap_min + sub_box.ascent
        parts.append(shift_box(slide_x(sub_box, base_box.width), 0.0, drop))
        script_width = max(script_width, sub_box.width)

    merged = overlay_centered(parts, "left")
    return replace(merged, width=base_box.width + script_width + c.space_after_script)


def slide_x(b: MathBox, dx: float) -> MathBox:
    """Translate a box right by dx without changing its metrics' baseline.

    """
    return replace(
        b,
        glyphs=tuple(replace(g, x=g.x + dx) for g in b.glyphs),
        rules=tuple(replace(r, x=r.x + dx) for r in b.rules),
        caret_stops=tuple(replace(stop, x=stop.x + dx) for stop in b.caret_stops),
    )


# --- Fractions ---------------------------------------------------------------

# Cambria Math's non-display denominator shift is 1030/2048 em. OOXML places
# non-matrix denominators with that shift, while STIX's own MATH table uses
# 0.585 em for both parts. OOXML compatibility wins for the bundled face;
# matrices keep their separately measured layout.
_WORD_FRACTION_DENOMINATOR_SHIFT_EM = 1030 / 2048


def frac_box(
    num_n: MathNode,
    den_n: MathNode,
    ctx: MathLayoutCtx,
    no_bar: bool,
    bevelled: bool,
) -> MathBox:
    """A stacked fraction (num over den with a bar) or a bevelled a/b.

    lays out cramped; both parts center on the wider box.
    """
    c = ctx.font.constants(ctx.style.size_px)
    child_style = ctx.style
    if ctx.style.compact_fraction and not bevelled:
        child_style = replace(
            child_style,
            size_px=min(ctx.style.size_px, max(8.0, ctx.style.size_px * 0.7)),
            display=False,
        )
    child_font = ctx.font if bevelled else fraction_ink_font(ctx.font)
    num_ctx = replace(
        ctx.child(0),
        font=child_font,
        style=child_style,
        matrix_cell=False,
    )
    den_ctx = replace(
        ctx.child(1),
        font=child_font,
        style=replace(child_style, cramped=True),
        matrix_cell=False,
    )
    num = layout_math_node(num_n, num_ctx)
    den = layout_math_node(
        den_n, den_ctx
    )
    if bevelled:
        # Diagonal fraction a/b: lay out inline with a slash (approximation).
        return hbox([num, atom("/", _UPRIGHT, ctx), den])
    t = 0.0 if no_bar else c.rule_thickness
    axis = c.axis_height
    padding = c.rule_thickness if ctx.matrix_cell else 2 * c.thin_space
    w = max(num.width, den.width) + padding

    num_baseline = min(
        -c.frac_num_shift_up,
        -(axis + t / 2) - c.frac_num_gap_min - num.descent,
    )
    den_shift_down = c.frac_den_shift_down
    if ctx.font.family == MATH_FONT_FAMILY and not ctx.matrix_cell:
        den_shift_down = _WORD_FRACTION_DENOMINATOR_SHIFT_EM * ctx.style.size_px
    if ctx.style.compact_fraction and ctx.font.family == MATH_FONT_FAMILY:
        # OOXML keeps compact denominators on the measured shift even when
        # stacked limits make their ink box tall; the ink may extend above it.
        den_baseline = den_shift_down
    else:
        den_baseline = max(
            den_shift_down,
            -(axis - t / 2) + c.frac_den_gap_min + den.ascent,
        )

    num_placed = shift_box(center_box(num, w), 0.0, num_baseline)
    den_placed = shift_box(center_box(den, w), 0.0, den_baseline)
    parts = [num_placed, den_placed]
    if t > 0:
        parts.append(rule_box(w, t, axis - t / 2))
    merged = overlay_centered(parts, "left")
    return replace(merged, width=w, italic_correction=0.0)


def center_box(b: MathBox, w: float) -> MathBox:
    """Center a box horizontally inside width ``w`` (no metric change).

    """
    return slide_x(b, (w - b.width) / 2)


# --- Radicals ----------------------------------------------------------------


def radical_box(
    radicand_n: MathNode, index_n: MathNode | None, ctx: MathLayoutCtx
) -> MathBox:
    """A surd over the radicand, with a vinculum rule; optional nth-root index.

    The surd stays at text size unless the radicand itself is tall; the
    denominator-style radicand lays out cramped.
    """
    c = ctx.font.constants(ctx.style.size_px)
    rad = layout_math_node(
        radicand_n,
        replace(
            ctx.child(0),
            style=replace(ctx.style, cramped=True),
            matrix_cell=False,
        ),
    )
    t = c.radical_rule_thickness
    gap = c.radical_vertical_gap
    extra = c.radical_extra_ascender

    # Scripts can increase measured ascent without requiring a larger surd.
    # Grow only when the radicand contains a vertically stacked construct.
    surd_height = rad.ascent + rad.descent + gap + t
    if _contains_stacked_math_content(radicand_n):
        surd_size = max(ctx.style.size_px, surd_height * 0.9)
    else:
        surd_size = ctx.style.size_px
    surd = ctx.font.measure("√", surd_size, False, False)
    surd_box = MathBox(
        width=surd.width,
        ascent=rad.ascent + gap + t + extra,
        descent=rad.descent,
        italic_correction=0.0,
        glyphs=(
            PlacedGlyph(
                x=0.0,
                y=0.0,
                text="√",
                size_px=surd_size,
                italic=False,
                bold=False,
            ),
        ),
        rules=(),
    )

    rad_shift = slide_x(rad, surd.width)
    vinculum = slide_x(rule_box(rad.width, t, rad.ascent + gap), surd.width)
    body = overlay_centered([surd_box, rad_shift, vinculum], "left")
    body_box = replace(body, width=surd.width + rad.width)

    if index_n is None:
        return body_box
    # Degree (nth root): a small index nestled into the surd's crook.
    deg = layout_math_node(index_n, script_ctx(script_ctx(ctx.child(1))))
    # A compact fraction's degree clears only the radicand's ascent; a tall
    # script descender must not lift it into the denominator's line.
    if ctx.style.compact_fraction:
        deg_raise = c.radical_degree_raise * rad.ascent
    else:
        deg_raise = c.radical_degree_raise * surd_height
    deg_placed = shift_box(deg, 0.0, -deg_raise)
    shifted_body = slide_x(body_box, deg.width)
    combined = overlay_centered([deg_placed, shifted_body], "left")
    return replace(combined, width=deg.width + body_box.width)


def _contains_stacked_math_content(node: MathNode) -> bool:
    """Return whether a subtree contains math that stacks content vertically."""
    match node:
        case MathFrac() | MathMatrix() | MathNary() | MathLimit() | MathRadical():
            return True
        case MathRow():
            return any(_contains_stacked_math_content(child) for child in node.children)
        case MathScript():
            return _contains_stacked_math_content(node.base)
        case MathFenced():
            return _contains_stacked_math_content(node.child)
        case MathPhantom():
            return _contains_stacked_math_content(node.child)
        case _:
            return False


# --- Fences ------------------------------------------------------------------


def fenced_box(
    open_delim: str, close_delim: str, child_n: MathNode, ctx: MathLayoutCtx
) -> MathBox:
    """Delimiters around the child, growing to fit tall content.

    parameters are named ``open``/``close``).
    """
    c = ctx.font.constants(ctx.style.size_px)
    child = layout_math_node(child_n, ctx.child(0))
    matrix = child_n
    while isinstance(matrix, MathRow) and len(matrix.children) == 1:
        matrix = matrix.children[0]
    assemble = isinstance(matrix, MathMatrix) and ctx.font.family == MATH_FONT_FAMILY
    grow_for_stacked_content = _contains_stacked_math_content(child_n)

    def fence(ch: str) -> MathBox:
        if assemble and child.ascent + child.descent >= ctx.style.size_px * 3:
            assembled = _matrix_fence(ch, child, ctx)
            if assembled is not None:
                return assembled
        return delimiter_box(ch, child, ctx, c, grow_for_stacked_content)

    boxes: list[MathBox] = []
    if open_delim:
        boxes.append(fence(open_delim))
    boxes.append(child)
    if close_delim:
        boxes.append(fence(close_delim))
    return hbox(boxes)


def _matrix_fence(ch: str, child: MathBox, ctx: MathLayoutCtx) -> MathBox | None:
    """Assemble tall STIX matrix fences from their top, extension and bottom glyphs."""
    parts = {
        "[": ("⎡", "⎢", "⎣", 1.274, 1.0),
        "]": ("⎤", "⎥", "⎦", 1.274, 1.0),
        "(": ("⎛", "⎜", "⎝", 1.272, 1.25),
        ")": ("⎞", "⎟", "⎠", 1.272, 1.25),
    }
    part = parts.get(ch)
    if part is None:
        return None
    top, middle, bottom, cap_em, extension_em = part
    size = ctx.style.size_px
    upper, lower = -child.ascent, child.descent
    cap = cap_em * size
    start, end = upper + cap, lower - cap
    glyphs = [
        PlacedGlyph(0, start, top, size, False, False),
        PlacedGlyph(0, lower, bottom, size, False, False),
    ]
    if end > start:
        count = ceil((end - start) / (extension_em * size * 0.85))
        glyphs.extend(
            PlacedGlyph(0, start + (end - start) * (i + 1) / count, middle, size, False, False)
            for i in range(count)
        )
    width = max(ctx.font.measure(g, size, False, False).width for g in (top, middle, bottom))
    return MathBox(width, child.ascent, child.descent, tuple(glyphs), (), 0)


def delimiter_box(
    ch: str,
    child: MathBox,
    ctx: MathLayoutCtx,
    c: MathConstants,
    grow_for_stacked_content: bool,
) -> MathBox:
    """A fence delimiter that GROWS to its content.

    content is taller than a normal glyph, the bracket is drawn at an enlarged
    size and vertically centered on the math axis (a size-variant
    approximation - no MATH table needed).
    """
    base = ctx.style.size_px
    content_h = child.ascent + child.descent
    if not grow_for_stacked_content or content_h <= base * 1.05:
        return atom(ch, _UPRIGHT, ctx)  # no stretch needed
    size = min(base * 3.5, content_h + 2 * c.rule_thickness)
    return axis_centered_glyph(ch, size, ctx, c)


# --- Under / over limits -----------------------------------------------------

# Accents OOXML draws stretched across the base instead of as a small mark at
# the center: vector arrows, over/under bars, hats and tildes.
_STRETCHY_ACCENTS = frozenset(
    "\u20d7\u2190\u2192\u2194\u21c4\u21c6\u0302\u0303\u00af\u02c9\u23de\u23df\u23e0"
)


def _stretch_accent(
    b: MathBox,
    target_width: float,
    center_x: float,
    font: MathFont,
) -> MathBox:
    """Stretch a one-glyph accent horizontally across its base, centered."""
    if len(b.glyphs) != 1:
        return b
    glyph = b.glyphs[0]
    if glyph.text not in _STRETCHY_ACCENTS:
        return b
    reference_width = b.width
    if reference_width <= 0.0:
        if glyph.text != "\u20d7":
            return b
        reference_width = font.measure(
            "\u2192", glyph.size_px, glyph.italic, glyph.bold
        ).width
    if reference_width <= 0.0:
        return b
    scale = max(1.0, target_width / reference_width)
    if scale == 1.0:
        return b
    x = center_x + (glyph.x - center_x) * scale
    return replace(b, glyphs=(replace(glyph, x=x, scale_x=scale),))


def _ink_span(b: MathBox) -> tuple[float, float] | None:
    """Ink extents of a box about its baseline: ``(bottom, top)``, above = +."""
    bottom: float | None = None
    top: float | None = None
    for g in b.glyphs:
        extents = stix_ink_extents(g.text, g.size_px)
        if extents is None:
            return None
        low, high = extents
        glyph_bottom = low - g.y
        glyph_top = high - g.y
        bottom = glyph_bottom if bottom is None else min(bottom, glyph_bottom)
        top = glyph_top if top is None else max(top, glyph_top)
    for r in b.rules:
        rule_bottom = -(r.y + r.h)
        rule_top = -r.y
        bottom = rule_bottom if bottom is None else min(bottom, rule_bottom)
        top = rule_top if top is None else max(top, rule_top)
    if bottom is None or top is None:
        return None
    return bottom, top


def _ink_shift_box(b: MathBox, raise_px: float) -> MathBox:
    """Raise a box by ``raise_px`` and report metrics from its painted ink.

    Font ascent/descent describe the em box; accent glyphs can live far above
    it (the combining vector arrow U+20D7 sits entirely above its baseline), so
    the line box must use the ink extent instead of the font metrics.
    """
    span = _ink_span(b)
    if span is None:
        return shift_box(b, 0.0, -raise_px)
    bottom, top = span
    moved = shift_box(b, 0.0, -raise_px)
    return replace(
        moved,
        ascent=max(0.0, raise_px + top),
        descent=max(0.0, -(raise_px + bottom)),
    )


def limit_box(
    base_n: MathNode,
    under_n: MathNode | None,
    over_n: MathNode | None,
    ctx: MathLayoutCtx,
    accent: bool = False,
    accent_under: bool = False,
    *,
    base_ctx: MathLayoutCtx | None = None,
    under_ctx: MathLayoutCtx | None = None,
    over_ctx: MathLayoutCtx | None = None,
) -> MathBox:
    """Limits stacked over/under a centered base (∑ under, accents over).

    An accent rides the base glyph's ink top rather than its font ascent: the
    em ascent of an uppercase base includes empty space the accent must not
    clear, and the accent's own ink can sit above its baseline.
    """
    c = ctx.font.constants(ctx.style.size_px)
    source_base_ctx = base_ctx if base_ctx is not None else ctx.child(0)
    source_under_ctx = (
        under_ctx
        if under_ctx is not None
        else ctx.child(1) if under_n is not None else None
    )
    source_over_ctx = (
        over_ctx
        if over_ctx is not None
        else ctx.child(2 if under_n is not None else 1)
        if over_n is not None
        else None
    )
    base = layout_math_node(base_n, source_base_ctx)
    ink_ready = ctx.font.family == MATH_FONT_FAMILY
    base_ink = _ink_span(base) if ink_ready and (accent or accent_under) else None
    under_box = (
        layout_math_node(under_n, script_ctx(source_under_ctx))
        if under_n is not None and source_under_ctx is not None
        else None
    )
    over_box = (
        layout_math_node(over_n, script_ctx(source_over_ctx))
        if over_n is not None and source_over_ctx is not None
        else None
    )
    w = max(
        base.width,
        under_box.width if under_box is not None else 0.0,
        over_box.width if over_box is not None else 0.0,
    )
    parts: list[MathBox] = [center_box(base, w)]
    if over_box is not None:
        over = center_box(over_box, w)
        if accent:
            over = _stretch_accent(over, base.width, w / 2.0, ctx.font)
        rise = base.ascent + c.thin_space + over.descent
        over_ink = _ink_span(over) if accent and base_ink is not None else None
        if base_ink is not None and over_ink is not None:
            rise = base_ink[1] + c.thin_space - over_ink[0]
            parts.append(_ink_shift_box(over, rise))
        else:
            parts.append(shift_box(over, 0.0, -rise))
    if under_box is not None:
        under = center_box(under_box, w)
        if accent_under:
            under = _stretch_accent(under, base.width, w / 2.0, ctx.font)
        drop = base.descent + c.thin_space + under.ascent
        under_ink = _ink_span(under) if accent_under and base_ink is not None else None
        if base_ink is not None and under_ink is not None:
            drop = under_ink[1] - base_ink[0] + c.thin_space
            parts.append(_ink_shift_box(under, -drop))
        else:
            parts.append(shift_box(under, 0.0, drop))
    merged = overlay_centered(parts, "left")
    return replace(merged, width=w)


# --- N-ary operators ---------------------------------------------------------


def nary_box(n: MathNary, ctx: MathLayoutCtx) -> MathBox:
    """∑/∫ operator with bounds: limits in display for ∑, scripts otherwise.

    through op_atom (enlarged for big-ops in display), so the bounds position
    around the enlarged glyph; ``hide_op`` keeps the bounds, drops the glyph.
    """
    c = ctx.font.constants(ctx.style.size_px)
    op_node = MathOperator(text="" if n.hide_op else n.op)
    next_slot = 0
    sub_ctx = None
    sup_ctx = None
    if n.sub is not None:
        sub_ctx = ctx.child(next_slot)
        next_slot += 1
    if n.sup is not None:
        sup_ctx = ctx.child(next_slot)
        next_slot += 1
    body_ctx = ctx.child(next_slot)
    limits = ctx.style.display is True and n.op in _LIMITS_OPS
    if limits:
        operator_box = limit_box(
            op_node,
            n.sub,
            n.sup,
            ctx,
            base_ctx=ctx,
            under_ctx=sub_ctx,
            over_ctx=sup_ctx,
        )
    else:
        operator_box = script_box(
            op_node,
            n.sub,
            n.sup,
            ctx,
            base_ctx=ctx,
            sub_ctx=sub_ctx,
            sup_ctx=sup_ctx,
        )
    body_gap = 0.0 if n.hide_op else c.thin_space
    return hbox(
        [operator_box, layout_math_node(n.body, body_ctx)],
        [0.0, body_gap],
    )


# --- Matrices ----------------------------------------------------------------

#: Measured OOXML plain matrix row pitch, in em. OOXML reports 11.8-12.2 pt
#: at 10 pt. A plain row keeps the normal line height without a separate grid gap.
_MATRIX_ROW_HEIGHT_EM = 1.18

#: Measured OOXML inter-column gap, in em (about 10.6 pt at 10 pt).
_MATRIX_COLUMN_GAP_EM = 1.06

#: Extra leading for rows that contain a stacked construct with a rule
#: (fractions, radicals). OOXML adds about 2.5 pt at 10 pt for those rows.
_MATRIX_RULE_LEADING_EM = 0.25


def matrix_box(rows: Sequence[Sequence[MathNode]], ctx: MathLayoutCtx) -> MathBox:
    """Row-major grid, column-centered, the whole grid centered on the math axis.

    """
    c = ctx.font.constants(ctx.style.size_px)
    size = ctx.style.size_px
    col_gap = _MATRIX_COLUMN_GAP_EM * size
    if not rows:
        return empty_box()
    cell_ctx = replace(ctx, matrix_cell=True)
    cells: list[list[MathBox]] = []
    source_index = 0
    for row in rows:
        laid_out_row: list[MathBox] = []
        for cell in row:
            laid_out_row.append(layout_math_node(cell, cell_ctx.child(source_index)))
            source_index += 1
        cells.append(laid_out_row)
    n_cols = max(len(r) for r in cells)
    if n_cols == 0:
        return empty_box()  # all-empty rows -> no negative width
    col_w = [
        max(0.0, *(r[j].width if j < len(r) else 0.0 for r in cells))
        for j in range(n_cols)
    ]
    row_h: list[tuple[float, float]] = []
    for r in cells:
        ascent = max(0.0, *(b.ascent for b in r))
        descent = max(0.0, *(b.descent for b in r))
        height = ascent + descent
        if any(b.rules for b in r):
            height += _MATRIX_RULE_LEADING_EM * size
        height = max(height, _MATRIX_ROW_HEIGHT_EM * size)
        row_h.append((ascent, descent + height - ascent - descent))
    total_h = sum(a + d for a, d in row_h)
    axis = c.axis_height
    # Center the grid on the math axis. The axis sits axisHeight ABOVE the
    # baseline, i.e. at y = -axisHeight (y grows downward), so the grid TOP is
    # at -axisHeight - totalH/2. (A +axis here put the grid below the baseline,
    # leaving the axis-centered fence brackets visibly too high.)
    y = -(total_h / 2) - axis
    parts: list[MathBox] = []
    for i, r_cells in enumerate(cells):
        h_ascent, h_descent = row_h[i]
        baseline = y + h_ascent
        x = 0.0
        for j in range(n_cols):
            b = r_cells[j] if j < len(r_cells) else None
            if b is not None:
                parts.append(shift_box(slide_x(center_box(b, col_w[j]), x), 0.0, baseline))
            x += col_w[j] + col_gap
        y += h_ascent + h_descent
    width = sum(col_w) + col_gap * (n_cols - 1)
    merged = overlay_centered(parts, "left")
    return replace(merged, width=width)
