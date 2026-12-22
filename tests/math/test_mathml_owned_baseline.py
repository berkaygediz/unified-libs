# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

r"""Owned-core baseline for ``parse_mathml``.

Hand-authored regression pins for the strict-XML-backed parser. These tests
never read a golden artifact: each expectation is stated against the concrete
AST that ``unified_libs.math.math_ast`` defines, and the round-trip checks pin
the serializer's fixed point against the same core.
"""

from __future__ import annotations

import pytest

from unified_libs.math.math_ast import (
    MathEquation,
    MathFenced,
    MathFrac,
    MathIdent,
    MathLimit,
    MathMatrix,
    MathNode,
    MathNumber,
    MathOperator,
    MathRadical,
    MathRow,
    MathScript,
    MathSpace,
    MathText,
    MathUnknown,
)
from unified_libs.math.mathml import parse_mathml, serialize_mathml


def equation(xml: str) -> MathEquation:
    return parse_mathml(xml)


def assert_syntax(eq: MathEquation) -> MathRow:
    assert eq.display is False
    assert isinstance(eq.root, MathRow)
    return eq.root


class TestBasics:
    def test_single_identifier(self) -> None:
        eq = equation("<math><mi>x</mi></math>")
        root = assert_syntax(eq)
        assert root.children == (MathIdent(text="x", variant=None),)

    def test_bare_fragment_is_wrapped(self) -> None:
        eq = equation("<mi>y</mi>")
        root = assert_syntax(eq)
        assert root.children == (MathIdent(text="y", variant=None),)

    def test_display_block_is_read(self) -> None:
        eq = equation('<math display="block"><mn>1</mn></math>')
        assert eq.display is True

    def test_mode_fallback(self) -> None:
        assert equation('<math mode="block"><mn>1</mn></math>').display is True
        assert equation('<math mode="inline"><mn>1</mn></math>').display is False
        assert equation("<math><mn>1</mn></math>").display is False

    def test_number_and_operator(self) -> None:
        eq = equation("<math><mn>42</mn><mo>+</mo></math>")
        root = assert_syntax(eq)
        assert root.children == (
            MathNumber(text="42", variant=None),
            MathOperator(text="+", stretchy=None, form=None),
        )

    def test_ident_variant(self) -> None:
        eq = equation('<math><mi mathvariant="bold-italic">v</mi></math>')
        ident = eq.root.children[0]
        assert ident == MathIdent(text="v", variant="bold-italic")

    def test_text_node(self) -> None:
        eq = equation("<math><mtext>see fig. 1</mtext></math>")
        assert eq.root.children == (MathText(text="see fig. 1"),)


class TestScripts:
    def test_mfrac(self) -> None:
        eq = equation("<math><mfrac><mn>1</mn><mn>2</mn></mfrac></math>")
        frac = eq.root.children[0]
        assert isinstance(frac, MathFrac)
        assert frac.num == MathNumber(text="1", variant=None)
        assert frac.den == MathNumber(text="2", variant=None)

    def test_mfrac_bevelled(self) -> None:
        eq = equation('<math><mfrac bevelled="true"><mn>1</mn><mn>2</mn></mfrac></math>')
        assert eq.root.children[0].bevelled is True  # type: ignore[union-attr]

    def test_mfrac_no_bar(self) -> None:
        eq = equation(
            '<math><mfrac linethickness="0"><mn>1</mn><mn>2</mn></mfrac></math>'
        )
        assert eq.root.children[0].thickness == "0"  # type: ignore[union-attr]

    def test_msup(self) -> None:
        eq = equation("<math><msup><mi>x</mi><mn>2</mn></msup></math>")
        assert eq.root.children == (
            MathScript(
                base=MathIdent(text="x", variant=None),
                sup=MathNumber(text="2", variant=None),
                sub=None,
            ),
        )

    def test_msub(self) -> None:
        eq = equation("<math><msub><mi>a</mi><mi>i</mi></msub></math>")
        assert eq.root.children == (
            MathScript(
                base=MathIdent(text="a", variant=None),
                sub=MathIdent(text="i", variant=None),
                sup=None,
            ),
        )

    def test_msubsup(self) -> None:
        eq = equation("<math><msubsup><mi>x</mi><mi>i</mi><mn>2</mn></msubsup></math>")
        assert eq.root.children == (
            MathScript(
                base=MathIdent(text="x", variant=None),
                sub=MathIdent(text="i", variant=None),
                sup=MathNumber(text="2", variant=None),
            ),
        )

    def test_msqrt(self) -> None:
        eq = equation("<math><msqrt><mi>x</mi></msqrt></math>")
        assert eq.root.children == (
            MathRadical(radicand=MathIdent(text="x", variant=None), index=None),
        )

    def test_mroot(self) -> None:
        eq = equation("<math><mroot><mi>x</mi><mn>3</mn></mroot></math>")
        assert eq.root.children == (
            MathRadical(
                radicand=MathIdent(text="x", variant=None),
                index=MathNumber(text="3", variant=None),
            ),
        )

    def test_mfenced_defaults(self) -> None:
        eq = equation("<math><mfenced><mi>x</mi></mfenced></math>")
        assert eq.root.children == (
            MathFenced(
                open="(",
                close=")",
                separators=None,
                child=MathIdent(text="x", variant=None),
            ),
        )


class TestLimits:
    def test_mover(self) -> None:
        eq = equation("<math><mover><mi>x</mi><mi>^</mi></mover></math>")
        assert eq.root.children == (
            MathLimit(
                base=MathIdent(text="x", variant=None),
                over=MathIdent(text="^", variant=None),
                under=None,
                accent=None,
                accent_under=None,
            ),
        )

    def test_munderover_accents(self) -> None:
        eq = equation(
            '<math><munderover accentunder="true" accent="true">'
            "<mi>m</mi><mi>j</mi><mi>k</mi>"
            "</munderover></math>"
        )
        limit = eq.root.children[0]
        assert limit == MathLimit(
            base=MathIdent(text="m", variant=None),
            under=MathIdent(text="j", variant=None),
            over=MathIdent(text="k", variant=None),
            accent=True,
            accent_under=True,
        )


class TestStructure:
    def test_mrow_collapses(self) -> None:
        eq = equation("<math><mrow><mi>x</mi></mrow></math>")
        # A single-child row stays a row at the top level (child structure).
        root = assert_syntax(eq)
        assert root.children == (MathRow(children=(MathIdent(text="x", variant=None),)),)

    def test_mtable_matrix(self) -> None:
        eq = equation(
            "<math><mtable>"
            "<mtr><mtd><mi>a</mi></mtd><mtd><mi>b</mi></mtd></mtr>"
            "<mtr><mtd><mi>c</mi></mtd><mtd><mi>d</mi></mtd></mtr>"
            "</mtable></math>"
        )
        assert eq.root.children == (
            MathMatrix(
                rows=(
                    (MathIdent(text="a", variant=None), MathIdent(text="b", variant=None)),
                    (MathIdent(text="c", variant=None), MathIdent(text="d", variant=None)),
                )
            ),
        )

    def test_mtable_skips_non_mtr(self) -> None:
        eq = equation(
            "<math><mtable><mfrac/><mtr><mtd><mn>1</mn></mtd></mtr></mtable></math>"
        )
        assert eq.root.children == (MathMatrix(rows=((MathNumber(text="1", variant=None),),)),)

    def test_semantics_first_child_wins(self) -> None:
        eq = equation(
            "<math><semantics><mi>x</mi>"
            "<annotation encoding=\"TeX\">x</annotation>"
            "</semantics></math>"
        )
        assert eq.root.children == (MathIdent(text="x", variant=None),)

    def test_unknown_leaf_becomes_unknown(self) -> None:
        eq = equation("<math><wibble/></math>")
        assert eq.root.children == (MathUnknown(),)

    def test_unknown_with_children_becomes_row(self) -> None:
        eq = equation("<math><wibble><mi>x</mi></wibble></math>")
        assert eq.root.children == (MathRow(children=(MathIdent(text="x", variant=None),)),)

    def test_malformed_xml_yields_empty_equation(self) -> None:
        eq = equation("MathML parse <-> serialize is a stable canonical form")
        assert eq.root.children == ()
        assert eq.display is False

    def test_namespace_prefix_stripping(self) -> None:
        eq = equation('<mml:math xmlns:mml="http://www.w3.org/1998/Math/MathML"><mml:mi>x</mml:mi></mml:math>')
        assert eq.root.children == (MathIdent(text="x", variant=None),)

    def test_mspace_em_widths(self) -> None:
        eq = equation('<math><mspace width="0.5em"/></math>')
        assert eq.root.children == (MathSpace(width_em=0.5),)

    def test_mspace_invalid_width_is_none(self) -> None:
        eq = equation('<math><mspace width="4px"/></math>')
        assert eq.root.children == (MathSpace(width_em=None),)


class TestRoundTrip:
    @pytest.mark.parametrize(
        "xml",
        [
            "<math><mi>x</mi></math>",
            "<math><mfrac><mn>1</mn><mn>2</mn></mfrac></math>",
            "<math><msup><mi>x</mi><mn>2</mn></msup></math>",
            "<math><msqrt><mi>x</mi></msqrt></math>",
            "<math display=\"block\"><mi>a</mi><mo>+</mo><mi>b</mi></math>",
        ],
    )
    def test_serialize_is_a_fixed_point(self, xml: str) -> None:
        once = serialize_mathml(parse_mathml(xml))
        twice = serialize_mathml(parse_mathml(once))
        assert once == twice


def test_equation_type_is_math_equation() -> None:
    assert isinstance(parse_mathml("<math><mi>x</mi></math>"), MathEquation)


def test_row_children_are_tuple_of_math_nodes() -> None:
    root = assert_syntax(equation("<math><mi>x</mi><mn>1</mn></math>"))
    assert isinstance(root.children, tuple)
    assert all(isinstance(c, MathNode) for c in root.children)
