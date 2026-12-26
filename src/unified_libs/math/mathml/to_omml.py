# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Serialize the MathML abstract syntax tree as Office Math Markup Language."""

from __future__ import annotations

import math
import re
from typing import Literal

from unified_libs.math.math_ast import (
    MathEquation,
    MathFenced,
    MathFrac,
    MathIdent,
    MathLimit,
    MathMatrix,
    MathNary,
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
)
from unified_libs.xml.entities import XML_WS_CLASS as _XML_WS_CLASS
from unified_libs.xml.write import el, escape_text


def _round_half_up(v: float) -> int:
    """Round to the nearest integer with halves going up."""
    return math.floor(v + 0.5)

__all__ = ["mathml_to_omml"]

Sty = Literal["i", "b", "bi", "p"]

Scr = Literal["double-struck", "script", "fraktur", "sans-serif", "monospace"]


def mathml_to_omml(eq: MathEquation) -> str:
    """
    Inline math → ``m:oMath``; display math → ``m:oMathPara`` wrapping it
    (OOXML's block-equation container).
    """
    o_math = el("m:oMath", None, "".join(_node_xml(node) for node in eq.root.children))
    return el("m:oMathPara", None, o_math) if eq.display else o_math


def _run_props_for(variant: MathVariant | None) -> tuple[Sty, Scr | None]:
    match variant:
        case None | "italic":
            return "i", None
        case "bold":
            return "b", None
        case "bold-italic":
            return "bi", None
        case "normal":
            return "p", None
        case "double-struck":
            return "p", "double-struck"
        case "script":
            return "p", "script"
        case "bold-script":
            return "b", "script"
        case "fraktur":
            return "p", "fraktur"
        case "bold-fraktur":
            return "b", "fraktur"
        case "sans-serif":
            return "p", "sans-serif"
        case "bold-sans-serif":
            return "b", "sans-serif"
        case "sans-serif-italic":
            return "i", "sans-serif"
        case "sans-serif-bold-italic":
            return "bi", "sans-serif"
        case "monospace":
            return "p", "monospace"
    raise AssertionError(f"run properties: no branch for variant {variant!r}")


def _needs_preserve(s: str) -> bool:
    return bool(
        re.match(_XML_WS_CLASS, s)
        or re.search(_XML_WS_CLASS + r"\Z", s)
        or re.search(_XML_WS_CLASS + _XML_WS_CLASS, s)
        or "\t" in s
    )


def _run_xml(content: str, sty: Sty, scr: Scr | None = None, force_sty: bool = False) -> str:
    """
    A math run: ``m:r`` with an optional ``m:rPr`` (``m:scr`` then ``m:sty``,
    schema order) and the ``m:t`` text. The math-run default is italic, so
    ``m:sty="i"`` is normally omitted; ``forceSty`` keeps it when italic is
    non-default (e.g. an upright-by-default number explicitly styled italic).
    """
    scr_el = el("m:scr", {"m:val": scr}) if scr else ""
    sty_el = "" if sty == "i" and not force_sty else el("m:sty", {"m:val": sty})
    inner = scr_el + sty_el
    r_pr = el("m:rPr", None, inner) if inner else ""
    t = el(
        "m:t",
        {"xml:space": "preserve"} if _needs_preserve(content) else None,
        escape_text(content),
    )
    return el("m:r", None, r_pr + t)


def _space_run_xml(width_em: float | None) -> str:
    """
    Approximate an ``mspace`` width (ems) as a run of literal spaces - OMML has
    no ``mspace``. ~0.25em per space; negative/zero widths emit nothing.
    """
    em = width_em if width_em is not None else 0.25
    if em <= 0:
        return ""
    n = max(1, _round_half_up(em / 0.25))
    return _run_xml(" " * n, "p")


def _wrap(tag: str, n: MathNode) -> str:
    """
    (``m:e``/``m:num``/… operand wrapper)."""
    return el(tag, None, _node_xml(n))


def _first_char(n: MathNode) -> str:
    match n:
        case MathOperator() | MathIdent() | MathText() | MathNumber():
            return n.text
        case MathRow():
            return _first_char(n.children[0]) if n.children else ""
        case _:
            return ""


def _node_xml(n: MathNode) -> str:
    match n:
        case MathRow():
            return "".join(_node_xml(c) for c in n.children)
        case MathIdent():
            sty, scr = _run_props_for(n.variant)
            return _run_xml(n.text, sty, scr)
        case MathNumber():
            # Numbers are upright/plain by default; a `variant` selects an
            # alphanumeric style (blackboard-bold, monospace, …) - same run
            # props as identifiers. `forceSty` emits an explicit `m:sty="i"` so
            # an italic digit isn't dropped back to a plain one (italic is the
            # run default, not the number default).
            if n.variant is None:
                return _run_xml(n.text, "p")
            sty, scr = _run_props_for(n.variant)
            return _run_xml(n.text, sty, scr, True)
        case MathOperator() | MathText():
            return _run_xml(n.text, "p")
        case MathSpace():
            return _space_run_xml(n.width_em)
        case MathFrac():
            f_type = "lin" if n.linear else "noBar" if n.thickness == "0" else None
            if f_type is None and n.bevelled:
                f_type = "skw"
            f_pr = el("m:fPr", None, el("m:type", {"m:val": f_type})) if f_type else ""
            return el("m:f", None, f_pr + _wrap("m:num", n.num) + _wrap("m:den", n.den))
        case MathScript():
            if n.sub is not None and n.sup is not None:
                return el(
                    "m:sSubSup",
                    None,
                    _wrap("m:e", n.base) + _wrap("m:sub", n.sub) + _wrap("m:sup", n.sup),
                )
            if n.sup is not None:
                return el("m:sSup", None, _wrap("m:e", n.base) + _wrap("m:sup", n.sup))
            assert n.sub is not None
            return el("m:sSub", None, _wrap("m:e", n.base) + _wrap("m:sub", n.sub))
        case MathRadical():
            rad_pr = (
                ""
                if n.index is not None
                else el("m:radPr", None, el("m:degHide", {"m:val": "1"}))
            )
            deg = _wrap("m:deg", n.index) if n.index is not None else el("m:deg")
            return el("m:rad", None, rad_pr + deg + _wrap("m:e", n.radicand))
        case MathFenced():
            d_pr = el(
                "m:dPr",
                None,
                el("m:begChr", {"m:val": n.open})
                + el("m:endChr", {"m:val": n.close})
                + (el("m:sepChr", {"m:val": n.separators}) if n.separators is not None else ""),
            )
            return el("m:d", None, d_pr + _wrap("m:e", n.child))
        case MathLimit():
            if n.over is not None and n.accent and not n.under:
                acc_pr = el("m:accPr", None, el("m:chr", {"m:val": _first_char(n.over) or "̂"}))
                return el("m:acc", None, acc_pr + _wrap("m:e", n.base))
            lower = (
                el("m:limLow", None, _wrap("m:e", n.base) + _wrap("m:lim", n.under))
                if n.under is not None
                else None
            )
            if n.over is not None:
                e = el("m:e", None, lower) if lower else _wrap("m:e", n.base)
                return el("m:limUpp", None, e + _wrap("m:lim", n.over))
            return lower if lower is not None else _wrap("m:e", n.base)
        case MathNary():
            # `hide_op` emits an empty n-ary operator character: OMML keeps the
            # sub/sup/body structure but paints no operator glyph.
            chr_xml = el("m:chr", {"m:val": "" if n.hide_op else n.op})
            nary_pr = el(
                "m:naryPr",
                None,
                chr_xml
                + ("" if n.sub else el("m:subHide", {"m:val": "1"}))
                + ("" if n.sup else el("m:supHide", {"m:val": "1"})),
            )
            sub = _wrap("m:sub", n.sub) if n.sub else el("m:sub")
            sup = _wrap("m:sup", n.sup) if n.sup else el("m:sup")
            return el("m:nary", None, nary_pr + sub + sup + _wrap("m:e", n.body))
        case MathMatrix():
            return el(
                "m:m",
                None,
                "".join(
                    el("m:mr", None, "".join(_wrap("m:e", c) for c in row)) for row in n.rows
                ),
            )
        case MathPhantom():
            # Preserve the invisible-spacing wrapper: `m:phant` keeps the child's
            # dimensions while painting nothing (`m:show` off). Without this the
            # phantom flattens to its visible child on a docx round-trip.
            phant_pr = el("m:phantPr", None, el("m:show", {"m:val": "0"}))
            return el("m:phant", None, phant_pr + _wrap("m:e", n.child))
        case MathUnknown():
            if n.omml is not None:
                return n.omml
            return _run_xml("?", "p")
    raise AssertionError(f"OMML: no branch for node type {type(n)!r}")
