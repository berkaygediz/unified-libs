# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Decoder for WordprocessingML run-property bags."""

from __future__ import annotations

from typing import Any

from unified_libs.xml.emitter import stringify_verbatim
from unified_libs.xml.model import XmlNode
from unified_libs.xml.nodes import (
    attr,
    index_children,
    num_attr,
    on_off,
    parse_number,
)

from ._props_util import _bag_sig, _bag_val
from ._values import INT32_MAX, INT32_MIN, bounded_int, hex_color
from .types import IREastAsianLayout, IRLang, IRRawBorder, IRRunProps

__all__ = ["decode_run_props"]

# Content-keyed memo for run-props decode: documents repeat a handful of rPr
# contents across ~30k bags, so equal subtrees share one immutable IRRunProps
# instance. Strong refs in the values keep id() uniqueness for id-keyed mapper
# caches; clear-on-full mirrors the other caches - instances are immutable,
# clearing only drops sharing.
_RUN_PROPS_MEMO: dict[tuple[Any, ...], IRRunProps] = {}
_RUN_PROPS_MEMO_MAX = 16384


def decode_run_props(r_pr: XmlNode) -> IRRunProps:
    """Decode a ``w:rPr`` element into immutable :class:`IRRunProps`.

    Equal bag contents share one memoized instance.
    """
    # Equal content already decoded in this process -> share the instance.
    sig = _bag_sig(r_pr)
    hit = _RUN_PROPS_MEMO.get(sig)
    if hit is not None:
        return hit
    # ~26 tag probes per run bag - index the children once (O(1) per probe)
    # instead of a linear children scan per probe.
    bag = index_children(r_pr)
    props: dict[str, Any] = {}
    # w:rPrChange - the format revision rides the run; see IRRunProps for why
    # it is kept as a serialized subtree instead of being decoded.
    r_pr_change = bag.get("w:rPrChange")
    if r_pr_change is not None:
        props["run_change_xml"] = stringify_verbatim(r_pr_change)

    style_id = _bag_val(bag, "w:rStyle")
    if style_id:
        props["style_id"] = style_id
    bold = on_off(bag.get("w:b"))
    if bold is not None:
        props["bold"] = bold
    italic = on_off(bag.get("w:i"))
    if italic is not None:
        props["italic"] = italic
    strike = on_off(bag.get("w:strike"))
    if strike is not None:
        props["strikethrough"] = strike
    u = bag.get("w:u")
    if u is not None:
        u_val = attr(u, "w:val")
        props["underline"] = u_val != "none"
        # Carry the line style (anything other than a plain "single") + color
        # so double/dotted/wave/etc. and colored rules survive round trips.
        if props["underline"] and u_val and u_val != "single":
            props["underline_style"] = u_val
        u_color = hex_color(attr(u, "w:color"))
        if u_color:
            props["underline_color"] = u_color
        u_theme_color = attr(u, "w:themeColor")
        if u_theme_color:
            props["underline_color_theme"] = u_theme_color
    color = bag.get("w:color")
    if color is not None:
        hex_val = hex_color(attr(color, "w:val"))
        if hex_val:
            props["color"] = hex_val
        theme_color = attr(color, "w:themeColor")
        if theme_color:
            props["color_theme"] = theme_color
        theme_tint = attr(color, "w:themeTint")
        if theme_tint:
            props["color_theme_tint"] = theme_tint
        theme_shade = attr(color, "w:themeShade")
        if theme_shade:
            props["color_theme_shade"] = theme_shade
    sz = num_attr(bag.get("w:sz"), "w:val")
    if sz is not None:
        props["size_half_points"] = sz
    sz_cs = num_attr(bag.get("w:szCs"), "w:val")
    if sz_cs is not None:
        props["sz_cs_half_points"] = sz_cs
    b_cs = on_off(bag.get("w:bCs"))
    if b_cs is not None:
        props["b_cs"] = b_cs
    i_cs = on_off(bag.get("w:iCs"))
    if i_cs is not None:
        props["i_cs"] = i_cs
    # w:spacing on a run is character tracking (twips); on a paragraph it is line
    # spacing - decode_para_props reads the paragraph form separately.
    spacing = num_attr(bag.get("w:spacing"), "w:val")
    if spacing is not None:
        props["letter_spacing_twips"] = spacing
    r_fonts = bag.get("w:rFonts")
    if r_fonts is not None:
        font = attr(r_fonts, "w:ascii")
        if font:
            props["font_ascii"] = font
        theme_font = attr(r_fonts, "w:asciiTheme")
        if theme_font:
            props["font_theme_ascii"] = theme_font
        h_ansi = attr(r_fonts, "w:hAnsi")
        if h_ansi:
            props["font_h_ansi"] = h_ansi
        h_ansi_theme = attr(r_fonts, "w:hAnsiTheme")
        if h_ansi_theme:
            props["font_theme_h_ansi"] = h_ansi_theme
        cs = attr(r_fonts, "w:cs")
        if cs:
            props["font_cs"] = cs
        cs_theme = attr(r_fonts, "w:cstheme")
        if cs_theme:
            props["font_theme_cs"] = cs_theme
        east_asia = attr(r_fonts, "w:eastAsia")
        if east_asia:
            props["font_east_asia"] = east_asia
        east_asia_theme = attr(r_fonts, "w:eastAsiaTheme")
        if east_asia_theme:
            props["font_theme_east_asia"] = east_asia_theme
    # Tri-state: "none" is an explicit clear (overrides a character
    # style's highlight), kept as None so merge_props propagates it; absent = inherit.
    highlight = _bag_val(bag, "w:highlight")
    if highlight == "none":
        props["highlight"] = None
    elif highlight:
        props["highlight"] = highlight
    vert_align = _bag_val(bag, "w:vertAlign")
    if vert_align:
        props["vert_align"] = vert_align
    vanish = on_off(bag.get("w:vanish"))
    if vanish is not None:
        props["vanish"] = vanish
    for tag, name in (("w:noProof", "no_proof"), ("w:webHidden", "web_hidden")):
        value = on_off(bag.get(tag))
        if value is not None:
            props[name] = value
    caps = on_off(bag.get("w:caps"))
    if caps is not None:
        props["caps"] = caps
    small_caps = on_off(bag.get("w:smallCaps"))
    if small_caps is not None:
        props["small_caps"] = small_caps
    rtl = on_off(bag.get("w:rtl"))
    if rtl is not None:
        props["rtl"] = rtl  # keep an explicit w:rtl="0" (clears inherited RTL)
    # Minor run typography & effects (w:rPr extras): double strike, baseline position,
    # kerning, character-width scaling, emphasis marks, the boolean text effects, a run
    # border, and fitText. Decode-only; downstream conversion handles units/borders.
    dstrike = on_off(bag.get("w:dstrike"))
    if dstrike is not None:
        props["double_strikethrough"] = dstrike
    position = num_attr(bag.get("w:position"), "w:val")
    if position is not None:
        props["position_half_points"] = position
    kern = num_attr(bag.get("w:kern"), "w:val")
    if kern is not None:
        props["kerning_half_points"] = kern
    lig_el = bag.get("w14:ligatures")
    if lig_el is not None:
        lig_val = attr(lig_el, "w14:val") or attr(lig_el, "w:val")
        if lig_val:
            props["ligatures"] = lig_val
    w = bag.get("w:w")
    if w is not None:
        # w:w/@w:val is a percentage; older producers append "%". Parse the number out.
        raw = attr(w, "w:val")
        if raw is not None:
            pct = parse_number(raw.replace("%", "", 1))
            if pct is not None and pct > 0:
                props["width_scale_pct"] = pct
    em = _bag_val(bag, "w:em")
    if em and em != "none":
        props["emphasis_mark"] = em
    outline = on_off(bag.get("w:outline"))
    if outline is not None:
        props["outline"] = outline
    shadow = on_off(bag.get("w:shadow"))
    if shadow is not None:
        props["shadow"] = shadow
    emboss = on_off(bag.get("w:emboss"))
    if emboss is not None:
        props["emboss"] = emboss
    imprint = on_off(bag.get("w:imprint"))
    if imprint is not None:
        props["imprint"] = imprint
    snap_to_grid = on_off(bag.get("w:snapToGrid"))
    if snap_to_grid is not None:
        props["snap_to_grid"] = snap_to_grid
    # w:lang - proofing language. Round-trip only; keep whichever of the
    # three attrs are present (OOXML emits w:val nearly everywhere, eastAsia/bidi for
    # CJK / complex-script documents).
    lang_el = bag.get("w:lang")
    if lang_el is not None:
        lang_val = attr(lang_el, "w:val")
        lang_ea = attr(lang_el, "w:eastAsia")
        lang_bidi = attr(lang_el, "w:bidi")
        if lang_val or lang_ea or lang_bidi:
            props["lang"] = IRLang(
                val=lang_val if lang_val else None,
                east_asia=lang_ea if lang_ea else None,
                bidi=lang_bidi if lang_bidi else None,
            )
    # w:eastAsianLayout - East-Asian run typography. Each attribute is
    # optional; schema-invalid values are dropped rather than failing the run.
    # If no attribute survives the decode the element is treated as absent.
    eal_el = bag.get("w:eastAsianLayout")
    if eal_el is not None:
        # ST_OnOff tokens: 1/true/on are true, 0/false/off are false
        # (case-insensitive); anything else leaves the attribute unset.
        def _tri(name: str) -> bool | None:
            v = attr(eal_el, name)
            if v is None:
                return None
            t = v.strip().lower()
            if t == "":
                return True  # value-less attribute reads as on
            if t in ("1", "true", "on"):
                return True
            if t in ("0", "false", "off"):
                return False
            return None

        # w:id - xsd:int with the i32 range of ST_SignedShort-compatible ids.
        eal_id = bounded_int(attr(eal_el, "w:id"), INT32_MIN, INT32_MAX)
        # w:combineBrackets - ST_CombineBrackets; keep only the known tokens.
        cb_raw = attr(eal_el, "w:combineBrackets")
        eal_brackets: str | None = None
        if cb_raw is not None:
            cb = cb_raw.strip()
            if cb in ("none", "round", "square", "angle", "curly"):
                eal_brackets = cb
        eal_combine = _tri("w:combine")
        eal_vert = _tri("w:vert")
        eal_vert_compress = _tri("w:vertCompress")
        if (
            eal_id is not None
            or eal_combine is not None
            or eal_brackets is not None
            or eal_vert is not None
            or eal_vert_compress is not None
        ):
            props["east_asian_layout"] = IREastAsianLayout(
                id=eal_id,
                combine=eal_combine,
                combine_brackets=eal_brackets,
                vert=eal_vert,
                vert_compress=eal_vert_compress,
            )
    bdr = bag.get("w:bdr")
    if bdr is not None:
        bdr_val = attr(bdr, "w:val")
        props["run_border"] = IRRawBorder(
            val="single" if bdr_val is None else bdr_val,
            size_eighth_pt=num_attr(bdr, "w:sz"),
            color=hex_color(attr(bdr, "w:color")),
        )
    fit_text = num_attr(bag.get("w:fitText"), "w:val")
    if fit_text is not None:
        props["fit_text_twips"] = fit_text
    out = IRRunProps(**props)
    if len(_RUN_PROPS_MEMO) >= _RUN_PROPS_MEMO_MAX:
        _RUN_PROPS_MEMO.clear()
    _RUN_PROPS_MEMO[sig] = out
    return out
