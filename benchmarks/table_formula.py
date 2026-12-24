# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from __future__ import annotations

import time

from unified_libs.table_formula import FormulaTable, evaluate


def main() -> None:
    cells = [["2", "3"], ["4", "5"]]
    table = FormulaTable(
        rows=2,
        grid_rows=2,
        grid_cols=2,
        at_grid=lambda r, c: cells[r][c] if 0 <= r < 2 and 0 <= c < 2 else None,
        at_array=lambda r, i: cells[r][i] if 0 <= r < 2 and 0 <= i < 2 else "",
        row_cells=lambda r: 2,
    )
    start = time.perf_counter()
    for _ in range(10000):
        evaluate(table, 1, 1, "=A1+B1*2")
    print(f"table_formula: {time.perf_counter() - start:.4f}s for 10000 evaluations")


if __name__ == "__main__":
    main()
