# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Decode WordprocessingML numbering definitions from ``numbering.xml``.

Definitions are keyed by ``numId`` (the id space paragraphs reference via
``w:numPr/w:numId``). Resolves ``w:num`` → ``w:abstractNum`` and applies
``w:lvlOverride`` entries; values stay in raw OOXML units. No Qt, no I/O.
"""

from __future__ import annotations

from dataclasses import replace

from unified_libs.xml.model import XmlNode
from unified_libs.xml.nodes import attr, el, els, num_attr, root_el, val

from ._values import INT32_MAX, bounded_int
from .props import decode_run_props
from .types import IRListDefinition, IRListLevel
from .xmlparse import parse_wml_xml

__all__ = [
    "EMPTY_NUMBERING",
    "NumberingData",
    "parse_level",
    "parse_levels",
    "parse_numbering_xml",
]

#: Mapping from ``w:num`` id to its resolved list definition.
NumberingData = dict[str, IRListDefinition]

#: Empty numbering map shared as the default for documents without numbering.
EMPTY_NUMBERING: NumberingData = {}


def parse_numbering_xml(xml_text: str) -> NumberingData:
    """Parse a ``numbering.xml`` part into definitions keyed by ``numId``."""
    out: NumberingData = {}
    root = root_el(parse_wml_xml(xml_text, "numbering.xml"), "w:numbering")
    if root is None:
        return out

    # abstractNumId → its 0..8 levels plus the verbatim style links.
    abstracts: dict[str, tuple[list[IRListLevel | None], str | None, str | None]] = {}
    for abs_el in els(root, "w:abstractNum"):
        abs_id = attr(abs_el, "w:abstractNumId")
        if abs_id is None:
            continue
        abstracts[abs_id] = (
            parse_levels(abs_el),
            val(abs_el, "w:styleLink"),
            val(abs_el, "w:numStyleLink"),
        )

    # w:num maps a public numId onto an abstractNum, with optional level overrides.
    groups: dict[str, str] = {}
    for num in els(root, "w:num"):
        num_id = attr(num, "w:numId")
        if num_id is None:
            continue
        abs_id = val(num, "w:abstractNumId")
        entry = abstracts.get(abs_id) if abs_id is not None else None
        if entry is None:
            continue  # numStyleLink-only definitions aren't resolved
        base, style_link, num_style_link = entry
        group = groups.setdefault(abs_id, num_id) if abs_id is not None else num_id
        starts: list[tuple[int, int]] = []
        # Copy the level slots so overrides affect only this numId.
        levels: list[IRListLevel | None] = list(base)
        for ovr in els(num, "w:lvlOverride"):
            raw_ilvl = attr(ovr, "w:ilvl")
            if raw_ilvl is None:
                ilvl = 0
            else:
                parsed_ilvl = bounded_int(raw_ilvl, 0, 8)
                if parsed_ilvl is None:
                    continue
                ilvl = parsed_ilvl
            start_override = bounded_int(
                val(ovr, "w:startOverride"), 0, INT32_MAX
            )
            lvl_el = el(ovr, "w:lvl")
            if lvl_el is not None:
                while len(levels) <= ilvl:
                    levels.append(None)
                levels[ilvl] = parse_level(lvl_el, ilvl)
            if start_override is not None and ilvl < len(levels):
                current = levels[ilvl]
                if current is not None:
                    levels[ilvl] = replace(current, start=start_override)
                    starts.append((ilvl, start_override))
        out[num_id] = IRListDefinition(
            id=num_id,
            levels=tuple(levels),
            style_link=style_link,
            num_style_link=num_style_link,
            counter_group=group,
            base_levels=tuple(base),
            start_overrides=tuple(starts),
        )
    return out


def parse_levels(abstract_num: XmlNode) -> list[IRListLevel | None]:
    """Parse the ``w:lvl`` children of an abstract numbering definition.

    Positions are the ``w:ilvl`` indexes (0..8); skipped levels stay holes
    (``None``) and out-of-range levels are ignored.
    """
    levels: list[IRListLevel | None] = []
    for lvl in els(abstract_num, "w:lvl"):
        raw_ilvl = attr(lvl, "w:ilvl")
        if raw_ilvl is None:
            ilvl = len(levels)
        else:
            parsed_ilvl = bounded_int(raw_ilvl, 0, 8)
            if parsed_ilvl is None:
                continue
            ilvl = parsed_ilvl
        if not 0 <= ilvl <= 8:
            continue
        while len(levels) <= ilvl:
            levels.append(None)  # extending a sparse array leaves a hole
        levels[ilvl] = parse_level(lvl, ilvl)
    return levels


def parse_level(lvl: XmlNode, ilvl: int) -> IRListLevel:
    """Decode one ``w:lvl`` element at its list level index ``ilvl``."""
    # lvlText present but valueless ("") is meaningful (a "none" marker); only an
    # absent element falls back to the conventional "%n." pattern.
    lvl_text_el = el(lvl, "w:lvlText")
    lvl_text: str
    if lvl_text_el is None:
        lvl_text = f"%{ilvl + 1}."
    else:
        raw = attr(lvl_text_el, "w:val")
        lvl_text = "" if raw is None else raw
    fmt = val(lvl, "w:numFmt")
    start_n = bounded_int(val(lvl, "w:start"), 0, INT32_MAX)
    restart_n = bounded_int(val(lvl, "w:lvlRestart"), 0, INT32_MAX)
    is_legal = el(lvl, "w:isLgl") is not None
    jc = val(lvl, "w:lvlJc")
    suffix = val(lvl, "w:suff") or "tab"

    p_pr = el(lvl, "w:pPr")
    ind = el(p_pr, "w:ind") if p_pr is not None else None
    indent_left: float | None = None
    hanging: float | None = None
    if ind is not None:
        left = num_attr(ind, "w:left")
        if left is None:
            left = num_attr(ind, "w:start")
        if left is not None:
            indent_left = left
        hanging = num_attr(ind, "w:hanging")
    r_pr = el(lvl, "w:rPr")
    return IRListLevel(
        format="decimal" if fmt is None else fmt,
        lvl_text=lvl_text,
        start=1 if start_n is None else start_n,
        indent_left_twips=indent_left,
        hanging_twips=hanging,
        marker_run_props=decode_run_props(r_pr) if r_pr is not None else None,
        restart=restart_n,
        is_legal=is_legal,
        jc=jc,
        suffix=suffix,
    )
