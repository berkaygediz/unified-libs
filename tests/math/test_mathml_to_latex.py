# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for AST -> LaTeX serialization.

Test discipline: pure AST - no Qt, no clipboard, no event loop."""

from __future__ import annotations

from unified_libs.math.math_ast import MathEquation, MathRow, MathText
from unified_libs.math.mathml.latex import latex_to_math
from unified_libs.math.mathml.parse import parse_mathml
from unified_libs.math.mathml.serialize import serialize_mathml
from unified_libs.math.mathml.to_latex import math_to_latex
from unified_libs.unicode_text.utf16 import u16_len


def from_latex(tex: str) -> MathRow:
    return latex_to_math(tex)


def _assert_survives(mml: str) -> None:
    """MathML view -> LaTeX view -> back to MathML view must keep the structure."""
    root1 = parse_mathml(mml).root
    latex = math_to_latex(root1)  # user switches to LaTeX view
    root2 = latex_to_math(latex)  # user switches back to MathML view
    out = serialize_mathml(MathEquation(root=root2, display=False))
    # A failed conversion would leak a command name as literal text - assert none.
    for broken in ["overset", "underset", "frac", "sqrt", "sum", "alpha"]:
        assert f"<mtext>{broken}" not in out
        assert f"<mi>{broken[0]}</mi><mi>{broken[1]}</mi>" not in out  # \frac → f,r,a,c
    # It never collapses to an empty equation.
    empty = serialize_mathml(MathEquation(root=MathRow(()), display=False))
    assert out != empty
    # And the operator/structure is still present.
    assert u16_len(out) > 40


# ---------------------------------------------------------------------------


def test_serializes_the_common_constructs():
    r"""serializes the common constructs"""
    assert math_to_latex(from_latex("\\frac{1}{2}")) == "\\frac{1}{2}"
    assert "x^{2}" in math_to_latex(from_latex("x^{2}"))
    assert math_to_latex(from_latex("\\sqrt{x}")) == "\\sqrt{x}"
    assert math_to_latex(from_latex("\\sqrt[3]{x}")) == "\\sqrt[3]{x}"
    assert math_to_latex(from_latex("\\alpha")) == "\\alpha"
    assert "\\leq" in math_to_latex(from_latex("a \\leq b"))
    assert math_to_latex(from_latex("\\mathbb{R}")) == "\\mathbb{R}"


def test_round_trips_delimiters_and_matrices():
    r"""round-trips delimiters and matrices"""
    assert "\\left(" in math_to_latex(from_latex("\\left(x\\right)"))
    m = math_to_latex(from_latex("\\begin{bmatrix} 1 & 0 \\\\ 0 & 1 \\end{bmatrix}"))
    assert "\\begin{bmatrix}" in m
    assert "&" in m
    assert "\\\\" in m


def test_round_trips_begin_cases_as_cases_not_bmatrix():
    r"""round-trips \begin{cases} as cases (not Bmatrix)"""
    m = math_to_latex(from_latex("\\begin{cases} a & x>0 \\\\ b & x<0 \\end{cases}"))
    assert "\\begin{cases}" in m
    assert "Bmatrix" not in m


def test_preserves_whitespace_inside_text_without_a_global_collapse():
    r"""preserves whitespace inside \text (no global collapse)"""
    assert math_to_latex(from_latex("\\text{a  b}")) == "\\text{a  b}"
    assert (
        math_to_latex(parse_mathml("<math><mtext>hello world</mtext></math>").root)
        == "\\text{hello world}"
    )


def test_escapes_latex_special_chars_inside_text():
    r"""escapes LaTeX special chars inside \text{…}"""
    tex = math_to_latex(parse_mathml("<math><mtext>a_b &amp; 50% #1</mtext></math>").root)
    assert tex == "\\text{a\\_b \\& 50\\% \\#1}"
    # Backslash / tilde / caret use control words (no single-char text escape).
    assert (
        math_to_latex(parse_mathml("<math><mtext>a\\b</mtext></math>").root)
        == "\\text{a\\textbackslash{}b}"
    )
    assert (
        math_to_latex(parse_mathml("<math><mtext>x^2~y</mtext></math>").root)
        == "\\text{x\\textasciicircum{}2\\textasciitilde{}y}"
    )


def test_round_trips_text_special_chars_through_latex():
    r"""round-trips \text{…} special chars through LaTeX (escape ∘ unescape == id)"""
    for raw in [
        "a_b",
        "50% off",
        "C# & F#",
        "a\\b",
        "x^2",
        "~tilde~",
        "{braces}",
        "$math$",
        "100% \\ {x}",
    ]:
        node = MathText(raw)
        round_trip = latex_to_math(math_to_latex(MathRow((node,))))
        # Compare the WHOLE row - a leaked sibling (bad brace capture/unescape)
        # would slip past a first-child-only check.
        assert round_trip.children == (MathText(raw),)


def test_maps_every_imported_mathvariant_to_a_style_command():
    r"""maps every imported mathvariant to a style command (no plain-identifier fallback)"""
    # fromOmml can emit these compound variants; the LaTeX view must keep a style
    # command rather than dropping back to an unstyled identifier.
    variants: list[tuple[str, str]] = [
        ("double-struck", "mathbb"),
        ("script", "mathcal"),
        ("fraktur", "mathfrak"),
        ("bold-fraktur", "mathfrak"),
        ("bold-script", "mathcal"),
        ("bold-sans-serif", "mathsf"),
        ("sans-serif-italic", "mathsf"),
        ("sans-serif-bold-italic", "mathsf"),
    ]
    for variant, cmd in variants:
        tex = math_to_latex(parse_mathml(f'<math><mi mathvariant="{variant}">X</mi></math>').root)
        assert tex == f"\\{cmd}{{X}}"


# ---------------------------------------------------------------------------
# const cases = [ … ] - 4 instances, each a full run through _assert_survives.


def test_survives_mml_latex_mml_for_mfrac_mrow_mi_a():
    r"""survives mml→latex→mml for <mfrac><mrow><mi>a</mi>…"""
    _assert_survives(
        "<math><mfrac><mrow><mi>a</mi><mo>+</mo><mn>1</mn></mrow><mn>2</mn></mfrac></math>"
    )


def test_survives_mml_latex_mml_for_msup_mi_x_mn():
    r"""survives mml→latex→mml for <msup><mi>x</mi><mn>…"""
    _assert_survives("<math><msup><mi>x</mi><mn>2</mn></msup></math>")


def test_survives_mml_latex_mml_for_msqrt_mrow_mi_x():
    r"""survives mml→latex→mml for <msqrt><mrow><mi>x</…"""
    _assert_survives("<math><msqrt><mrow><mi>x</mi><mo>+</mo><mn>1</mn></mrow></msqrt></math>")


def test_survives_mml_latex_mml_for_munderover_mo():
    r"""survives mml→latex→mml for <munderover><mo>∑</m…"""
    _assert_survives(
        "<math><munderover><mo>∑</mo><mrow><mi>n</mi><mo>=</mo><mn>1</mn></mrow>"
        "<mo>∞</mo></munderover></math>"
    )
