# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Decoder for WordprocessingML paragraph-property bags."""

from __future__ import annotations

from typing import Any, Literal, cast

from unified_libs.xml.emitter import stringify_verbatim
from unified_libs.xml.model import XmlNode
from unified_libs.xml.nodes import (
    attr,
    el,
    els,
    index_children,
    num_attr,
    on_off,
    val,
)

from ..missing import MISSING
from ..units import line_auto_to_multiplier
from ._props_util import _bag_sig, _bag_val
from ._run_props import decode_run_props
from ._section_props import _decode_section_props
from ._values import bounded_int, hex_color
from .borders import decode_shd_fill
from .types import (
    IRParaBorders,
    IRParaListRef,
    IRParaProps,
    IRRawBorder,
    IRTabStop,
)

__all__ = ["JC_MAP", "decode_para_props"]

# Same content-keyed memo for paragraph-props decode: schema sample repeats just 838
# distinct pPr contents across 19k bags (95.7% repeat), and decode_para_props
# never writes to the warnings sink (its `warnings` parameter is unread), so
# equal subtrees can share one immutable IRParaProps instance. Strong refs in
# the values keep id() uniqueness for id-keyed mapper caches; clear-on-full
# mirrors the run memo.
_PARA_PROPS_MEMO: dict[tuple[Any, ...], IRParaProps] = {}
_PARA_PROPS_MEMO_MAX = 16384


#: Map raw ``w:jc`` values to normalized paragraph alignment names.
JC_MAP: dict[str, Literal["left", "center", "right", "justify"]] = {
    "left": "left",
    "start": "left",
    "center": "center",
    "right": "right",
    "end": "right",
    "both": "justify",
    "distribute": "justify",
}


def decode_para_props(p_pr: XmlNode, warnings: Any) -> IRParaProps:
    """Decode a ``w:pPr`` element into immutable :class:`IRParaProps`.

    Equal bag contents share one memoized instance. ``warnings`` is accepted
    for interface compatibility and is currently unread.
    """
    # Equal content already decoded in this process -> share the instance
    # (this decode never emits a warning, so the replay-on-hit is unobservable).
    sig = _bag_sig(p_pr)
    hit = _PARA_PROPS_MEMO.get(sig)
    if hit is not None:
        return hit
    # Same one-pass child index as decode_run_props - this bag is probed for ~20
    # tags and runs once per paragraph.
    bag = index_children(p_pr)
    props: dict[str, Any] = {}
    # w:pPrChange - the format revision rides the paragraph; see IRParaProps
    # for why it is kept as a serialized subtree instead of being decoded.
    p_pr_change = bag.get("w:pPrChange")
    if p_pr_change is not None:
        props["para_change_xml"] = stringify_verbatim(p_pr_change)
    style_id = _bag_val(bag, "w:pStyle")
    if style_id:
        props["style_id"] = style_id

    jc = _bag_val(bag, "w:jc")
    align = JC_MAP.get(jc) if jc is not None else None
    if align:
        props["align"] = align

    spacing = bag.get("w:spacing")
    if spacing is not None:
        before = num_attr(spacing, "w:before")
        if before is not None:
            props["space_before_twips"] = before
        after = num_attr(spacing, "w:after")
        if after is not None:
            props["space_after_twips"] = after
        # Auto-spacing: when on, the explicit before/after is ignored and
        # OOXML computes the space itself. Kept as a flag; downstream bakes a
        # concrete pixel value. These are ATTRIBUTES of w:spacing (like
        # w:before), not child on/off elements.
        before_auto = attr(spacing, "w:beforeAutospacing")
        if before_auto is not None:
            props["space_before_auto"] = before_auto != "0" and before_auto != "false"
        after_auto = attr(spacing, "w:afterAutospacing")
        if after_auto is not None:
            props["space_after_auto"] = after_auto != "0" and after_auto != "false"
        line = num_attr(spacing, "w:line")
        rule = attr(spacing, "w:lineRule")
        if rule is None:
            rule = "auto"
        if line is not None:
            if rule == "exact" or (rule == "atLeast" and line > 0):
                # Fixed point spacing: w:line is twips here, not 240ths.
                props["line_rule"] = cast(
                    Literal["auto", "exact", "atLeast"], rule
                )
                props["line_exact_twips"] = line
            elif rule == "auto":
                # Multiplier of the single line height. Record the explicit "auto" so it
                # overrides an inherited fixed rule through the cascade (merge_props strips
                # absent, so absence can't clear an inherited value).
                props["line_rule"] = "auto"
                props["line_height"] = line_auto_to_multiplier(line)
            # else: a no-op atLeast=0 floor - leave line spacing untouched.

    ind = bag.get("w:ind")
    if ind is not None:
        left = num_attr(ind, "w:left")
        if left is None:
            left = num_attr(ind, "w:start")
        if left is not None:
            props["indent_left_twips"] = left
        right = num_attr(ind, "w:right")
        if right is None:
            right = num_attr(ind, "w:end")
        if right is not None:
            props["indent_right_twips"] = right
        first_line = num_attr(ind, "w:firstLine")
        hanging = num_attr(ind, "w:hanging")
        if first_line is not None:
            props["indent_first_line_twips"] = first_line
        elif hanging is not None:
            props["indent_first_line_twips"] = -hanging

    keep_next = on_off(bag.get("w:keepNext"))
    if keep_next is not None:
        props["keep_with_next"] = keep_next

    keep_lines = on_off(bag.get("w:keepLines"))
    if keep_lines is not None:
        props["keep_lines_together"] = keep_lines

    contextual_spacing = on_off(bag.get("w:contextualSpacing"))
    if contextual_spacing is not None:
        props["contextual_spacing"] = contextual_spacing

    bidi = on_off(bag.get("w:bidi"))
    if bidi is not None:
        props["direction"] = "rtl" if bidi else "ltr"  # keep explicit w:bidi="0"

    tabs = bag.get("w:tabs")
    if tabs is not None:
        stops: list[IRTabStop] = []
        for t in els(tabs, "w:tab"):
            pos = num_attr(t, "w:pos")
            tab_val = attr(t, "w:val")
            # "bar" is a vertical rule, not a tab stop. "clear" is PRESERVED:
            # it explicitly removes a tab an inherited paragraph style provides, so it must
            # round-trip instead of being silently dropped (the style tab would reappear).
            if pos is None or tab_val == "bar":
                continue
            leader = attr(t, "w:leader")
            stops.append(
                IRTabStop(
                    pos_twips=pos,
                    val=tab_val if tab_val else None,
                    leader=leader if leader else None,
                )
            )
        if stops:
            props["tab_stops"] = tuple(stops)

    page_break_before = on_off(bag.get("w:pageBreakBefore"))
    if page_break_before is not None:
        props["page_break_before"] = page_break_before

    # w:outlineLvl (0-8) - heading styles set it; absent = body text. Resolved
    # through the style cascade (merge_props), so a heading paragraph inherits it.
    outline = _bag_val(bag, "w:outlineLvl")
    if outline is not None:
        n = bounded_int(outline, 0, 8)
        if n is not None:
            props["outline_level"] = n

    num_pr = bag.get("w:numPr")
    if num_pr is not None:
        num_id = val(num_pr, "w:numId")
        ilvl_el = el(num_pr, "w:ilvl")
        level = bounded_int(
            attr(ilvl_el, "w:val") if ilvl_el is not None else None, 0, 8
        )
        # numId 0 = OOXML's "remove numbering" sentinel (overrides an inherited list).
        if num_id == "0":
            props["list"] = None
        elif num_id is not None:
            # w:numberingChange - the marker BEFORE a tracked renumbering,
            # kept verbatim like every other format revision.
            numbering_change = el(num_pr, "w:numberingChange")
            props["list"] = IRParaListRef(
                num_id=num_id,
                level=0 if level is None else level,
                numbering_change_xml=(
                    stringify_verbatim(numbering_change)
                    if numbering_change is not None
                    else None
                ),
            )
        elif level is not None:
            # w:ilvl without w:numId - a heading style can declare the number
            # series once on the top style and the level on derived styles, so
            # a bare level inherits the numId down the basedOn chain. The
            # empty id marks that partial ref; merge_props completes it.
            props["list"] = IRParaListRef(num_id="", level=level)

    # w:pBdr - paragraph borders (top/left/bottom/right/between/bar). Decoded raw
    # here; downstream collapses each edge to pixels (reusing the table border path).
    p_bdr = bag.get("w:pBdr")
    if p_bdr is not None:
        edges: dict[str, IRRawBorder] = {}

        def edge(key: str, tag_name: str) -> None:
            e = el(p_bdr, tag_name)
            if e is None:
                return
            edge_val = attr(e, "w:val")
            edges[key] = IRRawBorder(
                val="single" if edge_val is None else edge_val,
                size_eighth_pt=num_attr(e, "w:sz"),
                color=hex_color(attr(e, "w:color")),
                # w:space is the clearance OOXML keeps between the rule and the
                # text, in points. Ignoring it inflates every bordered
                # paragraph's height by the gap drawn without the offset.
                space_pt=num_attr(e, "w:space"),
            )

        edge("top", "w:top")
        edge("left", "w:left")
        edge("bottom", "w:bottom")
        edge("right", "w:right")
        edge("between", "w:between")
        # Tri-state: a w:pBdr element is present, so record `borders_specified`
        # and ALWAYS store the (possibly empty / all-nil) edge set. That defined-but-empty
        # object overrides an inherited style's borders through merge_props - an empty w:pBdr
        # clears the style's box - leaving `borders` absent would let the style win.
        props["borders"] = IRParaBorders(**edges)
        props["borders_specified"] = True

    # Paragraph-level w:shd (distinct from a run's or cell's shading).
    shd = decode_shd_fill(bag.get("w:shd"))
    if shd is not MISSING:
        props["shd"] = shd

    # Minor paragraph props: widow/orphan control, line-number
    # suppression, vertical line alignment, mirrored indents, right-indent adjust.
    widow = on_off(bag.get("w:widowControl"))
    if widow is not None:
        props["widow_control"] = widow
    suppress_ln = on_off(bag.get("w:suppressLineNumbers"))
    if suppress_ln is not None:
        props["suppress_line_numbers"] = suppress_ln
    text_align = _bag_val(bag, "w:textAlignment")
    if text_align in ("top", "center", "bottom", "baseline"):
        props["text_alignment"] = cast(
            Literal["top", "center", "bottom", "baseline"], text_align
        )
    mirror = on_off(bag.get("w:mirrorIndents"))
    if mirror is not None:
        props["mirror_indents"] = mirror
    adjust_right = on_off(bag.get("w:adjustRightInd"))
    if adjust_right is not None:
        props["adjust_right_ind"] = adjust_right
    # Unmodeled low-frequency CJK / hyphenation toggles: round-trip-only,
    # no layout behavior. Each keeps an explicit w:val="0" so an OFF override survives.
    snap_to_grid = on_off(bag.get("w:snapToGrid"))
    if snap_to_grid is not None:
        props["snap_to_grid"] = snap_to_grid
    suppress_auto_hyphens = on_off(bag.get("w:suppressAutoHyphens"))
    if suppress_auto_hyphens is not None:
        props["suppress_auto_hyphens"] = suppress_auto_hyphens
    kinsoku = on_off(bag.get("w:kinsoku"))
    if kinsoku is not None:
        props["kinsoku"] = kinsoku
    overflow_punct = on_off(bag.get("w:overflowPunct"))
    if overflow_punct is not None:
        props["overflow_punct"] = overflow_punct
    word_wrap = on_off(bag.get("w:wordWrap"))
    if word_wrap is not None:
        props["word_wrap"] = word_wrap
    top_line_punct = on_off(bag.get("w:topLinePunct"))
    if top_line_punct is not None:
        props["top_line_punct"] = top_line_punct
    auto_space_de = on_off(bag.get("w:autoSpaceDE"))
    if auto_space_de is not None:
        props["auto_space_de"] = auto_space_de
    auto_space_dn = on_off(bag.get("w:autoSpaceDN"))
    if auto_space_dn is not None:
        props["auto_space_dn"] = auto_space_dn

    r_pr = bag.get("w:rPr")
    if r_pr is not None:
        props["mark_run_props"] = decode_run_props(r_pr)

    sect_pr = bag.get("w:sectPr")
    if sect_pr is not None:
        props.update(_decode_section_props(sect_pr))
    out = IRParaProps(**props)
    if len(_PARA_PROPS_MEMO) >= _PARA_PROPS_MEMO_MAX:
        _PARA_PROPS_MEMO.clear()
    _PARA_PROPS_MEMO[sig] = out
    return out
