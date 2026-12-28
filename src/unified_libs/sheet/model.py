# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Core spreadsheet data model, A1 coordinate utilities, and serial date helpers."""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from typing import Literal

__all__ = [
    "CELL_ERRORS",
    "Cell",
    "CellStyle",
    "CellValue",
    "ConditionalFormatRule",
    "MergedRange",
    "Sheet",
    "Workbook",
    "col_to_letter",
    "datetime_to_serial",
    "format_a1",
    "letter_to_col",
    "parse_a1",
    "serial_to_datetime",
]

CellValue = None | bool | int | float | str

CELL_ERRORS: frozenset[str] = frozenset(
    {
        "#DIV/0!",
        "#N/A",
        "#NAME?",
        "#NULL!",
        "#NUM!",
        "#REF!",
        "#VALUE!",
        "#SPILL!",
        "#CALC!",
        "#GETTING_DATA",
        "#BLOCKED!",
        "#UNKNOWN!",
        "#FIELD!",
        "#CONNECT!",
    }
)

_A1_RE = re.compile(r"^\$?([A-Za-z]{1,3})\$?([1-9][0-9]*)$")
_EPOCH_1900 = datetime.datetime(1899, 12, 31)
_EPOCH_1904 = datetime.datetime(1904, 1, 1)


def col_to_letter(col: int) -> str:
    """Convert a 0-indexed column number to A1 letters (0 -> 'A', 26 -> 'AA')."""
    if col < 0:
        raise ValueError(f"Column index must be non-negative, got {col}")
    n = col + 1
    out: list[str] = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out.append(chr(ord("A") + rem))
    return "".join(reversed(out))


def letter_to_col(letters: str) -> int:
    """Convert A1 column letters to a 0-indexed column number ('A' -> 0, 'AA' -> 26)."""
    raw = letters.strip().upper()
    if not raw or not raw.isalpha():
        raise ValueError(f"Invalid column letters: {letters!r}")
    acc = 0
    for ch in raw:
        acc = acc * 26 + (ord(ch) - ord("A") + 1)
    return acc - 1


def parse_a1(ref: str) -> tuple[int, int]:
    """Parse an A1 cell reference into 0-indexed ``(row, col)``."""
    m = _A1_RE.match(ref.strip())
    if m is None:
        raise ValueError(f"Invalid A1 reference: {ref!r}")
    return int(m.group(2)) - 1, letter_to_col(m.group(1))


def format_a1(row: int, col: int) -> str:
    """Format 0-indexed ``(row, col)`` as an A1 cell reference."""
    if row < 0 or col < 0:
        raise ValueError(f"Negative cell coordinates: ({row}, {col})")
    return f"{col_to_letter(col)}{row + 1}"


def serial_to_datetime(serial: float, *, date_1904: bool = False) -> datetime.datetime:
    """Convert a spreadsheet serial date number to a naive ``datetime``."""
    if date_1904:
        return _EPOCH_1904 + datetime.timedelta(days=serial)
    # 1900 system includes the historical nonexistent 1900-02-29 at serial 60.
    adjusted = serial - 1.0 if serial >= 60.0 else serial
    return _EPOCH_1900 + datetime.timedelta(days=adjusted)


def datetime_to_serial(
    dt: datetime.datetime | datetime.date,
    *,
    date_1904: bool = False,
) -> float:
    """Convert a ``date`` or ``datetime`` into a spreadsheet serial number."""
    if isinstance(dt, datetime.date) and not isinstance(dt, datetime.datetime):
        full = datetime.datetime(dt.year, dt.month, dt.day)
    else:
        full = dt.replace(tzinfo=None)
    if date_1904:
        delta = full - _EPOCH_1904
        return delta.days + delta.seconds / 86400.0 + delta.microseconds / 86_400_000_000.0
    delta = full - _EPOCH_1900
    serial = delta.days + delta.seconds / 86400.0 + delta.microseconds / 86_400_000_000.0
    if serial >= 60.0:
        serial += 1.0
    return serial


@dataclass(frozen=True, slots=True)
class CellStyle:
    """Immutable formatting style shared across spreadsheet cells."""

    font_family: str | None = None
    font_size: float | None = None
    bold: bool = False
    italic: bool = False
    underline: bool = False
    strikethrough: bool = False
    font_color: str | None = None
    fill_color: str | None = None
    h_align: Literal["left", "center", "right", "justify"] | None = None
    v_align: Literal["top", "center", "bottom"] | None = None
    wrap_text: bool = False
    num_fmt: str | None = None
    border_top: str | None = None
    border_right: str | None = None
    border_bottom: str | None = None
    border_left: str | None = None
    indent: int = 0
    rotation: int = 0


@dataclass(frozen=True, slots=True)
class Cell:
    """One populated cell inside a worksheet."""

    value: CellValue = None
    formula: str | None = None
    style_id: int = 0
    comment: str | None = None
    hyperlink: str | None = None


@dataclass(frozen=True, slots=True)
class MergedRange:
    """Inclusive 0-indexed merged cell rectangle ``(r1, c1, r2, c2)``."""

    r1: int
    c1: int
    r2: int
    c2: int

    def to_a1(self) -> str:
        return f"{format_a1(self.r1, self.c1)}:{format_a1(self.r2, self.c2)}"

    @classmethod
    def from_a1(cls, text: str) -> MergedRange:
        parts = text.strip().split(":")
        if len(parts) == 1:
            r, c = parse_a1(parts[0])
            return cls(r, c, r, c)
        r1, c1 = parse_a1(parts[0])
        r2, c2 = parse_a1(parts[1])
        return cls(min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2))


@dataclass(frozen=True, slots=True)
class ConditionalFormatRule:
    """OOXML worksheet conditional formatting rule."""

    sqref: str
    rule_type: Literal["cellIs", "dataBar", "colorScale", "iconSet", "expression"]
    operator: str | None = None
    formula: str | None = None
    colors: tuple[str, ...] = ()
    icon_set: str | None = None
    priority: int = 1


@dataclass(slots=True)
class Sheet:
    """Sparse worksheet storing cells, dimensions, merges, freeze panes, and filters."""

    name: str
    cells: dict[tuple[int, int], Cell] = field(default_factory=dict)
    row_heights: dict[int, float] = field(default_factory=dict)
    col_widths: dict[int, float] = field(default_factory=dict)
    merges: list[MergedRange] = field(default_factory=list)
    frozen_rows: int = 0
    frozen_cols: int = 0
    auto_filter: tuple[int, int, int, int] | None = None
    hidden_rows: set[int] = field(default_factory=set)
    hidden_cols: set[int] = field(default_factory=set)
    conditional_formats: list[ConditionalFormatRule] = field(default_factory=list)

    def bounds(self) -> tuple[int, int]:
        """Return ``(row_count, col_count)`` covering all populated cells and merges."""
        max_r = -1
        max_c = -1
        for r, c in self.cells:
            if r > max_r:
                max_r = r
            if c > max_c:
                max_c = c
        for m in self.merges:
            if m.r2 > max_r:
                max_r = m.r2
            if m.c2 > max_c:
                max_c = m.c2
        return (max_r + 1, max_c + 1) if max_r >= 0 else (0, 0)


@dataclass(slots=True)
class Workbook:
    """Format-neutral multi-sheet workbook with deduplicated styles and defined names."""

    sheets: list[Sheet] = field(default_factory=list)
    styles: list[CellStyle] = field(default_factory=lambda: [CellStyle()])
    defined_names: dict[str, str] = field(default_factory=dict)
    date_1904: bool = False

    def intern_style(self, style: CellStyle) -> int:
        """Return the index of ``style``, appending it if not already present."""
        for idx, existing in enumerate(self.styles):
            if existing == style:
                return idx
        self.styles.append(style)
        return len(self.styles) - 1
