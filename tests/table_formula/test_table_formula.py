# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Behavior tests for table formula evaluation and numeric field formatting."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from unified_libs.table_formula import (
    MAX_CELL_VISITS,
    MAX_FORMULA,
    FormulaError,
    FormulaTable,
    auto_formula_instr,
    cell_ref,
    decimal_separator,
    evaluate,
    evaluate_field,
    format_picture,
    format_result,
    formula_instr,
    parse_number,
    picture_of,
    split_switch,
)


def _grid_table(rows: Sequence[Sequence[str]]) -> FormulaTable:
    width = max((len(row) for row in rows), default=1)
    cells = [list(row) + [""] * (width - len(row)) for row in rows]
    lengths = tuple(len(row) for row in rows)
    return FormulaTable(
        rows=len(cells),
        grid_rows=len(cells),
        grid_cols=width,
        at_grid=lambda r, c: (
            cells[r][c] if 0 <= r < len(cells) and 0 <= c < width else None
        ),
        at_array=lambda r, i: (
            cells[r][i] if 0 <= r < len(cells) and 0 <= i < lengths[r] else ""
        ),
        row_cells=lambda r: lengths[r] if 0 <= r < len(lengths) else 0,
    )


def _calc(table: FormulaTable, row: int, col: int, text: str) -> float:
    return evaluate(table, row, col, text)


# ---------------------------------------------------------------------------
# Addresses and table views


def test_address_letters_and_digits_become_grid_coordinates() -> None:
    assert cell_ref("C1") == (0, 2)
    assert cell_ref("D7") == (6, 3)
    assert cell_ref("AB3") == (2, 27)
    assert cell_ref("BK32767") == (32766, 62)
    assert cell_ref("b2") == (1, 1)
    assert cell_ref("A0") is None
    assert cell_ref("7C") is None
    assert cell_ref("BL1") is None
    assert cell_ref("A32768") is None
    assert cell_ref("R2C3") is None


def test_rc_address_token_is_not_a_supported_cell_reference() -> None:
    table = _grid_table([["2", "3"], ["4", "5"]])
    with pytest.raises(FormulaError):
        _calc(table, 1, 1, "=R2C2")


def test_merged_cell_separates_grid_column_from_array_column() -> None:
    grid = [["8", "", "3"], ["2", "", ""]]
    table = FormulaTable(
        rows=2,
        grid_rows=2,
        grid_cols=3,
        at_grid=lambda r, c: grid[r][c] if 0 <= c < 3 else None,
        at_array=lambda r, i: grid[r][0] if i == 0 else grid[r][2],
        row_cells=lambda r: 2,
        grid_col_of=lambda r, i: 0 if i == 0 else 2,
    )
    assert _calc(table, 1, 1, "=SUM(ABOVE)") == pytest.approx(3.0)
    assert _calc(table, 1, 1, "=SUM(LEFT)") == pytest.approx(2.0)
    assert _calc(table, 1, 1, "=A1*2") == pytest.approx(16.0)


# ---------------------------------------------------------------------------
# Directions


def test_direction_scans_skip_leading_blanks_and_stop_at_the_first_gap() -> None:
    table = _grid_table((["9"], ["label"], ["4"], [""]))
    assert _calc(table, 3, 0, "=SUM(ABOVE)") == pytest.approx(4.0)
    assert _calc(table, 2, 0, "=SUM(ABOVE)") == pytest.approx(9.0)

    blanks_above = _grid_table((["12"], [""], [""], [""]))
    assert _calc(blanks_above, 3, 0, "=SUM(ABOVE)") == pytest.approx(12.0)

    gap_above = _grid_table((["12"], ["5"], [""], ["7"], [""]))
    assert _calc(gap_above, 4, 0, "=SUM(ABOVE)") == pytest.approx(7.0)


def test_below_scan_collects_the_nearest_numeric_run() -> None:
    table = _grid_table(([""], ["3"], ["6"], ["end"], ["11"], [""]))
    assert _calc(table, 0, 0, "=SUM(BELOW)") == pytest.approx(9.0)
    assert _calc(table, 4, 0, "=SUM(BELOW)") == pytest.approx(0.0)


def test_direction_scans_outside_the_row_range_return_no_numbers() -> None:
    table = _grid_table([["5"]])
    assert _calc(table, 1, 0, "=SUM(BELOW)") == pytest.approx(0.0)
    assert _calc(table, -1, 0, "=SUM(ABOVE)") == pytest.approx(0.0)


def test_horizontal_directions_use_array_order() -> None:
    table = _grid_table((["10", "20", "30"], ["40", "50", "60"]))
    assert _calc(table, 0, 2, "=SUM(LEFT)") == pytest.approx(30.0)
    assert _calc(table, 0, 0, "=SUM(LEFT)") == pytest.approx(0.0)
    assert _calc(table, 0, 0, "=SUM(RIGHT)") == pytest.approx(50.0)
    assert _calc(table, 0, 2, "=SUM(RIGHT)") == pytest.approx(0.0)
    assert _calc(table, 0, 1, "=SUM(BELOW)") == pytest.approx(50.0)


def test_bare_aggregator_direction_depends_on_cells_above_or_left() -> None:
    table = _grid_table((["7"], ["11"], [""]))
    assert auto_formula_instr(table, 2, 0, "=sum") == "=SUM(ABOVE)"
    assert auto_formula_instr(table, 0, 0, "=sum") == "=SUM(LEFT)"
    assert auto_formula_instr(table, 2, 0, "=MAX(BELOW)") == "=MAX(BELOW)"
    assert auto_formula_instr(table, 0, 0, "=product") == "=PRODUCT(LEFT)"
    left_only = _grid_table((["text", ""], ["8", ""]))
    assert auto_formula_instr(left_only, 1, 1, "=count") == "=COUNT(LEFT)"


# ---------------------------------------------------------------------------
# Syntax, operators, and functions


def test_empty_argument_lists_and_bare_function_names_fail() -> None:
    table = _grid_table((["4"], [""]))
    for formula in ("=SUM()", "=AVERAGE", "=IF()", "=ROUND()"):
        with pytest.raises(FormulaError):
            _calc(table, 1, 0, formula)


def test_unknown_function_is_named_in_the_error() -> None:
    table = _grid_table((["2"], ["4"], ["6"], [""]))
    with pytest.raises(FormulaError) as caught:
        _calc(table, 3, 0, "=MODE(ABOVE)")
    assert "MODE" in str(caught.value)


def test_ranges_arithmetic_and_precedence() -> None:
    table = _grid_table((["2", "5"], ["4", "8"], ["", ""]))
    assert _calc(table, 2, 0, "=SUM(B2:A1)") == pytest.approx(19.0)
    assert _calc(table, 2, 1, "=B2*A1+3") == pytest.approx(19.0)
    assert _calc(table, 2, 0, "=(B1+A2)/2") == pytest.approx(4.5)
    assert _calc(table, 2, 0, "=3^2-(-2)") == pytest.approx(11.0)
    assert _calc(table, 2, 0, "=2^2^2") == pytest.approx(16.0)
    assert _calc(table, 2, 0, "=AVERAGE(B2:A1)") == pytest.approx(4.75)
    assert _calc(table, 2, 0, "=MAX(B2:A1)") == pytest.approx(8.0)
    assert _calc(table, 2, 0, "=ROUND(3.5, 0)") == pytest.approx(4.0)
    assert _calc(table, 2, 0, "=MOD(17, 5)") == pytest.approx(2.0)
    assert _calc(table, 2, 0, "sum(B2:A1)") == pytest.approx(19.0)


def test_statistical_and_math_functions_cover_supported_set() -> None:
    table = _grid_table((["4", "8"], ["1", "-3"], ["0", "0.25"]))
    assert _calc(table, 2, 0, "=COUNT(B1:B3)") == pytest.approx(3.0)
    assert _calc(table, 2, 0, "=MIN(B1:B3)") == pytest.approx(-3.0)
    assert _calc(table, 2, 0, "=PRODUCT(B1:B3)") == pytest.approx(-6.0)
    assert _calc(table, 2, 0, "=ABS(B2)") == pytest.approx(3.0)
    assert _calc(table, 2, 0, "=INT(B1/3)") == pytest.approx(2.0)
    assert _calc(table, 2, 0, "=SIGN(B2)") == pytest.approx(-1.0)
    assert _calc(table, 2, 0, "=SIGN(B3)") == pytest.approx(1.0)
    assert _calc(table, 2, 0, "=TRUE") == pytest.approx(1.0)
    assert _calc(table, 2, 0, "=FALSE") == pytest.approx(0.0)
    with pytest.raises(FormulaError):
        _calc(table, 2, 0, "=TRUE(2)")
    with pytest.raises(FormulaError):
        _calc(table, 2, 0, "=ABS(B1, B2)")
    with pytest.raises(FormulaError):
        _calc(table, 2, 0, "=ROUND(2)")
    with pytest.raises(FormulaError):
        _calc(table, 2, 0, "=MOD(2)")
    with pytest.raises(FormulaError):
        _calc(table, 2, 0, "=DEFINED(B1, B2)")


def test_invalid_syntax_and_division_by_zero_are_errors() -> None:
    table = _grid_table((["8"], ["0"]))
    for formula in (
        "=8/A2",
        "=AVERAGE(A1",
        "=A1 B1",
        "=B1:",
        "=*2",
        "=1+",
        "=1/0",
    ):
        with pytest.raises(FormulaError):
            _calc(table, 1, 0, formula)
    with pytest.raises(FormulaError) as caught:
        _calc(table, 1, 0, "=" + "(" * 35 + "1" + ")" * 35)
    assert "nested too deeply" in str(caught.value)


def test_formula_length_ceiling_is_enforced() -> None:
    table = _grid_table((["4"], [""]))
    too_long = "=0" + "+0" * 300
    assert len(too_long) > MAX_FORMULA
    with pytest.raises(FormulaError) as caught:
        evaluate(table, 1, 0, too_long)
    assert "longer than" in str(caught.value)


def test_range_outside_a_function_is_rejected() -> None:
    table = _grid_table((["4"], ["8"]))
    with pytest.raises(FormulaError) as caught:
        _calc(table, 1, 0, "=B2:A1")
    assert "needs a function" in str(caught.value)


def test_chained_comparisons_fail_while_parenthesized_comparisons_work() -> None:
    table = _grid_table((["0", "11"], ["0", "6"]))
    assert _calc(table, 1, 1, "=B1>B2") == pytest.approx(1.0)
    assert _calc(table, 1, 1, "=B1<=B2") == pytest.approx(0.0)
    assert _calc(table, 1, 1, "=B1<>B2") == pytest.approx(1.0)
    assert _calc(table, 1, 1, "=B2>=6") == pytest.approx(1.0)
    assert _calc(table, 1, 1, "=B1=11") == pytest.approx(1.0)
    assert _calc(table, 1, 1, "=(B1>B2)*5") == pytest.approx(5.0)
    with pytest.raises(FormulaError) as caught:
        _calc(table, 1, 1, "=B1>B2>0")
    assert str(caught.value) == "syntax error: unexpected text after the formula"


def test_if_short_circuits_and_boolean_functions_test_nonzero() -> None:
    table = _grid_table((["0", "9", "bad"], ["0", "4", ""]))
    assert _calc(table, 1, 0, "=IF(B1>B2, 30, 40)") == pytest.approx(30.0)
    assert _calc(table, 1, 0, "=IF(B1<B2, 30, 40)") == pytest.approx(40.0)
    assert _calc(table, 1, 0, "=IF(B1>B2, 3, C1+1)") == pytest.approx(3.0)
    with pytest.raises(FormulaError):
        _calc(table, 1, 0, "=IF(B1<B2, 3, C1+1)")
    assert _calc(table, 1, 0, "=AND(B1>5, B2>1)") == pytest.approx(1.0)
    assert _calc(table, 1, 0, "=AND(B1>5, B2>8)") == pytest.approx(0.0)
    assert _calc(table, 1, 0, "=OR(B1<5, B2>1)") == pytest.approx(1.0)
    assert _calc(table, 1, 0, "=OR(B1<5, B2<1)") == pytest.approx(0.0)
    assert _calc(table, 1, 0, "=NOT(B1<5)") == pytest.approx(1.0)
    assert _calc(table, 1, 0, "=NOT(B2>1)") == pytest.approx(0.0)


def test_defined_reports_whether_an_expression_evaluates() -> None:
    table = _grid_table([["", "12", "word"]])
    assert _calc(table, 0, 0, "=DEFINED(B1)") == pytest.approx(1.0)
    assert _calc(table, 0, 0, "=DEFINED(C1)") == pytest.approx(0.0)
    assert _calc(table, 0, 0, "=DEFINED(A1)") == pytest.approx(0.0)
    assert _calc(table, 0, 0, "=DEFINED(B1:C1)") == pytest.approx(1.0)
    assert _calc(table, 0, 0, "=DEFINED(1/0)") == pytest.approx(0.0)
    assert _calc(table, 0, 0, "=IF(DEFINED(A1), A1, 42)") == pytest.approx(42.0)


# ---------------------------------------------------------------------------
# Numbers and locale


def test_parse_number_handles_currency_percent_and_accounting_forms() -> None:
    assert parse_number("€1,450.75") == pytest.approx(1450.75)
    assert parse_number("($2,500)") == pytest.approx(-2500.0)
    assert parse_number("75%") == pytest.approx(75.0)
    assert parse_number("3.25") == pytest.approx(3.25)
    assert parse_number("12abc") is None
    assert parse_number("NaN") is None
    assert parse_number("1.2.3") is None
    assert parse_number("") is None


def test_parse_number_honors_locale_grouping_and_currency_words() -> None:
    assert parse_number("2 500,75", "pl-PL") == pytest.approx(2500.75)
    assert parse_number("2\u00a0500,75 z\u0142", "pl-PL") == pytest.approx(2500.75)
    assert parse_number("USD 42", "pl-PL") == pytest.approx(42.0)
    assert parse_number("\u22127,25", "pl-PL") == pytest.approx(-7.25)
    assert parse_number("1.5", "de-DE") == pytest.approx(1.5)
    assert decimal_separator("tr_TR") == ","
    assert decimal_separator("es-MX") == "."
    assert decimal_separator("de-AT") == ","
    assert decimal_separator("en-GB") == "."
    assert decimal_separator(None) == "."


def test_format_result_handles_whole_decimals_and_non_finite_values() -> None:
    assert format_result(2048.0) == "2048"
    assert format_result(12.5) == "12.50"
    assert format_result(12.5, "de-DE") == "12,50"
    assert format_result(float("nan")) == "0"
    assert format_result(float("-inf")) == "0"


# ---------------------------------------------------------------------------
# Pictures and field instructions


def test_numeric_picture_formats_groups_percent_signs_and_sections() -> None:
    assert format_picture(9876543.21, "#,##0.###") == "9,876,543.21"
    assert format_picture(0.125, "#%") == "13%"
    assert format_picture(4.0, "#.###") == "4"
    assert format_picture(1.375, "0.00") == "1.38"
    assert format_picture(-7.0, "£#,##0") == "-£7"
    assert format_picture(-7.0, "£#,##0.0;(£#,##0.0)") == "(£7.0)"
    assert format_picture(0.0, "0.0;minus;nil") == "nil"
    assert format_picture(9.0, "00000") == "00009"
    assert format_picture(-0.0004, "0.000") == "0.000"
    assert format_picture(3.0, "none") == "none"


def test_field_switch_separates_formula_and_picture() -> None:
    table = _grid_table((["0", "0"], ["0", "9876.5"]))
    assert split_switch('=B2 \\# "#,##0.0"') == ("=B2", '\\# "#,##0.0"')
    assert split_switch("=B2+1") == ("=B2+1", None)
    assert picture_of('\\# "000.0"') == "000.0"
    assert picture_of("\\# #,##0") == "#,##0"
    assert picture_of('\\# ""') is None
    assert picture_of("=B2") is None
    assert evaluate_field(table, 1, 0, '=B2 \\# "#,##0.0"') == "9,876.5"
    assert evaluate_field(table, 1, 0, "=B2") == "9876.50"
    assert evaluate_field(table, 1, 0, "=B2 \\# 0") == "9877"
    assert evaluate_field(table, 1, 0, '=B2 \\# ""') == "9876.50"


def test_formula_instruction_is_canonicalized() -> None:
    assert formula_instr("=average(above)") == "=AVERAGE(ABOVE)"
    assert formula_instr("count(above)") == "=COUNT(ABOVE)"
    assert formula_instr('=b2 \\# "0.0"') == '=B2 \\# "0.0"'
    assert formula_instr("  =max(A1:A3)  ") == "=MAX(A1:A3)"


# ---------------------------------------------------------------------------
# Bounds and complexity


def test_large_ranges_are_clamped_to_the_small_table() -> None:
    table = _grid_table((["2", "4", "6"], ["3", "5", "7"]))
    formula = "=SUM({})".format(",".join(["BK32767:A1"] * 30))
    assert len(formula) <= MAX_FORMULA
    assert _calc(table, 1, 0, formula) == pytest.approx(27.0 * 30)


def test_cell_visit_budget_stops_excessive_range_scans() -> None:
    height, width = 1250, 8
    grid = [["" for _ in range(width)] for _ in range(height)]
    grid[0][0] = "3"
    table = FormulaTable(
        rows=height,
        grid_rows=height,
        grid_cols=width,
        at_grid=lambda r, c: grid[r][c],
        at_array=lambda r, i: grid[r][i],
        row_cells=lambda r: width,
    )
    within = "=SUM({})".format(",".join(["A1:H1250"] * 10))
    over = "=SUM({})".format(",".join(["A1:H1250"] * 11))
    assert _calc(table, 0, 1, within) == pytest.approx(30.0)
    with pytest.raises(FormulaError) as caught:
        _calc(table, 0, 1, over)
    assert str(caught.value) == "Formula too complex"
    with pytest.raises(FormulaError) as caught:
        evaluate_field(table, 0, 1, over)
    assert str(caught.value) == "Formula too complex"
    assert MAX_CELL_VISITS == 100_000


def test_nesting_limits_cover_parentheses_powers_and_unary_chains() -> None:
    table = _grid_table((["1"],))
    assert _calc(table, 0, 0, "=2^2^2") == pytest.approx(16.0)
    assert _calc(table, 0, 0, "=-+-+6") == pytest.approx(6.0)
    deep_forms = (
        "=" + "(" * 35 + "1" + ")" * 35,
        "{}1".format("1^" * 34),
        "{}1".format("+" * 35),
        "{}1".format("-+" * 18),
    )
    for formula in deep_forms:
        with pytest.raises(FormulaError) as caught:
            _calc(table, 0, 0, formula)
        assert "nested too deeply" in str(caught.value), formula
