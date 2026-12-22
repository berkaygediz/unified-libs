# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for ``unified_libs.math.mathml.parse`` - Presentation MathML -> AST.

helpers (nodeFrom, collapse/slot/rowOf, accentFlags, matrixFrom, parseEm), backed by the owned
strict XML core and producing ``unified_libs.math.math_ast`` nodes.
"""

from __future__ import annotations

from typing import Any

import pytest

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
from unified_libs.math.mathml.parse import parse_mathml


def _node_json(n: MathNode) -> dict[str, Any]:
    """Serialize a math node to its JSON form."""
    match n:
        case MathRow():
            d: dict[str, Any] = {"type": "row", "children": [_node_json(c) for c in n.children]}
        case MathIdent():
            d = {"type": "ident", "text": n.text}
            if n.variant is not None:
                d["variant"] = n.variant
        case MathNumber():
            d = {"type": "number", "text": n.text}
            if n.variant is not None:
                d["variant"] = n.variant
        case MathOperator():
            d = {"type": "op", "text": n.text}
            if n.stretchy is not None:
                d["stretchy"] = n.stretchy
            if n.form is not None:
                d["form"] = n.form
        case MathText():
            d = {"type": "text", "text": n.text}
        case MathSpace():
            d = {"type": "space"}
            if n.width_em is not None:
                d["widthEm"] = n.width_em
        case MathFrac():
            d = {"type": "frac", "num": _node_json(n.num), "den": _node_json(n.den)}
            if n.bevelled:
                d["bevelled"] = True
            if n.thickness is not None:
                d["thickness"] = n.thickness
        case MathScript():
            d = {"type": "script", "base": _node_json(n.base)}
            if n.sub is not None:
                d["sub"] = _node_json(n.sub)
            if n.sup is not None:
                d["sup"] = _node_json(n.sup)
        case MathRadical():
            d = {"type": "radical", "radicand": _node_json(n.radicand)}
            if n.index is not None:
                d["index"] = _node_json(n.index)
        case MathFenced():
            d = {"type": "fenced", "open": n.open, "close": n.close}
            if n.separators is not None:
                d["separators"] = n.separators
            d["child"] = _node_json(n.child)
        case MathLimit():
            d = {"type": "limit", "base": _node_json(n.base)}
            if n.under is not None:
                d["under"] = _node_json(n.under)
            if n.over is not None:
                d["over"] = _node_json(n.over)
            if n.accent:
                d["accent"] = True
            if n.accent_under:
                d["accentUnder"] = True
        case MathNary():
            d = {"type": "nary", "op": n.op, "body": _node_json(n.body)}
            if n.sub is not None:
                d["sub"] = _node_json(n.sub)
            if n.sup is not None:
                d["sup"] = _node_json(n.sup)
            if n.hide_op:
                d["hideOp"] = True
        case MathMatrix():
            d = {"type": "matrix", "rows": [[_node_json(c) for c in row] for row in n.rows]}
            if n.col_align is not None:
                d["colAlign"] = list(n.col_align)
        case MathPhantom():
            d = {"type": "phantom", "child": _node_json(n.child)}
        case MathUnknown():
            d = {"type": "unknown"}
            if n.omml is not None:
                d["omml"] = n.omml
            if n.mathml is not None:
                d["mathml"] = n.mathml
        case _:  # pragma: no cover - MathNode union is exhaustive
            raise AssertionError(f"unhandled MathNode: {n!r}")
    return d


class TestHandProbes:
    """Corpus-independent behaviour pinned from directly."""

    def test_bare_fragment_wrapped_inline(self) -> None:
        eq = parse_mathml("<mi>x</mi><mo>+</mo>")
        assert eq.display is False
        assert _node_json(eq.root) == {
            "type": "row",
            "children": [{"type": "ident", "text": "x"}, {"type": "op", "text": "+"}],
        }

    def test_display_block(self) -> None:
        assert parse_mathml("<math display='block'/>").display is True

    def test_display_inline_default(self) -> None:
        assert parse_mathml("<math display='inline'/>").display is False

    def test_mode_fallback(self) -> None:
        # A bare mode="block" still means display math.
        assert parse_mathml("<math mode='block'/>").display is True

    def test_namespace_local_names(self) -> None:
        eq = parse_mathml("<mml:math display='block'><mml:mi>x</mml:mi></mml:math>")
        assert eq.display is True
        assert _node_json(eq.root)["children"] == [{"type": "ident", "text": "x"}]

    def test_tolerant_xml_throw_returns_empty_equation(self) -> None:
        # Mismatched close tags make the strict XML parser throw; parse_mathml catches it.
        eq = parse_mathml("<a><b></a></b>")
        assert _node_json(eq.root) == {"type": "row", "children": []}
        assert eq.display is False

    def test_unknown_leaf_keeps_type_unknown(self) -> None:
        eq = parse_mathml("<mfoo/>")
        assert _node_json(eq.root)["children"] == [{"type": "unknown"}]

    def test_unknown_with_children_becomes_row(self) -> None:
        eq = parse_mathml("<mfoo><mi>x</mi></mfoo>")
        assert _node_json(eq.root)["children"] == [
            {"type": "row", "children": [{"type": "ident", "text": "x"}]}
        ]

    def test_semantics_takes_first_child(self) -> None:
        eq = parse_mathml("<semantics><mi>x</mi><annotation>note</annotation></semantics>")
        assert _node_json(eq.root)["children"] == [{"type": "ident", "text": "x"}]

    @pytest.mark.parametrize("width,expected", [("12em", 12.0), (".5 em", 0.5), ("0.25em", 0.25)])
    def test_mspace_em_units(self, width: str, expected: float) -> None:
        eq = parse_mathml(f"<mspace width='{width}'/>")
        assert _node_json(eq.root)["children"] == [{"type": "space", "widthEm": expected}]

    def test_mspace_u2000_em_regression(self) -> None:
        # Regression: the implemented `\\s` class once lacked U+2000/U+2001, so
        # `12<U+2000>em` stopped matching the `^...\\s*em$` unit regex.
        eq = parse_mathml("<mspace width='12" + chr(0x2000) + "em'/>")
        assert _node_json(eq.root)["children"] == [{"type": "space", "widthEm": 12.0}]

    @pytest.mark.parametrize("width", ["12px", "em", "12", "wide"])
    def test_mspace_non_em_is_none(self, width: str) -> None:
        eq = parse_mathml(f"<mspace width='{width}'/>")
        assert _node_json(eq.root)["children"] == [{"type": "space"}]

    def test_mo_stretchy_false_is_real_false(self) -> None:
        # A non-None stretchy attribute becomes a boolean: true unless the
        # value is the string "false". An explicit "false" stores False
        # (emitted), no attribute stores None.
        eq = parse_mathml("<mo stretchy='false'>+</mo>")
        assert _node_json(eq.root)["children"] == [
            {"type": "op", "text": "+", "stretchy": False}
        ]
        eq2 = parse_mathml("<mo>+</mo>")
        assert _node_json(eq2.root)["children"] == [{"type": "op", "text": "+"}]

    def test_mfenced_defaults(self) -> None:
        eq = parse_mathml("<mfenced><mi>x</mi></mfenced>")
        assert _node_json(eq.root)["children"] == [
            {"type": "fenced", "open": "(", "close": ")", "child": {"type": "ident", "text": "x"}}
        ]

    def test_mfrac_bevelled_and_no_bar(self) -> None:
        eq = parse_mathml("<mfrac bevelled='true' linethickness='0'><mi>a</mi><mi>b</mi></mfrac>")
        node = _node_json(eq.root)["children"][0]
        assert node["bevelled"] is True
        assert node["thickness"] == "0"

    def test_munderover_accent_flags_are_independent(self) -> None:
        eq = parse_mathml("<munderover accent='true'><mi>a</mi><mi>b</mi><mi>c</mi></munderover>")
        node = _node_json(eq.root)["children"][0]
        assert node.get("accent") is True
        assert "accentUnder" not in node

    def test_mtable_matrix_rows(self) -> None:
        eq = parse_mathml("<mtable><mtr><mtd><mi>a</mi></mtd></mtr></mtable>")
        assert _node_json(eq.root)["children"] == [
            {
                "type": "matrix",
                "rows": [[{"type": "ident", "text": "a"}]],
            }
        ]
