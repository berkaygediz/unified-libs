# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""unified-libs spreadsheet and word-processor table formula evaluator."""

from __future__ import annotations

from .evaluator import (
    MAX_CELL_VISITS,
    MAX_DEPTH,
    MAX_FORMULA,
    MAX_PICTURE,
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

__all__ = [
    "FormulaError",
    "FormulaTable",
    "MAX_CELL_VISITS",
    "MAX_DEPTH",
    "MAX_FORMULA",
    "MAX_PICTURE",
    "auto_formula_instr",
    "cell_ref",
    "decimal_separator",
    "evaluate",
    "evaluate_field",
    "format_picture",
    "format_result",
    "formula_instr",
    "parse_number",
    "picture_of",
    "split_switch",
]
