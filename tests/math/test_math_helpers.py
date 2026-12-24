# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Coverage for public math AST helpers, fallbacks, and layout edge cases."""

from __future__ import annotations

from dataclasses import replace

import pytest

from unified_libs.math.layout.layout_math import (
    MathLayoutCtx,
    MathStyle,
    layout_math_node,
    layout_math_row,
)
from unified_libs.math.layout.math_box import MathBox, box_height
from unified_libs.math.layout.math_font import create_math_font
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
    as_math_row,
    empty_math_row,
    is_empty_math_row,
    map_math_slots,
    math_slots,
    math_to_plain_text,
    walk_math,
)
from unified_libs.math.mathml.from_omml import omml_to_mathml
from unified_libs.math.mathml.parse import parse_mathml
from unified_libs.math.mathml.serialize import math_node_to_mathml, serialize_mathml
from unified_libs.math.mathml.to_latex import math_to_latex
from unified_libs.math.mathml.to_omml import mathml_to_omml
from unified_libs.xml.model import is_element_node
from unified_libs.xml.reader import parse_strict

SIZE = 20.0


def _ctx(*, display: bool = False) -> MathLayoutCtx:
    return MathLayoutCtx(
        font=create_math_font("serif"),
        style=MathStyle(size_px=SIZE, cramped=False, display=display),
    )


def _first_element(xml: str):
    return next(node for node in parse_strict(xml) if is_element_node(node))


# ---------------------------------------------------------------------------
# AST helpers


def test_math_node_to_mathml_serializes_individual_nodes_and_fallbacks() -> None:
    assert math_node_to_mathml(MathIdent("x")) == "<mi>x</mi>"
    assert (
        math_node_to_mathml(MathNumber("1", variant="italic"))
        == '<mn mathvariant="italic">1</mn>'
    )
    assert (
        math_node_to_mathml(MathOperator("-", stretchy=False, form="prefix"))
        == '<mo stretchy="false" form="prefix">-</mo>'
    )
    assert math_node_to_mathml(MathText("a&b")) == "<mtext>a&amp;b</mtext>"
    assert math_node_to_mathml(MathSpace(width_em=0.5)) == '<mspace width="0.5em"/>'
    assert math_node_to_mathml(MathSpace()) == "<mspace/>"
    assert math_node_to_mathml(MathUnknown(mathml="<mi>raw</mi>")) == "<mi>raw</mi>"
    assert math_node_to_mathml(MathUnknown()) == "<merror><mtext>?</mtext></merror>"
    assert math_node_to_mathml(MathPhantom(MathIdent("x"))) == (
        "<mphantom><mi>x</mi></mphantom>"
    )
    assert math_node_to_mathml(MathFenced("(", ")", MathIdent("x"))) == (
        '<mfenced open="(" close=")"><mi>x</mi></mfenced>'
    )
    matrix = MathMatrix(rows=((MathNumber("1"),), (MathNumber("2"),)))
    assert math_node_to_mathml(matrix) == (
        "<mtable><mtr><mtd><mn>1</mn></mtd></mtr>"
        "<mtr><mtd><mn>2</mn></mtd></mtr></mtable>"
    )


def test_math_to_plain_text_covers_nodes_and_hidden_nary() -> None:
    assert math_to_plain_text(MathIdent("x")) == "x"
    assert math_to_plain_text(MathNumber("12")) == "12"
    assert math_to_plain_text(MathOperator("+")) == "+"
    assert math_to_plain_text(MathText("if")) == "if"
    assert math_to_plain_text(MathSpace(width_em=1.0)) == " "
    assert math_to_plain_text(MathFrac(MathNumber("1"), MathNumber("2"))) == "1/2"
    assert math_to_plain_text(MathFenced("(", ")", MathRow((MathIdent("x"),)))) == "(x)"
    assert math_to_plain_text(MathRow((MathIdent("a"), MathIdent("b")))) == "ab"
    assert math_to_plain_text(MathScript(MathIdent("x"), sub=MathIdent("i"))) == "xi"
    assert math_to_plain_text(MathRadical(MathIdent("x"), index=MathNumber("3"))) == "x3"
    assert math_to_plain_text(MathMatrix(rows=((MathNumber("1"), MathNumber("2")),))) == "12"
    assert math_to_plain_text(MathPhantom(MathIdent("x"))) == "x"
    assert math_to_plain_text(MathUnknown()) == ""
    nary = MathNary(
        op="sum",
        sub=MathIdent("i"),
        sup=MathNumber("3"),
        body=MathNumber("1"),
        hide_op=True,
    )
    assert math_to_plain_text(nary) == "i31"
    assert math_to_plain_text(replace(nary, hide_op=False)) == "sumi31"


def test_empty_row_helpers() -> None:
    empty = empty_math_row()
    assert empty == MathRow(children=())
    assert is_empty_math_row(empty)
    assert not is_empty_math_row(MathRow((MathIdent("x"),)))
    assert not is_empty_math_row(MathIdent("x"))
    assert as_math_row(empty) is empty
    wrapped = as_math_row(MathIdent("x"))
    assert wrapped == MathRow((MathIdent("x"),))
    existing = MathRow((MathIdent("x"),))
    assert as_math_row(existing) is existing


def test_math_slots_exposes_all_structural_children() -> None:
    assert math_slots(MathRow((MathIdent("a"), MathIdent("b")))) == (
        MathIdent("a"),
        MathIdent("b"),
    )
    assert math_slots(MathFrac(MathNumber("1"), MathNumber("2"))) == (
        MathNumber("1"),
        MathNumber("2"),
    )
    assert math_slots(MathScript(MathIdent("x"))) == (MathIdent("x"),)
    sub = MathIdent("i")
    sup = MathNumber("2")
    assert math_slots(MathScript(MathIdent("x"), sub=sub, sup=sup)) == (
        MathIdent("x"),
        sub,
        sup,
    )
    assert math_slots(MathScript(MathIdent("x"), sup=sup)) == (MathIdent("x"), sup)
    index = MathNumber("3")
    assert math_slots(MathRadical(MathIdent("x"))) == (MathIdent("x"),)
    assert math_slots(MathRadical(MathIdent("x"), index=index)) == (MathIdent("x"), index)
    assert math_slots(MathFenced("(", ")", MathIdent("x"))) == (MathIdent("x"),)
    under = MathNumber("0")
    over = MathNumber("1")
    assert math_slots(MathLimit(MathIdent("x"))) == (MathIdent("x"),)
    assert math_slots(MathLimit(MathIdent("x"), under=under, over=over)) == (
        MathIdent("x"),
        under,
        over,
    )
    body = MathNumber("9")
    assert math_slots(MathNary("∫", body)) == (body,)
    assert math_slots(MathNary("∫", body, sub=sub, sup=sup)) == (sub, sup, body)
    cells = (MathNumber("1"), MathNumber("2"), MathNumber("3"), MathNumber("4"))
    assert math_slots(MathMatrix(rows=(cells[:2], cells[2:]))) == cells
    assert math_slots(MathPhantom(MathIdent("x"))) == (MathIdent("x"),)
    assert math_slots(MathIdent("x")) == ()
    assert math_slots(MathUnknown()) == ()


def test_map_math_slots_maps_every_slot_child() -> None:
    def upper(n: MathNode) -> MathNode:
        if isinstance(n, MathIdent):
            return replace(n, text=n.text.upper())
        if isinstance(n, MathNumber):
            return replace(n, text=f"[{n.text}]")
        return n

    row = MathRow((MathIdent("a"), MathNumber("1")))
    assert map_math_slots(row, upper) == MathRow((MathIdent("A"), MathNumber("[1]")))
    frac = MathFrac(MathIdent("a"), MathIdent("b"))
    assert map_math_slots(frac, upper) == MathFrac(MathIdent("A"), MathIdent("B"))
    script = MathScript(MathIdent("x"), sub=MathIdent("s"), sup=MathNumber("2"))
    assert map_math_slots(script, upper) == MathScript(
        MathIdent("X"), sub=MathIdent("S"), sup=MathNumber("[2]")
    )
    plain_script = MathScript(MathIdent("x"))
    assert map_math_slots(plain_script, upper) == MathScript(MathIdent("X"))
    radical = MathRadical(MathIdent("x"), index=MathNumber("3"))
    assert map_math_slots(radical, upper) == MathRadical(
        MathIdent("X"), index=MathNumber("[3]")
    )
    fenced = MathFenced("(", ")", MathIdent("x"))
    assert map_math_slots(fenced, upper) == MathFenced("(", ")", MathIdent("X"))
    limit = MathLimit(MathIdent("x"), under=MathIdent("u"), over=MathIdent("o"))
    assert map_math_slots(limit, upper) == MathLimit(
        MathIdent("X"), under=MathIdent("U"), over=MathIdent("O")
    )
    nary = MathNary("∑", MathIdent("b"), sub=MathIdent("s"), sup=MathNumber("2"))
    assert map_math_slots(nary, upper) == MathNary(
        "∑", MathIdent("B"), sub=MathIdent("S"), sup=MathNumber("[2]")
    )
    matrix = MathMatrix(((MathIdent("a"), MathNumber("1")),))
    assert map_math_slots(matrix, upper) == MathMatrix(
        ((MathIdent("A"), MathNumber("[1]")),)
    )
    phantom = MathPhantom(MathIdent("x"))
    assert map_math_slots(phantom, upper) == MathPhantom(MathIdent("X"))
    leaf = MathIdent("x")
    assert map_math_slots(leaf, upper) is leaf
    unknown = MathUnknown(omml="<x/>")
    assert map_math_slots(unknown, upper) is unknown


def test_walk_math_visits_preorder() -> None:
    tree = MathRow(
        (
            MathFrac(MathIdent("a"), MathScript(MathIdent("b"), sup=MathNumber("2"))),
            MathUnknown(),
        )
    )
    seen: list[MathNode] = []
    walk_math(tree, seen.append)
    assert seen[0] is tree
    assert seen == [
        tree,
        tree.children[0],
        tree.children[0].num,
        tree.children[0].den,
        tree.children[0].den.base,
        tree.children[0].den.sup,
        tree.children[1],
    ]


# ---------------------------------------------------------------------------
# Node fallbacks and serialization gaps


def test_math_space_roundtrip_omml_latex_and_layout() -> None:
    node = MathSpace(width_em=0.5)
    assert parse_mathml(math_node_to_mathml(node)).root.children == (
        MathSpace(width_em=0.5),
    )
    omml = mathml_to_omml(MathEquation(MathRow((node,)), display=False))
    assert "  " in omml  # 0.5em -> two 0.25em spaces
    assert 'xml:space="preserve"' in omml
    default_omml = mathml_to_omml(
        MathEquation(MathRow((MathSpace(),)), display=False)
    )
    assert " " in default_omml  # missing width falls back to 0.25em
    assert math_to_latex(MathRow((MathSpace(width_em=1.0),))) == "\\quad"
    assert math_to_latex(MathRow((MathSpace(),))) == ""

    ctx = _ctx()
    wide = layout_math_node(MathSpace(width_em=1.0), ctx)
    assert wide.width == pytest.approx(SIZE)
    assert wide.glyphs == ()
    assert len(wide.caret_stops) == 2
    fallback = layout_math_node(MathSpace(), ctx)
    assert fallback.width == 0.0
    assert len(fallback.caret_stops) == 2


def test_bevelled_fraction_roundtrips_all_backends_and_lays_out_as_slash() -> None:
    frac = MathFrac(num=MathNumber("1"), den=MathNumber("2"), bevelled=True)
    xml = math_node_to_mathml(frac)
    assert 'bevelled="true"' in xml
    parsed = parse_mathml(xml).root.children[0]
    assert isinstance(parsed, MathFrac) and parsed.bevelled is True

    omml = mathml_to_omml(MathEquation(MathRow((frac,)), display=False))
    assert '<m:type m:val="skw"/>' in omml
    back = omml_to_mathml(_first_element(omml)).children[0]
    assert isinstance(back, MathFrac) and back.bevelled is True
    assert math_to_latex(MathRow((frac,))) == "\\frac{1}{2}"

    box = layout_math_node(frac, _ctx())
    glyphs = [glyph.text for glyph in box.glyphs]
    assert "/" in glyphs
    assert "1" in glyphs and "2" in glyphs
    assert box.rules == ()
    stacked = layout_math_node(replace(frac, bevelled=None), _ctx())
    assert len(stacked.rules) == 1


def test_math_unknown_fallbacks_are_visible_and_non_throwing() -> None:
    unknown = MathUnknown()
    assert math_node_to_mathml(unknown) == "<merror><mtext>?</mtext></merror>"
    raw_mathml = MathUnknown(mathml="<mi>raw</mi>")
    assert math_node_to_mathml(raw_mathml) == "<mi>raw</mi>"

    assert "<m:t>?</m:t>" in mathml_to_omml(
        MathEquation(MathRow((unknown,)), display=False)
    )
    raw_omml = MathUnknown(omml="<m:r><m:t>raw</m:t></m:r>")
    assert "<m:t>raw</m:t>" in mathml_to_omml(
        MathEquation(MathRow((raw_omml,)), display=False)
    )

    assert math_to_latex(MathRow((unknown,))) == "\\square"
    box = layout_math_node(unknown, _ctx())
    assert [glyph.text for glyph in box.glyphs] == ["▯"]
    assert box.width > 0.0


@pytest.mark.parametrize(
    ("width_em", "expected"),
    [
        (None, ""),
        (0.0, ""),
        (-0.1, "\\!"),
        (0.05, "\\,"),
        (0.2, "\\:"),
        (0.26, "\\:"),
        (0.27, "\\;"),
        (0.9, "\\;"),
        (1.0, "\\quad"),
        (1.99, "\\quad"),
        (2.0, "\\qquad"),
        (5.0, "\\qquad"),
    ],
)
def test_to_latex_spacing_branches(width_em: float | None, expected: str) -> None:
    node = MathSpace(width_em=width_em)
    assert math_to_latex(MathRow((node,))) == expected


@pytest.mark.parametrize(
    ("open_delim", "close_delim", "expected_open", "expected_close"),
    [
        ("(", ")", "(", ")"),
        ("[", "]", "[", "]"),
        ("{", "}", "\\{", "\\}"),
        ("‖", "‖", "\\|", "\\|"),
        ("⟨", "⟩", "\\langle", "\\rangle"),
        ("⌊", "⌋", "\\lfloor", "\\rfloor"),
        ("⌈", "⌉", "\\lceil", "\\rceil"),
        ("", "", ".", "."),
    ],
)
def test_to_latex_delimiter_branches(
    open_delim: str, close_delim: str, expected_open: str, expected_close: str
) -> None:
    node = MathFenced(open_delim, close_delim, MathIdent("x"))
    assert math_to_latex(MathRow((node,))) == (
        f"\\left{expected_open} x \\right{expected_close}"
    )


# ---------------------------------------------------------------------------
# OMML matrix variants


def test_from_omml_matrices_parse_rows_cells_properties_and_eqarr() -> None:
    matrix_xml = (
        '<m:oMath xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
        "<m:m><m:mPr><m:mcs><m:mc><m:mcPr><m:count m:val=\"2\"/>"
        '<m:mcJc m:val="center"/></m:mcPr></m:mc></m:mcs></m:mPr>'
        "<m:mr><m:e><m:r><m:t>1</m:t></m:r></m:e>"
        "<m:e><m:r><m:t>x</m:t></m:r><m:r><m:t>+</m:t></m:r><m:r><m:t>1</m:t></m:r></m:e></m:mr>"
        "<m:mr><m:e><m:r><m:t>2</m:t></m:r></m:e><m:e/></m:mr></m:m></m:oMath>"
    )
    root = omml_to_mathml(_first_element(matrix_xml))
    assert len(root.children) == 1
    matrix = root.children[0]
    assert isinstance(matrix, MathMatrix)
    assert len(matrix.rows) == 2
    assert math_to_plain_text(matrix.rows[0][0]) == "1"
    assert math_to_plain_text(matrix.rows[0][1]) == "x+1"
    assert math_to_plain_text(matrix.rows[1][0]) == "2"
    assert matrix.rows[1][1] == MathRow(children=())

    eqarr_xml = (
        '<m:oMath xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
        "<m:eqArr><m:e><m:r><m:t>a</m:t></m:r></m:e>"
        "<m:e><m:r><m:t>b</m:t></m:r></m:e></m:eqArr></m:oMath>"
    )
    eqarr = omml_to_mathml(_first_element(eqarr_xml)).children[0]
    assert isinstance(eqarr, MathMatrix)
    assert len(eqarr.rows) == 2
    assert all(len(row) == 1 for row in eqarr.rows)
    assert math_to_plain_text(eqarr) == "ab"

    empty = omml_to_mathml(
        _first_element(
            '<m:oMath xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
            "<m:m/></m:oMath>"
        )
    ).children[0]
    assert empty == MathMatrix(rows=())


# ---------------------------------------------------------------------------
# Layout edge cases


def test_layout_unknown_phantom_and_empty_slots() -> None:
    ctx = _ctx()
    unknown = layout_math_node(MathUnknown(), ctx)
    assert [glyph.text for glyph in unknown.glyphs] == ["▯"]
    assert unknown.width > 0.0

    child = layout_math_node(MathIdent("x"), ctx.child(0))
    phantom = layout_math_node(MathPhantom(MathIdent("x")), ctx)
    assert phantom.glyphs == ()
    assert phantom.rules == ()
    assert phantom.width == child.width
    assert phantom.ascent == child.ascent
    assert phantom.descent == child.descent
    assert phantom.italic_correction == child.italic_correction
    assert phantom.caret_stops == child.caret_stops

    empty_row = layout_math_row((), ctx)
    assert isinstance(empty_row, MathBox)
    assert empty_row.width == pytest.approx(0.5 * SIZE)
    assert empty_row.ascent == pytest.approx(0.7 * SIZE)
    assert empty_row.descent == 0.0
    assert empty_row.glyphs == ()
    assert len(empty_row.caret_stops) == 1

    empty_frac = layout_math_node(
        MathFrac(empty_math_row(), empty_math_row()), ctx
    )
    assert box_height(empty_frac) > SIZE
    empty_matrix = layout_math_node(MathMatrix(rows=()), ctx)
    assert empty_matrix.width == 0.0
    empty_rows = layout_math_node(MathMatrix(rows=((), ())), ctx)
    assert empty_rows.width == 0.0
    empty_fence = layout_math_node(MathFenced("(", ")", empty_math_row()), ctx)
    assert empty_fence.width > 0.0

    assert parse_mathml(serialize_mathml(MathEquation(empty_math_row(), False))).root == (
        empty_math_row()
    )
