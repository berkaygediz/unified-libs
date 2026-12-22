# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for MathML <-> AST <-> OMML bridges.

No Qt, no I/O - pure string/AST work."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from unified_libs.math._xml.model import XmlNode, is_element_node
from unified_libs.math._xml.reader import parse_strict
from unified_libs.math.math_ast import (
    MathEquation,
    MathFenced,
    MathIdent,
    MathLimit,
    MathNary,
    MathNumber,
    MathOperator,
    MathRow,
)
from unified_libs.math.mathml import mathml_to_omml, omml_to_mathml, parse_mathml, serialize_mathml


def canonical(mathml: str) -> str:
    return serialize_mathml(parse_mathml(mathml))


def first_el(xml: str) -> XmlNode:
    """First el."""
    nodes = [n for n in parse_strict(xml) if is_element_node(n)]
    return nodes[0]


def omml_of(mathml: str) -> str:
    return mathml_to_omml(parse_mathml(mathml))


def roundtrip(omml: str) -> str:
    root = omml_to_mathml(first_el(omml))
    return mathml_to_omml(MathEquation(root=root, display=False))


def _match(node: Any, expect: Any) -> None:
    """
    Dicts → attribute subsets (keys are Python field names), lists → same-length
    positional match against a tuple of nodes (``{}`` matches anything), anything
    else → ``==``.
    """
    if isinstance(expect, dict):
        for key, want in expect.items():
            assert hasattr(node, key), f"{node!r} has no field {key!r}"
            _match(getattr(node, key), want)
    elif isinstance(expect, list):
        assert isinstance(node, tuple), f"{node!r} is not a tuple of nodes"
        assert len(node) == len(expect), f"length {len(node)} != {len(expect)}"
        for got, want in zip(node, expect, strict=True):
            _match(got, want)
    else:
        assert node == expect, f"{node!r} != {expect!r}"


# ---------------------------------------------------------------------------

CASES: dict[str, str] = {
    "fraction": "<math><mfrac><mn>1</mn><mn>2</mn></mfrac></math>",
    "superscript": "<math><msup><mi>x</mi><mn>2</mn></msup></math>",
    "subscript": "<math><msub><mi>a</mi><mi>n</mi></msub></math>",
    "subsup": "<math><msubsup><mi>x</mi><mn>1</mn><mn>2</mn></msubsup></math>",
    "sqrt": "<math><msqrt><mrow><mi>x</mi><mo>+</mo><mn>1</mn></mrow></msqrt></math>",
    "nthRoot": "<math><mroot><mi>x</mi><mn>3</mn></mroot></math>",
    "fenced": '<math><mfenced close=")" open="("><mi>x</mi></mfenced></math>',
    "overAccent": '<math><mover accent="true"><mi>x</mi><mo>^</mo></mover></math>',
    "underAccent": '<math><munder accentunder="true"><mi>x</mi><mo>⏟</mo></munder></math>',
    "underOverAccent": (
        '<math><munderover accent="true" accentunder="true">'
        '<mi>x</mi><mo>⏟</mo><mo>^</mo></munderover></math>'
    ),
    "blackboardNumber": '<math><mn mathvariant="double-struck">1</mn></math>',
    "monospaceNumber": '<math><mn mathvariant="monospace">0</mn></math>',
    # Numbers are upright by default, so an explicit italic must NOT be dropped.
    "italicNumber": '<math><mn mathvariant="italic">1</mn></math>',
    "phantom": "<math><mphantom><mi>x</mi></mphantom></math>",
    "matrix": (
        "<math><mtable><mtr><mtd><mn>1</mn></mtd><mtd><mn>0</mn></mtd></mtr>"
        "<mtr><mtd><mn>0</mn></mtd><mtd><mn>1</mn></mtd></mtr></mtable></math>"
    ),
    "blackboard": '<math><mi mathvariant="double-struck">R</mi></math>',
}


def _idempotent(mathml: str) -> None:
    once = canonical(mathml)
    twice = canonical(once)
    assert twice == once


def test_fraction_is_idempotent() -> None:
    r"""
    "fraction is idempotent"
    """
    _idempotent(CASES["fraction"])


def test_superscript_is_idempotent() -> None:
    r"""
    "superscript is idempotent"
    """
    _idempotent(CASES["superscript"])


def test_subscript_is_idempotent() -> None:
    r"""
    "subscript is idempotent"
    """
    _idempotent(CASES["subscript"])


def test_subsup_is_idempotent() -> None:
    r"""
    "subsup is idempotent"
    """
    _idempotent(CASES["subsup"])


def test_sqrt_is_idempotent() -> None:
    r"""
    "sqrt is idempotent"
    """
    _idempotent(CASES["sqrt"])


def test_nth_root_is_idempotent() -> None:
    r"""
    "nthRoot is idempotent"
    """
    _idempotent(CASES["nthRoot"])


def test_fenced_is_idempotent() -> None:
    r"""
    "fenced is idempotent"
    """
    _idempotent(CASES["fenced"])


def test_over_accent_is_idempotent() -> None:
    r"""
    "overAccent is idempotent"
    """
    _idempotent(CASES["overAccent"])


def test_under_accent_is_idempotent() -> None:
    r"""
    "underAccent is idempotent"
    """
    _idempotent(CASES["underAccent"])


def test_under_over_accent_is_idempotent() -> None:
    r"""
    "underOverAccent is idempotent"
    """
    _idempotent(CASES["underOverAccent"])


def test_blackboard_number_is_idempotent() -> None:
    r"""
    "blackboardNumber is idempotent"
    """
    _idempotent(CASES["blackboardNumber"])


def test_monospace_number_is_idempotent() -> None:
    r"""
    "monospaceNumber is idempotent"
    """
    _idempotent(CASES["monospaceNumber"])


def test_omml_mixed_run_splits_embedded_operators() -> None:
    omml = (
        '<m:oMath xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
        "<m:r><m:t>Yol kaybı+Atmosferik kayıp</m:t></m:r>"
        "</m:oMath>"
    )
    equation = omml_to_mathml(first_el(omml))

    assert equation.children == (
        MathIdent(text="Yol kaybı"),
        MathOperator(text="+"),
        MathIdent(text="Atmosferik kayıp"),
    )


def test_omml_mixed_run_groups_relation_operator() -> None:
    omml = (
        '<m:oMath xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
        "<m:r><m:t>x&lt;=y</m:t></m:r>"
        "</m:oMath>"
    )
    equation = omml_to_mathml(first_el(omml))

    assert equation.children == (
        MathIdent(text="x"),
        MathOperator(text="<="),
        MathIdent(text="y"),
    )


def test_omml_mixed_run_preserves_decimal_numbers() -> None:
    omml = (
        '<m:oMath xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
        "<m:r><m:t>5.2+6,1</m:t></m:r>"
        "</m:oMath>"
    )
    equation = omml_to_mathml(first_el(omml))

    assert equation.children == (
        MathNumber(text="5.2"),
        MathOperator(text="+"),
        MathNumber(text="6,1"),
    )


def test_omml_mixed_run_splits_thesis_equivalence_and_delimiters() -> None:
    omml = (
        '<m:oMath xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
        "<m:r><m:t>G/Çekf≅f(G)</m:t></m:r>"
        "</m:oMath>"
    )
    equation = omml_to_mathml(first_el(omml))

    assert equation.children == (
        MathIdent(text="G"),
        MathOperator(text="/"),
        MathIdent(text="Çekf"),
        MathOperator(text="≅"),
        MathIdent(text="f"),
        MathOperator(text="("),
        MathIdent(text="G"),
        MathOperator(text=")"),
    )


def test_italic_number_is_idempotent() -> None:
    r"""
    "italicNumber is idempotent"
    """
    _idempotent(CASES["italicNumber"])


def test_phantom_is_idempotent() -> None:
    r"""
    "phantom is idempotent"
    """
    _idempotent(CASES["phantom"])


def test_matrix_is_idempotent() -> None:
    r"""
    "matrix is idempotent"
    """
    _idempotent(CASES["matrix"])


def test_blackboard_is_idempotent() -> None:
    r"""
    "blackboard is idempotent"
    """
    _idempotent(CASES["blackboard"])


def test_preserves_quadratic_formula_structure_end_to_end() -> None:
    r"""
    "preserves quadratic-formula structure end to end"
    """
    quad = (
        "<math><mi>x</mi><mo>=</mo><mfrac>"
        "<mrow><mo>-</mo><mi>b</mi><mo>±</mo><msqrt><mrow><msup><mi>b</mi><mn>2</mn></msup>"
        "<mo>-</mo><mn>4</mn><mi>a</mi><mi>c</mi></mrow></msqrt></mrow>"
        "<mrow><mn>2</mn><mi>a</mi></mrow></mfrac></math>"
    )
    out = canonical(quad)
    # Round-trips to a fixed point...
    assert canonical(out) == out
    # ...and still contains the key structure.
    assert "<mfrac>" in out
    assert "<msqrt>" in out
    assert "<msup>" in out


def test_over_and_under_accents_have_distinct_unambiguous_encodings() -> None:
    r"""
    "over- and under-accents have distinct, unambiguous encodings"
    """
    over = parse_mathml(
        '<math><mover accent="true"><mi>x</mi><mo>^</mo></mover></math>'
    ).root.children[0]
    _match(over, {"type": "limit", "accent": True})
    assert over.accent_under is None  # no accentUnder attribute

    under = parse_mathml(
        '<math><munder accentunder="true"><mi>x</mi><mo>⏟</mo></munder></math>'
    ).root.children[0]
    _match(under, {"type": "limit", "accent_under": True})
    assert under.accent is None  # no accent attribute

    # `accent` reads ONLY as an over hint, `accentunder` ONLY as an under hint -
    # a stray opposite attribute on the wrong element is ignored.
    stray = parse_mathml(
        '<math><munder accent="true"><mi>x</mi><mo>⏟</mo></munder></math>'
    ).root.children[0]
    assert stray.accent is None  # no accent attribute

    # munder serializes with accentunder - never the over-only `accent` attribute.
    under_mml = serialize_mathml(
        parse_mathml('<math><munder accentunder="true"><mi>x</mi><mo>⏟</mo></munder></math>')
    )
    assert '<munder accentunder="true">' in under_mml
    assert "<munder accent=" not in under_mml


# ---------------------------------------------------------------------------


def test_fraction_emits_m_f_m_num_m_den() -> None:
    r"""
    "fraction emits m:f / m:num / m:den"
    """
    assert omml_of("<math><mfrac><mn>1</mn><mn>2</mn></mfrac></math>") == (
        '<m:oMath><m:f><m:num><m:r><m:rPr><m:sty m:val="p"/></m:rPr><m:t>1</m:t></m:r></m:num>'
        '<m:den><m:r><m:rPr><m:sty m:val="p"/></m:rPr><m:t>2</m:t></m:r></m:den></m:f></m:oMath>'
    )


def test_identifier_defaults_to_italic_no_explicit_m_sty() -> None:
    r"""
    "identifier defaults to italic (no explicit m:sty)"
    """
    assert omml_of("<math><mi>x</mi></math>") == "<m:oMath><m:r><m:t>x</m:t></m:r></m:oMath>"


def test_superscript_emits_m_s_sup() -> None:
    r"""
    "superscript emits m:sSup"
    """
    omml = omml_of("<math><msup><mi>x</mi><mn>2</mn></msup></math>")
    assert "<m:sSup>" in omml
    assert "<m:sup>" in omml
    assert "<m:e>" in omml


def test_sqrt_hides_the_degree() -> None:
    r"""
    "sqrt hides the degree"
    """
    omml = omml_of("<math><msqrt><mi>x</mi></msqrt></math>")
    assert "<m:rad>" in omml
    assert '<m:degHide m:val="1"/>' in omml


def test_display_math_is_wrapped_in_m_o_math_para() -> None:
    r"""
    "display math is wrapped in m:oMathPara"
    """
    omml = mathml_to_omml(parse_mathml('<math display="block"><mi>x</mi></math>'))
    assert omml.startswith("<m:oMathPara><m:oMath>")


def test_n_ary_sum_emits_m_nary_with_the_operator_char() -> None:
    r"""
    "n-ary sum emits m:nary with the operator char"
    """
    # Build via AST round-trip from OMML below; here just assert the emit shape.
    eq = MathEquation(
        root=MathRow(
            (
                MathNary(
                    op="∑",
                    sub=MathRow((MathIdent(text="i"),)),
                    sup=MathIdent(text="n"),
                    body=MathIdent(text="i"),
                ),
            )
        ),
        display=False,
    )
    omml = mathml_to_omml(eq)
    assert "<m:nary>" in omml
    assert '<m:chr m:val="∑"/>' in omml


def test_phantom_emits_m_phantom_invisible_spacing_wrapper_not_just_its_child() -> None:
    r"""
    "phantom emits m:phant (invisible-spacing wrapper, not just its child)"
    """
    omml = omml_of("<math><mphantom><mi>x</mi></mphantom></math>")
    assert "<m:phant>" in omml
    assert '<m:show m:val="0"/>' in omml
    assert "<m:e>" in omml


def test_styled_number_emits_its_alphanumeric_run_style_m_scr() -> None:
    r"""
    "styled number emits its alphanumeric run style (m:scr)"
    """
    assert '<m:scr m:val="double-struck"/>' in omml_of(
        '<math><mn mathvariant="double-struck">1</mn></math>'
    )
    assert '<m:scr m:val="monospace"/>' in omml_of(
        '<math><mn mathvariant="monospace">0</mn></math>'
    )
    # A plain number stays plain (no scr, just m:sty="p").
    plain = omml_of("<math><mn>2</mn></math>")
    assert "<m:scr" not in plain
    assert '<m:sty m:val="p"/>' in plain


# ---------------------------------------------------------------------------


def test_fraction_survives() -> None:
    r"""
    "fraction survives"
    """
    omml = (
        "<m:oMath><m:f><m:num><m:r><m:t>1</m:t></m:r></m:num>"
        "<m:den><m:r><m:t>2</m:t></m:r></m:den></m:f></m:oMath>"
    )
    back = roundtrip(omml)
    assert "<m:f>" in back
    assert "<m:num>" in back
    assert "<m:den>" in back


def test_classifies_digits_as_numbers_and_letters_as_identifiers() -> None:
    r"""
    "classifies digits as numbers and letters as identifiers"
    """
    root = omml_to_mathml(
        first_el("<m:oMath><m:r><m:t>x</m:t></m:r><m:r><m:t>2</m:t></m:r></m:oMath>")
    )
    _match(root.children[0], {"type": "ident", "text": "x"})
    _match(root.children[1], {"type": "number", "text": "2"})


def test_classifies_operator_characters_as_operators() -> None:
    r"""
    "classifies operator characters as operators"
    """
    root = omml_to_mathml(first_el("<m:oMath><m:r><m:t>+</m:t></m:r></m:oMath>"))
    _match(root.children[0], {"type": "op", "text": "+"})


def test_n_ary_integral_survives_with_its_operator_and_bounds() -> None:
    r"""
    "n-ary integral survives with its operator and bounds"
    """
    omml = (
        '<m:oMath><m:nary><m:naryPr><m:chr m:val="∫"/></m:naryPr>'
        '<m:sub><m:r><m:t>0</m:t></m:r></m:sub><m:sup><m:r><m:t>1</m:t></m:r></m:sup>'
        '<m:e><m:r><m:t>f</m:t></m:r></m:e></m:nary></m:oMath>'
    )
    root = omml_to_mathml(first_el(omml))
    _match(root.children[0], {"type": "nary", "op": "∫"})
    back = mathml_to_omml(MathEquation(root=root, display=False))
    assert '<m:chr m:val="∫"/>' in back
    assert "<m:sub>" in back
    assert "<m:sup>" in back


def test_delimiter_fences_survives_with_beg_chr_end_chr() -> None:
    r"""
    "delimiter (fences) survives with begChr/endChr"
    """
    omml = (
        '<m:oMath><m:d><m:dPr><m:begChr m:val="["/><m:endChr m:val="]"/></m:dPr>'
        '<m:e><m:r><m:t>x</m:t></m:r></m:e></m:d></m:oMath>'
    )
    root = omml_to_mathml(first_el(omml))
    _match(root.children[0], {"type": "fenced", "open": "[", "close": "]"})


def test_multi_operand_delimiter_materializes_the_separator_glyph_18() -> None:
    r"""
    "multi-operand delimiter materializes the separator glyph"
    """
    # A tuple `(a,b)`: two `m:e` operands, comma in `m:sepChr`. The separator
    # must come back as a real `op` node, not vanish into `fenced.separators`.
    omml = (
        '<m:oMath><m:d><m:dPr><m:begChr m:val="("/><m:endChr m:val=")"/>'
        '<m:sepChr m:val=","/></m:dPr>'
        "<m:e><m:r><m:t>a</m:t></m:r></m:e><m:e><m:r><m:t>b</m:t></m:r></m:e></m:d></m:oMath>"
    )
    root = omml_to_mathml(first_el(omml))
    node = root.children[0]
    _match(
        node,
        {
            "type": "fenced",
            "open": "(",
            "close": ")",
            "child": {
                "type": "row",
                "children": [
                    {"type": "row", "children": [{"type": "ident", "text": "a"}]},
                    {"type": "op", "text": ","},
                    {"type": "row", "children": [{"type": "ident", "text": "b"}]},
                ],
            },
        },
    )
    # The unused `separators` field is not set on OMML import.
    assert isinstance(node, MathFenced)
    assert node.separators is None
    # The comma round-trips back into the OMML as a literal operator run.
    back = mathml_to_omml(MathEquation(root=root, display=False))
    assert "<m:t>,</m:t>" in back


def test_multi_operand_delimiter_defaults_to_a_comma_when_sep_chr_is_absent_18() -> None:
    r"""
    "multi-operand delimiter defaults the separator to a comma when m:sepChr is absent"
    """
    omml = (
        '<m:oMath><m:d><m:dPr><m:begChr m:val="("/><m:endChr m:val=")"/></m:dPr>'
        "<m:e><m:r><m:t>a</m:t></m:r></m:e><m:e><m:r><m:t>b</m:t></m:r></m:e></m:d></m:oMath>"
    )
    root = omml_to_mathml(first_el(omml))
    _match(
        root.children[0],
        {
            "type": "fenced",
            "child": {"type": "row", "children": [{}, {"type": "op", "text": ","}, {}]},
        },
    )


def test_multi_operand_delimiter_with_an_empty_m_sep_chr_inserts_no_separator_18() -> None:
    r"""
    "multi-operand delimiter with an empty m:sepChr inserts no separator"
    """
    # An explicit empty `m:sepChr` means "no separator" - operands stay adjacent.
    omml = (
        '<m:oMath><m:d><m:dPr><m:begChr m:val="("/><m:endChr m:val=")"/>'
        '<m:sepChr m:val=""/></m:dPr>'
        "<m:e><m:r><m:t>a</m:t></m:r></m:e><m:e><m:r><m:t>b</m:t></m:r></m:e></m:d></m:oMath>"
    )
    root = omml_to_mathml(first_el(omml))
    node = root.children[0]
    _match(
        node,
        {
            "type": "fenced",
            "child": {
                "type": "row",
                "children": [
                    {"type": "row", "children": [{"type": "ident", "text": "a"}]},
                    {"type": "row", "children": [{"type": "ident", "text": "b"}]},
                ],
            },
        },
    )
    # No operator nodes were inserted between the operands.
    assert isinstance(node, MathFenced)
    child = node.child
    assert isinstance(child, MathRow)
    assert len(child.children) == 2
    assert not any(c.type == "op" for c in child.children)


def test_multi_operand_delimiter_cycles_a_multi_character_m_sep_chr_18() -> None:
    r"""
    "multi-operand delimiter cycles a multi-character m:sepChr"
    """
    # Three operands with a two-char separator: the chars cycle `;`, `,`, `;`…
    omml = (
        '<m:oMath><m:d><m:dPr><m:begChr m:val="("/><m:endChr m:val=")"/>'
        '<m:sepChr m:val=";,"/></m:dPr>'
        "<m:e><m:r><m:t>a</m:t></m:r></m:e><m:e><m:r><m:t>b</m:t></m:r></m:e>"
        "<m:e><m:r><m:t>c</m:t></m:r></m:e></m:d></m:oMath>"
    )
    root = omml_to_mathml(first_el(omml))
    _match(
        root.children[0],
        {
            "type": "fenced",
            "child": {
                "type": "row",
                "children": [
                    {"type": "row", "children": [{"type": "ident", "text": "a"}]},
                    {"type": "op", "text": ";"},
                    {"type": "row", "children": [{"type": "ident", "text": "b"}]},
                    {"type": "op", "text": ","},
                    {"type": "row", "children": [{"type": "ident", "text": "c"}]},
                ],
            },
        },
    )




def test_munderover_round_trips_nested_lim_upp_lim_low_collapses_back_to_one_limit() -> None:
    r"""
    "munderover round-trips (nested limUpp/limLow collapses back to one limit)"
    """
    eq = parse_mathml("<math><munderover><mi>x</mi><mn>1</mn><mn>2</mn></munderover></math>")
    root = omml_to_mathml(first_el(mathml_to_omml(eq)))
    node = root.children[0]
    _match(
        node,
        {
            "type": "limit",
            "under": {"children": [{"type": "number", "text": "1"}]},
            "over": {"children": [{"type": "number", "text": "2"}]},
        },
    )
    # Merged, not left nested: the base is the identifier, not another limit.
    assert isinstance(node, MathLimit)
    assert node.base.type != "limit"
    assert '"x"' in json.dumps(asdict(node.base))


def test_double_struck_identifier_round_trips_via_m_scr() -> None:
    r"""
    "double-struck identifier round-trips via m:scr"
    """
    omml = mathml_to_omml(parse_mathml('<math><mi mathvariant="double-struck">R</mi></math>'))
    assert '<m:scr m:val="double-struck"/>' in omml
    root = omml_to_mathml(first_el(omml))
    _match(root.children[0], {"type": "ident", "text": "R", "variant": "double-struck"})


def test_fraktur_script_sans_serif_monospace_variants_survive_m_scr() -> None:
    r"""
    "fraktur / script / sans-serif / monospace variants survive m:scr"
    """
    cases: list[tuple[str, str]] = [
        ("fraktur", "g"),
        ("script", "L"),
        ("sans-serif", "A"),
        ("monospace", "x"),
    ]
    for variant, ch in cases:
        omml = mathml_to_omml(parse_mathml(f'<math><mi mathvariant="{variant}">{ch}</mi></math>'))
        assert f'<m:scr m:val="{variant}"/>' in omml
        node = omml_to_mathml(first_el(omml)).children[0]
        _match(node, {"type": "ident", "text": ch, "variant": variant})


def test_phantom_round_trips_through_omml_wrapper_preserved_not_flattened() -> None:
    r"""
    "phantom round-trips through OMML (wrapper preserved, not flattened)"
    """
    eq = parse_mathml(
        "<math><mphantom><mrow><mi>x</mi><mo>+</mo><mn>1</mn></mrow></mphantom></math>"
    )
    root = omml_to_mathml(first_el(mathml_to_omml(eq)))
    _match(root.children[0], {"type": "phantom"})


def test_styled_number_round_trips_through_omml_via_m_scr() -> None:
    r"""
    "styled number round-trips through OMML via m:scr"
    """
    eq = parse_mathml('<math><mn mathvariant="double-struck">1</mn></math>')
    root = omml_to_mathml(first_el(mathml_to_omml(eq)))
    _match(root.children[0], {"type": "number", "text": "1", "variant": "double-struck"})


def test_italic_number_survives_omml_explicit_m_sty_i_not_dropped_as_default() -> None:
    r"""
    "italic number survives OMML (explicit m:sty="i", not dropped as default)"
    """
    omml = mathml_to_omml(parse_mathml('<math><mn mathvariant="italic">1</mn></math>'))
    assert '<m:sty m:val="i"/>' in omml
    root = omml_to_mathml(first_el(omml))
    _match(root.children[0], {"type": "number", "text": "1", "variant": "italic"})


def test_plain_digits_import_without_a_spurious_variant() -> None:
    r"""
    "plain digits import without a spurious variant"
    """
    root = omml_to_mathml(
        first_el('<m:oMath><m:r><m:rPr><m:sty m:val="p"/></m:rPr><m:t>2</m:t></m:r></m:oMath>')
    )
    node = root.children[0]
    _match(node, {"type": "number", "text": "2"})
    assert node.variant is None  # no variant attribute


def test_mspace_width_survives_approximately_through_omml() -> None:
    r"""
    "mspace width survives approximately through OMML"
    """
    eq = parse_mathml('<math><mi>a</mi><mspace width="0.5em"/><mi>b</mi></math>')
    root = omml_to_mathml(first_el(mathml_to_omml(eq)))
    space = next((c for c in root.children if c.type == "space"), None)
    assert space is not None
    assert space.width_em is not None and space.width_em > 0
