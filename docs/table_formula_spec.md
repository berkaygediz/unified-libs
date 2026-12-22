# Table Formula Behavior Specification

This document is the behavior specification for unified-libs's
table formula engine (`unified_libs.table_formula.evaluator`). It was
written from the product's table-formula callers, UI requirements, and
behavioral tests. It records required user-visible behavior and public API
contracts, not an implementation recipe.

## Public API

The module exports:

- Constants: `MAX_FORMULA = 512`, `MAX_PICTURE = 64`, `MAX_DEPTH = 32`,
  `MAX_CELL_VISITS = 100_000`.
- `FormulaError`, a `ValueError` subclass raised for invalid formulas,
  invalid operations, and values that cannot produce a number.
- `FormulaTable`, a read-only callback view of a table.
- Entry points: `evaluate`, `evaluate_field`, `format_result`,
  `format_picture`, `parse_number`, `decimal_separator`, `split_switch`,
  `picture_of`, `formula_instr`, `auto_formula_instr`, and `cell_ref`.

Callers use these entry points directly:
`formula_table_cmd` builds a table view, canonicalizes the instruction, and
stores the evaluated result; `formula_instr` normalizes imported field
instructions; `parse_number` drives suggestions and cell checks.

## Table model and coordinates

`FormulaTable` exposes:

- `rows`: number of array rows (formula row indices are array indices).
- `grid_rows`, `grid_cols`: table grid extent including merged spans.
- `at_grid(row, col)`: cell text covering a grid coordinate, or `None` for a
  grid hole or out-of-table position.
- `at_array(row, index)`: cell text by array position in a row.
- `row_cells(row)`: number of array cells in a row.
- `grid_col_of(row, index)`: optional map from array cell to its starting grid
  column. When absent or `None`, the grid column equals the array index.

A formula cell is addressed by `(row, col)` array position. Its vertical
direction scans use its mapped grid column; its horizontal direction scans and
range references use array coordinates for `LEFT`/`RIGHT` and grid coordinates
for `ABOVE`/`BELOW` and cell/range references.

Cell addresses use A1 notation: ASCII letters select columns starting at `A`
(zero-based index), followed by ASCII digits for the 1-based row. Addresses are
case-insensitive. Supported columns are `A` through `BK` (63 columns) and rows
`1` through `32767`. Malformed addresses, row zero, column `A0`, and R1C1-style
tokens are not valid cell references. A range is two cell references separated
by `:` and covers the inclusive rectangle between them (either corner order).

## Formula syntax

A formula may optionally begin with `=` after surrounding whitespace. The raw
formula length is capped at `MAX_FORMULA` characters before trimming; longer
input raises a `FormulaError`.

Supported literal/operand forms:

- Decimal numeric literals made of ASCII digits and `.` (for example `12`,
  `0.5`, `.25`). Invalid numeric literals are syntax errors.
- A1 cell references and `A1:B2` ranges.
- Direction keywords `ABOVE`, `LEFT`, `RIGHT`, `BELOW`, used as function
  arguments.
- Function names, case-insensitive, followed by parenthesized comma-separated
  arguments. Empty argument lists are parsed and then rejected for functions
  that need arguments.
- Boolean keywords `TRUE` and `FALSE` as zero-argument functions.
- Grouping parentheses.

Operators and precedence, highest to lowest:

1. Unary `+` and unary `-`.
2. Exponent `^`, right-associative.
3. Multiplication `*` and division `/`, left-associative.
4. Addition `+` and subtraction `-`, left-associative.
5. Comparisons `=`, `<>`, `<`, `<=`, `>`, `>=`, producing `1` or `0`.

Comparisons do not chain at the same nesting level: `A1<A2<1` is a syntax error
containing `unexpected text after the formula`. A parenthesized comparison can
participate as a value in an outer comparison. Unary `+` is a no-op; unary `-`
negates. Division by zero raises a `FormulaError` (`division by zero`). Power
uses IEEE-style behavior (`0` to a negative power is infinite, invalid
fractional powers produce `NaN`); a non-finite result raises `FormulaError`
(`the result is not a number`).

## Ranges and directions

A range used as a function argument reads grid cells in the inclusive
rectangle, clamped to `grid_rows`/`grid_cols` so a huge range over a small
table only visits actual table positions. Only cells whose text parses as a
number contribute; other cells are skipped. A range or direction keyword used
outside a function (or directly as the top-level formula result) raises a
`FormulaError` stating that it needs a function such as `SUM`.

Direction keywords collect the contiguous run of numbers adjacent to the
formula cell on the requested side:

- Start at the immediately adjacent cell and skip cells without a number until
  the first number is found.
- Once a number is found, collect consecutive numeric cells and stop at the
  first cell without a number.
- `ABOVE` walks rows upward in the formula cell's grid column; `BELOW` walks
  rows downward to `rows - 1`.
- `LEFT` and `RIGHT` walk the current row's array cells before or after the
  formula cell's array column.

Each cell read in ranges or vertical scans counts against `MAX_CELL_VISITS`;
horizontal scans count the row's array cell count before reading. Exceeding
the budget raises `FormulaError("Formula too complex")`.

## Functions

Functions receive scalar arguments, ranges, or direction runs. Ranges and
directions flatten into numeric values; scalar arguments must be finite
numbers. A range in a scalar-only position raises a syntax error about ranges
being used only inside a function.

- `SUM`: sum of flattened numeric arguments (`0` when empty).
- `COUNT`: count of flattened values (`0` when empty).
- `AVERAGE`: arithmetic mean, or `0` when empty.
- `MIN` / `MAX`: smallest/largest value, or `0` when empty.
- `PRODUCT`: product of flattened values (`1` when empty).
- `ABS`, `INT` (floor to integer), `SIGN` (`1`, `0`, or `-1`): exactly one
  scalar argument each.
- `ROUND(value, digits)`: exactly two arguments; rounds halfway cases away
  from zero; `digits` is truncated to an integer and clamped to `-15..15`; a
  non-finite result is an error.
- `MOD(dividend, divisor)`: exactly two arguments; floor-based remainder
  `dividend - divisor * floor(dividend / divisor)`; zero divisor is a
  `division by zero` error.
- `IF(condition, true_value, false_value)`: exactly three arguments; nonzero
  condition selects `true_value`, zero selects `false_value`; only the chosen
  branch is evaluated, so an error in the untaken branch is ignored.
- `AND` / `OR`: flatten arguments and test nonzero truth; empty input raises
  `FormulaError`; `NOT` takes one scalar and returns `1` for zero, `0`
  otherwise.
- `TRUE` / `FALSE`: no arguments, return `1` / `0`; passing arguments is an
  error.
- `DEFINED(argument)`: exactly one argument; returns `1` if evaluating the
  argument succeeds (including ranges) and `0` if evaluation raises
  `FormulaError`.
- Unknown function names raise `FormulaError` naming the function.

Functions that require input but receive an empty argument list raise
`FormulaError("<NAME>() needs an argument")`. Fixed arities report errors such
as `ROUND takes two arguments`, `MOD takes two arguments`,
`DEFINED takes one argument`, and `IF takes three arguments: a condition, the
value when it is true, and the value when it is false`. Single-argument
functions report `<NAME> takes one argument`. `AND`/`OR` with no numeric
values report `<NAME> has no numbers to test`.

## Limits and syntax errors

- Nesting of grouping parentheses, function calls, unary sign chains, and
  right-associative power chains is limited to `MAX_DEPTH`; deeper input raises
  a syntax error containing `nested too deeply`.
- The raw formula length limit raises a syntax error containing
  `longer than 512 characters`.
- Read-only range limits prevent huge addresses from scanning outside the
  table; visit limits raise `Formula too complex`.
- Syntax failures raise `FormulaError` with messages prefixed `syntax error: `
  (for example ``syntax error: unexpected text after the formula``).
- A cell reference to a cell whose text is not numeric raises
  `FormulaError("<ADDRESS> doesn't hold a number")`.

## Cell number parsing

`decimal_separator(lang)` takes a BCP 47-style language tag (case-insensitive,
`_` accepted as `-`). English/`None` and most tags use `.`; a documented set of
comma-decimal languages uses `,`, with specific point-decimal regional
overrides (including `de-CH`, `it-CH`, `es-MX`, `es-419`, and related tags).

`parse_number(text, lang=None)` returns a finite `float` or `None`:

- Outer whitespace is ignored. Accounting parentheses around the text make the
  value negative.
- A trailing `%` is stripped (not divided by 100).
- Leading/trailing currency symbols (`$`, `?`, `€`, `£`, `¥`, `₹`, `₽`, `₺`,
  `₴`, `₦`, `₩`, `¢`) and surrounding spaces are removed. A short trailing word
  of one to three letters (or `.`) after a space, or a leading three-letter
  ASCII uppercase currency code before a space, is also removed.
- Signs `-`, Unicode minus `−`, and en dash `–` are negative; `+` is positive.
- In the locale-aware pass, grouping separators may be normal spaces, NBSP,
  thin/narrow spaces, apostrophe, right single quote, or the non-decimal
  punctuation mark. An integer part with separators must start with a 1-3
  digit nonzero group and have later groups of exactly three digits; an
  ungrouped integer part may be all ASCII digits. A decimal fraction, if
  present, must be ASCII digits. In comma-decimal locales a single `.` with no
  comma acts as a decimal fallback.
- If locale parsing fails, a permissive ASCII fallback removes grouping,
  currency, `%` and `?` marks and whitespace, then accepts a finite decimal
  float using digits, `.`, `-`, `+`, `e`, `E`, provided no other characters
  remain. Letters, `inf`/`nan`, empty text, and non-finite values return
  `None`.

`format_result(value, lang=None)` returns `0` for non-finite values, an
integer string when the value is whole and below `1e15` in magnitude, otherwise
two decimal places using the language's decimal separator.

## Numeric pictures and field instructions

Field instructions may carry a `\#` switch followed by a numeric picture.

- `split_switch(instr)` splits at the first `\#`: returns the text before it
  (right-trimmed) and the switch from `\#` onward, or `(instr, None)` when
  absent.
- `picture_of(switch)` returns the picture text from a `\#` switch: quoted
  content when it starts with `"`, otherwise the first word; the result is
  limited to `MAX_PICTURE` characters and empty pictures return `None`.
- `format_picture(value, picture)` selects one of up to three semicolon-
  separated sections: positive/zero/negative default, second for negative,
  third for zero. The first `#` or `0` begins the numeric pattern; prefix and
  suffix are literal, with `%` scaling the magnitude by 100. In the pattern,
  `0` is a required digit, `#` is optional, `,` inserts thousands separators in
  the integer part, `.` separates decimals. Up to 15 fractional placeholders
  are honored; rounding is halfway away from zero; integer digits are padded to
  required zeros; trailing fraction zeros are removed down to required zeros;
  a single-section negative value receives a leading `-` before the prefix;
  rounded zero has no sign. A section with no placeholders returns literally.
  Non-finite values fall back to `format_result`.
- `evaluate_field(table, row, col, instr, lang=None)` splits the switch,
  evaluates the formula, applies the picture when present, otherwise formats
  with `format_result`.
- `formula_instr(raw)` canonicalizes a stored instruction: trims, removes one
  leading `=`, uppercases the formula part, and keeps the `\#` switch verbatim.
- `auto_formula_instr(table, row, grid_col, raw, lang=None)` canonicalizes first;
  when the body is a bare aggregation name (`SUM`, `AVERAGE`, `COUNT`, `MAX`,
  `MIN`, `PRODUCT`) with no parentheses, it expands to `ABOVE` if any cell above
  in that grid column parses as a number, otherwise to `LEFT`. Any body with
  parentheses or another name is returned canonicalized unchanged.
