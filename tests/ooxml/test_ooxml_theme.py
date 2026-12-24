# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for theme1.xml decoding and colour/effects helpers."""

from __future__ import annotations

import pytest

from unified_libs.ooxml.theme import (
    EMPTY_THEME,
    Theme,
    apply_tint_shade,
    outline_width_emu,
    parse_theme_xml,
    theme_color,
    theme_font,
)
from unified_libs.xml import XmlError
from unified_libs.xml.model import XmlNode

THEME_XML = (
    '<?xml version="1.0"?>\n'
    '<a:theme xmlns:a="urn">\n'
    "  <a:themeElements>\n"
    "    <a:fontScheme>\n"
    '      <a:majorFont><a:latin typeface="Calibri Light"/>'
    '<a:ea typeface="Yu Gothic Light"/>'
    '<a:cs typeface="Times New Roman"/></a:majorFont>\n'
    '      <a:minorFont><a:latin typeface="Calibri"/>'
    '<a:ea typeface="Yu Gothic"/><a:cs typeface="Arial"/></a:minorFont>\n'
    "    </a:fontScheme>\n"
    "    <a:clrScheme>\n"
    '      <a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1>\n'
    '      <a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>\n'
    '      <a:dk2><a:srgbClr val="44546A"/></a:dk2>\n'
    '      <a:accent1><a:srgbClr val="4472C4"/></a:accent1>\n'
    '      <a:hlink><a:srgbClr val="0563C1"/></a:hlink>\n'
    "    </a:clrScheme>\n"
    "  </a:themeElements>\n"
    "</a:theme>"
)


def test_extracts_major_and_minor_latin_typefaces() -> None:
    t = parse_theme_xml(THEME_XML)
    assert t.major_latin == "Calibri Light"
    assert t.minor_latin == "Calibri"


def test_extracts_east_asian_and_complex_script_typefaces() -> None:
    t = parse_theme_xml(THEME_XML)
    assert t.major_east_asia == "Yu Gothic Light"
    assert t.minor_east_asia == "Yu Gothic"
    assert t.major_complex_script == "Times New Roman"
    assert t.minor_complex_script == "Arial"


def test_extracts_srgb_scheme_colors_by_slot_name() -> None:
    t = parse_theme_xml(THEME_XML)
    assert t.colors.get("dk2") == "44546A"
    assert t.colors.get("accent1") == "4472C4"


def test_falls_back_to_sys_clr_last_clr_when_there_is_no_srgb_clr() -> None:
    t = parse_theme_xml(THEME_XML)
    assert t.colors.get("dk1") == "000000"
    assert t.colors.get("lt1") == "FFFFFF"


def test_returns_an_empty_theme_when_theme_elements_is_missing() -> None:
    t = parse_theme_xml('<a:theme xmlns:a="urn"></a:theme>')
    assert t.major_latin is None
    assert t.minor_latin is None
    assert len(t.colors) == 0


def test_ignores_an_empty_typeface() -> None:
    t = parse_theme_xml(
        '<a:theme xmlns:a="urn"><a:themeElements><a:fontScheme>'
        '<a:majorFont><a:latin typeface=""/></a:majorFont>'
        "</a:fontScheme></a:themeElements></a:theme>"
    )
    assert t.major_latin is None


def test_parses_line_style_widths_and_filters_invalid_values() -> None:
    t = parse_theme_xml(
        '<a:theme xmlns:a="urn"><a:themeElements><a:fmtScheme><a:lnStyleLst>'
        '<a:ln w="9525"/><a:ln w="-1"/><a:ln/><a:other w="1"/>'
        "</a:lnStyleLst></a:fmtScheme></a:themeElements></a:theme>"
    )
    assert t.line_widths_emu == (9525.0, None, None)


def test_malformed_theme_xml_surfaces_a_parse_error() -> None:
    with pytest.raises(XmlError):
        parse_theme_xml("<a:theme>")


def test_deep_malformed_theme_xml_raises_xml_error_not_recursion_error() -> None:
    deep = (
        '<a:theme xmlns:a="urn"><!-- force the strict reader -->'
        + "<a:x>" * 1500
    )
    with pytest.raises(XmlError):
        parse_theme_xml(deep)


THEME = parse_theme_xml(THEME_XML)


def test_resolves_an_aliased_name_to_the_underlying_scheme_slot() -> None:
    assert theme_color(THEME, "text1") == "000000"
    assert theme_color(THEME, "background1") == "FFFFFF"
    assert theme_color(THEME, "hyperlink") == "0563C1"


def test_resolves_a_direct_non_aliased_slot_name() -> None:
    assert theme_color(THEME, "accent1") == "4472C4"


def test_returns_absent_for_an_unknown_slot() -> None:
    assert theme_color(THEME, "accent6") is None


def test_maps_major_hansi_ascii_slots_to_the_major_latin_typeface() -> None:
    assert theme_font(THEME, "majorHAnsi") == "Calibri Light"
    assert theme_font(THEME, "majorAscii") == "Calibri Light"


def test_maps_minor_hansi_ascii_slots_to_the_minor_latin_typeface() -> None:
    assert theme_font(THEME, "minorHAnsi") == "Calibri"


def test_maps_eastasia_and_bidi_slots_to_their_own_theme_faces() -> None:
    assert theme_font(THEME, "majorEastAsia") == "Yu Gothic Light"
    assert theme_font(THEME, "minorEastAsia") == "Yu Gothic"
    assert theme_font(THEME, "majorBidi") == "Times New Roman"
    assert theme_font(THEME, "minorBidi") == "Arial"


def test_returns_absent_for_a_non_major_minor_slot() -> None:
    assert theme_font(THEME, "somethingElse") is None


def test_returns_absent_for_unknown_or_missing_major_minor_suffixes() -> None:
    assert theme_font(THEME, "major") is None
    assert theme_font(THEME, "minorUnknown") is None
    assert theme_font(THEME, "majorEastAsiaExtra") is None
    assert theme_font(THEME, "minorAscii") == "Calibri"


def test_ignores_malformed_theme_colors_and_falls_back_from_an_empty_srgb_value() -> None:
    theme = parse_theme_xml(
        '<a:theme xmlns:a="urn"><a:themeElements><a:clrScheme>'
        '<a:accent1><a:srgbClr val="nothex"/></a:accent1>'
        '<a:accent2><a:srgbClr val=""/><a:sysClr val="window" lastClr="AABBCC"/></a:accent2>'
        '<a:accent3><a:srgbClr val="112233"/><a:sysClr lastClr="FFFFFF"/></a:accent3>'
        '<a:accent4><a:sysClr val="window" lastClr="xyz"/></a:accent4>'
        "</a:clrScheme></a:themeElements></a:theme>"
    )
    assert "accent1" not in theme.colors
    assert theme.colors.get("accent2") == "AABBCC"
    assert theme.colors.get("accent3") == "112233"
    assert "accent4" not in theme.colors


def test_is_an_empty_color_less_theme() -> None:
    assert EMPTY_THEME.major_latin is None
    assert len(EMPTY_THEME.colors) == 0
    assert EMPTY_THEME == Theme()


def test_outline_width_emu_accepts_only_the_schema_range() -> None:
    assert outline_width_emu(None) is None
    assert outline_width_emu(XmlNode("a:ln", {}, ())) is None
    assert outline_width_emu(XmlNode("a:ln", {"w": "9525"}, ())) == 9525.0
    assert outline_width_emu(XmlNode("a:ln", {"w": "0"}, ())) == 0.0
    assert outline_width_emu(XmlNode("a:ln", {"w": "20116800"}, ())) == 20116800.0
    assert outline_width_emu(XmlNode("a:ln", {"w": "20116801"}, ())) is None
    assert outline_width_emu(XmlNode("a:ln", {"w": "-1"}, ())) is None
    assert outline_width_emu(XmlNode("a:ln", {"w": "abc"}, ())) is None


def test_apply_tint_shade_applies_tint_and_shade() -> None:
    assert apply_tint_shade("4472C4", tint="80") == "a1b8e1"
    assert apply_tint_shade("4472C4", shade="80") == "223962"
    assert apply_tint_shade("000000", tint="80") == "7f7f7f"
    assert apply_tint_shade("FFFFFF", shade="80") == "808080"
    assert apply_tint_shade("AABBCC") == "aabbcc"


def test_apply_tint_shade_handles_extreme_byte_values() -> None:
    assert apply_tint_shade("4472C4", tint="FF") == "4472c4"
    assert apply_tint_shade("4472C4", tint="00") == "ffffff"
    assert apply_tint_shade("4472C4", shade="00") == "000000"
    assert apply_tint_shade("4472C4", shade="FF") == "4472c4"


def test_apply_tint_shade_prefers_tint_and_ignores_invalid_bytes() -> None:
    assert apply_tint_shade("4472C4", tint="80", shade="80") == "a1b8e1"
    assert apply_tint_shade("4472C4", tint="xyz", shade="80") == "223962"
    assert apply_tint_shade("4472C4", tint="xyz", shade="") == "4472c4"
    assert apply_tint_shade("zzzzzz", tint="80") == "zzzzzz"
