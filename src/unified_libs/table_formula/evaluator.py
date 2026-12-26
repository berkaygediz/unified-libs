# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Table formula compiler/evaluator, localized number parsing, and field pictures.

The formula pipeline is split into three independent stages: a lexer builds
simple tokens, a shunting-yard compiler emits a postfix bytecode program, and
a stack machine executes that program against a ``FormulaTable`` callback view.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from typing import Any, NamedTuple

__all__ = [
    "MAX_CELL_VISITS",
    "MAX_DEPTH",
    "MAX_FORMULA",
    "MAX_PICTURE",
    "FormulaError",
    "FormulaTable",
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

MAX_FORMULA = 512
MAX_PICTURE = 64
MAX_DEPTH = 32
MAX_CELL_VISITS = 100_000
MAX_ROWS = 32_767
MAX_COLS = 63


class FormulaError(ValueError):
    """A formula syntax problem or an operation that cannot produce a number."""


class FormulaTable(NamedTuple):
    """Read-only callback view of the table a formula evaluates against.

    ``rows`` is the array row count; ``grid_rows`` and ``grid_cols`` describe
    the grid including merged spans. ``at_grid`` returns covering grid text or
    ``None``, ``at_array`` returns cell text by array index, ``row_cells``
    returns a row's array length, and ``grid_col_of`` optionally maps array
    positions to their origin grid column.
    """

    rows: int
    grid_rows: int
    grid_cols: int
    at_grid: Callable[[int, int], str | None]
    at_array: Callable[[int, int], str]
    row_cells: Callable[[int], int]
    grid_col_of: Callable[[int, int], int | None] | None = None


# ---------------------------------------------------------------------------
# Locale-aware cell number parsing

_DOT_DECIMAL_REGIONS = (
    "de-ch",
    "de-li",
    "it-ch",
    "es-mx",
    "es-us",
    "es-419",
    "es-pr",
    "es-do",
    "es-gt",
    "es-hn",
    "es-ni",
    "es-pa",
    "es-sv",
)
_COMMA_DECIMAL_LANGUAGES = frozenset(
    "af az be bg bs ca cs da de el es et eu fi fo fr gl hr hu hy id is it ka "
    "kk ky lb lt lv mk mn nb nl nn no pl pt ro ru sk sl sq sr sv tr uk uz vi".split()
)
_SPACE_GROUPERS = (" ", "\u00a0", "\u202f", "\u2009")
_MONEY_MARKS = "$?€£¥₹₽₺₴₦₩¢"
_FALLBACK_DROP = frozenset(",?$%€£¥₹₽₺₴₦₩¢")
_EDGE_TRIM_RE = re.compile(rf"^[\s{re.escape(_MONEY_MARKS)}]+|[\s{re.escape(_MONEY_MARKS)}]+$")
_GROUP_TEXT_BASE = "".join(_SPACE_GROUPERS) + "'\u2019"
_GROUP_RES = {
    ".": re.compile(
        rf"^[1-9][0-9]{{0,2}}(?:[{re.escape(_GROUP_TEXT_BASE + ',')}][0-9]{{3}})+$"
    ),
    ",": re.compile(
        rf"^[1-9][0-9]{{0,2}}(?:[{re.escape(_GROUP_TEXT_BASE + '.')}][0-9]{{3}})+$"
    ),
}


def decimal_separator(lang: str | None) -> str:
    """Return the decimal mark used by a language tag (``'.'`` by default)."""
    tag = (lang or "").strip().lower().replace("_", "-")
    if any(tag == region or tag.startswith(region + "-") for region in _DOT_DECIMAL_REGIONS):
        return "."
    primary = tag.split("-", 1)[0]
    return "," if primary in _COMMA_DECIMAL_LANGUAGES else "."


def _clean_number_edges(text: str) -> str:
    return _EDGE_TRIM_RE.sub("", text)


def _remove_currency_words(text: str) -> str:
    text = _clean_number_edges(text)
    last_space = max(text.rfind(char) for char in _SPACE_GROUPERS)
    if last_space >= 0:
        trailing = text[last_space + 1 :]
        if 1 <= len(trailing) <= 3 and all(
            char.isalpha() or char == "." for char in trailing
        ):
            text = text[:last_space]
    first_positions = [
        text.find(char) for char in _SPACE_GROUPERS if char in text
    ]
    if first_positions:
        first_space = min(first_positions)
        leading = text[:first_space]
        if len(leading) == 3 and leading.isascii() and leading.isupper():
            text = text[first_space + 1 :]
    return _clean_number_edges(text)


def _ascii_digits_only(text: str) -> bool:
    return all(char.isascii() and char.isdigit() for char in text)


def _validated_integer_digits(text: str, decimal: str) -> str | None:
    if _ascii_digits_only(text):
        return text
    if not _GROUP_RES[decimal].match(text):
        return None
    return "".join(char for char in text if char.isascii() and char.isdigit())


def _localized_value(text: str, lang: str | None) -> float | None:
    decimal = decimal_separator(lang)
    body = text.strip()
    negative = False
    if body.startswith("(") and body.endswith(")"):
        body = body[1:-1].strip()
        negative = True
    if body.endswith("%"):
        body = body[:-1].rstrip()
    body = _remove_currency_words(body)
    for sign in ("-", "\u2212", "\u2013"):
        if body.startswith(sign):
            negative = True
            body = _remove_currency_words(body[len(sign) :])
            break
    else:
        if body.startswith("+"):
            body = _remove_currency_words(body[1:])
    if not body or len(body) > 400:
        return None

    if decimal in body:
        integer_text, _, fraction_text = body.partition(decimal)
        fraction: str | None = fraction_text
    else:
        integer_text = body
        fraction = None

    integer_digits = _validated_integer_digits(integer_text, decimal)
    if integer_digits is None:
        if decimal == "," and fraction is None and integer_text.count(".") == 1:
            prefix = "-" if negative else ""
            repaired = prefix + integer_text.replace(".", ",")
            return _localized_value(repaired, lang)
        return None
    if fraction is None:
        fraction_digits = ""
    elif _ascii_digits_only(fraction):
        fraction_digits = fraction
    else:
        return None
    if not integer_digits and not fraction_digits:
        return None
    try:
        value = float(
            f"{integer_digits or '0'}.{fraction_digits or '0'}"
        )
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return -value if negative else value


def parse_number(text: str, lang: str | None = None) -> float | None:
    """Return the finite number represented by cell text, or ``None``."""
    body = text.strip()
    negative = False
    if body.startswith("(") and body.endswith(")"):
        body = body[1:-1].strip()
        negative = True
    localized = _localized_value(body, lang)
    if localized is not None:
        result = -abs(localized) if negative else localized
        return result if math.isfinite(result) else None

    cleaned = "".join(
        char for char in body if char not in _FALLBACK_DROP and not char.isspace()
    )
    if not cleaned:
        return None
    if not all(
        (char.isascii() and char.isdigit()) or char in ".-+eE" for char in cleaned
    ):
        return None
    try:
        fallback = float(cleaned)
    except ValueError:
        return None
    if negative:
        fallback = -abs(fallback)
    return fallback if math.isfinite(fallback) else None


def format_result(value: float, lang: str | None = None) -> str:
    """Format an evaluated value as an integer or a two-decimal number."""
    if not math.isfinite(value):
        return "0"
    if abs(value) < 1e15 and value == math.trunc(value):
        return str(int(value))
    text = f"{value:.2f}"
    if decimal_separator(lang) == ",":
        text = text.replace(".", ",")
    return text


# ---------------------------------------------------------------------------
# Numeric picture formatting and field switches


def split_switch(instr: str) -> tuple[str, str | None]:
    """Split a field instruction into formula text and a trailing ``\\#`` switch."""
    head, marker, tail = instr.partition("\\#")
    if not marker:
        return instr, None
    return head.rstrip(), marker + tail


def picture_of(switch: str) -> str | None:
    """Return the numeric picture named by a ``\\#`` switch, if any."""
    if not switch.startswith("\\#"):
        return None
    remainder = switch[2:].lstrip()
    if remainder.startswith('"'):
        closing = remainder.find('"', 1)
        picture = remainder[1:] if closing < 0 else remainder[1:closing]
    else:
        words = remainder.split()
        picture = words[0] if words else ""
    return picture[:MAX_PICTURE] or None


def _round_nearest_away(number: float) -> float:
    if not math.isfinite(number):
        return number
    magnitude = float(math.floor(abs(number) + 0.5))
    return -magnitude if number < 0.0 else magnitude


def _safe_power(base: float, exponent: float) -> float:
    try:
        return math.pow(base, exponent)
    except OverflowError:
        if (
            base < 0.0
            and math.isfinite(exponent)
            and float(exponent) % 1.0 == 0.0
            and int(exponent) % 2 != 0
        ):
            return -math.inf
        return math.inf
    except ValueError:
        if base == 0.0 and exponent < 0.0:
            return math.inf
        return math.nan


def _format_commas(digits: str) -> str:
    if not digits:
        return digits
    lead = len(digits) % 3 or 3
    pieces = [digits[:lead]]
    pieces.extend(digits[pos : pos + 3] for pos in range(lead, len(digits), 3))
    return ",".join(pieces)


def _select_picture_section(
    picture: str, value: float
) -> tuple[str, float, bool]:
    sections = picture.split(";")
    if value < 0.0 and len(sections) >= 2:
        return sections[1], -value, False
    if value == 0.0 and len(sections) >= 3:
        return sections[2], 0.0, False
    return sections[0], abs(value), value < 0.0


def _split_picture_pattern(section: str) -> tuple[str, str, str] | None:
    first_placeholder = next(
        (idx for idx, char in enumerate(section) if char in "#0"), None
    )
    if first_placeholder is None:
        return None
    prefix = section[:first_placeholder]
    rest = section[first_placeholder:]
    end = next(
        (idx for idx, char in enumerate(rest) if char not in "#0,."), len(rest)
    )
    return prefix, rest[:end], rest[end:]


def format_picture(value: float, picture: str) -> str:
    """Format ``value`` with a OOXML-style semicolon-section numeric picture."""
    section, magnitude, add_minus = _select_picture_section(picture, value)
    split = _split_picture_pattern(section)
    if split is None:
        return section
    prefix, pattern, suffix = split
    if "%" in prefix or "%" in suffix:
        magnitude *= 100.0

    if "." in pattern:
        integer_pattern, fractional_pattern = pattern.split(".", 1)
    else:
        integer_pattern, fractional_pattern = pattern, None
    minimum_integer = min(integer_pattern.count("0"), MAX_PICTURE)
    if fractional_pattern is None:
        maximum_fraction = 0
        minimum_fraction = 0
    else:
        maximum_fraction = min(
            sum(1 for char in fractional_pattern if char in "0#"), 15
        )
        minimum_fraction = min(
            fractional_pattern.count("0"), maximum_fraction
        )

    scale = 10.0**maximum_fraction
    rounded = _round_nearest_away(magnitude * scale) / scale
    if not math.isfinite(rounded):
        return format_result(value)
    rendered = f"{rounded:.{maximum_fraction}f}"
    if "." in rendered:
        whole, decimals = rendered.split(".", 1)
    else:
        whole, decimals = rendered, ""
    if whole == "0" and minimum_integer == 0:
        whole = ""
    whole = whole.zfill(minimum_integer)
    if "," in integer_pattern:
        whole = _format_commas(whole)
    while len(decimals) > minimum_fraction and decimals.endswith("0"):
        decimals = decimals[:-1]
    body = whole + ("." + decimals if decimals else "")
    minus = "-" if add_minus and rounded != 0.0 else ""
    return f"{minus}{prefix}{body}{suffix}"


# ---------------------------------------------------------------------------
# Lexer

_NUM = "number"
_WORD = "word"
_PUNCT = "punct"
_RELATION = "relation"

_OPERATOR_PRECEDENCE = {"u+": 5, "u-": 5, "^": 4, "*": 3, "/": 3, "+": 2, "-": 2}
_RELATIONS = frozenset({"<", "<=", ">", ">=", "=", "<>"})
_DIRECTIONS = frozenset({"ABOVE", "LEFT", "RIGHT", "BELOW"})
_DIRECTION_FUNCTIONS = ("SUM", "AVERAGE", "COUNT", "MAX", "MIN", "PRODUCT")
_NEEDS_ARGUMENTS = frozenset(
    "SUM COUNT AVERAGE MAX MIN PRODUCT ABS INT SIGN ROUND MOD AND OR NOT IF DEFINED".split()
)


class _Lexeme(NamedTuple):
    kind: str
    text: str
    number: float | None = None


def _is_ascii_alpha(char: str) -> bool:
    return char.isascii() and char.isalpha()


def _is_ascii_alnum(char: str) -> bool:
    return char.isascii() and char.isalnum()


def _lex(source: str) -> list[_Lexeme]:
    tokens: list[_Lexeme] = []
    pos = 0
    length = len(source)
    while pos < length:
        char = source[pos]
        if char.isspace():
            pos += 1
            continue
        if char == "." or (char.isascii() and char.isdigit()):
            start = pos
            while pos < length and (
                source[pos] == "."
                or (source[pos].isascii() and source[pos].isdigit())
            ):
                pos += 1
            literal = source[start:pos]
            try:
                numeric = float(literal)
            except ValueError:
                raise FormulaError(f"syntax error: `{literal}` isn't a number") from None
            tokens.append(_Lexeme(_NUM, literal, numeric))
            continue
        if _is_ascii_alpha(char):
            start = pos
            while pos < length and _is_ascii_alnum(source[pos]):
                pos += 1
            word = source[start:pos].upper()
            tokens.append(_Lexeme(_WORD, word))
            continue
        if char in "+-*/^(),:":
            tokens.append(_Lexeme(_PUNCT, char))
            pos += 1
            continue
        if char in "<>=":
            pos += 1
            following = source[pos] if pos < length else ""
            if char == "<" and following == "=":
                relation, pair = "<=", True
            elif char == "<" and following == ">":
                relation, pair = "<>", True
            elif char == ">" and following == "=":
                relation, pair = ">=", True
            elif char == "<":
                relation, pair = "<", False
            elif char == ">":
                relation, pair = ">", False
            else:
                relation, pair = "=", False
            if pair:
                pos += 1
            tokens.append(_Lexeme(_RELATION, relation))
            continue
        raise FormulaError(f"syntax error: `{char}` isn't part of a formula")
    return tokens


# ---------------------------------------------------------------------------
# Bytecode compiler using an explicit operator stack


_Program = tuple[tuple[str, Any], ...]


def _matching_close(tokens: list[_Lexeme], open_index: int, nesting: int) -> int:
    depth = 0
    for index in range(open_index, len(tokens)):
        token = tokens[index]
        if token.kind == _PUNCT and token.text == "(":
            depth += 1
            if nesting + depth > MAX_DEPTH:
                raise FormulaError("syntax error: the formula is nested too deeply")
        elif token.kind == _PUNCT and token.text == ")":
            depth -= 1
            if depth == 0:
                return index
    raise FormulaError("syntax error: a `(` is missing its `)`")


def _split_call_arguments(tokens: list[_Lexeme]) -> list[list[_Lexeme]]:
    if not tokens:
        return []
    arguments: list[list[_Lexeme]] = []
    current: list[_Lexeme] = []
    depth = 0
    for token in tokens:
        if token.kind == _PUNCT and token.text == "(":
            depth += 1
            current.append(token)
        elif token.kind == _PUNCT and token.text == ")":
            depth -= 1
            if depth < 0:
                raise FormulaError("syntax error: `)` is in the wrong place")
            current.append(token)
        elif token.kind == _PUNCT and token.text == "," and depth == 0:
            arguments.append(current)
            current = []
        else:
            current.append(token)
    if depth != 0:
        raise FormulaError("syntax error: a `(` is missing its `)`")
    arguments.append(current)
    if any(not argument for argument in arguments):
        raise FormulaError("syntax error: the formula ends too soon")
    return arguments


def _trailing_power_count(operator_stack: list[str]) -> int:
    count = 0
    for operator in reversed(operator_stack):
        if operator != "^":
            break
        count += 1
    return count


def cell_ref(name: str) -> tuple[int, int] | None:
    """Convert an A1 address to zero-based ``(row, column)`` coordinates."""
    split_at = 0
    while (
        split_at < len(name)
        and name[split_at].isascii()
        and name[split_at].isalpha()
    ):
        split_at += 1
    letters = name[:split_at]
    digits = name[split_at:]
    if not letters or not digits or not _ascii_digits_only(digits):
        return None
    column = 0
    for char in letters.upper():
        column = column * 26 + (ord(char) - ord("A")) + 1
    column -= 1
    row = int(digits) - 1
    if column < 0 or row < 0 or column >= MAX_COLS or row >= MAX_ROWS:
        return None
    return row, column


def _emit_operator(program: list[tuple[str, Any]], operator: str) -> None:
    if operator in ("u+", "u-"):
        program.append(("unary", operator[1]))
    else:
        program.append(("binary", operator))


def _compile_expression(tokens: list[_Lexeme], nesting: int = 0) -> _Program:
    if nesting > MAX_DEPTH:
        raise FormulaError("syntax error: the formula is nested too deeply")
    program: list[tuple[str, Any]] = []
    operators: list[str] = []
    expect_operand = True
    comparison: str | None = None
    unary_chain = 0

    def flush_until(predicate: Callable[[str], bool]) -> None:
        while operators and predicate(operators[-1]):
            _emit_operator(program, operators.pop())

    def push_binary(symbol: str) -> None:
        precedence = _OPERATOR_PRECEDENCE[symbol]
        right_associative = symbol == "^"
        while operators:
            top = operators[-1]
            top_precedence = _OPERATOR_PRECEDENCE[top]
            if right_associative:
                should_pop = top_precedence > precedence
            else:
                should_pop = top_precedence >= precedence
            if not should_pop:
                break
            _emit_operator(program, operators.pop())
        if symbol == "^":
            chain = _trailing_power_count(operators) + 1
            if nesting + unary_chain + chain > MAX_DEPTH:
                raise FormulaError("syntax error: the formula is nested too deeply")
        operators.append(symbol)

    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.kind == _NUM:
            if not expect_operand:
                raise FormulaError("syntax error: unexpected text after the formula")
            program.append(("push", float(token.number or 0.0)))
            expect_operand = False
            unary_chain = 0
            index += 1
            continue

        if token.kind == _WORD:
            if not expect_operand:
                raise FormulaError("syntax error: unexpected text after the formula")
            name = token.text
            next_is_call = (
                index + 1 < len(tokens)
                and tokens[index + 1].kind == _PUNCT
                and tokens[index + 1].text == "("
            )
            if next_is_call:
                close = _matching_close(tokens, index + 1, nesting)
                inner = tokens[index + 2 : close]
                argument_tokens = _split_call_arguments(inner)
                argument_programs = tuple(
                    _compile_expression(argument, nesting + 1)
                    for argument in argument_tokens
                )
                program.append(("call", (name, argument_programs)))
                index = close + 1
            elif name in _DIRECTIONS:
                program.append(("side", name))
                index += 1
            elif name in ("TRUE", "FALSE"):
                program.append(("call", (name, ())))
                index += 1
            else:
                reference = cell_ref(name)
                if reference is None:
                    raise FormulaError(
                        f"syntax error: `{name}` isn't a cell reference or a function"
                    )
                row, col = reference
                if (
                    index + 1 < len(tokens)
                    and tokens[index + 1].kind == _PUNCT
                    and tokens[index + 1].text == ":"
                ):
                    if index + 2 >= len(tokens) or tokens[index + 2].kind != _WORD:
                        raise FormulaError(
                            "syntax error: a range ends with a cell reference, such as B4"
                        )
                    other_name = tokens[index + 2].text
                    other_reference = cell_ref(other_name)
                    if other_reference is None:
                        raise FormulaError(
                            f"syntax error: `{other_name}` isn't a cell reference"
                        )
                    row2, col2 = other_reference
                    program.append(
                        (
                            "range",
                            (
                                min(row, row2),
                                min(col, col2),
                                max(row, row2),
                                max(col, col2),
                            ),
                        )
                    )
                    index += 3
                else:
                    program.append(("cell", (row, col, name)))
                    index += 1
            expect_operand = False
            unary_chain = 0
            continue

        if token.kind == _RELATION:
            if expect_operand:
                raise FormulaError(
                    f"syntax error: `{token.text}` is in the wrong place"
                )
            if comparison is not None:
                raise FormulaError("syntax error: unexpected text after the formula")
            flush_until(lambda _operator: True)
            comparison = token.text
            expect_operand = True
            unary_chain = 0
            index += 1
            continue

        if token.kind != _PUNCT:
            raise FormulaError(
                f"syntax error: `{token.text}` is in the wrong place"
            )

        symbol = token.text
        if symbol == "(":
            if not expect_operand:
                raise FormulaError("syntax error: unexpected text after the formula")
            close = _matching_close(tokens, index, nesting)
            inner = tokens[index + 1 : close]
            program.extend(_compile_expression(inner, nesting + 1))
            index = close + 1
            expect_operand = False
            unary_chain = 0
            continue

        if symbol in ("+", "-"):
            if expect_operand:
                unary_chain += 1
                pending_power = _trailing_power_count(operators)
                if nesting + unary_chain + pending_power > MAX_DEPTH:
                    raise FormulaError(
                        "syntax error: the formula is nested too deeply"
                    )
                operators.append("u" + symbol)
            else:
                push_binary(symbol)
                expect_operand = True
            index += 1
            continue

        if symbol in ("*", "/", "^"):
            if expect_operand:
                raise FormulaError(
                    f"syntax error: `{symbol}` is in the wrong place"
                )
            push_binary(symbol)
            expect_operand = True
            index += 1
            continue

        raise FormulaError(f"syntax error: `{symbol}` is in the wrong place")

    if expect_operand:
        raise FormulaError("syntax error: the formula ends too soon")
    while operators:
        _emit_operator(program, operators.pop())
    if comparison is not None:
        program.append(("compare", comparison))
    if not program:
        raise FormulaError("syntax error: the formula ends too soon")
    return tuple(program)


# ---------------------------------------------------------------------------
# Stack machine


def _syntax(message: str) -> FormulaError:
    return FormulaError(f"syntax error: {message}")


def _finite(number: float) -> float:
    if not math.isfinite(number):
        raise FormulaError("the result is not a number")
    return number


class _StackMachine:
    def __init__(
        self, table: FormulaTable, row: int, col: int, lang: str | None
    ) -> None:
        self.table = table
        self.row = row
        self.col = col
        self.lang = lang
        self.reads = 0
        mapper = table.grid_col_of
        mapped = mapper(row, col) if mapper is not None else col
        self.grid_column = col if mapped is None else mapped

    def _spend(self, amount: int = 1) -> None:
        self.reads += amount
        if self.reads > MAX_CELL_VISITS:
            raise FormulaError("Formula too complex")

    def _grid_number(self, row: int, grid_col: int) -> float | None:
        self._spend()
        if not (
            0 <= row < self.table.grid_rows
            and 0 <= grid_col < self.table.grid_cols
        ):
            return None
        content = self.table.at_grid(row, grid_col)
        if content is None:
            return None
        return parse_number(content, self.lang)

    def _pop_scalar(self, stack: list[float | list[float]]) -> float:
        value = stack.pop()
        if isinstance(value, list):
            raise _syntax("a range can only be used inside a function")
        return _finite(value)

    def _scalar_program(self, program: _Program) -> float:
        value = self.execute(program)
        if isinstance(value, list):
            raise _syntax("a range can only be used inside a function")
        return _finite(value)

    def _flatten_arguments(self, programs: tuple[_Program, ...]) -> list[float]:
        numbers: list[float] = []
        for program in programs:
            value = self.execute(program)
            if isinstance(value, list):
                numbers.extend(value)
            else:
                numbers.append(_finite(value))
        return numbers

    def _adjacent_run(self, direction: str) -> list[float]:
        values: list[float] = []
        started = False
        if direction in ("ABOVE", "BELOW"):
            row_range = (
                range(self.row - 1, -1, -1)
                if direction == "ABOVE"
                else range(self.row + 1, self.table.rows)
            )
            for row in row_range:
                candidate = self._grid_number(row, self.grid_column)
                if candidate is None:
                    if started:
                        break
                else:
                    values.append(candidate)
                    started = True
            return values

        if self.row >= self.table.rows:
            return values
        count = self.table.row_cells(self.row)
        self._spend(count)
        row_numbers = [
            parse_number(self.table.at_array(self.row, index), self.lang)
            for index in range(count)
        ]
        positions = (
            range(self.col - 1, -1, -1)
            if direction == "LEFT"
            else range(self.col + 1, count)
        )
        for index in positions:
            candidate = (
                row_numbers[index] if 0 <= index < len(row_numbers) else None
            )
            if candidate is None:
                if started:
                    break
            else:
                values.append(candidate)
                started = True
        return values

    def _unary_operand(self, name: str, args: tuple[_Program, ...]) -> float:
        if len(args) != 1:
            raise FormulaError(f"{name} takes one argument")
        return self._scalar_program(args[0])

    def _run_function(self, name: str, args: tuple[_Program, ...]) -> float:
        if not args and name in _NEEDS_ARGUMENTS:
            raise _syntax(f"{name}() needs an argument")
        if name in ("TRUE", "FALSE"):
            if args:
                raise FormulaError(f"{name} takes no arguments")
            return 1.0 if name == "TRUE" else 0.0
        if name == "NOT":
            return 1.0 if self._unary_operand("NOT", args) == 0.0 else 0.0
        if name in ("AND", "OR"):
            numbers = self._flatten_arguments(args)
            if not numbers:
                raise FormulaError(f"{name} has no numbers to test")
            if name == "AND":
                return 1.0 if all(item != 0.0 for item in numbers) else 0.0
            return 1.0 if any(item != 0.0 for item in numbers) else 0.0
        if name == "IF":
            if len(args) != 3:
                raise FormulaError(
                    "IF takes three arguments: a condition, the value when it is true, "
                    "and the value when it is false"
                )
            condition = self._scalar_program(args[0])
            branch = args[1] if condition != 0.0 else args[2]
            return self._scalar_program(branch)
        if name == "DEFINED":
            if len(args) != 1:
                raise FormulaError("DEFINED takes one argument")
            try:
                self.execute(args[0])
            except FormulaError:
                return 0.0
            return 1.0
        if name in ("SUM", "COUNT", "AVERAGE", "MAX", "MIN", "PRODUCT"):
            numbers = self._flatten_arguments(args)
            if name == "SUM":
                return float(sum(numbers))
            if name == "COUNT":
                return float(len(numbers))
            if name == "AVERAGE":
                return float(sum(numbers) / len(numbers)) if numbers else 0.0
            if name == "MAX":
                return float(max(numbers)) if numbers else 0.0
            if name == "MIN":
                return float(min(numbers)) if numbers else 0.0
            product = 1.0
            for item in numbers:
                product *= item
            return product
        if name in ("ABS", "INT", "SIGN"):
            value = self._unary_operand(name, args)
            if name == "ABS":
                return abs(value)
            if name == "INT":
                return float(math.floor(value))
            if value > 0.0:
                return 1.0
            if value < 0.0:
                return -1.0
            return 0.0
        if name == "ROUND":
            if len(args) != 2:
                raise FormulaError("ROUND takes two arguments")
            value = self._scalar_program(args[0])
            digits = int(self._scalar_program(args[1]))
            digits = max(-15, min(15, digits))
            scale = 10.0**digits
            return _finite(_round_nearest_away(value * scale) / scale)
        if name == "MOD":
            if len(args) != 2:
                raise FormulaError("MOD takes two arguments")
            dividend = self._scalar_program(args[0])
            divisor = self._scalar_program(args[1])
            if divisor == 0.0:
                raise FormulaError("division by zero")
            return dividend - divisor * math.floor(dividend / divisor)
        raise FormulaError(f"unknown formula function `{name}`")

    def execute(self, program: _Program) -> float | list[float]:
        stack: list[float | list[float]] = []
        for instruction in program:
            code = instruction[0]
            payload = instruction[1]
            if code == "push":
                stack.append(float(payload))
            elif code == "cell":
                row, col, label = payload
                number = self._grid_number(row, col)
                if number is None:
                    raise FormulaError(f"{label} doesn't hold a number")
                stack.append(number)
            elif code == "range":
                first_row, first_col, last_row, last_col = payload
                collected: list[float] = []
                row_limit = min(self.table.rows, last_row + 1)
                col_limit = min(self.table.grid_cols, last_col + 1)
                for row in range(first_row, row_limit):
                    for grid_col in range(first_col, col_limit):
                        number = self._grid_number(row, grid_col)
                        if number is not None:
                            collected.append(number)
                stack.append(collected)
            elif code == "side":
                stack.append(self._adjacent_run(payload))
            elif code == "unary":
                value = self._pop_scalar(stack)
                stack.append(-value if payload == "-" else value)
            elif code == "binary":
                right = self._pop_scalar(stack)
                left = self._pop_scalar(stack)
                if payload == "+":
                    stack.append(left + right)
                elif payload == "-":
                    stack.append(left - right)
                elif payload == "*":
                    stack.append(left * right)
                elif payload == "/":
                    if right == 0.0:
                        raise FormulaError("division by zero")
                    stack.append(left / right)
                else:
                    stack.append(_finite(_safe_power(left, right)))
            elif code == "compare":
                right = self._pop_scalar(stack)
                left = self._pop_scalar(stack)
                outcomes = {
                    "=": left == right,
                    "<>": left != right,
                    "<": left < right,
                    "<=": left <= right,
                    ">": left > right,
                    ">=": left >= right,
                }
                stack.append(1.0 if outcomes[payload] else 0.0)
            elif code == "call":
                name, argument_programs = payload
                stack.append(self._run_function(name, argument_programs))
            else:
                raise FormulaError("syntax error: invalid formula instruction")
        if len(stack) != 1:
            raise FormulaError("syntax error: unexpected text after the formula")
        return stack[0]


def evaluate(
    table: FormulaTable,
    row: int,
    col: int,
    formula: str,
    lang: str | None = None,
) -> float:
    """Evaluate ``formula`` for array position ``(row, col)`` in ``table``."""
    if len(formula) > MAX_FORMULA:
        raise _syntax(f"the formula is longer than {MAX_FORMULA} characters")
    source = formula.strip()
    if source.startswith("="):
        source = source[1:]
    program = _compile_expression(_lex(source))
    machine = _StackMachine(table, row, col, lang)
    result = machine.execute(program)
    if isinstance(result, list):
        raise _syntax(
            "a range or ABOVE/LEFT/RIGHT/BELOW needs a function, such as SUM"
        )
    return _finite(result)


def evaluate_field(
    table: FormulaTable,
    row: int,
    col: int,
    instr: str,
    lang: str | None = None,
) -> str:
    """Evaluate a formula field instruction and format its display text."""
    formula, switch = split_switch(instr)
    result = evaluate(table, row, col, formula, lang)
    picture = picture_of(switch) if switch is not None else None
    if picture is not None:
        return format_picture(result, picture)
    return format_result(result, lang)


def formula_instr(raw: str) -> str:
    """Canonicalize a stored formula instruction: upper case, one leading ``=``."""
    body = raw.strip()
    if body.startswith("="):
        body = body[1:]
    formula, switch = split_switch(body)
    canonical = f"={formula.strip().upper()}"
    return canonical if switch is None else f"{canonical} {switch}"


def auto_formula_instr(
    table: FormulaTable,
    row: int,
    grid_col: int,
    raw: str,
    lang: str | None = None,
) -> str:
    """Expand a bare aggregation name to ``ABOVE`` or ``LEFT`` from nearby cells."""
    canonical = formula_instr(raw)
    body = canonical[1:] if canonical.startswith("=") else canonical
    if "(" in body or body not in _DIRECTION_FUNCTIONS:
        return canonical
    for above_row in range(row - 1, -1, -1):
        cell_text = table.at_grid(above_row, grid_col)
        if cell_text is not None and parse_number(str(cell_text), lang) is not None:
            return f"={body}(ABOVE)"
    return f"={body}(LEFT)"
