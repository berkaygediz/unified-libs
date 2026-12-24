# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Serialize the MathML abstract syntax tree back to markup."""

from __future__ import annotations

from unified_libs.math.math_ast import (
    MathEquation,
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
)
from unified_libs.xml.write import el, escape_text, xml_value_text

__all__ = ["math_node_to_mathml", "serialize_mathml"]

MATHML_NS = "http://www.w3.org/1998/Math/MathML"


def serialize_mathml(eq: MathEquation) -> str:
    return el(
        "math",
        {"xmlns": MATHML_NS, "display": "block" if eq.display else "inline"},
        "".join(_node_xml(node) for node in eq.root.children),
    )


def math_node_to_mathml(n: MathNode) -> str:
    """Serialize one math node to standalone MathML for fragments and previews."""
    return _node_xml(n)


def _ident_variant_attr(v: MathVariant | None) -> dict[str, str] | None:
    """Return the ``mathvariant`` attribute for an identifier, skipping the
    redundant explicit ``italic`` variant.
    """
    return {"mathvariant": v} if v is not None and v != "italic" else None


def _number_variant_attr(v: MathVariant | None) -> dict[str, str] | None:
    """Return the ``mathvariant`` attribute for a number; here ``italic`` is
    meaningful and must be emitted.
    """
    return {"mathvariant": v} if v is not None else None


def _node_xml(n: MathNode) -> str:
    match n:
        case MathRow():
            return el("mrow", None, "".join(_node_xml(c) for c in n.children))
        case MathIdent():
            return el("mi", _ident_variant_attr(n.variant), escape_text(n.text))
        case MathNumber():
            return el("mn", _number_variant_attr(n.variant), escape_text(n.text))
        case MathOperator():
            attrs: dict[str, str] = {}
            if n.stretchy is not None:
                attrs["stretchy"] = xml_value_text(n.stretchy)
            if n.form is not None:
                attrs["form"] = n.form
            return el("mo", attrs if attrs else None, escape_text(n.text))
        case MathText():
            return el("mtext", None, escape_text(n.text))
        case MathSpace():
            width = (
                {"width": xml_value_text(n.width_em) + "em"} if n.width_em is not None else None
            )
            return el("mspace", width)
        case MathFrac():
            attrs = {}
            if n.linear:
                attrs["data-unified-fraction"] = "linear"
            if n.bevelled:
                attrs["bevelled"] = "true"
            if n.thickness == "0":
                attrs["linethickness"] = "0"
            return el("mfrac", attrs if attrs else None, _node_xml(n.num) + _node_xml(n.den))
        case MathScript():
            if n.sub is not None and n.sup is not None:
                return el(
                    "msubsup",
                    None,
                    _node_xml(n.base) + _node_xml(n.sub) + _node_xml(n.sup),
                )
            if n.sup is not None:
                return el("msup", None, _node_xml(n.base) + _node_xml(n.sup))
            if n.sub is not None:
                return el("msub", None, _node_xml(n.base) + _node_xml(n.sub))
            return _node_xml(n.base)
        case MathRadical():
            if n.index is not None:
                return el("mroot", None, _node_xml(n.radicand) + _node_xml(n.index))
            return el("msqrt", None, _node_xml(n.radicand))
        case MathFenced():
            attrs = {"open": n.open, "close": n.close}
            if n.separators is not None:
                attrs["separators"] = n.separators
            return el("mfenced", attrs, _node_xml(n.child))
        case MathLimit():
            # `accent` belongs on the OVER script, `accentunder` on the UNDER script.
            over_acc = {"accent": "true"} if n.accent else None
            under_acc = {"accentunder": "true"} if n.accent_under else None
            if n.under is not None and n.over is not None:
                attrs = {**(over_acc or {}), **(under_acc or {})}
                return el(
                    "munderover",
                    attrs if attrs else None,
                    _node_xml(n.base) + _node_xml(n.under) + _node_xml(n.over),
                )
            if n.over is not None:
                return el("mover", over_acc, _node_xml(n.base) + _node_xml(n.over))
            if n.under is not None:
                return el("munder", under_acc, _node_xml(n.base) + _node_xml(n.under))
            return _node_xml(n.base)
        case MathNary():
            # No MathML n-ary element: emit a scripted operator then the body.
            # `hide_op` hides only the operator glyph; the empty base keeps the
            # script structure so sub/sup and the body still render.
            if n.hide_op:
                if n.sub is None and n.sup is None:
                    return _node_xml(n.body)
                scripted: MathNode = MathScript(
                    base=MathRow(children=()), sub=n.sub, sup=n.sup
                )
            else:
                op_node = MathOperator(text=n.op, stretchy=False)
                scripted = MathScript(base=op_node, sub=n.sub, sup=n.sup)
            return el("mrow", None, _node_xml(scripted) + _node_xml(n.body))
        case MathMatrix():
            return el(
                "mtable",
                None,
                "".join(
                    el(
                        "mtr",
                        None,
                        "".join(el("mtd", None, _node_xml(c)) for c in row),
                    )
                    for row in n.rows
                ),
            )
        case MathPhantom():
            return el("mphantom", None, _node_xml(n.child))
        case MathUnknown():
            # Re-emit verbatim MathML when we have it; otherwise a visible marker.
            if n.mathml is not None:
                return n.mathml
            return el("merror", None, el("mtext", None, "?"))
    raise AssertionError(f"serialize: no branch for node type {type(n)!r}")
