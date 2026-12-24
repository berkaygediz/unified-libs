# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Regression tests for ``MathNary.hide_op`` across every render path."""

from __future__ import annotations

import pytest

from unified_libs.math.layout.layout_math import (
    MathLayoutCtx,
    MathStyle,
    layout_math_node,
)
from unified_libs.math.layout.math_font import create_math_font
from unified_libs.math.math_ast import (
    MathEquation,
    MathIdent,
    MathNary,
    MathNumber,
    MathRow,
)
from unified_libs.math.mathml.from_omml import omml_to_mathml
from unified_libs.math.mathml.serialize import math_node_to_mathml, serialize_mathml
from unified_libs.math.mathml.to_latex import math_to_latex
from unified_libs.math.mathml.to_omml import mathml_to_omml
from unified_libs.xml.model import is_element_node
from unified_libs.xml.reader import parse_strict


def _nary(*, hide_op: bool, op: str = "∑") -> MathNary:
    return MathNary(
        op=op,
        sub=MathIdent(text="i"),
        sup=MathNumber(text="3"),
        body=MathNumber(text="1"),
        hide_op=hide_op,
    )


def _first_element(xml: str):
    return next(node for node in parse_strict(xml) if is_element_node(node))


@pytest.mark.parametrize("op", ["∑", "sum"])
def test_hidden_op_mathml_keeps_scripts_and_body_without_operator(op: str) -> None:
    hidden = _nary(hide_op=True, op=op)
    visible = _nary(hide_op=False, op=op)

    xml = math_node_to_mathml(hidden)
    assert op not in xml
    assert "<mo" not in xml
    assert "<msubsup>" in xml
    assert "<mi>i</mi>" in xml
    assert "<mn>3</mn>" in xml
    assert "<mn>1</mn>" in xml
    assert "∑" not in xml

    visible_xml = math_node_to_mathml(visible)
    assert op in visible_xml
    assert "<mo" in visible_xml
    assert serialize_mathml(MathEquation(root=MathRow(children=(visible,)), display=False)) == (
        '<math xmlns="http://www.w3.org/1998/Math/MathML" display="inline">'
        + visible_xml
        + "</math>"
    )


def test_hidden_op_mathml_without_bounds_emits_just_body() -> None:
    node = MathNary(op="∑", body=MathNumber(text="7"), hide_op=True)
    assert math_node_to_mathml(node) == "<mn>7</mn>"


@pytest.mark.parametrize("op", ["∑", "sum"])
def test_hidden_op_omml_keeps_nary_structure_but_not_glyph(op: str) -> None:
    hidden = mathml_to_omml(
        MathEquation(root=MathRow(children=(_nary(hide_op=True, op=op),)), display=False)
    )
    assert "<m:nary>" in hidden
    assert '<m:chr m:val=""/>' in hidden
    assert op not in hidden
    assert "<m:sub>" in hidden and "<m:sup>" in hidden and "<m:e>" in hidden
    assert "<m:t>i</m:t>" in hidden
    assert "<m:t>3</m:t>" in hidden
    assert "<m:t>1</m:t>" in hidden

    visible = mathml_to_omml(
        MathEquation(root=MathRow(children=(_nary(hide_op=False, op=op),)), display=False)
    )
    assert f'<m:chr m:val="{op}"/>' in visible

    parsed = omml_to_mathml(_first_element(hidden))
    assert len(parsed.children) == 1
    node = parsed.children[0]
    assert isinstance(node, MathNary)
    assert node.hide_op is True
    assert node.op == ""
    assert node.sub is not None
    assert node.sup is not None
    assert node.body is not None


@pytest.mark.parametrize("op", ["∑", "sum"])
def test_hidden_op_latex_keeps_bounds_and_body_without_glyph(op: str) -> None:
    hidden = math_to_latex(MathRow(children=(_nary(hide_op=True, op=op),)))
    visible = math_to_latex(MathRow(children=(_nary(hide_op=False, op=op),)))

    assert hidden == "{}_{i}^{3} 1"
    assert op not in hidden
    assert visible == f"{'\\sum' if op == '∑' else op}_{{i}}^{{3}} 1"

    bare = math_to_latex(
        MathRow(children=(MathNary(op=op, body=MathNumber(text="1"), hide_op=True),))
    )
    assert bare == "1"


@pytest.mark.parametrize("op", ["∑", "sum"])
@pytest.mark.parametrize("display", [False, True])
def test_hidden_op_layout_keeps_bounds_and_body_glyphs(op: str, display: bool) -> None:
    font = create_math_font("serif")
    ctx = MathLayoutCtx(
        font=font,
        style=MathStyle(size_px=20.0, cramped=False, display=display),
    )
    hidden = layout_math_node(_nary(hide_op=True, op=op), ctx)
    visible = layout_math_node(_nary(hide_op=False, op=op), ctx)

    hidden_text = [glyph.text for glyph in hidden.glyphs]
    visible_text = [glyph.text for glyph in visible.glyphs]
    assert op not in hidden_text
    assert "1" in hidden_text
    assert "3" in hidden_text
    assert chr(0x1D456) in hidden_text  # math italic small i
    assert "1" in visible_text
    assert "3" in visible_text
    if op == "∑":
        assert "∑" in visible_text
    else:
        assert "sum" in visible_text
    assert hidden.width > 0.0
    assert hidden.ascent > 0.0
    assert hidden.descent > 0.0
