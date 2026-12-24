# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Gap tests for number parsing, power errors, pictures, and syntax errors."""

from __future__ import annotations

import math

import pytest

from unified_libs.table_formula import FormulaError, evaluate, format_picture, parse_number
from unified_libs.table_formula.evaluator import (
    _compile_expression,
    _lex,
    _localized_value,
    _safe_power,
)


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("-1,5", "de-DE", -1.5),
        ("\u22121,5", "de-DE", -1.5),
        ("\u20131,5", "de-DE", -1.5),
        ("$1,234.50", None, 1234.5),
        ("\u20ac 1 234,56", "de-DE", 1234.56),
        ("-\u00a31 234,50", "de-DE", -1234.5),
        ("+$42", None, 42.0),
        ("75%", None, 75.0),
        ("USD 42", None, 42.0),
        ("2 500,75 z\u0142", "pl-PL", 2500.75),
        ("(2,500)", None, -2500.0),
        ("(-1,5)", "de-DE", -1.5),
        ("($1,234.50)", None, -1234.5),
        ("(50%)", None, -50.0),
    ],
)
def test_localized_value_signs_currency_and_parentheses(
    text: str, lang: str | None, expected: float
) -> None:
    assert _localized_value(text, lang) == pytest.approx(expected)


def test_parse_number_accounting_parentheses_and_negative_signs() -> None:
    assert parse_number("($2,500)") == pytest.approx(-2500.0)
    assert parse_number("(\u22127,25)", "pl-PL") == pytest.approx(-7.25)
    assert parse_number("(-5)") == pytest.approx(-5.0)
    assert parse_number("(50%)") == pytest.approx(-50.0)
    assert parse_number("-1.5") == pytest.approx(-1.5)
    assert parse_number("+(3.5)") is None


def test_parse_number_fallback_path_and_negative_fallback() -> None:
    # Locale pass rejects the embedded scientific notation; the ASCII fallback
    # strips currency/grouping and evaluates the float.
    assert parse_number("$1,234e2") == pytest.approx(123400.0)
    assert parse_number("(1e2)") == pytest.approx(-100.0)
    # Accounting parentheses must not double-negate an inner minus sign.
    assert parse_number("(-1e2)") == pytest.approx(-100.0)
    assert parse_number("1e999") is None
    assert parse_number("12abc") is None


def test_safe_power_handles_overflow_domain_errors_and_zero_negative() -> None:
    assert _safe_power(2.0, 3.0) == 8.0
    assert _safe_power(1e308, 2.0) == math.inf
    assert _safe_power(-1e308, 3.0) == -math.inf
    assert _safe_power(-1e308, 2.0) == math.inf
    assert _safe_power(0.0, -1.0) == math.inf
    assert math.isnan(_safe_power(-1.0, 0.5))


@pytest.mark.parametrize(
    ("value", "picture", "expected"),
    [
        (float("nan"), "#,##0.00", "0"),
        (float("inf"), "#,##0.00", "0"),
        (float("-inf"), "#,##0.00", "0"),
        (float("-inf"), "0;(0);zero", "0"),
        (float("nan"), "none", "none"),
        (0.5, "#.00", ".50"),
        (0.5, "#.##", ".5"),
        (0.0, "#", ""),
        (0.0, "$#", "$"),
        (0.0, "#,###", ""),
        (0.0, "0", "0"),
        (0.0, "0.0;(minus);zero", "zero"),
    ],
)
def test_format_picture_non_finite_and_empty_whole_branches(
    value: float, picture: str, expected: str
) -> None:
    assert format_picture(value, picture) == expected


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("1.2.3", "isn't a number"),
        (".", "isn't a number"),
        ("..", "isn't a number"),
        ("@", "isn't part of a formula"),
        ("\u00e9", "isn't part of a formula"),
    ],
)
def test_lexer_rejects_invalid_numbers_and_characters(
    source: str, message: str
) -> None:
    with pytest.raises(FormulaError, match=message):
        _lex(source)


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (")", r"`\)` is in the wrong place"),
        ("(", r"a `\(` is missing its `\)`"),
        ("1 2", "unexpected text after the formula"),
        ("1+", "the formula ends too soon"),
        ("*1", r"`\*` is in the wrong place"),
        ("<1", r"`<` is in the wrong place"),
        ("1<", "the formula ends too soon"),
        ("1=2=3", "unexpected text after the formula"),
        ("A1:", "a range ends with a cell reference"),
        ("A1:B0", r"`B0` isn't a cell reference"),
        ("1,2", r"`,` is in the wrong place"),
        ("SUM(1,)", "the formula ends too soon"),
        ("SUM(1", r"a `\(` is missing its `\)`"),
        ("SUM(1))", r"`\)` is in the wrong place"),
        ("()", "the formula ends too soon"),
        ("NOPE", "isn't a cell reference or a function"),
    ],
)
def test_compile_expression_syntax_errors(source: str, message: str) -> None:
    with pytest.raises(FormulaError, match=message) as caught:
        _compile_expression(_lex(source))
    assert str(caught.value).startswith("syntax error:")


def test_evaluate_power_domain_errors_raise_formula_error() -> None:
    from unified_libs.table_formula import FormulaTable

    table = FormulaTable(
        rows=1,
        grid_rows=1,
        grid_cols=1,
        at_grid=lambda _r, _c: "1",
        at_array=lambda _r, _i: "1",
        row_cells=lambda _r: 1,
    )
    for formula in ("=0^-1", "=(-1)^0.5", "=10^400"):
        with pytest.raises(FormulaError, match="not a number"):
            evaluate(table, 0, 0, formula)
