# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Decoders for section-level properties and standalone page-layout elements."""

from __future__ import annotations

from typing import Any, Final, Literal, cast

from unified_libs.xml.emitter import stringify_verbatim
from unified_libs.xml.model import XmlNode
from unified_libs.xml.nodes import attr, el, els, num_attr, on_off, val

from ..units import TwipsBox
from ._values import INT32_MAX, INT32_MIN, bounded_int, hex_color
from .types import (
    BandRefs,
    IRColumnEntry,
    IRColumns,
    IRDocGrid,
    IRLineNumbering,
    IRPageBorderEdge,
    IRPageBorders,
    IRSectionPgSize,
)

__all__ = [
    "decode_doc_grid",
    "decode_line_numbering",
]


def decode_line_numbering(ln_num_type: XmlNode | None) -> IRLineNumbering | None:
    """Decode a ``w:lnNumType`` element, or return ``None`` when it is absent."""
    if ln_num_type is None:
        return None
    out: dict[str, Any] = {}
    count_by = bounded_int(attr(ln_num_type, "w:countBy"), 0, INT32_MAX)
    if count_by is not None:
        out["count_by"] = count_by
    start = bounded_int(attr(ln_num_type, "w:start"), 0, INT32_MAX)
    if start is not None:
        out["start"] = start
    distance = num_attr(ln_num_type, "w:distance")
    if distance is not None:
        out["distance_twips"] = distance
    restart = attr(ln_num_type, "w:restart")
    if restart in ("continuous", "newPage", "newSection"):
        out["restart"] = cast(
            Literal["continuous", "newPage", "newSection"], restart
        )
    return IRLineNumbering(**out)


_DOC_GRID_TYPES: Final[tuple[str, ...]] = ("default", "lines", "linesAndChars", "snapToGrid")


def decode_doc_grid(element: XmlNode | None) -> IRDocGrid | None:
    """Decode a typed ``w:docGrid`` element.

    Returns ``None`` when the element is absent - and also when it is present
    but not decodable (an unknown ST_DocGrid ``w:type`` spelling, or a
    ``w:linePitch``/``w:charSpace`` that does not parse as a number). Callers
    keep the raw subtree as a verbatim extra child in the undecodable case, so
    no file content is dropped.
    """
    if element is None:
        return None
    raw_type = attr(element, "w:type")
    if raw_type is None:
        grid_type: Literal["default", "lines", "linesAndChars", "snapToGrid"] = "default"
    elif raw_type in _DOC_GRID_TYPES:
        grid_type = cast(
            Literal["default", "lines", "linesAndChars", "snapToGrid"], raw_type
        )
    else:
        return None
    line_pitch: float | None = None
    raw_line_pitch = attr(element, "w:linePitch")
    if raw_line_pitch is not None:
        parsed_line_pitch = bounded_int(raw_line_pitch, INT32_MIN, INT32_MAX)
        if parsed_line_pitch is None:
            return None
        line_pitch = float(parsed_line_pitch)
    char_space: float | None = None
    raw_char_space = attr(element, "w:charSpace")
    if raw_char_space is not None:
        parsed_char_space = bounded_int(raw_char_space, INT32_MIN, INT32_MAX)
        if parsed_char_space is None:
            return None
        char_space = float(parsed_char_space)
    return IRDocGrid(
        type=grid_type,
        line_pitch_twips=line_pitch,
        char_space_twips=char_space,
        present=True,
    )


def _decode_section_props(sect_pr: XmlNode) -> dict[str, Any]:
    """Decode a ``w:pPr/w:sectPr`` element into IRParaProps field values."""
    props: dict[str, Any] = {}
    # Page geometry of non-last sections is still lossy (last wins), but the
    # page boundary the break implies IS respected via page_break_before - when
    # the geometry actually changes (downstream compares sectionPgSize).
    sect_type = val(sect_pr, "w:type")
    props["section_break"] = (
        "continuous" if sect_type in ("continuous", "nextColumn") else "page"
    )
    if sect_type in ("evenPage", "oddPage", "continuous", "nextColumn"):
        props["section_break_type"] = cast(
            Literal["nextPage", "evenPage", "oddPage", "continuous", "nextColumn"], sect_type
        )
    ln_num = decode_line_numbering(el(sect_pr, "w:lnNumType"))
    if ln_num:
        props["section_line_numbering"] = ln_num
    pg_sz = el(sect_pr, "w:pgSz")
    w = num_attr(pg_sz, "w:w")
    h = num_attr(pg_sz, "w:h")
    if w is not None and h is not None:
        props["section_pg_size"] = IRSectionPgSize(w=w, h=h)
    pg_mar = el(sect_pr, "w:pgMar")
    if pg_mar is not None:
        top = num_attr(pg_mar, "w:top")
        right = num_attr(pg_mar, "w:right")
        bottom = num_attr(pg_mar, "w:bottom")
        left = num_attr(pg_mar, "w:left")
        if (
            top is not None
            and right is not None
            and bottom is not None
            and left is not None
        ):
            props["section_margin_twips"] = TwipsBox(
                top=top, right=right, bottom=bottom, left=left
            )
        header_dist = num_attr(pg_mar, "w:header")
        if header_dist is not None:
            props["section_header_dist_twips"] = header_dist
        footer_dist = num_attr(pg_mar, "w:footer")
        if footer_dist is not None:
            props["section_footer_dist_twips"] = footer_dist
        gutter = num_attr(pg_mar, "w:gutter")
        if gutter is not None and gutter != 0:
            props["section_gutter_twips"] = gutter
    cols = el(sect_pr, "w:cols")
    if cols is not None:
        col_els = els(cols, "w:col")
        raw_col_count = attr(cols, "w:num")
        fallback_count = len(col_els) if len(col_els) > 1 else 1
        if raw_col_count is None:
            col_count = fallback_count
        else:
            parsed_col_count = bounded_int(raw_col_count, 0, INT32_MAX)
            col_count = fallback_count if parsed_col_count is None else parsed_col_count
        if col_count > 1:
            space = num_attr(cols, "w:space")
            sep = attr(cols, "w:sep") in ("1", "true")
            col_list: tuple[IRColumnEntry, ...] | None = None
            if len(col_els) == col_count:
                entries = []
                for cel in col_els:
                    col_width = num_attr(cel, "w:w")
                    cspace = num_attr(cel, "w:space")
                    entries.append(
                        IRColumnEntry(
                            w_twips=0.0 if col_width is None else col_width,
                            space_twips=0.0 if cspace is None else cspace,
                        )
                    )
                if any(c.w_twips > 0 for c in entries):
                    col_list = tuple(entries)
            props["section_columns"] = IRColumns(
                count=col_count,
                space_twips=space,
                sep=True if sep else None,
                cols=col_list,
            )
    pg_borders = el(sect_pr, "w:pgBorders")
    if pg_borders is not None:
        offset_from = attr(pg_borders, "w:offsetFrom")
        pg_edges: dict[str, IRPageBorderEdge] = {}

        def pg_edge(name: str) -> None:
            e = el(pg_borders, f"w:{name}")
            if e is None:
                return
            pg_edges[name] = IRPageBorderEdge(
                style=attr(e, "w:val") or "single",
                sz=num_attr(e, "w:sz"),
                space=num_attr(e, "w:space"),
                color=hex_color(attr(e, "w:color")),
            )

        pg_edge("top")
        pg_edge("right")
        pg_edge("bottom")
        pg_edge("left")
        if pg_edges:
            offset = "text" if offset_from == "text" else "page"
            props["section_pg_borders"] = IRPageBorders(
                offset_from=cast(Literal["page", "text"], offset),
                **pg_edges,
            )
    pg_num = el(sect_pr, "w:pgNumType")
    if pg_num is not None:
        pg_num_start = bounded_int(attr(pg_num, "w:start"), 0, INT32_MAX)
        if pg_num_start is not None:
            props["section_page_number_start"] = pg_num_start
        # w:fmt is an ATTRIBUTE of w:pgNumType (val() would hunt a <w:fmt>
        # child element, which the tag never has).
        pg_num_fmt = attr(pg_num, "w:fmt")
        if pg_num_fmt is not None:
            props["section_page_number_format"] = pg_num_fmt
        props["section_page_number_set"] = True
    h_refs_nodes = els(sect_pr, "w:headerReference")
    f_refs_nodes = els(sect_pr, "w:footerReference")
    if h_refs_nodes or f_refs_nodes:
        props["section_has_bands"] = True

        def _parse_band_refs(nodes: tuple[XmlNode, ...]) -> BandRefs | None:
            out: dict[str, str] = {}
            for node in nodes:
                rel_id = attr(node, "r:id")
                if not rel_id:
                    continue
                kind = attr(node, "w:type") or "default"
                if kind in ("default", "first", "even"):
                    out[kind] = rel_id
            return BandRefs(**out) if out else None

        h_refs = _parse_band_refs(h_refs_nodes)
        f_refs = _parse_band_refs(f_refs_nodes)
        if h_refs is not None:
            props["section_header_refs"] = h_refs
        if f_refs is not None:
            props["section_footer_refs"] = f_refs
    section_title_pg = on_off(el(sect_pr, "w:titlePg"))
    if section_title_pg is not None:
        props["section_title_pg"] = section_title_pg
    # w:formProt - forms mode, carried so a mid-document section break keeps
    # it too (the body-level path goes through its own section parser).
    section_form_prot = on_off(el(sect_pr, "w:formProt"))
    if section_form_prot is not None:
        props["section_form_prot"] = section_form_prot
    # w:textDirection - same carry-through for a mid-document section break.
    section_text_direction = val(sect_pr, "w:textDirection")
    if section_text_direction is not None:
        props["section_text_direction"] = section_text_direction
    # w:vAlign - same carry-through for a mid-document section break.
    section_valign = val(sect_pr, "w:vAlign")
    if section_valign in ("center", "both", "bottom"):
        props["section_valign"] = section_valign
    # w:footnotePr / w:endnotePr - verbatim note config; a writer re-emits the
    # captured subtree byte-for-byte.
    for tag, key in (
        ("w:footnotePr", "section_footnote_pr_xml"),
        ("w:endnotePr", "section_endnote_pr_xml"),
    ):
        note_pr = el(sect_pr, tag)
        if note_pr is not None:
            try:
                props[key] = stringify_verbatim(note_pr)
            except Exception:
                pass  # verbatim capture is cosmetic - never block import
    # w:docGrid - the section document grid (typed). A present but
    # undecodable element (unknown ST_DocGrid w:type, unparsable number)
    # falls back to the verbatim capture below.
    grid_el = el(sect_pr, "w:docGrid")
    section_doc_grid = decode_doc_grid(grid_el)
    if section_doc_grid is not None:
        props["section_doc_grid"] = section_doc_grid
    # w:sectPr children with no model home — keep the subtree, never drop it.
    # (w:chapStyle/w:chapSep are attributes of w:pgNumType, not sectPr children.)
    captured: list[str] = []
    for tag in (
        "w:bidi",
        "w:rtlGutter",
        "w:noEndnote",
        "w:paperSrc",
        "w:printerSettings",
    ):
        child = el(sect_pr, tag)
        if child is not None:
            try:
                captured.append(stringify_verbatim(child))
            except Exception:
                pass  # verbatim capture is cosmetic - never block import
    if grid_el is not None and section_doc_grid is None:
        try:
            captured.append(stringify_verbatim(grid_el))
        except Exception:
            pass  # verbatim capture is cosmetic - never block import
    if captured:
        props["section_extra_xml"] = tuple(captured)
    return props
