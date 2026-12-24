# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Convert Office Math Markup Language into the MathML abstract syntax tree."""

from __future__ import annotations

import re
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
    MathVariant,
    empty_math_row,
)
from unified_libs.xml.entities import XML_WS_CLASS as _XML_WS_CLASS
from unified_libs.xml.model import XmlNode

from .xml_node import (
    child_by_local,
    child_els,
    local,
    math_on,
    math_val,
)

__all__ = ["omml_to_mathml"]


def omml_to_mathml(o_math: XmlNode) -> MathRow:
    """
    An ``m:oMathPara`` (display equation) is peeled to its inner ``m:oMath``
    when present, otherwise used as-is.
    """
    if local(o_math.tagName) == "oMathPara":
        el = child_by_local(o_math, "oMath")
        target = o_math if el is None else el
    else:
        target = o_math
    return row_like(child_els(target))


_WS_ONLY = re.compile(_XML_WS_CLASS + r"+\Z")  
_NUMBER_RE = re.compile(r"[0-9]+([.,][0-9]+)?\Z")
_MIXED_REL_CHARS = frozenset("=≠<>≤≥≈≡∈∉⊂⊆⊃⊇⊄→←↔⇒⇐⇔⟺∼≅∝")
_MIXED_BIN_CHARS = frozenset("+−-±∓×÷·∗⋅∪∩∨∧⊕⊗∖")
_MIXED_DELIM_CHARS = frozenset("/:!()[]{}")


def is_operator(t: str) -> bool:
    if not t:
        return False
    return all(not c.isalpha() and not c.isnumeric() and not _WS_ONLY.fullmatch(c) for c in t)


def has_letter(t: str) -> bool:
    return any(c.isalpha() for c in t)


def is_prop(n: XmlNode) -> bool:
    return local(n.tagName).endswith("Pr")


def row_like(els: tuple[XmlNode, ...]) -> MathRow:
    children: list[MathNode] = []
    for el in els:
        if is_prop(el):
            continue
        node = node_from(el)
        if local(el.tagName) == "r" and isinstance(node, MathRow):
            children.extend(node.children)
        else:
            children.append(node)
    return MathRow(children=tuple(children))


def slot(parent: XmlNode, name: str) -> MathNode:
    c = child_by_local(parent, name)
    if c is None:
        return empty_math_row()
    return row_like(child_els(c))


def sole_child(n: MathNode) -> MathNode | None:
    if isinstance(n, MathRow) and len(n.children) == 1:
        return n.children[0]
    return None


def interleave_separators(operands: tuple[MathNode, ...], sep: str | None) -> tuple[MathNode, ...]:
    """
    ``sep`` is the ``m:sepChr`` value: ``None`` defaults to ``","``; an empty
    string means no separator; multiple chars cycle (as MathML ``mfenced``
    separators do).
    """
    chars = "," if sep is None else sep
    if len(chars) == 0:
        return operands
    out: list[MathNode] = []
    for i, operand in enumerate(operands):
        if i > 0:
            out.append(MathOperator(text=chars[(i - 1) % len(chars)]))
        out.append(operand)
    return tuple(out)


def run_text(r: XmlNode) -> str:
    out = ""
    for t in child_els(r):
        if local(t.tagName) != "t":
            continue
        for c in t.children:
            if isinstance(c, str):
                out += c
    return out


def variant_from_sty(sty: str | None) -> MathVariant | None:
    if sty == "b":
        return "bold"
    if sty == "bi":
        return "bold-italic"
    if sty == "p":
        return "normal"
    return None


def variant_from(sty: str | None, scr: str | None) -> MathVariant | None:
    bold = sty in ("b", "bi")
    if scr == "double-struck":
        return "double-struck"
    if scr == "fraktur":
        return "bold-fraktur" if bold else "fraktur"
    if scr == "script":
        return "bold-script" if bold else "script"
    if scr == "sans-serif":
        if sty == "bi":
            return "sans-serif-bold-italic"
        if sty == "i":
            return "sans-serif-italic"
        if sty == "b":
            return "bold-sans-serif"
        return "sans-serif"
    if scr == "monospace":
        return "monospace"
    return variant_from_sty(sty)


def run_node(r: XmlNode) -> MathNode:
    t = run_text(r)
    r_pr = child_by_local(r, "rPr")
    sty = math_val(r_pr, "sty") if r_pr is not None else None
    scr = math_val(r_pr, "scr") if r_pr is not None else None
    variant = variant_from(sty, scr)
    # A whitespace-only run is intentional spacing (no other mspace representation
    # in OMML) - recover it as a `space` node, ~0.25em per space. All ES \s chars
    if len(t) > 0 and _WS_ONLY.fullmatch(t) is not None:
        return MathSpace(width_em=len(t) * 0.25)
    if any(c.isalpha() or c.isnumeric() for c in t) and any(
        c in _MIXED_REL_CHARS or c in _MIXED_BIN_CHARS or c in _MIXED_DELIM_CHARS
        for c in t
    ):
        children: list[MathNode] = []
        text_start = 0
        i = 0
        while i < len(t):
            char = t[i]
            operator_chars = (
                _MIXED_REL_CHARS if char in _MIXED_REL_CHARS else
                _MIXED_BIN_CHARS if char in _MIXED_BIN_CHARS else
                None
            )
            if operator_chars is None and char in _MIXED_DELIM_CHARS:
                if text_start < i:
                    children.append(_text_run_node(t[text_start:i], sty, variant))
                children.append(MathOperator(text=char))
                i += 1
                text_start = i
                continue
            if operator_chars is None:
                i += 1
                continue
            if text_start < i:
                children.append(_text_run_node(t[text_start:i], sty, variant))
            end = i + 1
            while end < len(t) and t[end] in operator_chars:
                end += 1
            children.append(MathOperator(text=t[i:end]))
            text_start = end
            i = end
        if text_start < len(t):
            children.append(_text_run_node(t[text_start:], sty, variant))
        return MathRow(children=tuple(children))
    if _NUMBER_RE.fullmatch(t) is not None:
        # Numbers are upright by default; keep only a non-plain alphanumeric style
        # (blackboard/monospace/bold/…) so ordinary digits stay variant-free. An
        # explicit m:sty="i" IS meaningful on a number (its default is upright),
        # so recover it as `italic` - variantFromSty treats "i" as the run default.
        if variant is None and sty == "i":
            variant = "italic"
        if variant and variant != "normal":
            return MathNumber(text=t, variant=variant)
        return MathNumber(text=t)
    if len(t) > 0 and is_operator(t):
        return MathOperator(text=t)
    if has_letter(t):
        if variant:
            return MathIdent(text=t, variant=variant)
        return MathIdent(text=t)
    return MathText(text=t)


def _text_run_node(
    text: str, sty: str | None, variant: MathVariant | None
) -> MathNode:
    """Convert a non-operator slice of a mixed OMML run."""
    if _NUMBER_RE.fullmatch(text) is not None:
        number_variant = variant
        if number_variant is None and sty == "i":
            number_variant = "italic"
        if number_variant and number_variant != "normal":
            return MathNumber(text=text, variant=number_variant)
        return MathNumber(text=text)
    if has_letter(text):
        if variant:
            return MathIdent(text=text, variant=variant)
        return MathIdent(text=text)
    if _WS_ONLY.fullmatch(text) is not None:
        return MathSpace(width_em=len(text) * 0.25)
    return MathText(text=text)


def node_from(n: XmlNode) -> MathNode:
    name = local(n.tagName)
    if name in ("oMath", "oMathPara", "e", "num", "den", "sub", "sup", "lim", "deg", "fName"):
        return row_like(child_els(n))
    if name == "r":
        return run_node(n)
    if name == "f":
        f_pr = child_by_local(n, "fPr")
        frac_type = math_val(f_pr, "type") if f_pr is not None else None
        bevelled = True if frac_type == "skw" else None
        thickness: Literal["0", "normal"] | None = "0" if frac_type == "noBar" else None
        return MathFrac(
            num=slot(n, "num"),
            den=slot(n, "den"),
            bevelled=bevelled,
            thickness=thickness,
            linear=frac_type == "lin",
        )
    if name == "sSup":
        return MathScript(base=slot(n, "e"), sup=slot(n, "sup"))
    if name == "sSub":
        return MathScript(base=slot(n, "e"), sub=slot(n, "sub"))
    if name == "sSubSup":
        return MathScript(base=slot(n, "e"), sub=slot(n, "sub"), sup=slot(n, "sup"))
    if name == "sPre":
        # Pre-scripts: best-effort approximation as post-scripts on the base.
        return MathScript(base=slot(n, "e"), sub=slot(n, "sub"), sup=slot(n, "sup"))
    if name == "rad":
        rad_pr = child_by_local(n, "radPr")
        deg_hidden = math_on(rad_pr, "degHide") if rad_pr is not None else False
        deg_el = child_by_local(n, "deg")
        has_index = (
            not deg_hidden and deg_el is not None and len(child_els(deg_el)) > 0
        )
        return MathRadical(
            radicand=slot(n, "e"),
            index=slot(n, "deg") if has_index else None,
        )
    if name == "d":
        d_pr = child_by_local(n, "dPr")
        open_ch = math_val(d_pr, "begChr") if d_pr is not None else None
        close = math_val(d_pr, "endChr") if d_pr is not None else None
        sep = math_val(d_pr, "sepChr") if d_pr is not None else None
        operands = tuple(
            row_like(child_els(e)) for e in child_els(n) if local(e.tagName) == "e"
        )
        # A multi-operand delimiter (e.g. the tuple `(a,b)`) carries its separator
        # in m:sepChr (default `,`). The layout/LaTeX paths don't read
        # `fenced.separators`, so materialize the separators as real `op` nodes
        # between operands instead of storing them in that unused field.
        if len(operands) <= 1:
            child: MathNode = operands[0] if operands else empty_math_row()
        else:
            child = MathRow(children=interleave_separators(operands, sep))
        return MathFenced(open="(" if open_ch is None else open_ch,
                          close=")" if close is None else close,
                          child=child)
    if name == "nary":
        nary_pr = child_by_local(n, "naryPr")
        chr_el = child_by_local(nary_pr, "chr") if nary_pr is not None else None
        chr_value = math_val(nary_pr, "chr") if nary_pr is not None else None
        hidden_op = chr_el is not None and chr_value == ""
        if hidden_op:
            op = ""
        else:
            op = chr_value or "∫"
        sub_hidden = math_on(nary_pr, "subHide") if nary_pr is not None else False
        sup_hidden = math_on(nary_pr, "supHide") if nary_pr is not None else False
        sub_el = child_by_local(n, "sub")
        sup_el = child_by_local(n, "sup")
        # An integral with no bounds has empty (or absent) m:sub/m:sup - omit them
        # rather than emitting empty limit slots.
        sub = (
            row_like(child_els(sub_el))
            if not sub_hidden and sub_el is not None and child_els(sub_el)
            else None
        )
        sup = (
            row_like(child_els(sup_el))
            if not sup_hidden and sup_el is not None and child_els(sup_el)
            else None
        )
        return MathNary(
            op=op,
            sub=sub,
            sup=sup,
            body=slot(n, "e"),
            hide_op=True if hidden_op else None,
        )
    if name == "limLow":
        # Combined under+over (munderover) exports as nested limUpp/limLow; collapse
        # the inner partner back into a single limit so it round-trips.
        base = slot(n, "e")
        under = slot(n, "lim")
        inner = sole_child(base)
        if (
            isinstance(inner, MathLimit)
            and inner.over is not None
            and inner.under is None
            and not inner.accent
        ):
            return MathLimit(base=inner.base, under=under, over=inner.over)
        return MathLimit(base=base, under=under)
    if name == "limUpp":
        base = slot(n, "e")
        over = slot(n, "lim")
        inner = sole_child(base)
        if (
            isinstance(inner, MathLimit)
            and inner.under is not None
            and inner.over is None
            and not inner.accent
        ):
            return MathLimit(base=inner.base, under=inner.under, over=over)
        return MathLimit(base=base, over=over)
    if name == "acc":
        acc_pr = child_by_local(n, "accPr")
        chr_ = (math_val(acc_pr, "chr") if acc_pr is not None else None) or "̂"
        return MathLimit(
            base=slot(n, "e"),
            over=MathOperator(text=chr_),
            accent=True,
        )
    if name == "bar":
        bar_pr = child_by_local(n, "barPr")
        pos = (math_val(bar_pr, "pos") if bar_pr is not None else None) or "top"
        bar = MathOperator(text="_" if pos == "bot" else "‾", stretchy=True)
        if pos == "bot":
            return MathLimit(base=slot(n, "e"), under=bar)
        return MathLimit(base=slot(n, "e"), over=bar)
    if name == "groupChr":
        g_pr = child_by_local(n, "groupChrPr")
        chr_ = (math_val(g_pr, "chr") if g_pr is not None else None) or "⏟"
        pos = (math_val(g_pr, "pos") if g_pr is not None else None) or "bot"
        g = MathOperator(text=chr_, stretchy=True)
        if pos == "top":
            return MathLimit(base=slot(n, "e"), over=g)
        return MathLimit(base=slot(n, "e"), under=g)
    if name == "func":
        return MathRow(children=(slot(n, "fName"), slot(n, "e")))
    if name == "phant":
        # Invisible-spacing wrapper - recover the phantom so its dimensions
        # survive re-export (inverse of toOmml's `m:phant`).
        return MathPhantom(child=slot(n, "e"))
    if name in ("box", "borderBox"):
        return slot(n, "e")
    if name == "eqArr":
        rows = tuple(
            (row_like(child_els(e)),)
            for e in child_els(n)
            if local(e.tagName) == "e"
        )
        return MathMatrix(rows=rows)
    if name == "m":
        return matrix_from(n)
    children_of = child_els(n)
    if children_of:
        return row_like(children_of)
    return MathUnknown()


def matrix_from(n: XmlNode) -> MathMatrix:
    rows: list[tuple[MathNode, ...]] = []
    for mr in child_els(n):
        if local(mr.tagName) != "mr":
            continue
        rows.append(
            tuple(row_like(child_els(e)) for e in child_els(mr) if local(e.tagName) == "e")
        )
    return MathMatrix(rows=tuple(rows))
