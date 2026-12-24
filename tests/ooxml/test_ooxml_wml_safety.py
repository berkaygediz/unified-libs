# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Regression tests for WML numeric, nesting, colour and resolver safety."""

from __future__ import annotations

import pytest

from unified_libs.ooxml import EMPTY_THEME, MISSING
from unified_libs.ooxml.wml import (
    IRBorders,
    IRDocGrid,
    IREastAsianLayout,
    IRLineNumbering,
    IRParaListRef,
    IRParaProps,
    IRRawBorder,
    IRRunProps,
    _style_resolver,
    create_style_resolver,
    decode_borders,
    decode_doc_grid,
    decode_line_numbering,
    decode_para_props,
    decode_run_props,
    decode_shd_fill,
    parse_numbering_xml,
    parse_styles_xml,
)
from unified_libs.ooxml.wml._props_util import _bag_sig
from unified_libs.ooxml.wml._style_resolver import _MAX_CHAIN_DEPTH, _chain_of
from unified_libs.ooxml.wml.xmlparse import parse_wml_xml
from unified_libs.xml.model import XmlNode

W = 'xmlns:w="urn"'
HUGE = "9" * 5000


def _node(xml: str) -> XmlNode:
    return parse_wml_xml(xml, "test.xml")[0]


def _rpr(inner: str) -> XmlNode:
    return _node(f"<w:rPr {W}>{inner}</w:rPr>")


def _ppr(inner: str) -> XmlNode:
    return _node(f"<w:pPr {W}>{inner}</w:pPr>")


def test_east_asian_layout_id_validation_is_total() -> None:
    huge = decode_run_props(
        _rpr(f'<w:eastAsianLayout w:id="{HUGE}" w:combine="1"/>')
    )
    assert huge.east_asian_layout == IREastAsianLayout(combine=True)
    for bad in (
        HUGE,
        "١٢٣",
        "1.5",
        "1e2",
        "0x10",
        "2147483648",
        "-2147483649",
    ):
        props = decode_run_props(
            _rpr(
                f'<w:eastAsianLayout w:id="{bad}" '
                'w:combineBrackets="round"/>'
            )
        )
        assert props.east_asian_layout == IREastAsianLayout(
            combine_brackets="round"
        )
    assert decode_run_props(
        _rpr('<w:eastAsianLayout w:id="+7"/>')
    ).east_asian_layout == IREastAsianLayout(id=7)
    assert decode_run_props(
        _rpr('<w:eastAsianLayout w:id="-2147483648"/>')
    ).east_asian_layout == IREastAsianLayout(id=-(2**31))
    assert decode_run_props(
        _rpr('<w:eastAsianLayout w:id="2147483647"/>')
    ).east_asian_layout == IREastAsianLayout(id=2**31 - 1)


def test_shading_percent_rejects_unicode_huge_and_out_of_range() -> None:
    assert (
        decode_shd_fill(
            _node(
                f'<w:shd {W} w:val="pct{HUGE}" w:fill="auto" '
                'w:color="112233"/>'
            )
        )
        == "#112233"
    )
    assert (
        decode_shd_fill(
            _node(
                f'<w:shd {W} w:val="pct{HUGE}" w:fill="auto" w:color="auto"/>'
            )
        )
        is None
    )
    assert (
        decode_shd_fill(
            _node(
                f'<w:shd {W} w:val="pct١٠" w:fill="auto" w:color="112233"/>'
            )
        )
        == "#112233"
    )
    assert (
        decode_shd_fill(
            _node(
                f'<w:shd {W} w:val="pct١٠" w:fill="auto" w:color="auto"/>'
            )
        )
        is None
    )
    # pct101 is outside the schema range: do not clamp; fall back to the fill.
    assert (
        decode_shd_fill(
            _node(
                f'<w:shd {W} w:val="pct101" w:fill="FFFFFF" w:color="000000"/>'
            )
        )
        == "#ffffff"
    )
    assert (
        decode_shd_fill(
            _node(
                f'<w:shd {W} w:val="pct100" w:fill="FFFFFF" w:color="000000"/>'
            )
        )
        == "#000000"
    )
    assert (
        decode_shd_fill(
            _node(
                f'<w:shd {W} w:val="pct50" w:fill="FFFFFF" w:color="000000"/>'
            )
        )
        == "#808080"
    )


def test_para_ilvl_and_outline_level_validation() -> None:
    valid = decode_para_props(
        _ppr(
            '<w:numPr><w:numId w:val="3"/><w:ilvl w:val="8"/></w:numPr>'
        ),
        None,
    )
    assert valid.list == IRParaListRef(num_id="3", level=8)
    for bad in (
        "2.5",
        "1e2",
        "9",
        "-1",
        HUGE,
        "١",
    ):
        props = decode_para_props(
            _ppr(
                f'<w:numPr><w:numId w:val="3"/>'
                f'<w:ilvl w:val="{bad}"/></w:numPr>'
            ),
            None,
        )
        assert props.list == IRParaListRef(num_id="3", level=0)
        bare = decode_para_props(
            _ppr(f'<w:numPr><w:ilvl w:val="{bad}"/></w:numPr>'), None
        )
        # A bare invalid level must not create a partial list reference.
        assert bare.list is MISSING
    for bad in ("2.5", "1e1", "9", "-1", HUGE):
        assert (
            decode_para_props(
                _ppr(f'<w:outlineLvl w:val="{bad}"/>'), None
            ).outline_level
            is None
        )
    assert (
        decode_para_props(
            _ppr('<w:outlineLvl w:val="8"/>'), None
        ).outline_level
        == 8
    )
    assert (
        decode_para_props(
            _ppr('<w:outlineLvl w:val="0"/>'), None
        ).outline_level
        == 0
    )


def test_section_and_numbering_integer_attributes_are_bounded() -> None:
    assert decode_line_numbering(
        _node(
            f'<w:lnNumType {W} w:countBy="1.5" w:start="1e2" '
            'w:restart="continuous"/>'
        )
    ) == IRLineNumbering(restart="continuous")
    assert decode_line_numbering(
        _node(
            f'<w:lnNumType {W} w:countBy="{HUGE}" w:start="-1"/>'
        )
    ) == IRLineNumbering()
    assert decode_line_numbering(
        _node(f'<w:lnNumType {W} w:countBy="2" w:start="3"/>')
    ) == IRLineNumbering(count_by=2, start=3)
    assert decode_doc_grid(
        _node(f'<w:docGrid {W} w:linePitch="1.5"/>')
    ) is None
    assert decode_doc_grid(
        _node(f'<w:docGrid {W} w:charSpace="1e2"/>')
    ) is None
    assert decode_doc_grid(
        _node(f'<w:docGrid {W} w:linePitch="{HUGE}"/>')
    ) is None
    assert decode_doc_grid(
        _node(f'<w:docGrid {W} w:linePitch="360" w:charSpace="20"/>')
    ) == IRDocGrid(
        type="default",
        line_pitch_twips=360.0,
        char_space_twips=20.0,
        present=True,
    )

    section = decode_para_props(
        _ppr(
            '<w:sectPr>'
            '<w:cols w:num="2.5"/>'
            '<w:pgNumType w:start="1e2" w:fmt="decimal"/>'
            '<w:pgBorders><w:top w:color="nothex"/>'
            '<w:bottom w:color="auto"/></w:pgBorders>'
            '</w:sectPr>'
        ),
        None,
    )
    assert section.section_columns is None
    assert section.section_page_number_start is None
    assert section.section_page_number_format == "decimal"
    assert section.section_page_number_set is True
    assert section.section_pg_borders is not None
    assert section.section_pg_borders.top is not None
    assert section.section_pg_borders.top.color is None
    assert section.section_pg_borders.bottom is not None
    assert section.section_pg_borders.bottom.color == "auto"

    huge_cols = decode_para_props(
        _ppr(
            f'<w:sectPr><w:cols w:num="{HUGE}"/></w:sectPr>'
        ),
        None,
    )
    assert huge_cols.section_columns is None

    numbering = parse_numbering_xml(
        f'<w:numbering {W}>'
        '<w:abstractNum w:abstractNumId="0">'
        '<w:lvl w:ilvl="0"><w:start w:val="1.5"/>'
        '<w:lvlRestart w:val="1e2"/></w:lvl>'
        '<w:lvl w:ilvl="1.5"><w:lvlText w:val="bad"/></w:lvl>'
        f'<w:lvl w:ilvl="{HUGE}"><w:lvlText w:val="bad"/></w:lvl>'
        '<w:lvl w:ilvl="2"><w:start w:val="4"/>'
        '<w:lvlRestart w:val="0"/></w:lvl>'
        '</w:abstractNum>'
        '<w:num w:numId="1"><w:abstractNumId w:val="0"/>'
        '<w:lvlOverride w:ilvl="1.5"><w:lvl w:ilvl="1"/></w:lvlOverride>'
        '<w:lvlOverride w:ilvl="9">'
        f'<w:startOverride w:val="{HUGE}"/></w:lvlOverride>'
        '<w:lvlOverride w:ilvl="0">'
        '<w:startOverride w:val="1e2"/></w:lvlOverride>'
        '<w:lvlOverride w:ilvl="2">'
        '<w:startOverride w:val="7"/></w:lvlOverride>'
        '</w:num>'
        '</w:numbering>'
    )
    definition = numbering["1"]
    assert len(definition.levels) == 3
    assert definition.levels[0] is not None
    assert definition.levels[0].start == 1
    assert definition.levels[0].restart is None
    assert definition.levels[1] is None
    assert definition.levels[2] is not None
    assert definition.levels[2].start == 7
    assert definition.levels[2].restart == 0
    assert definition.start_overrides == ((2, 7),)


def test_styles_band_sizes_validate_integers() -> None:
    data = parse_styles_xml(
        f"<w:styles {W}>"
        '<w:style w:type="table" w:styleId="T"><w:tblPr>'
        '<w:tblStyleRowBandSize w:val="1.5"/>'
        '<w:tblStyleColBandSize w:val="1e2"/>'
        '</w:tblPr></w:style>'
        '<w:style w:type="table" w:styleId="U"><w:tblPr>'
        f'<w:tblStyleRowBandSize w:val="{HUGE}"/>'
        '<w:tblStyleColBandSize w:val="3"/>'
        '</w:tblPr></w:style>'
        '</w:styles>',
        None,
    )
    assert data.styles["T"].row_band_size is None
    assert data.styles["T"].col_band_size is None
    assert data.styles["U"].row_band_size is None
    assert data.styles["U"].col_band_size == 3


def test_hex_colours_and_shading_fill_are_validated() -> None:
    props = decode_run_props(
        _rpr(
            '<w:color w:val="nothex"/>'
            '<w:u w:val="double" w:color="#FF0000"/>'
            '<w:bdr w:val="single" w:color="GGGGGG"/>'
        )
    )
    assert props.color is None
    assert props.underline_style == "double"
    assert props.underline_color is None
    assert props.run_border is not None and props.run_border.color is None

    auto = decode_run_props(
        _rpr(
            '<w:color w:val="auto"/>'
            '<w:u w:val="single" w:color="auto"/>'
            '<w:bdr w:color="auto"/>'
        )
    )
    assert auto.color == "auto"
    assert auto.underline_color == "auto"
    assert auto.run_border is not None and auto.run_border.color == "auto"
    assert decode_run_props(_rpr('<w:color w:val="abc"/>')).color == "abc"
    assert decode_run_props(_rpr('<w:color w:val="FFFF"/>')).color is None

    borders = decode_borders(
        _node(
            f"<w:borders {W}>"
            '<w:top w:color="nothex"/>'
            '<w:left w:color="auto"/>'
            "</w:borders>"
        )
    )
    assert borders == IRBorders(
        top=IRRawBorder(val="single", color=None),
        left=IRRawBorder(val="single", color="auto"),
    )
    para = decode_para_props(
        _ppr(
            '<w:pBdr><w:top w:color="nothex"/>'
            '<w:left w:color="AABBCC"/></w:pBdr>'
        ),
        None,
    )
    assert para.borders is not None
    assert para.borders.top is not None and para.borders.top.color is None
    assert (
        para.borders.left is not None and para.borders.left.color == "AABBCC"
    )

    assert decode_shd_fill(_node(f'<w:shd {W} w:fill="nothex"/>')) is None
    assert decode_shd_fill(_node(f'<w:shd {W} w:fill="12345G"/>')) is None
    assert (
        decode_shd_fill(
            _node(f'<w:shd {W} w:val="clear" w:fill="auto" w:color="nothex"/>')
        )
        is None
    )
    assert (
        decode_shd_fill(
            _node(
                f'<w:shd {W} w:val="solid" w:fill="auto" w:color="GGGGGG"/>'
            )
        )
        is None
    )
    assert (
        decode_shd_fill(
            _node(
                f'<w:shd {W} w:val="solid" w:fill="auto" w:color="ABCDEF"/>'
            )
        )
        == "#abcdef"
    )
    assert decode_shd_fill(_node(f'<w:shd {W} w:fill="ABC"/>')) == "#abc"
    assert (
        decode_shd_fill(_node(f'<w:shd {W} w:fill="１２３４５６"/>')) is None
    )


def test_bag_sig_and_props_decoders_handle_deep_nodes_iteratively() -> None:
    child = XmlNode("w:x", {}, ())
    for _ in range(1500):
        child = XmlNode("w:x", {}, (child,))
    rpr = XmlNode("w:rPr", {"xmlns:w": "urn"}, (child,))
    sig = _bag_sig(rpr)
    assert len(sig) > 1500
    assert hash(sig) == hash(sig)
    assert decode_run_props(rpr) == IRRunProps()
    ppr = XmlNode("w:pPr", {"xmlns:w": "urn"}, (child,))
    assert decode_para_props(ppr, None) == IRParaProps()


def test_style_layer_cache_key_handles_pipe_in_style_ids() -> None:
    data = parse_styles_xml(
        f"<w:styles {W}>"
        '<w:style w:type="paragraph" w:styleId="a|b">'
        "<w:rPr><w:b/></w:rPr></w:style>"
        '<w:style w:type="paragraph" w:styleId="a">'
        "<w:rPr><w:i/></w:rPr></w:style>"
        '<w:style w:type="character" w:styleId="c">'
        '<w:rPr><w:color w:val="FF0000"/></w:rPr></w:style>'
        '<w:style w:type="character" w:styleId="b|c">'
        '<w:rPr><w:color w:val="00FF00"/></w:rPr></w:style>'
        "</w:styles>",
        None,
    )
    resolver = create_style_resolver(data, EMPTY_THEME)
    first = resolver.run("a|b", IRRunProps(style_id="c"))
    second = resolver.run("a", IRRunProps(style_id="b|c"))
    assert first.bold is True and first.color == "FF0000"
    assert second.italic is True and second.color == "00FF00"
    assert first != second


def test_long_based_on_chain_is_iterative_and_capped() -> None:
    count = 600
    parts = [f"<w:styles {W}>"]
    for i in range(count):
        based_on = f'<w:basedOn w:val="S{i - 1}"/>' if i else ""
        parts.append(
            f'<w:style w:type="paragraph" w:styleId="S{i}">'
            f"{based_on}<w:rPr><w:i/></w:rPr></w:style>"
        )
    parts.append("</w:styles>")
    data = parse_styles_xml("".join(parts), None)
    chain = _chain_of(data, f"S{count - 1}")
    assert len(chain) == _MAX_CHAIN_DEPTH
    assert chain[0].id == f"S{count - _MAX_CHAIN_DEPTH}"
    assert chain[-1].id == f"S{count - 1}"
    resolver = create_style_resolver(data, EMPTY_THEME)
    assert resolver.run(f"S{count - 1}", IRRunProps()).italic is True


def test_style_result_caches_clear_on_overflow_and_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(_style_resolver, "_RUN_RESULT_CACHE_MAX", 2)
    monkeypatch.setattr(_style_resolver, "_PARA_RESULT_CACHE_MAX", 2)
    monkeypatch.setattr(_style_resolver, "_LAYER_CACHE_MAX", 2)
    data = parse_styles_xml(f"<w:styles {W}/>", None)
    resolver = create_style_resolver(data, EMPTY_THEME)
    for i in range(4):
        out = resolver.run(None, IRRunProps(font_ascii=f"F{i}"))
        assert out.font_ascii == f"F{i}"
    assert len(resolver._run_result_cache) <= 2
    for i in range(4):
        out_para = resolver.para(IRParaProps(indent_left_twips=float(i)))
        assert out_para.indent_left_twips == float(i)
    assert len(resolver._para_result_cache) <= 2
    for i in range(4):
        resolver.run(f"P{i}", IRRunProps(style_id=f"R{i}"))
    assert len(resolver._layer_cache) <= 2
    fallback = resolver.run("MissingStyle", IRRunProps(bold=True))
    assert fallback.bold is True
