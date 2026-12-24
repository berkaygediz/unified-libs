# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Equation and math abstract syntax records."""


from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal

__all__ = [
    "MathVariant",
    "MathRow",
    "MathIdent",
    "MathNumber",
    "MathOperator",
    "MathText",
    "MathSpace",
    "MathFrac",
    "MathScript",
    "MathRadical",
    "MathFenced",
    "MathLimit",
    "MathNary",
    "MathMatrix",
    "MathPhantom",
    "MathUnknown",
    "MathNode",
    "MathEquation",
    "empty_math_row",
    "is_empty_math_row",
    "as_math_row",
    "math_slots",
    "map_math_slots",
    "walk_math",
    "math_to_plain_text",
]

MathVariant = Literal[
    "normal",
    "bold",
    "italic",
    "bold-italic",
    "double-struck",
    "fraktur",
    "bold-fraktur",
    "script",
    "bold-script",
    "sans-serif",
    "bold-sans-serif",
    "sans-serif-italic",
    "sans-serif-bold-italic",
    "monospace",
]


@dataclass(frozen=True, slots=True)
class MathRow:
    """A horizontal sequence of math nodes."""

    children: tuple[MathNode, ...]
    type: Literal["row"] = "row"


@dataclass(frozen=True, slots=True)
class MathIdent:
    """An identifier such as a variable or function name."""

    text: str
    type: Literal["ident"] = "ident"
    variant: MathVariant | None = None


@dataclass(frozen=True, slots=True)
class MathNumber:
    """A numeric literal."""

    text: str
    type: Literal["number"] = "number"
    variant: MathVariant | None = None


@dataclass(frozen=True, slots=True)
class MathOperator:
    """An operator or relation symbol."""

    text: str
    type: Literal["op"] = "op"
    stretchy: bool | None = None
    form: Literal["prefix", "infix", "postfix"] | None = None


@dataclass(frozen=True, slots=True)
class MathText:
    """Literal text rendered upright inside a formula."""

    text: str
    type: Literal["text"] = "text"


@dataclass(frozen=True, slots=True)
class MathSpace:
    """Horizontal spacing, optionally with an explicit em width."""

    type: Literal["space"] = "space"
    width_em: float | None = None


@dataclass(frozen=True, slots=True)
class MathFrac:
    """A stacked, bevelled, or linear fraction."""

    num: MathNode
    den: MathNode
    type: Literal["frac"] = "frac"
    bevelled: bool | None = None
    # `thickness: "0"` = no bar (binomial coefficients).
    thickness: Literal["0", "normal"] | None = None
    # OMML linear fractions place both operands on the same baseline.
    linear: bool = False


@dataclass(frozen=True, slots=True)
class MathScript:
    """A base with an optional subscript and superscript."""

    base: MathNode
    type: Literal["script"] = "script"
    sub: MathNode | None = None
    sup: MathNode | None = None


@dataclass(frozen=True, slots=True)
class MathRadical:
    """A square or nth root."""

    radicand: MathNode
    type: Literal["radical"] = "radical"
    # `index` present = nth root.
    index: MathNode | None = None


@dataclass(frozen=True, slots=True)
class MathFenced:
    """A delimiter pair wrapped around a child expression."""

    open: str
    close: str
    child: MathNode
    type: Literal["fenced"] = "fenced"
    # Separator chars cycled between children when the content is a row.
    separators: str | None = None


@dataclass(frozen=True, slots=True)
class MathLimit:
    """A base with optional under/over limits or accents."""

    base: MathNode
    type: Literal["limit"] = "limit"
    under: MathNode | None = None
    over: MathNode | None = None
    accent: bool | None = None
    accent_under: bool | None = None


@dataclass(frozen=True, slots=True)
class MathNary:
    """An n-ary operator with optional bounds and a body operand.

    ``hide_op`` hides only the operator glyph while keeping the bounds and body.
    """

    op: str
    body: MathNode
    type: Literal["nary"] = "nary"
    sub: MathNode | None = None
    sup: MathNode | None = None
    hide_op: bool | None = None


@dataclass(frozen=True, slots=True)
class MathMatrix:
    """A row-major table of math nodes."""

    rows: tuple[tuple[MathNode, ...], ...]
    type: Literal["matrix"] = "matrix"
    col_align: tuple[Literal["left", "center", "right"], ...] | None = None


@dataclass(frozen=True, slots=True)
class MathPhantom:
    """An invisible child that still occupies its layout dimensions."""

    child: MathNode
    type: Literal["phantom"] = "phantom"


@dataclass(frozen=True, slots=True)
class MathUnknown:
    """A placeholder for markup that could not be mapped to a richer node."""

    type: Literal["unknown"] = "unknown"
    omml: str | None = None
    mathml: str | None = None


MathNode = (
    MathRow
    | MathIdent
    | MathNumber
    | MathOperator
    | MathText
    | MathSpace
    | MathFrac
    | MathScript
    | MathRadical
    | MathFenced
    | MathLimit
    | MathNary
    | MathMatrix
    | MathPhantom
    | MathUnknown
)


@dataclass(frozen=True, slots=True)
class MathEquation:
    """A complete display or inline equation."""

    root: MathRow
    display: bool


def empty_math_row() -> MathRow:
    """Return an empty math row."""
    return MathRow(children=())


def is_empty_math_row(n: MathNode) -> bool:
    """Return whether ``n`` is a row with no children."""
    return isinstance(n, MathRow) and not n.children


def as_math_row(n: MathNode) -> MathRow:
    """Return ``n`` when it is already a row, otherwise wrap it in one."""
    return n if isinstance(n, MathRow) else MathRow(children=(n,))


def math_slots(n: MathNode) -> tuple[MathNode, ...]:
    """Return a node's structural children in deterministic slot order."""
    slots: list[MathNode]
    match n:
        case MathRow():
            return n.children
        case MathFrac():
            return (n.num, n.den)
        case MathScript():
            slots = [n.base]
            if n.sub is not None:
                slots.append(n.sub)
            if n.sup is not None:
                slots.append(n.sup)
            return tuple(slots)
        case MathRadical():
            slots = [n.radicand]
            if n.index is not None:
                slots.append(n.index)
            return tuple(slots)
        case MathFenced():
            return (n.child,)
        case MathLimit():
            slots = [n.base]
            if n.under is not None:
                slots.append(n.under)
            if n.over is not None:
                slots.append(n.over)
            return tuple(slots)
        case MathNary():
            slots = []
            if n.sub is not None:
                slots.append(n.sub)
            if n.sup is not None:
                slots.append(n.sup)
            slots.append(n.body)
            return tuple(slots)
        case MathMatrix():
            return tuple(cell for row in n.rows for cell in row)
        case MathPhantom():
            return (n.child,)
        case _:
            return ()


def map_math_slots(n: MathNode, f: Callable[[MathNode], MathNode]) -> MathNode:
    """Rebuild ``n`` by applying ``f`` to each direct slot child."""
    match n:
        case MathRow():
            return replace(n, children=tuple(f(c) for c in n.children))
        case MathFrac():
            return replace(n, num=f(n.num), den=f(n.den))
        case MathScript():
            return replace(
                n,
                base=f(n.base),
                sub=f(n.sub) if n.sub is not None else None,
                sup=f(n.sup) if n.sup is not None else None,
            )
        case MathRadical():
            return replace(
                n,
                radicand=f(n.radicand),
                index=f(n.index) if n.index is not None else None,
            )
        case MathFenced():
            return replace(n, child=f(n.child))
        case MathLimit():
            return replace(
                n,
                base=f(n.base),
                under=f(n.under) if n.under is not None else None,
                over=f(n.over) if n.over is not None else None,
            )
        case MathNary():
            return replace(
                n,
                sub=f(n.sub) if n.sub is not None else None,
                sup=f(n.sup) if n.sup is not None else None,
                body=f(n.body),
            )
        case MathMatrix():
            return replace(n, rows=tuple(tuple(f(c) for c in row) for row in n.rows))
        case MathPhantom():
            return replace(n, child=f(n.child))
        case _:
            return n


def walk_math(n: MathNode, visit: Callable[[MathNode], None]) -> None:
    """Visit ``n`` and all descendants in pre-order."""
    visit(n)
    for child in math_slots(n):
        walk_math(child, visit)


def math_to_plain_text(n: MathNode) -> str:
    """Flatten a math node to a plain-text approximation."""
    match n:
        case MathIdent() | MathNumber() | MathOperator() | MathText():
            return n.text
        case MathSpace():
            return " "
        case MathFrac():
            return f"{math_to_plain_text(n.num)}/{math_to_plain_text(n.den)}"
        case MathFenced():
            return f"{n.open}{math_to_plain_text(n.child)}{n.close}"
        case MathNary():
            op = "" if n.hide_op else n.op
            return op + "".join(math_to_plain_text(s) for s in math_slots(n))
        case _:
            return "".join(math_to_plain_text(s) for s in math_slots(n))
