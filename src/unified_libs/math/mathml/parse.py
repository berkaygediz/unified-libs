# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Parse presentation MathML into the abstract syntax tree."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from typing import Literal, cast

from unified_libs.math._xml.entities import XML_WS_CLASS, xml_trim
from unified_libs.math._xml.model import XmlNode, is_element_node
from unified_libs.math._xml.reader import parse_strict
from unified_libs.math.math_ast import (
    MathEquation,
    MathFenced,
    MathFrac,
    MathIdent,
    MathLimit,
    MathMatrix,
    MathNode,
    MathNumber,
    MathOperator,
    MathPhantom,
    MathRadical,
    MathRow,
    MathScript,
    MathSpace,
    MathText,
    MathUnknown,
    MathVariant,
    empty_math_row,
)

from .xml_node import attr, child_els, local, text

__all__ = ["parse_mathml"]

KNOWN_VARIANTS: frozenset[str] = frozenset(
    (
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
    )
)

# Shared via the owned XML core so every user gets the same whitespace class.
_EM_RE = re.compile(
    r"^(-?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+))" + XML_WS_CLASS + r"*em\Z"
)

def parse_mathml(xml: str) -> MathEquation:
    """Parse a standalone MathML string into an equation.

    fragment (no ``<math>`` wrapper) is accepted and wrapped; a parse failure
    returns the empty, inline equation.
    """
    try:
        roots = [n for n in parse_strict(xml) if is_element_node(n)]
    except Exception:
        return MathEquation(root=empty_math_row(), display=False)
    math_el = find_math(roots)
    if math_el is None:
        # No <math> wrapper - treat the top-level elements as the row contents.
        return MathEquation(root=row_of(roots), display=False)
    display = attr(math_el, "display")
    if display is None:
        display = attr(math_el, "mode")
    return MathEquation(root=row_of(child_els(math_el)), display=display == "block")


def find_math(roots: list[XmlNode] | tuple[XmlNode, ...]) -> XmlNode | None:
    """The ``<math>`` element: a top-level root or ONE level below a root.

    """
    for r in roots:
        if local(r.tagName) == "math":
            return r
        for deep in child_els(r):
            if local(deep.tagName) == "math":
                return deep
    return None


def nodes_of(els: Sequence[XmlNode]) -> tuple[MathNode, ...]:
    """Map a list of element children to nodes.

    """
    return tuple(node_from(e) for e in els)


def row_of(els: Sequence[XmlNode]) -> MathRow:
    """A ``row`` over every element child.

    """
    return MathRow(children=nodes_of(els))


def slot(els: tuple[XmlNode, ...], i: int) -> MathNode:
    """Content slot ``i``: missing children become an empty placeholder row.

    """
    if i < len(els):
        return node_from(els[i])
    return empty_math_row()


def collapse(els: tuple[XmlNode, ...]) -> MathNode:
    """A content slot holding ALL children: one stays itself, several a row.

    Keeping this collapsed is what makes ``parse∘serialize`` a fixed point.

    """
    if len(els) == 0:
        return empty_math_row()
    if len(els) == 1:
        return node_from(els[0])
    return row_of(els)


def node_from(n: XmlNode) -> MathNode:
    """One XML element -> one MathNode.

    """
    els = child_els(n)
    name = local(n.tagName)
    if name in ("math", "mrow", "mstyle", "mpadded"):
        return row_of(els)
    if name == "semantics":
        # The presentation node is the FIRST child; the rest are <annotation> /
        # <annotation-xml> metadata, not renderable content.
        return node_from(els[0]) if els else empty_math_row()
    if name == "mi":
        return MathIdent(text=text(n), variant=_variant(n))
    if name == "mn":
        return MathNumber(text=text(n), variant=_variant(n))
    if name == "mo":
        stretchy = attr(n, "stretchy")
        form = attr(n, "form")
        return MathOperator(
            text=text(n),
            stretchy=(stretchy != "false") if stretchy is not None else None,
            form=cast("Literal['prefix', 'infix', 'postfix']", form)
            if form in ("prefix", "infix", "postfix")
            else None,
        )
    if name == "mtext":
        return MathText(text=text(n))
    if name == "mspace":
        return MathSpace(width_em=parse_em(attr(n, "width")))
    if name == "mfrac":
        bevelled = attr(n, "bevelled") == "true"
        linethickness = attr(n, "linethickness")
        no_bar = linethickness in ("0", "0pt")
        return MathFrac(
            num=slot(els, 0),
            den=slot(els, 1),
            bevelled=True if bevelled else None,
            thickness="0" if no_bar else None,
            linear=attr(n, "data-unified-fraction") == "linear",
        )
    if name == "msup":
        return MathScript(base=slot(els, 0), sup=slot(els, 1))
    if name == "msub":
        return MathScript(base=slot(els, 0), sub=slot(els, 1))
    if name == "msubsup":
        return MathScript(base=slot(els, 0), sub=slot(els, 1), sup=slot(els, 2))
    if name == "msqrt":
        return MathRadical(radicand=collapse(els))
    if name == "mroot":
        return MathRadical(radicand=slot(els, 0), index=slot(els, 1))
    if name == "mfenced":
        open_attr = attr(n, "open")
        close_attr = attr(n, "close")
        return MathFenced(
            open="(" if open_attr is None else open_attr,
            close=")" if close_attr is None else close_attr,
            separators=attr(n, "separators"),
            child=collapse(els),
        )
    if name == "mover":
        flags = accent_flags(n, over=True)
        return MathLimit(
            base=slot(els, 0),
            over=slot(els, 1),
            accent=flags.get("accent"),
            accent_under=flags.get("accent_under"),
        )
    if name == "munder":
        flags = accent_flags(n, under=True)
        return MathLimit(
            base=slot(els, 0),
            under=slot(els, 1),
            accent=flags.get("accent"),
            accent_under=flags.get("accent_under"),
        )
    if name == "munderover":
        flags = accent_flags(n, over=True, under=True)
        return MathLimit(
            base=slot(els, 0),
            under=slot(els, 1),
            over=slot(els, 2),
            accent=flags.get("accent"),
            accent_under=flags.get("accent_under"),
        )
    if name == "mtable":
        return matrix_from(els)
    if name == "mphantom":
        return MathPhantom(child=collapse(els))
    # Unknown element: keep children editable rather than dropping anything.
    return row_of(els) if els else MathUnknown()


def _variant(n: XmlNode) -> MathVariant | None:
    v = attr(n, "mathvariant")
    return cast("MathVariant", v) if v in KNOWN_VARIANTS else None


def accent_flags(
    n: XmlNode, *, over: bool = False, under: bool = False
) -> dict[str, bool]:
    """Read MathML's two independent accent hints (each governs one script only).

    ``accent`` ties the OVER script to the base (hat/overbrace), ``accentunder``
    the UNDER script (underbrace/underbar); a stray opposite attribute on the
    wrong element is ignored.

    ``{accentUnder: true}`` become ``accent`` / ``accent_under``).
    """
    out: dict[str, bool] = {}
    if over and attr(n, "accent") == "true":
        out["accent"] = True
    if under and attr(n, "accentunder") == "true":
        out["accent_under"] = True
    return out


def matrix_from(row_els: tuple[XmlNode, ...]) -> MathMatrix:
    """``mtable`` -> row-major matrix (non-``mtr`` children are skipped).

    """
    rows: list[tuple[MathNode, ...]] = []
    for tr in row_els:
        if local(tr.tagName) != "mtr":
            continue
        cells = [collapse(child_els(td)) for td in child_els(tr) if local(td.tagName) == "mtd"]
        rows.append(tuple(cells))
    return MathMatrix(rows=tuple(rows))


def parse_em(w: str | None) -> float | None:
    """``"0.5em"`` -> ``0.5``; anything else (or no ``em`` unit) is ``None``.

    """
    if not w:
        return None
    m = _EM_RE.match(xml_trim(w))
    if not m:
        return None
    try:
        value = float(m.group(1))
    except ValueError:
        return None
    return value if math.isfinite(value) else None
