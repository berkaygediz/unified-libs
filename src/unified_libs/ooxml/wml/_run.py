# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Run-property and content-control IR records."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..missing import MISSING, MissingType
from ._common import IREastAsianLayout, IRLang, IRRawBorder, IRSymbol

__all__ = [
    "IRRunProps",
    "IRSdtListItem",
    "IRSdtProps",
    "IRSdtStateSymbol",
]


@dataclass(frozen=True, slots=True)
class IRRunProps:
    """Run formatting decoded from a ``w:rPr`` bag.

    Every field is ``None`` (or a missing sentinel for the tri-state fields)
    when the source does not state the property.
    """

    # w:rStyle reference - recorded raw, resolved by a style resolver.
    style_id: str | None = None
    # w:rPr/w:rPrChange - the format revision this run carries, kept VERBATIM
    # (serialized with entity encoding) rather than decoded: it holds the
    # PREVIOUS rPr, which OOXML writes with only the properties it changed, so
    # decoding it would mean inventing the rest. Round-trip-only, like
    # suppress_auto_hyphens on the paragraph side.
    run_change_xml: str | None = None
    bold: bool | None = None
    italic: bool | None = None
    underline: bool | None = None
    # Raw w:u/@w:val ("single", "double", "dotted", "dash", "wave", …) when the
    # underline is on and not a plain single line.
    underline_style: str | None = None
    # Raw w:u/@w:color: hex without '#' ("FF0000") or "auto".
    underline_color: str | None = None
    # w:u/@w:themeColor - theme color slot for the underline ("accent1", …).
    underline_color_theme: str | None = None
    strikethrough: bool | None = None
    # Raw w:color value: hex without '#' ("FF0000") or "auto".
    color: str | None = None
    # w:sz - half-points.
    size_half_points: float | None = None
    # w:szCs - complex-script half-points; absent on the source = OOXML uses w:sz.
    sz_cs_half_points: float | None = None
    # w:bCs w:iCs - complex-script bold/italic.
    b_cs: bool | None = None
    i_cs: bool | None = None
    # w:spacing w:val - character tracking (inter-glyph spacing) in twips
    # (twentieths of a point); negative = condensed.
    letter_spacing_twips: float | None = None
    # w:rFonts w:ascii.
    font_ascii: str | None = None
    # w:rFonts w:asciiTheme - theme font slot ("minorHAnsi", "majorHAnsi", …).
    font_theme_ascii: str | None = None
    # w:rFonts w:hAnsi / w:hAnsiTheme - high-ANSI (Latin) slot.
    font_h_ansi: str | None = None
    font_theme_h_ansi: str | None = None
    # w:rFonts w:cs / w:cstheme - complex-script slot.
    font_cs: str | None = None
    font_theme_cs: str | None = None
    # w:rFonts w:eastAsia / w:eastAsiaTheme - East-Asian (CJK) slot.
    font_east_asia: str | None = None
    font_theme_east_asia: str | None = None
    # w:color w:themeColor - theme color slot ("accent1", "text1", …).
    color_theme: str | None = None
    # w:color w:themeTint - hex byte ("00".."FF"); lightens toward white.
    color_theme_tint: str | None = None
    # w:color w:themeShade - hex byte ("00".."FF"); darkens toward black.
    color_theme_shade: str | None = None
    # w:highlight w:val - named highlight color ("yellow", "green", …), tri-state
    # a color name, None for an explicit w:val="none" (clears a highlight
    # inherited from a character style), or MISSING (inherit). The None flows
    # through merge_run/merge_props to override an inherited color.
    highlight: str | None | MissingType = MISSING
    # w:vertAlign w:val - "superscript" | "subscript" | "baseline".
    vert_align: str | None = None
    # w:vanish - hidden text (OOXML shows it only with ¶ marks on).
    vanish: bool | None = None
    no_proof: bool | None = None
    web_hidden: bool | None = None
    # w:caps - all-caps display toggle.
    caps: bool | None = None
    # w:smallCaps - small-capitals display toggle.
    small_caps: bool | None = None
    # w:rtl - explicit right-to-left run direction.
    rtl: bool | None = None
    # w:dstrike - double strikethrough.
    double_strikethrough: bool | None = None
    # w:position/@w:val - signed baseline raise/lower in half-points (+ raises).
    position_half_points: float | None = None
    # w:kern/@w:val - kerning min font size in half-points.
    kerning_half_points: float | None = None
    # w14:ligatures/@w14:val - OpenType ligature mode ("none", "standard", "all", …).
    ligatures: str | None = None
    # w:w/@w:val - character width scaling as a percentage (1..600).
    width_scale_pct: float | None = None
    # w:em/@w:val - emphasis-mark style ("dot", "comma", "circle", "underDot", "none").
    emphasis_mark: str | None = None
    # w:outline - outlined text effect.
    outline: bool | None = None
    # w:shadow - drop-shadow text effect.
    shadow: bool | None = None
    # w:emboss - embossed text effect.
    emboss: bool | None = None
    # w:imprint - imprinted/engraved text effect.
    imprint: bool | None = None
    # w:snapToGrid - snap glyph advances to the document grid
    # (OOXML default ON; explicit "0" = off).
    snap_to_grid: bool | None = None
    # w:lang - proofing language (@w:val/@w:eastAsia/@w:bidi); at least one attr present.
    lang: IRLang | None = None
    # w:eastAsianLayout - East-Asian run typography; at most five attrs
    # (@w:id/@w:combine/@w:combineBrackets/@w:vert/@w:vertCompress).
    east_asian_layout: IREastAsianLayout | None = None
    # w:bdr - raw run border.
    run_border: IRRawBorder | None = None
    # w:fitText/@w:val - fit-text target width in twips.
    fit_text_twips: float | None = None
    # w:sym - a symbol-font glyph: the font name + the hex code point OOXML stores.
    symbol: IRSymbol | None = None
    # Hyperlink membership (set on runs inside a w:hyperlink). Resolved
    # downstream to a URL: relId via the part's rels (external target), or
    # anchor for an in-document bookmark (kept as "#name").
    link_rel_id: str | None = None
    link_anchor: str | None = None
    # w:footnoteReference w:id - this run is a footnote marker.
    footnote_id: str | None = None
    # w:endnoteReference w:id - this run is an endnote marker.
    endnote_id: str | None = None


@dataclass(frozen=True, slots=True)
class IRSdtListItem:
    """One choice in a dropdown or combo-box content control."""

    display: str
    value: str


@dataclass(frozen=True, slots=True)
class IRSdtStateSymbol:
    """Checked or unchecked glyph (font and code point) for a checkbox control."""

    font: str
    val: str


@dataclass(frozen=True, slots=True)
class IRSdtProps:
    """Properties of a structured document tag (content control).

    Runs inside the control carry the control ancestry in ``sdt_path``.
    """

    type: Literal["richText", "plainText", "checkbox", "dropDown", "comboBox", "date"]
    alias: str | None = None
    tag: str | None = None
    # w:showingPlcHdr - the content is currently the gray placeholder.
    placeholder: bool | None = None
    list_items: tuple[IRSdtListItem, ...] | None = None
    date_format: str | None = None
    checked: bool | None = None
    # w14:checkedState / w14:uncheckedState - the checked/unchecked glyph
    # (font + UPPER-CASE hex code point). Preserved so the checkbox
    # round-trips its marks.
    checked_symbol: IRSdtStateSymbol | None = None
    unchecked_symbol: IRSdtStateSymbol | None = None
    lock_content: bool | None = None
    lock_control: bool | None = None
