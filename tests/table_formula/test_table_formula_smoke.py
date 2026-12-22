# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from unified_libs.table_formula import (
    FormulaError,
    FormulaTable,
    cell_ref,
    evaluate,
    format_result,
    parse_number,
)


def _table() -> FormulaTable:
    cells = [["2", "3"], ["4", "5"]]
    return FormulaTable(
        rows=2,
        grid_rows=2,
        grid_cols=2,
        at_grid=lambda r, c: cells[r][c] if 0 <= r < 2 and 0 <= c < 2 else None,
        at_array=lambda r, i: cells[r][i] if 0 <= r < 2 and 0 <= i < 2 else "",
        row_cells=lambda r: 2,
    )


def test_formula_public_behavior() -> None:
    table = _table()
    assert cell_ref("B2") == (1, 1)
    assert evaluate(table, 1, 1, "=A1+B1") == 5.0
    assert evaluate(table, 1, 1, "=SUM(ABOVE)") == 3.0
    assert parse_number("$1,234.50") == 1234.5
    assert format_result(12.0) == "12"
    assert issubclass(FormulaError, ValueError)
