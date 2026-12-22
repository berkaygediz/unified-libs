# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for LaTeX -> MathML AST parsing.

ENV NOTE: no measure host is involved - this file is pure AST, no layout."""

from __future__ import annotations

from unified_libs.math.math_ast import (
    MathEquation,
    MathFenced,
    MathIdent,
    MathNary,
    MathNode,
    MathNumber,
    MathOperator,
    MathRow,
    MathScript,
    MathSpace,
    MathText,
)
from unified_libs.math.mathml.latex import latex_to_math
from unified_libs.math.mathml.serialize import serialize_mathml
from unified_libs.math.mathml.to_omml import mathml_to_omml


def first(src: str) -> MathNode:
    return latex_to_math(src).children[0]


def children(src: str) -> tuple[MathNode, ...]:
    return latex_to_math(src).children


def mml(tex: str) -> str:
    return serialize_mathml(MathEquation(root=latex_to_math(tex), display=False))


def omml(tex: str) -> str:
    return mathml_to_omml(MathEquation(root=latex_to_math(tex), display=False))


# ---------------------------------------------------------------------------


def test_parses_a_fraction():
    r"""parses a fraction"""
    assert "<mfrac><mn>1</mn><mn>2</mn></mfrac>" in mml(r"\frac{1}{2}")


def test_parses_superscripts_and_subscripts():
    r"""parses superscripts and subscripts"""
    assert "<msup><mi>x</mi><mn>2</mn></msup>" in mml("x^2")
    assert "<msub><mi>a</mi><mi>n</mi></msub>" in mml("a_n")
    assert "<msubsup>" in mml("x_i^2")


def test_groups_braced_arguments():
    r"""groups braced arguments"""
    assert "<msup><mi>x</mi><mrow><mn>2</mn><mi>n</mi></mrow></msup>" in mml("x^{2n}")


def test_parses_roots():
    r"""parses roots"""
    assert "<msqrt><mi>x</mi></msqrt>" in mml(r"\sqrt{x}")
    assert "<mroot><mi>x</mi><mn>3</mn></mroot>" in mml(r"\sqrt[3]{x}")


def test_maps_greek_and_operators():
    r"""maps Greek and operators"""
    assert "<mi>α</mi>" in mml(r"\alpha + \beta")
    assert "<mo>≤</mo>" in mml("a \\leq b")
    assert "<mi>π</mi>" in mml(r"\pi")


def test_parses_left_right_fences():
    r"""parses \left … \right fences"""
    out = mml("\\left(\\frac{1}{2}\\right)")
    assert "<mfenced" in out
    assert 'open="("' in out
    assert 'close=")"' in out


def test_parses_a_bmatrix_into_an_mtable():
    r"""parses a bmatrix into an mtable"""
    out = mml("\\begin{bmatrix} 1 & 0 \\\\ 0 & 1 \\end{bmatrix}")
    assert "<mtable>" in out
    assert "<mtr>" in out
    assert 'open="["' in out


def test_maps_function_names_to_upright_identifiers():
    r"""maps function names to upright identifiers"""
    node = first(r"\sin x")
    assert isinstance(node, MathIdent)
    assert node.text == "sin"
    assert node.variant == "normal"


def test_applies_mathbb_variant():
    r"""applies \mathbb variant"""
    node = first(r"\mathbb{R}")
    assert isinstance(node, MathIdent)
    assert node.text == "R"
    assert node.variant == "double-struck"


def test_parses_accents():
    r"""parses accents"""
    assert "<mover" in mml(r"\hat{x}")
    assert "→" in mml(r"\vec{v}")


def test_handles_the_quadratic_formula_end_to_end():
    r"""handles the quadratic formula end to end"""
    out = mml("x = \\frac{-b \\pm \\sqrt{b^2-4ac}}{2a}")
    assert "<mfrac>" in out
    assert "<msqrt>" in out
    assert "<msup><mi>b</mi><mn>2</mn></msup>" in out
    assert "±" in out


def test_is_lenient_unknown_commands_become_text_no_throw():
    r"""is lenient: unknown commands become text, no throw"""
    latex_to_math(r"\foobar x")


def test_preserves_whitespace_inside_text_mbox_operatorname():
    r"""preserves whitespace inside \text / \mbox / \operatorname"""
    node = first(r"\text{hello world}")
    assert isinstance(node, MathText)
    assert node.text == "hello world"
    node = first(r"\mbox{a   b}")
    assert isinstance(node, MathText)
    assert node.text == "a   b"
    node = first(r"\operatorname{arg max}")
    assert isinstance(node, MathText)
    assert node.text == "arg max"
    #: ``mml("a + \\text{is positive}")`` emits an ``mtext`` element.
    assert "<mtext>is positive</mtext>" in mml("a + \\text{is positive}")


def test_balances_nested_braces_in_a_text_argument():
    r"""balances nested braces in a \text argument"""
    node = first(r"\text{f(x) = {y}}")
    assert isinstance(node, MathText)
    assert node.text == "f(x) = {y}"


def test_parses_sum_int_as_nary_objects_not_plain_scripted_operators():
    r"""parses \sum / \int as n-ary objects, not plain scripted operators"""
    s = first(r"\sum_{i=1}^{n}")
    assert isinstance(s, MathNary)
    assert s.op == "∑"
    assert isinstance(s.sub, MathRow)
    sub_types = [(n.type, getattr(n, "text", None)) for n in s.sub.children]
    assert sub_types == [("ident", "i"), ("op", "="), ("number", "1")]
    assert isinstance(s.sup, MathIdent)
    assert s.sup.text == "n"
    i = first(r"\int_0^1")
    assert isinstance(i, MathNary)
    assert i.op == "∫"
    # A bare big operator with no bounds is still n-ary.
    p = first(r"\prod")
    assert isinstance(p, MathNary)
    assert p.op == "∏"


def test_exports_latex_big_operators_as_omml_m_nary_with_the_operator_char():
    r"""exports LaTeX big operators as OMML m:nary with the operator char"""
    out = omml("\\sum_{i=1}^{n}")
    assert "<m:nary>" in out
    assert '<m:chr m:val="∑"/>' in out
    assert "<m:sub>" in out
    assert "<m:sup>" in out
    # Not serialized as an ordinary scripted run.
    assert "<m:sSubSup>" not in out


def test_binds_the_following_operand_into_nary_body_for_sum_i_1_n_i():
    r"""binds the following operand into nary.body for \sum_{i=1}^{n} i"""
    s = first(r"\sum_{i=1}^{n} i")
    assert isinstance(s, MathNary)
    assert s.op == "∑"
    assert isinstance(s.sub, MathRow)
    sub_types = [(n.type, getattr(n, "text", None)) for n in s.sub.children]
    assert sub_types == [("ident", "i"), ("op", "="), ("number", "1")]
    assert isinstance(s.sup, MathIdent)
    assert s.sup.text == "n"
    assert isinstance(s.body, MathIdent)
    assert s.body.text == "i"


def test_exports_the_summand_inside_the_n_ary_m_e_base():
    r"""exports the summand inside the n-ary's <m:e> base"""
    out = omml("\\sum_{i=1}^{n} i")
    assert "<m:nary>" in out
    assert "<m:e><m:r><m:t>i</m:t></m:r></m:e>" in out


def test_binds_a_scripted_summand_factor_and_its_scripts_into_the_body():
    r"""binds a scripted summand (factor + its scripts) into the body"""
    # The body is the whole following FACTOR, so `i^2` stays together.
    s = first(r"\sum_{i=1}^{n} i^2")
    assert isinstance(s, MathNary)
    assert s.op == "∑"
    assert isinstance(s.body, MathScript)
    assert isinstance(s.body.base, MathIdent)
    assert s.body.base.text == "i"
    assert isinstance(s.body.sup, MathNumber)
    assert s.body.sup.text == "2"


def test_binds_an_integrand_for_int_a_b_f():
    r"""binds an integrand for \int_a^b f"""
    n = first(r"\int_a^b f")
    assert isinstance(n, MathNary)
    assert n.op == "∫"
    assert isinstance(n.body, MathIdent)
    assert n.body.text == "f"


def test_leaves_the_body_empty_when_no_operand_follows_and_keeps_relations_as_siblings():
    r"""leaves the body empty when no operand follows, and keeps relations as siblings"""
    # A bare big operator (or one followed only by a relation) keeps an empty
    # body; the relation `= S` stays a sibling rather than being swallowed.
    p = first(r"\prod")
    assert isinstance(p, MathNary)
    assert p.op == "∏"
    assert isinstance(p.body, MathRow)
    assert p.body.children == ()
    kids = children(r"\sum_{i} a_i = S")
    first_node = kids[0]
    assert isinstance(first_node, MathNary)
    assert first_node.op == "∑"
    assert isinstance(first_node.body, MathScript)
    assert isinstance(first_node.body.base, MathIdent)
    assert first_node.body.base.text == "a"
    assert isinstance(first_node.body.sub, MathIdent)
    assert first_node.body.sub.text == "i"
    second = kids[1]
    assert isinstance(second, MathOperator)
    assert second.text == "="
    third = kids[2]
    assert isinstance(third, MathIdent)
    assert third.text == "S"


def test_does_not_bind_spacing_structural_commands_as_the_body():
    r"""does not bind spacing/structural commands as the body"""
    # A spacing command (\quad, \,) is not an operand: it stays a sibling and
    # the body remains an empty placeholder rather than swallowing the space.
    kids = children(r"\sum_i \quad x")
    n = kids[0]
    assert isinstance(n, MathNary)
    assert n.op == "∑"
    assert isinstance(n.body, MathRow)
    assert n.body.children == ()
    assert isinstance(kids[1], MathSpace)
    x = kids[2]
    assert isinstance(x, MathIdent)
    assert x.text == "x"


def test_binds_a_left_right_fenced_integrand_as_the_body():
    r"""binds a \left..\right fenced integrand as the body"""
    n = first(r"\int_a^b \left(x+1\right)")
    assert isinstance(n, MathNary)
    assert n.op == "∫"
    assert isinstance(n.body, MathFenced)
    assert n.body.open == "("
    assert n.body.close == ")"
    assert isinstance(n.body.child, MathRow)
    inner = n.body.child.children
    assert isinstance(inner[0], MathIdent) and inner[0].text == "x"
    assert isinstance(inner[1], MathOperator) and inner[1].text == "+"
    assert isinstance(inner[2], MathNumber) and inner[2].text == "1"


def test_keeps_the_variant_on_styled_numbers_mathbb_1_mathtt_0():
    r"""keeps the variant on styled numbers (\mathbb{1}, \mathtt{0})"""
    n = first(r"\mathbb{1}")
    assert isinstance(n, MathNumber)
    assert n.text == "1"
    assert n.variant == "double-struck"
    n = first(r"\mathtt{0}")
    assert isinstance(n, MathNumber)
    assert n.text == "0"
    assert n.variant == "monospace"
    #: The double-struck variant survives serialization.

    assert '<mn mathvariant="double-struck">1</mn>' in mml("\\mathbb{1}")
    # Numbers are upright by default, so \mathit{1} (italic digit) must survive.
    n = first("\\mathit{1}")
    assert isinstance(n, MathNumber)
    assert n.text == "1"
    assert n.variant == "italic"
    assert '<mn mathvariant="italic">1</mn>' in mml("\\mathit{1}")


def test_parses_phantom_as_a_phantom_node():
    r"""parses \phantom as a phantom node"""
    n = first(r"\phantom{xy}")
    assert n.type == "phantom"
    #: The phantom node survives OMML serialization.
    assert "<m:phant>" in omml("\\phantom{x}")
