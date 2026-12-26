# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for legacy symbol-font Unicode mapping and w14:ligatures decoding."""

from __future__ import annotations

import pytest

from unified_libs.ooxml import (
    RPR_ORDER,
    SYMBOL_FONT_NAMES,
    decode_run_props,
    decode_symbol_codepoint,
    decode_symbol_text,
    is_symbol_font,
    merge_run,
    order_children,
    parse_wml_xml,
)


def test_symbol_font_identification_and_pua_8bit_equivalence() -> None:
    assert {"symbol", "wingdings", "wingdings 2", "wingdings 3", "webdings"} <= SYMBOL_FONT_NAMES
    assert is_symbol_font("Symbol") is True
    assert is_symbol_font("Wingdings, sans-serif") is True
    assert is_symbol_font("Wingdings 2") is True
    assert is_symbol_font("Wingdings 3") is True
    assert is_symbol_font("Webdings") is True
    assert is_symbol_font("Calibri") is False
    assert is_symbol_font(None) is False

    # Symbol: bullet, alpha, omega, sum, <=, ->
    assert decode_symbol_codepoint("Symbol", 0xF0B7) == "\u2022"
    assert decode_symbol_codepoint("Symbol", 0xB7) == "\u2022"
    assert decode_symbol_codepoint("Symbol", 0xF061) == "\u03B1"
    assert decode_symbol_codepoint("Symbol", 0x61) == "\u03B1"
    assert decode_symbol_codepoint("Symbol", 0xF057) == "\u03A9"
    assert decode_symbol_codepoint("Symbol", 0xF0E5) == "\u2211"
    assert decode_symbol_codepoint("Symbol", 0xF0A3) == "\u2264"
    assert decode_symbol_codepoint("Symbol", 0xF0AE) == "\u2192"

    # Wingdings: smiley, check, cross, square bullet, right arrow
    assert decode_symbol_codepoint("Wingdings", 0xF04A) == "\u263A"
    assert decode_symbol_codepoint("Wingdings", 0xF0FC) == "\u2714"
    assert decode_symbol_codepoint("Wingdings", 0xF0FB) == "\u2717"
    assert decode_symbol_codepoint("Wingdings", 0xF0A7) == "\u25AA"
    assert decode_symbol_codepoint("Wingdings", 0xF0E0) == "\u2192"

    # Wingdings 2 & 3 & Webdings
    assert decode_symbol_codepoint("Wingdings 2", 0xF050) == "\u2713"
    assert decode_symbol_codepoint("Wingdings 2", 0xF06A) == "\u2460"
    assert decode_symbol_codepoint("Wingdings 3", 0xF022) == "\u2192"
    assert decode_symbol_codepoint("Webdings", 0xF069) == "\u2139"
    assert decode_symbol_codepoint("Webdings", 0xF061) == "\u2714"


def test_decode_symbol_text_preserves_unmapped_and_regular_fonts() -> None:
    assert decode_symbol_text("Symbol", "\uf061+\uf062=\uf067") == "α+β=γ"
    assert decode_symbol_text("Calibri", "alpha") == "alpha"
    assert decode_symbol_text("Wingdings", "") == ""


@pytest.mark.parametrize("lig_val", ["none", "standard", "contextual", "all", "standardContextual"])
def test_decode_and_merge_w14_ligatures(lig_val: str) -> None:
    xml = (
        '<w:rPr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml">'
        '<w:kern w:val="24"/>'
        f'<w14:ligatures w14:val="{lig_val}"/>'
        "</w:rPr>"
    )
    node = parse_wml_xml(xml, "test.xml")[0]
    props = decode_run_props(node)
    assert props.kerning_half_points == 24.0
    assert props.ligatures == lig_val

    base = decode_run_props(
        parse_wml_xml(
            '<w:rPr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:b/>"
            "</w:rPr>",
            "test.xml",
        )[0]
    )
    merged = merge_run(base, props)
    assert merged.bold is True
    assert merged.ligatures == lig_val


def test_rpr_schema_order_places_w14_ligatures_before_rpr_change() -> None:
    assert "w14:ligatures" in RPR_ORDER
    ordered = order_children(
        ['<w:rPrChange/>', '<w14:ligatures w14:val="standard"/>', '<w:kern w:val="24"/>'],
        RPR_ORDER,
    )
    assert ordered == [
        '<w:kern w:val="24"/>',
        '<w14:ligatures w14:val="standard"/>',
        '<w:rPrChange/>',
    ]
