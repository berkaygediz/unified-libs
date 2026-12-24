# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""WordprocessingML IR, sentinels, decoders and parsing helpers."""

from __future__ import annotations

import dataclasses
import inspect
import typing
from dataclasses import FrozenInstanceError

import pytest

import unified_libs.ooxml as ooxml
from unified_libs.math.math_ast import MathRow
from unified_libs.ooxml import (
    EMPTY_THEME,
    MISSING,
    MissingType,
    PathClose,
    PathCubicBezierTo,
    PathLineTo,
    PathMoveTo,
    ShapePath,
    Theme,
    TwipsBox,
    is_missing,
)
from unified_libs.ooxml.shapes import ShapePath as LibraryShapePath
from unified_libs.ooxml.wml import (
    EMPTY_NUMBERING,
    EMPTY_STYLES,
    BandRefs,
    BookmarkMarker,
    BorderSources,
    CellPosition,
    CommentMarker,
    IRAnchorFloat,
    IRBlock,
    IRBorders,
    IRCellMargin,
    IRColumnEntry,
    IRColumns,
    IRCrop,
    IRDocGrid,
    IRDocument,
    IREastAsianLayout,
    IRInline,
    IRInlineBreak,
    IRInlineImage,
    IRInlineMath,
    IRInlinePict,
    IRInlineRuby,
    IRInlineRun,
    IRInlineShape,
    IRLang,
    IRLineNumbering,
    IRListDefinition,
    IRListLevel,
    IRMath,
    IRPageBorderEdge,
    IRPageBorders,
    IRParaBorders,
    IRParagraph,
    IRParaListRef,
    IRParaProps,
    IRPreferredWidthAbs,
    IRPreferredWidthPct,
    IRRawBorder,
    IRRunProps,
    IRSdtListItem,
    IRSdtProps,
    IRSdtStateSymbol,
    IRSection,
    IRSectionPgSize,
    IRShapeChild,
    IRShapeFillNone,
    IRShapeFillSolid,
    IRShapeGroup,
    IRShapeStrokeNone,
    IRShapeStrokeSolid,
    IRSymbol,
    IRTable,
    IRTableCell,
    IRTableFloat,
    IRTableLook,
    IRTableRow,
    IRTableRowProps,
    IRTabStop,
    IRWatermark,
    RevisionMarker,
    StyleDef,
    StylesData,
    TblCondDef,
    WmlXmlError,
    create_style_resolver,
    decode_borders,
    decode_doc_grid,
    decode_line_numbering,
    decode_para_props,
    decode_run_props,
    decode_shd_fill,
    merge_borders,
    merge_props,
    merge_run,
    parse_level,
    parse_levels,
    parse_numbering_xml,
    parse_styles_xml,
    parse_wml_xml,
    resolve_table_style,
)
from unified_libs.ooxml.wml import types as wml_types
from unified_libs.ooxml.wml.props import _bag_sig
from unified_libs.xml import XmlError
from unified_libs.xml.model import XmlNode

W = 'xmlns:w="urn"'


def _node(xml: str) -> XmlNode:
    return parse_wml_xml(xml, "test.xml")[0]


def _rpr(inner: str) -> XmlNode:
    return _node(f"<w:rPr {W}>{inner}</w:rPr>")


def _ppr(inner: str) -> XmlNode:
    return _node(f"<w:pPr {W}>{inner}</w:pPr>")


def test_missing_sentinel_is_singleton_with_falsy_repr() -> None:
    assert MISSING is MissingType()
    assert isinstance(MISSING, MissingType)
    assert repr(MISSING) == "MISSING"
    assert bool(MISSING) is False
    assert MISSING == MISSING
    assert MISSING != object()
    assert hash(MISSING) == id(MISSING)
    assert is_missing(MISSING) is True
    assert is_missing(None) is False
    assert ooxml.MISSING is MISSING


def test_shape_geometry_is_shared_and_frozen() -> None:
    assert ShapePath is LibraryShapePath
    path = ShapePath(
        (
            PathMoveTo(0.0, 0.0),
            PathLineTo(1.0, 0.0),
            PathCubicBezierTo(1.0, 0.5, 0.5, 1.0, 0.0, 1.0),
            PathClose(),
        )
    )
    assert path.segments[0] == PathMoveTo(0.0, 0.0)
    assert path.segments[3].type == "close"
    with pytest.raises(FrozenInstanceError):
        path.segments = ()  # type: ignore[misc]


def test_ir_types_keep_tri_state_defaults_and_opaque_fields() -> None:
    run = IRRunProps()
    assert run.highlight is MISSING
    para = IRParaProps()
    assert para.list is MISSING
    assert para.shd is MISSING
    assert para.section_extra_xml == ()
    cell = IRTableCell(blocks=(), grid_span=1, v_merge_continue=False)
    assert cell.shd is MISSING
    table = IRTable(rows=())
    assert table.shd is MISSING
    level = IRListLevel(format="decimal", lvl_text="%1.", start=1)
    assert level.is_legal is False and level.suffix is None
    opaque = object()
    doc = IRDocument(blocks=(), section=None, sdts={}, fields={"f1": opaque})
    assert doc.fields == {"f1": opaque}
    assert doc.page_color_hex is None
    assert ooxml.IRRunProps is IRRunProps
    with pytest.raises(FrozenInstanceError):
        run.bold = True  # type: ignore[misc]


def test_wml_types_and_package_export_lists_are_complete() -> None:
    for name in wml_types.__all__:
        assert hasattr(wml_types, name), name
        assert hasattr(ooxml.wml, name), name
    for name in ("MISSING", "MissingType", "is_missing", "ShapePath"):
        assert name in ooxml.__all__
        assert hasattr(ooxml, name)
    assert ooxml.IRRunProps is IRRunProps
    assert "IRRunProps" not in ooxml.__all__


def test_border_decoding_shading_and_merge() -> None:
    assert decode_borders(None) is None
    assert decode_borders(_node(f"<w:bogus {W}/>")) is None
    borders = decode_borders(
        _node(
            f"<w:borders {W}>"
            '<w:top w:val="single" w:sz="8" w:color="FF0000"/>'
            '<w:left w:val="double" w:sz="12"/>'
            '<w:insideH w:sz="4"/>'
            "</w:borders>"
        )
    )
    assert borders == IRBorders(
        top=IRRawBorder(val="single", size_eighth_pt=8, color="FF0000"),
        left=IRRawBorder(val="double", size_eighth_pt=12),
        inside_h=IRRawBorder(val="single", size_eighth_pt=4),
    )
    assert decode_shd_fill(None) is MISSING
    assert decode_shd_fill(_node(f'<w:shd {W} w:fill="FFFF00"/>')) == "#ffff00"
    assert decode_shd_fill(_node(f'<w:shd {W} w:fill="auto"/>')) is None
    assert (
        decode_shd_fill(
            _node(f'<w:shd {W} w:val="pct50" w:fill="auto" w:color="00FF00"/>')
        )
        == "#80ff80"
    )
    assert (
        decode_shd_fill(_node(f'<w:shd {W} w:val="pct5" w:fill="auto" w:color="auto"/>'))
        == "#f2f2f2"
    )
    assert decode_shd_fill(_node(f'<w:shd {W} w:val="nil" w:fill="auto"/>')) is None
    assert decode_shd_fill(
        _node(f'<w:shd {W} w:val="pct10" w:fill="auto" w:color="112233"/>')
    ) == "#e7e9eb"

    base = IRBorders(top=IRRawBorder(val="single"), left=IRRawBorder(val="single"))
    over = IRBorders(top=IRRawBorder(val="double"), right=IRRawBorder(val="single"))
    assert merge_borders(None, over) is over
    assert merge_borders(base, None) is base
    assert merge_borders(base, over) == IRBorders(
        top=IRRawBorder(val="double"),
        left=IRRawBorder(val="single"),
        right=IRRawBorder(val="single"),
    )
    assert BorderSources() == BorderSources(
        cell=None, row=None, cond=None, table=None, style=None
    )
    pos = CellPosition(top=True, bottom=False, left=True, right=False)
    assert (pos.top, pos.bottom, pos.left, pos.right) == (True, False, True, False)


def test_run_props_decoder_preserves_wire_values_and_tri_state() -> None:
    assert decode_run_props(_rpr("<w:b/>")).bold is True
    assert decode_run_props(_rpr('<w:b w:val="0"/>')).bold is False
    assert decode_run_props(_rpr("<w:caps/><w:smallCaps/>")).caps is True
    props = decode_run_props(
        _rpr(
            '<w:rStyle w:val="Emphasis"/>'
            '<w:color w:val="112233" w:themeColor="accent1" w:themeTint="99"/>'
            '<w:u w:val="double" w:color="FF0000" w:themeColor="accent2"/>'
            '<w:rFonts w:ascii="Calibri" w:asciiTheme="minorHAnsi" '
            'w:cs="Arial" w:eastAsia="SimSun" w:eastAsiaTheme="minorEastAsia"/>'
            '<w:sz w:val="24"/><w:szCs w:val="22"/><w:spacing w:val="-20"/>'
            '<w:highlight w:val="yellow"/>'
            '<w:lang w:val="fr-FR" w:eastAsia="ja-JP" w:bidi="ar-SA"/>'
            '<w:eastAsianLayout w:id="7" w:combine="1" w:combineBrackets="square" '
            'w:vertCompress="0"/>'
            '<w:bdr w:val="dashed" w:sz="12" w:color="1A73E8"/>'
            '<w:w w:val="66%"/><w:fitText w:val="900"/>'
        )
    )
    assert props.style_id == "Emphasis"
    assert props.color == "112233" and props.color_theme_tint == "99"
    assert props.underline is True and props.underline_style == "double"
    assert props.underline_color == "FF0000"
    assert props.font_ascii == "Calibri" and props.font_theme_ascii == "minorHAnsi"
    assert props.font_cs == "Arial" and props.font_east_asia == "SimSun"
    assert props.size_half_points == 24
    assert props.sz_cs_half_points == 22
    assert props.letter_spacing_twips == -20
    assert props.highlight == "yellow"
    assert props.lang == IRLang(val="fr-FR", east_asia="ja-JP", bidi="ar-SA")
    assert props.east_asian_layout is not None
    assert props.east_asian_layout.id == 7
    assert props.east_asian_layout.vert_compress is False
    assert props.run_border == IRRawBorder(
        val="dashed", size_eighth_pt=12, color="1A73E8"
    )
    assert props.width_scale_pct == 66
    assert props.fit_text_twips == 900
    assert decode_run_props(_rpr('<w:highlight w:val="none"/>')).highlight is None
    assert decode_run_props(_rpr("")).highlight is MISSING
    invalid = decode_run_props(
        _rpr(
            '<w:eastAsianLayout w:id="2147483648" w:combine="bogus" '
            'w:combineBrackets="wide" w:vert="yes"/>'
        )
    )
    assert invalid.east_asian_layout is None
    assert decode_run_props(_rpr('<w:u w:val="none"/>')).underline is False
    assert decode_run_props(_rpr('<w:em w:val="none"/>')).emphasis_mark is None


def test_run_and_para_props_memoize_equal_bags() -> None:
    first = decode_run_props(_rpr('<w:color w:themeColor="accent1" w:val="1F4E79"/>'))
    second = decode_run_props(_rpr('<w:color w:val="1F4E79" w:themeColor="accent1"/>'))
    third = decode_run_props(_rpr('<w:color w:val="000000" w:themeColor="accent1"/>'))
    assert first is second
    assert third is not first
    sig = _bag_sig(_rpr('<w:u w:val="a\u2028b"/>'))
    assert "a\u2028b" in sig and "a" not in sig
    assert _bag_sig(_rpr('<w:u w:val="w:i"/>')) != _bag_sig(_rpr('<w:i w:val="w:i"/>'))
    p1 = decode_para_props(_ppr('<w:jc w:val="center"/>'), None)
    p2 = decode_para_props(_ppr('<w:jc w:val="center"/>'), None)
    assert p1 is p2


def test_paragraph_props_decoder_covers_cascade_and_section_fields() -> None:
    props = decode_para_props(
        _ppr(
            '<w:pStyle w:val="Heading1"/><w:jc w:val="both"/>'
            '<w:spacing w:before="120" w:after="240" w:line="360" w:lineRule="auto"/>'
            '<w:ind w:start="720" w:end="360" w:hanging="180"/>'
            "<w:keepNext/><w:keepLines/><w:contextualSpacing/>"
            '<w:tabs><w:tab w:val="left" w:pos="720"/>'
            '<w:tab w:val="clear" w:pos="1440"/><w:tab w:val="bar" w:pos="2160"/>'
            "</w:tabs>"
            '<w:numPr><w:ilvl w:val="2"/><w:numId w:val="3"/>'
            '<w:numberingChange w:id="5" w:author="A"/></w:numPr>'
            '<w:pBdr><w:top w:val="single" w:sz="6" w:space="6"/></w:pBdr>'
            '<w:shd w:fill="auto"/><w:bidi w:val="0"/>'
            '<w:sectPr>'
            '<w:type w:val="continuous"/>'
            '<w:pgSz w:w="12240" w:h="15840"/>'
            '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" '
            'w:header="720" w:footer="720" w:gutter="180"/>'
            '<w:cols w:num="2" w:space="720" w:sep="1"/>'
            '<w:pgBorders w:offsetFrom="text">'
            '<w:top w:val="double" w:sz="8" w:space="4" w:color="FF0000"/>'
            "</w:pgBorders>"
            '<w:pgNumType w:start="3" w:fmt="lowerRoman"/>'
            '<w:headerReference w:type="default" r:id="rH"/>'
            '<w:docGrid w:type="lines" w:linePitch="360"/>'
            '<w:lnNumType w:countBy="2" w:start="1" w:distance="120" w:restart="newPage"/>'
            "</w:sectPr>"
        ),
        None,
    )
    assert props.style_id == "Heading1" and props.align == "justify"
    assert props.space_before_twips == 120 and props.space_after_twips == 240
    assert props.line_rule == "auto" and props.line_height == 1.5
    assert props.indent_left_twips == 720 and props.indent_right_twips == 360
    assert props.indent_first_line_twips == -180
    assert props.keep_with_next is True and props.keep_lines_together is True
    assert props.contextual_spacing is True
    assert props.tab_stops is not None and len(props.tab_stops) == 2
    assert props.tab_stops[1].val == "clear"
    assert props.list is not None
    assert props.list.num_id == "3" and props.list.level == 2
    assert props.list.numbering_change_xml is not None
    assert props.borders is not None and props.borders.top is not None
    assert props.borders.top.space_pt == 6
    assert props.borders_specified is True
    assert props.shd is None
    assert props.direction == "ltr"
    assert props.section_break == "continuous"
    assert props.section_columns is not None and props.section_columns.count == 2
    assert props.section_columns.sep is True
    assert props.section_page_number_start == 3
    assert props.section_page_number_format == "lowerRoman"
    assert props.section_pg_borders is not None
    assert props.section_pg_borders.offset_from == "text"
    assert props.section_pg_borders.top is not None
    assert props.section_pg_borders.top.style == "double"
    assert props.section_header_refs is not None and props.section_header_refs.default == "rH"
    assert props.section_gutter_twips == 180
    assert props.section_doc_grid == IRDocGrid(
        type="lines", line_pitch_twips=360.0, char_space_twips=None, present=True
    )
    assert props.section_line_numbering == IRLineNumbering(
        count_by=2, start=1, restart="newPage", distance_twips=120
    )
    clear = decode_para_props(
        _ppr('<w:numPr><w:numId w:val="0"/></w:numPr><w:pBdr/>'), None
    )
    assert clear.list is None
    assert clear.borders is not None and clear.borders.top is None
    assert clear.borders_specified is True


def test_doc_grid_and_line_numbering_decoders_reject_bad_values() -> None:
    assert decode_doc_grid(None) is None
    assert decode_doc_grid(_node(f"<w:docGrid {W}/>")) == IRDocGrid()
    assert decode_doc_grid(_node(f'<w:docGrid {W} w:type="waterfall"/>')) is None
    assert decode_doc_grid(_node(f'<w:docGrid {W} w:linePitch="abc"/>')) is None
    assert decode_line_numbering(None) is None
    ln = decode_line_numbering(
        _node(f'<w:lnNumType {W} w:countBy="5" w:start="2" w:restart="bogus"/>')
    )
    assert ln == IRLineNumbering(count_by=5, start=2, restart=None)


def test_styles_parse_table_styles_and_table_cascade() -> None:
    styles_xml = (
        f"<w:styles {W}>"
        "<w:docDefaults><w:rPrDefault><w:rPr><w:b/></w:rPr></w:rPrDefault>"
        '<w:pPrDefault><w:pPr><w:spacing w:after="160"/></w:pPr></w:pPrDefault>'
        "</w:docDefaults>"
        '<w:latentStyles w:count="1"/>'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
        '<w:name w:val="Normal"/><w:qFormat/>'
        '<w:pPr><w:ind w:left="720"/></w:pPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Heading1">'
        '<w:name w:val="Heading 1"/><w:basedOn w:val="Normal"/>'
        '<w:next w:val="Normal"/><w:link w:val="Heading1Char"/>'
        '<w:rPr><w:rFonts w:asciiTheme="majorHAnsi"/>'
        '<w:color w:themeColor="accent1" w:themeTint="99"/></w:rPr></w:style>'
        '<w:style w:type="table" w:styleId="BaseTable">'
        '<w:tblPr><w:tblBorders><w:top w:val="single" w:sz="8"/></w:tblBorders>'
        '<w:shd w:fill="FFFFFF"/><w:tblStyleRowBandSize w:val="1"/>'
        "</w:tblPr></w:style>"
        '<w:style w:type="table" w:styleId="ChildTable">'
        '<w:basedOn w:val="BaseTable"/>'
        '<w:tblPr><w:tblBorders><w:left w:val="double" w:sz="12"/></w:tblBorders>'
        '<w:tblStyleColBandSize w:val="2"/></w:tblPr>'
        '<w:tblStylePr w:type="firstRow">'
        '<w:rPr><w:b/></w:rPr>'
        '<w:tcPr><w:tcBorders><w:bottom w:val="single" w:sz="6"/></w:tcBorders>'
        '<w:shd w:fill="EEEEEE"/></w:tcPr>'
        "</w:tblStylePr></w:style>"
        "</w:styles>"
    )
    data = parse_styles_xml(styles_xml, None)
    assert isinstance(data, StylesData)
    assert data.default_para_style_id == "Normal"
    assert data.doc_defaults_run.bold is True
    assert data.doc_defaults_para.space_after_twips == 160
    assert data.doc_defaults_xml is not None and "<w:docDefaults" in data.doc_defaults_xml
    assert data.latent_styles_xml is not None
    assert 'w:count="1"' in data.latent_styles_xml
    heading = data.styles["Heading1"]
    assert isinstance(heading, StyleDef)
    assert heading.based_on_id == "Normal"
    assert heading.next_style == "Normal"
    assert heading.linked_style == "Heading1Char"
    assert data.styles["Normal"].quick is True
    child = data.styles["ChildTable"]
    assert child.row_band_size is None and child.col_band_size == 2
    assert child.tbl_style_pr is not None
    first_row = child.tbl_style_pr["firstRow"]
    assert first_row.r_pr.bold is True
    assert first_row.borders is not None
    assert first_row.borders.bottom is not None
    assert first_row.borders.bottom.size_eighth_pt == 6
    assert first_row.shd == "#eeeeee"
    resolved = resolve_table_style(data, "ChildTable")
    assert resolved.borders is not None
    assert resolved.borders.top is not None and resolved.borders.left is not None
    assert resolved.borders.left.val == "double"
    assert resolved.shd == "#ffffff"
    assert EMPTY_STYLES.styles == {}


def test_style_resolver_cascade_theme_toggles_and_cell_defaults() -> None:
    styles_xml = (
        f"<w:styles {W}>"
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
        '<w:name w:val="Normal"/><w:pPr><w:ind w:left="720"/></w:pPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Heading1">'
        '<w:name w:val="Heading 1"/><w:basedOn w:val="Normal"/>'
        "<w:rPr><w:b/><w:i/><w:rFonts w:asciiTheme=\"minorHAnsi\"/>"
        '<w:color w:themeColor="accent1" w:themeTint="99"/></w:rPr></w:style>'
        '<w:style w:type="character" w:styleId="Bold">'
        '<w:rPr><w:b/></w:rPr></w:style>'
        '<w:style w:type="table" w:styleId="Grid">'
        '<w:pPr><w:jc w:val="center"/></w:pPr>'
        '<w:tblStylePr w:type="wholeTable">'
        '<w:pPr><w:jc w:val="center"/><w:ind w:firstLine="240"/></w:pPr>'
        "</w:tblStylePr></w:style>"
        "</w:styles>"
    )
    data = parse_styles_xml(styles_xml, None)
    theme = Theme(
        minor_latin="Calibri",
        colors={"accent1": "4472C4"},
    )
    resolver = create_style_resolver(data, theme)
    merged = resolver.run("Heading1", IRRunProps(style_id="Bold"))
    assert merged.bold is False and merged.italic is True
    assert merged.font_ascii == "Calibri"
    assert merged.color == "8faadc"
    assert resolver.run("Heading1", IRRunProps(style_id="Bold", bold=True)).bold is True
    assert resolver.run("Heading1", IRRunProps(bold=False)).bold is False
    para = resolver.para(IRParaProps(style_id="Heading1"))
    assert para.indent_left_twips == 720
    assert para.style_id == "Heading1"
    cell = resolver.para_in_cell(
        IRParaProps(style_id="Normal"), table_style_id="Grid"
    )
    assert cell.align == "center"
    assert cell.indent_first_line_twips == 240
    assert resolver.is_heading("Heading1") is True
    assert resolver.is_heading("Normal") is False
    assert resolver.is_heading(None) is False


def test_style_merges_clear_slots_and_merge_partial_list_refs() -> None:
    base_run = IRRunProps(
        font_ascii="Arial",
        font_theme_ascii="minorHAnsi",
        color="FF0000",
        color_theme="accent1",
        color_theme_tint="99",
        underline_color="00FF00",
    )
    merged_run = merge_run(
        base_run,
        IRRunProps(
            font_theme_ascii="majorHAnsi",
            color_theme="accent2",
            underline_style="double",
        ),
    )
    assert merged_run.font_ascii is None
    assert merged_run.font_theme_ascii == "majorHAnsi"
    assert merged_run.color is None
    assert merged_run.color_theme == "accent2"
    assert merged_run.color_theme_tint is None
    assert merged_run.underline_color is None
    assert merged_run.underline_style == "double"

    base_para = IRParaProps(
        list=IRParaListRef(num_id="3", level=1), shd="#ffffff"
    )
    child = merge_props(
        base_para,
        IRParaProps(list=IRParaListRef(num_id="", level=2), shd=None),
    )
    assert child.list == IRParaListRef(num_id="3", level=2)
    assert child.shd is None
    replaced = merge_props(
        base_para, IRParaProps(list=IRParaListRef(num_id="4", level=0))
    )
    assert replaced.list == IRParaListRef(num_id="4", level=0)


def test_style_cycles_are_guarded_and_subheading_is_not_a_heading() -> None:
    data = parse_styles_xml(
        f"<w:styles {W}>"
        '<w:style w:type="paragraph" w:styleId="A"><w:basedOn w:val="B"/>'
        "<w:rPr><w:b/></w:rPr></w:style>"
        '<w:style w:type="paragraph" w:styleId="B"><w:basedOn w:val="A"/>'
        "<w:rPr><w:i/></w:rPr></w:style>"
        '<w:style w:type="paragraph" w:styleId="Subheading">'
        '<w:name w:val="Subheading"/></w:style>'
        "</w:styles>",
        None,
    )
    resolver = create_style_resolver(data, EMPTY_THEME)
    resolved = resolver.run("A", IRRunProps())
    assert resolved.bold is True and resolved.italic is True
    assert resolver.is_heading("Subheading") is False


def test_malformed_styles_and_numbering_raise_neutral_errors() -> None:
    with pytest.raises(WmlXmlError) as style_exc:
        parse_styles_xml("<w:styles>", None)
    assert isinstance(style_exc.value, XmlError)
    assert "Failed to parse styles.xml" in str(style_exc.value)
    with pytest.raises(WmlXmlError) as numbering_exc:
        parse_numbering_xml("<w:numbering>")
    assert "Failed to parse numbering.xml" in str(numbering_exc.value)
    with pytest.raises(WmlXmlError):
        parse_wml_xml("<w:p>", "word/document.xml")


def test_numbering_decoder_sparse_levels_overrides_and_links() -> None:
    numbering_xml = (
        f"<w:numbering {W}>"
        '<w:abstractNum w:abstractNumId="0">'
        '<w:styleLink w:val="ListPara"/><w:numStyleLink w:val="Other"/>'
        '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/>'
        '<w:lvlText w:val="%1."/><w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr>'
        '<w:rPr><w:b/></w:rPr></w:lvl>'
        '<w:lvl w:ilvl="2"><w:start w:val="5"/><w:numFmt w:val="lowerLetter"/>'
        '<w:lvlRestart w:val="0"/><w:isLgl/><w:lvlJc w:val="end"/>'
        '<w:lvlText w:val="%3."/></w:lvl>'
        "</w:abstractNum>"
        '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'
        '<w:num w:numId="2"><w:abstractNumId w:val="0"/>'
        '<w:lvlOverride w:ilvl="1"><w:startOverride w:val="7"/>'
        '<w:lvl w:ilvl="1"><w:start w:val="3"/><w:numFmt w:val="lowerLetter"/>'
        '<w:lvlText w:val="%1.%2)"/></w:lvl></w:lvlOverride>'
        "</w:num>"
        "</w:numbering>"
    )
    data = parse_numbering_xml(numbering_xml)
    assert list(data) == ["1", "2"]
    first = data["1"]
    assert len(first.levels) == 3 and first.levels[1] is None
    assert first.style_link == "ListPara" and first.num_style_link == "Other"
    assert first.counter_group == "1" and data["2"].counter_group == "1"
    assert first.levels[0] is not None
    assert first.levels[0].marker_run_props is not None
    assert first.levels[0].marker_run_props.bold is True
    assert first.levels[0].indent_left_twips == 720
    assert first.levels[0].hanging_twips == 360
    assert first.levels[0].suffix == "tab"
    level2 = first.levels[2]
    assert level2 is not None
    assert level2.restart == 0 and level2.is_legal is True
    assert level2.jc == "end" and level2.start == 5
    second = data["2"]
    assert second.levels[1] is not None
    assert second.levels[1].start == 7
    assert second.levels[1].lvl_text == "%1.%2)"
    assert second.start_overrides == ((1, 7),)
    assert second.base_levels is not None and second.base_levels[1] is None
    assert second.levels[2] is not None and second.levels[2].format == "lowerLetter"
    assert parse_numbering_xml(f"<w:notNumbering {W}/>") == {}


def test_parse_wml_xml_keeps_strict_reader_tolerances() -> None:
    nodes = parse_wml_xml(
        "<w:p w:unknown><w:r><w:t>a &unknown; b</w:t></w:r></w:p>", "part.xml"
    )
    assert len(nodes) == 1
    assert nodes[0].tagName == "w:p"
    assert nodes[0].attributes == {"w:unknown": ""}
    assert parse_wml_xml("<w:p/>text<w:r/>", "part.xml")[0].tagName == "w:p"


def test_wml_public_api_documentation_licensing_and_dependency_graph() -> None:
    import ast
    import pathlib
    import sys

    allowed_parent_helpers = {"missing", "units", "theme", "shapes"}
    allowed_external = ("unified_libs.xml", "unified_libs.math")
    package_dir = pathlib.Path(ooxml.wml.__file__).parent
    files = sorted(package_dir.glob("*.py"))
    assert files

    graph: dict[str, set[str]] = {}
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert text.startswith("# SPDX-License-Identifier: Apache-2.0\n")
        assert ("solid" + "writing") not in text.lower()
        tree = ast.parse(text)
        assert ast.get_docstring(tree), path.name
        deps = graph.setdefault(path.stem, set())

        def runtime_nodes(node: ast.AST) -> typing.Iterator[ast.AST]:
            if (
                isinstance(node, ast.If)
                and isinstance(node.test, ast.Name)
                and node.test.id == "TYPE_CHECKING"
            ):
                return
            yield node
            for child in ast.iter_child_nodes(node):
                yield from runtime_nodes(child)

        for node in runtime_nodes(tree):
            if isinstance(node, ast.ImportFrom):
                if node.level == 0:
                    module = node.module or ""
                    if (
                        module == "__future__"
                        or module.split(".")[0] in sys.stdlib_module_names
                    ):
                        continue
                    assert any(
                        module == a or module.startswith(a + ".") for a in allowed_external
                    ), (path.name, module)
                elif node.level == 1:
                    if node.module:
                        deps.add(node.module.split(".")[0])
                    else:
                        for alias in node.names:
                            deps.add(alias.name)
                elif node.level == 2:
                    assert node.module in allowed_parent_helpers, (path.name, node.module)
                else:
                    raise AssertionError((path.name, node.level))
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    assert top in sys.stdlib_module_names, (path.name, alias.name)

    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(module: str) -> None:
        assert module not in visiting, f"import cycle at {module}"
        if module in visited or module not in graph:
            return
        visiting.add(module)
        for dep in graph[module]:
            if dep in graph:
                visit(dep)
        visiting.remove(module)
        visited.add(module)

    for module in graph:
        visit(module)

    for name in ooxml.wml.__all__:
        obj = getattr(ooxml.wml, name)
        if inspect.isfunction(obj):
            assert inspect.getdoc(obj), name
            signature = inspect.signature(obj)
            assert signature.return_annotation is not inspect.Signature.empty, name
            for parameter in signature.parameters.values():
                assert (
                    parameter.annotation is not inspect.Parameter.empty
                ), (name, parameter.name)
        elif inspect.isclass(obj):
            assert inspect.getdoc(obj), name


def test_ir_type_unions_and_representative_records() -> None:
    for name in wml_types.__all__:
        obj = getattr(wml_types, name)
        if isinstance(obj, type) and dataclasses.is_dataclass(obj):
            assert obj.__dataclass_params__.frozen
            assert hasattr(obj, "__slots__")
    assert ooxml.IRBlock is IRBlock
    assert typing.get_args(IRBlock) == (IRParagraph, IRTable, IRMath)
    assert set(typing.get_args(IRInline)) == {
        IRInlineRun,
        IRInlineMath,
        IRInlineBreak,
        IRInlineImage,
        IRInlineShape,
        IRInlineRuby,
        IRInlinePict,
    }
    assert typing.get_args(wml_types.IRPreferredWidth) == (
        IRPreferredWidthAbs,
        IRPreferredWidthPct,
    )
    assert typing.get_args(wml_types.IRShapeFill) == (IRShapeFillSolid, IRShapeFillNone)
    assert typing.get_args(wml_types.IRShapeStroke) == (
        IRShapeStrokeSolid,
        IRShapeStrokeNone,
    )

    assert IRLang(east_asia="ja-JP") == IRLang(None, "ja-JP", None)
    assert IREastAsianLayout(id=3, combine=False).combine is False
    assert IRSymbol(font="Symbol", char="F0B7").char == "F0B7"
    raw = IRRawBorder(val="double", size_eighth_pt=12, color="FF0000", space_pt=6)
    crop = IRCrop(left=0.1, top=0.2, right=0.3, bottom=0.4)
    anchor = IRAnchorFloat(
        behind=True,
        offset_x_emu=10,
        offset_y_emu=20,
        rel_from_h="page",
        rel_from_v="margin",
        decorative=True,
        z=2,
    )
    assert anchor.z == 2 and crop.right == 0.3
    watermark = IRWatermark(text="DRAFT")
    assert (watermark.font, watermark.color_hex) == ("Calibri", "#C0C0C0")
    assert watermark.diagonal is True and watermark.semitransparent is True
    assert IRTabStop(pos_twips=720, val="left", leader="dot").leader == "dot"
    assert IRParaListRef(num_id="3", level=1).numbering_change_xml is None
    assert IRColumnEntry(w_twips=1440, space_twips=120).w_twips == 1440
    assert IRColumns(count=2, space_twips=120, sep=True).sep is True
    assert IRSectionPgSize(w=12240, h=15840).h == 15840
    assert IRDocGrid(type="lines", line_pitch_twips=360).present is True
    assert IRLineNumbering(restart="continuous").count_by is None
    page_edge = IRPageBorderEdge(style="single", sz=8, space=4, color="000000")
    assert IRPageBorders(top=page_edge, offset_from="text").offset_from == "text"
    para_borders = IRParaBorders(top=raw, between=raw)
    assert para_borders.between == raw and para_borders.left is None
    assert BandRefs(default="rIdH", first="rIdF", even="rIdE").first == "rIdF"
    assert IRPreferredWidthAbs(twips=1440).type == "abs"
    assert IRPreferredWidthPct(frac=0.5).type == "pct"
    assert IRCellMargin(top=1.0, right=2.0, bottom=3.0, left=4.0).left == 4.0

    fill = IRShapeFillSolid(color="#ff0000")
    assert IRShapeFillNone().none is True
    stroke = IRShapeStrokeSolid(color="#000000", width_pt=1.5, dash="dash")
    assert IRShapeStrokeNone().none is True
    paragraph = IRParagraph(props=IRParaProps(), inlines=())
    child = IRShapeChild(
        x_emu=0,
        y_emu=0,
        preset="rect",
        width_emu=100,
        height_emu=200,
        adjust={"adj": 0.5},
        custom=ShapePath((PathMoveTo(0.0, 0.0), PathLineTo(1.0, 1.0), PathClose())),
        rotation_deg=45,
        fill=fill,
        stroke=stroke,
        fill_extra_xml="<a:gradFill/>",
        effect_extra_xml="<a:effectLst/>",
        fill_image_rel_id="rIdImg",
        fill_image_stretch=True,
        text=(paragraph,),
        text_vertical_anchor="ctr",
        text_insets_emu=(1.0, None, 2.0, None),
        text_auto_fit=True,
        text_wrap_none=True,
    )
    group = IRShapeGroup(
        child_off_x_emu=0,
        child_off_y_emu=0,
        child_ext_x_emu=100,
        child_ext_y_emu=100,
        children=(child,),
    )
    shape = IRInlineShape(
        preset="rect",
        adjust={"adj": 1.0},
        custom=child.custom,
        width_emu=100,
        height_emu=200,
        rotation_deg=90,
        fill=fill,
        stroke=IRShapeStrokeNone(),
        fill_extra_xml="<a:pattFill/>",
        effect_extra_xml="<a:effectDag/>",
        fill_image_rel_id="rIdImg",
        fill_image_stretch=True,
        text=(paragraph,),
        text_vertical_anchor="b",
        text_insets_emu=(1.0, 2.0, 3.0, 4.0),
        text_auto_fit=True,
        text_wrap_none=True,
        group=group,
        anchored=True,
        anchor_wrap="square",
        anchor_align="center",
        anchor_valign="bottom",
        anchor_float=anchor,
        wrap_xml="<wp:wrapSquare/>",
        anchor_id="a1",
        edit_id="e1",
        alt_text="Alt",
    )
    assert shape.kind == "shape" and shape.group is group
    assert child.custom is not None and shape.custom is not None
    assert IRInlineShape(preset="ellipse").custom is None


def test_ir_inline_marker_and_sdt_records() -> None:
    run = IRInlineRun(
        text="hi", props=IRRunProps(bold=True), sdt_path=("s",), field_id="f"
    )
    assert run.kind == "run"
    assert IRInlineRuby(xml="<w:ruby/>").kind == "ruby"
    assert IRInlinePict(xml="<w:pict/>").kind == "pict"
    math_inline = IRInlineMath(root=MathRow(children=()), props=IRRunProps())
    assert math_inline.kind == "mathInline"
    line_break = IRInlineBreak(page=True, column=False, sdt_path=("s",), field_id="b")
    assert line_break.kind == "break" and line_break.page is True
    image = IRInlineImage(
        rel_id="rId9",
        anchored=True,
        drawing_inline=True,
        width_emu=100,
        height_emu=50,
        crop=IRCrop(0.0, 0.0, 0.0, 0.0),
        rotation_deg=90,
        anchor_wrap="block",
        anchor_align="left",
        anchor_valign="top",
        anchor_id="a",
        edit_id="e",
        alt_text="pic",
        anchor_float=IRAnchorFloat(
            behind=False,
            offset_x_emu=1,
            offset_y_emu=2,
            rel_from_h="column",
            rel_from_v="paragraph",
        ),
        wrap_xml="<wp:wrapNone/>",
        svg_rel_id="rId10",
        props=IRRunProps(),
        sdt_path=("s",),
        field_id="f",
    )
    assert image.kind == "image" and image.svg_rel_id == "rId10"

    bookmark = BookmarkMarker(id="1", kind="start", offset=3, name="mark", inline_index=2)
    comment = CommentMarker(id="2", kind="end", offset=4, inline_index=1)
    revision = RevisionMarker(
        id="3",
        kind="point",
        offset=5,
        tag="del",
        inline_index=0,
        text="gone",
        author="A",
        date="2026-01-01",
        range_id="r",
    )
    assert bookmark.name == "mark" and comment.inline_index == 1
    assert (revision.tag, revision.text, revision.author) == ("del", "gone", "A")
    paragraph = IRParagraph(
        props=IRParaProps(),
        inlines=(run, math_inline, line_break, image),
        bookmarks=("mark",),
        bookmark_markers=(bookmark,),
        comment_markers=(comment,),
        revision_markers=(revision,),
        field_id="f",
        sdt_path=("tp",),
        toc_field="TOC",
        para_id="p1",
        text_id="t1",
        mark_hidden=True,
    )
    assert paragraph.kind == "paragraph" and paragraph.bookmark_markers == (bookmark,)

    item = IRSdtListItem(display="One", value="1")
    checked = IRSdtStateSymbol(font="MS Gothic", val="2611")
    unchecked = IRSdtStateSymbol(font="MS Gothic", val="2610")
    sdt = IRSdtProps(
        type="dropDown",
        alias="pick",
        tag="t",
        placeholder=True,
        list_items=(item,),
        date_format="yyyy",
        checked=False,
        checked_symbol=checked,
        unchecked_symbol=unchecked,
        lock_content=True,
        lock_control=False,
    )
    assert sdt.list_items == (item,) and sdt.unchecked_symbol == unchecked


def test_ir_table_section_document_math_and_numbering_records() -> None:
    paragraph = IRParagraph(props=IRParaProps(), inlines=())
    borders = IRBorders(top=IRRawBorder(val="single"), inside_h=IRRawBorder(val="dotted"))
    margins = IRCellMargin(top=10, bottom=20)
    pref_abs = IRPreferredWidthAbs(twips=1440)
    pref_pct = IRPreferredWidthPct(frac=0.25)
    cell = IRTableCell(
        blocks=(paragraph,),
        grid_span=2,
        v_merge_continue=True,
        borders=borders,
        borders_specified=True,
        shd="#abcdef",
        margin_twips=margins,
        preferred_width=pref_abs,
        v_align="center",
        text_direction="tbRl",
        no_wrap=True,
        fit_text=True,
        hide_mark=True,
        cell_change_xml="<w:tcPrChange/>",
        cell_mark_xml="<w:cellIns/>",
        h_merge="restart",
        cnf_style="firstRow",
    )
    row_props = IRTableRowProps(
        height_twips=400,
        height_rule="exact",
        cant_split=True,
        tbl_header=True,
        row_change_xml="<w:trPrChange/>",
        tbl_prex_xml="<w:tblPrEx/>",
        row_borders=borders,
    )
    row = IRTableRow(
        cells=(cell,),
        props=row_props,
        grid_before=1,
        grid_after=2,
        grid_before_width=pref_abs,
        grid_after_width=pref_pct,
    )
    float_props = IRTableFloat(
        horz_anchor="column",
        vert_anchor="text",
        left_offset_twips=10,
        top_offset_twips=20,
        left_align="center",
        top_align="bottom",
        left_from_text_twips=1,
        right_from_text_twips=2,
        top_from_text_twips=3,
        bottom_from_text_twips=4,
    )
    look = IRTableLook(
        first_row=True,
        last_row=False,
        first_col=True,
        last_col=False,
        band_rows=True,
        band_cols=False,
    )
    table = IRTable(
        rows=(row,),
        col_widths_twips=(1440.0, 2880.0),
        width_mode="autofitWindow",
        preferred_width_twips=4320,
        preferred_width_pct=100,
        align="center",
        indent_twips=120,
        bidi_visual=True,
        float_props=float_props,
        overlap="never",
        caption="Cap",
        description="Desc",
        style_id="Grid",
        look=look,
        borders=borders,
        borders_specified=False,
        shd=None,
        cell_margin_twips=margins,
        field_id="tf",
        sdt_path=("st",),
        tbl_change_xml="<w:tblPrChange/>",
    )
    assert table.kind == "table" and table.rows == (row,)
    assert cell.text_direction == "tbRl" and cell.preferred_width == pref_abs
    assert float_props.horz_anchor == "column" and look.band_cols is False

    cols = IRColumns(
        count=2,
        space_twips=360,
        sep=True,
        cols=(IRColumnEntry(w_twips=2880, space_twips=360),),
    )
    page_borders = IRPageBorders(top=IRPageBorderEdge(style="single"), offset_from="text")
    section = IRSection(
        page_width_twips=12240,
        page_height_twips=15840,
        margin_twips=TwipsBox(top=1440, right=1440, bottom=1440, left=1440),
        header_dist_twips=720,
        footer_dist_twips=720,
        gutter_twips=180,
        header_refs=BandRefs(default="h"),
        footer_refs=BandRefs(even="f"),
        title_pg=True,
        form_prot=False,
        text_direction="tbRl",
        valign="center",
        columns=cols,
        page_number_start=1,
        page_number_format="decimal",
        page_number_set=True,
        page_borders=page_borders,
        line_numbering=IRLineNumbering(count_by=1),
        doc_grid=IRDocGrid(type="linesAndChars", line_pitch_twips=360, char_space_twips=20),
        break_type="oddPage",
        sect_change_xml="<w:sectPrChange/>",
        footnote_pr_xml="<w:footnotePr/>",
        endnote_pr_xml="<w:endnotePr/>",
        extra_xml=("<w:bidi/>",),
    )
    math_block = IRMath(
        root=MathRow(children=()),
        display=True,
        align="center",
        scale=1.25,
        paragraph_style_id="Normal",
        inherit_default_size=True,
        field_id="mf",
        sdt_path=("ms",),
    )
    doc = IRDocument(
        blocks=(paragraph, table, math_block),
        section=section,
        sdts={"pick": IRSdtProps(type="checkbox", checked=True)},
        fields={"f": object()},
        page_color_hex="FFFFFF",
    )
    assert doc.page_color_hex == "FFFFFF" and math_block.kind == "math"
    assert section.break_type == "oddPage" and section.columns == cols
    assert isinstance(paragraph, IRBlock) and isinstance(table, IRBlock)
    assert IRSection().extra_xml == () and IRSection().page_number_set is False

    level = IRListLevel(
        format="bullet",
        lvl_text="\u2022",
        start=1,
        indent_left_twips=720,
        hanging_twips=360,
        marker_run_props=IRRunProps(italic=True),
        restart=2,
        is_legal=True,
        jc="left",
        suffix="space",
    )
    definition = IRListDefinition(
        id="1",
        levels=(level, None),
        style_link="ListPara",
        num_style_link="Other",
        counter_group="1",
        base_levels=(level, None),
        start_overrides=((0, 3),),
    )
    assert definition.levels == (level, None) and definition.start_overrides == ((0, 3),)


def test_run_props_decoder_extended_fields_and_invalid_tokens() -> None:
    props = decode_run_props(
        _rpr(
            '<w:rStyle w:val="Strong"/>'
            '<w:rPrChange w:id="1"><w:b/></w:rPrChange>'
            "<w:b/><w:i/><w:strike/><w:bCs/><w:iCs/>"
            '<w:vanish/><w:noProof/><w:webHidden/><w:rtl w:val="0"/>'
            "<w:dstrike/><w:outline/><w:shadow/><w:emboss/><w:imprint/>"
            '<w:snapToGrid w:val="0"/>'
            '<w:u w:val="wave" w:color="00FF00" w:themeColor="accent2"/>'
            '<w:color w:val="112233" w:themeColor="accent1" w:themeTint="80" '
            'w:themeShade="33"/>'
            '<w:sz w:val="28"/><w:szCs w:val="24"/><w:spacing w:val="-10"/>'
            '<w:position w:val="6"/><w:kern w:val="20"/><w:w w:val="75%"/>'
            '<w:rFonts w:ascii="A" w:asciiTheme="majorHAnsi" w:hAnsi="B" '
            'w:hAnsiTheme="minorHAnsi" w:cs="C" w:cstheme="minorBidi" '
            'w:eastAsia="D" w:eastAsiaTheme="minorEastAsia"/>'
            '<w:vertAlign w:val="superscript"/><w:em w:val="dot"/>'
            '<w:lang w:eastAsia="ja-JP"/><w:highlight w:val="green"/>'
            '<w:eastAsianLayout w:id="-5" w:combine="" w:combineBrackets="curly" '
            'w:vert="false" w:vertCompress="on"/>'
            '<w:bdr w:sz="8" w:color=""/>'
            '<w:fitText w:val="500"/>'
        )
    )
    assert props.style_id == "Strong"
    assert props.run_change_xml is not None and "w:rPrChange" in props.run_change_xml
    assert props.bold is True and props.italic is True and props.strikethrough is True
    assert props.b_cs is True and props.i_cs is True
    assert props.vanish is True and props.no_proof is True and props.web_hidden is True
    assert props.rtl is False
    assert props.double_strikethrough is True
    assert props.outline is True and props.shadow is True
    assert props.emboss is True and props.imprint is True
    assert props.snap_to_grid is False
    assert props.underline is True and props.underline_style == "wave"
    assert props.underline_color == "00FF00" and props.underline_color_theme == "accent2"
    assert props.color == "112233" and props.color_theme == "accent1"
    assert props.color_theme_tint == "80" and props.color_theme_shade == "33"
    assert props.size_half_points == 28 and props.sz_cs_half_points == 24
    assert props.letter_spacing_twips == -10
    assert props.position_half_points == 6 and props.kerning_half_points == 20
    assert props.width_scale_pct == 75
    assert props.font_ascii == "A" and props.font_theme_ascii == "majorHAnsi"
    assert props.font_h_ansi == "B" and props.font_theme_h_ansi == "minorHAnsi"
    assert props.font_cs == "C" and props.font_theme_cs == "minorBidi"
    assert props.font_east_asia == "D" and props.font_theme_east_asia == "minorEastAsia"
    assert props.vert_align == "superscript" and props.emphasis_mark == "dot"
    assert props.lang == IRLang(east_asia="ja-JP")
    assert props.highlight == "green"
    assert props.east_asian_layout == IREastAsianLayout(
        id=-5,
        combine=True,
        combine_brackets="curly",
        vert=False,
        vert_compress=True,
    )
    assert props.run_border == IRRawBorder(val="single", size_eighth_pt=8, color=None)
    assert props.fit_text_twips == 500

    assert decode_run_props(_rpr("<w:u/>")).underline is True
    assert decode_run_props(_rpr('<w:rStyle w:val=""/>')).style_id is None
    assert decode_run_props(_rpr('<w:lang w:val=""/>')).lang is None
    assert decode_run_props(_rpr('<w:lang w:bidi="ar-SA"/>')).lang == IRLang(bidi="ar-SA")
    assert (
        decode_run_props(_rpr('<w:eastAsianLayout w:combine="bogus"/>')).east_asian_layout
        is None
    )
    partial = decode_run_props(
        _rpr('<w:eastAsianLayout w:id="2147483648" w:combineBrackets="round"/>')
    )
    assert partial.east_asian_layout == IREastAsianLayout(combine_brackets="round")
    assert decode_run_props(_rpr('<w:w w:val="50%"/>')).width_scale_pct == 50
    assert decode_run_props(_rpr('<w:w w:val="0"/>')).width_scale_pct is None
    assert decode_run_props(_rpr('<w:w w:val="bogus"/>')).width_scale_pct is None
    assert decode_run_props(_rpr('<w:em w:val="comma"/>')).emphasis_mark == "comma"
    bare_underline = decode_run_props(
        _rpr('<w:u w:val="single" w:color="" w:themeColor=""/>')
    )
    assert bare_underline.underline is True and bare_underline.underline_style is None
    assert bare_underline.underline_color is None
    assert decode_run_props(_rpr('<w:noProof w:val="0"/>')).no_proof is False


def test_para_props_decoder_extended_flags_and_precedence() -> None:
    props = decode_para_props(
        _ppr(
            '<w:pPrChange w:id="1"><w:jc w:val="left"/></w:pPrChange>'
            '<w:pStyle w:val="Custom"/><w:jc w:val="distribute"/>'
            '<w:spacing w:before="100" w:after="200" w:beforeAutospacing="1" '
            'w:afterAutospacing="false" w:line="360" w:lineRule="exact"/>'
            '<w:ind w:left="100" w:right="200" w:firstLine="30" w:hanging="40"/>'
            '<w:keepNext w:val="0"/><w:keepLines/><w:contextualSpacing w:val="0"/>'
            '<w:tabs><w:tab w:val="right" w:pos="720" w:leader="dot"/>'
            '<w:tab w:val="clear" w:pos="1440"/>'
            '<w:tab w:val="bar" w:pos="10"/><w:tab w:val="left"/></w:tabs>'
            '<w:pageBreakBefore/><w:outlineLvl w:val="4"/>'
            '<w:numPr><w:ilvl w:val="2"/></w:numPr>'
            '<w:pBdr><w:top/><w:left w:val="double"/>'
            '<w:bottom w:color="FF0000"/><w:right/>'
            '<w:between w:val="single"/></w:pBdr>'
            '<w:shd w:fill="ABCDEF"/>'
            '<w:widowControl w:val="0"/><w:suppressLineNumbers/>'
            '<w:textAlignment w:val="baseline"/>'
            '<w:mirrorIndents/><w:adjustRightInd w:val="0"/>'
            '<w:snapToGrid w:val="0"/><w:suppressAutoHyphens/>'
            '<w:kinsoku w:val="0"/><w:overflowPunct/>'
            '<w:wordWrap w:val="0"/><w:topLinePunct/>'
            '<w:autoSpaceDE w:val="0"/><w:autoSpaceDN/>'
            "<w:rPr><w:b/></w:rPr>"
        ),
        None,
    )
    assert props.para_change_xml is not None and "w:pPrChange" in props.para_change_xml
    assert props.style_id == "Custom" and props.align == "justify"
    assert props.space_before_twips == 100 and props.space_after_twips == 200
    assert props.space_before_auto is True and props.space_after_auto is False
    assert props.line_rule == "exact" and props.line_exact_twips == 360
    assert props.line_height is None
    assert props.indent_left_twips == 100 and props.indent_right_twips == 200
    assert props.indent_first_line_twips == 30
    assert props.keep_with_next is False and props.keep_lines_together is True
    assert props.contextual_spacing is False
    assert props.tab_stops == (
        IRTabStop(pos_twips=720, val="right", leader="dot"),
        IRTabStop(pos_twips=1440, val="clear", leader=None),
    )
    assert props.page_break_before is True and props.outline_level == 4
    assert props.list == IRParaListRef(num_id="", level=2)
    assert props.borders == IRParaBorders(
        top=IRRawBorder(val="single"),
        left=IRRawBorder(val="double"),
        bottom=IRRawBorder(val="single", color="FF0000"),
        right=IRRawBorder(val="single"),
        between=IRRawBorder(val="single"),
    )
    assert props.borders_specified is True
    assert props.shd == "#abcdef"
    assert props.widow_control is False and props.suppress_line_numbers is True
    assert props.text_alignment == "baseline"
    assert props.mirror_indents is True and props.adjust_right_ind is False
    assert props.snap_to_grid is False and props.suppress_auto_hyphens is True
    assert props.kinsoku is False and props.overflow_punct is True
    assert props.word_wrap is False and props.top_line_punct is True
    assert props.auto_space_de is False and props.auto_space_dn is True
    assert props.mark_run_props is not None and props.mark_run_props.bold is True

    exact = decode_para_props(
        _ppr('<w:spacing w:line="240" w:lineRule="atLeast"/>'), None
    )
    assert exact.line_rule == "atLeast" and exact.line_exact_twips == 240
    floor = decode_para_props(
        _ppr('<w:spacing w:line="0" w:lineRule="atLeast"/>'), None
    )
    assert floor.line_rule is None and floor.line_exact_twips is None
    assert floor.line_height is None
    auto_line = decode_para_props(_ppr('<w:spacing w:line="300"/>'), None)
    assert auto_line.line_rule == "auto" and auto_line.line_height == 1.25
    start_ind = decode_para_props(
        _ppr('<w:ind w:start="10" w:end="20" w:hanging="5"/>'), None
    )
    assert start_ind.indent_left_twips == 10
    assert start_ind.indent_right_twips == 20
    assert start_ind.indent_first_line_twips == -5
    assert decode_para_props(_ppr('<w:outlineLvl w:val="9"/>'), None).outline_level is None
    num_default = decode_para_props(
        _ppr('<w:numPr><w:numId w:val="7"/></w:numPr>'), None
    )
    assert num_default.list == IRParaListRef(num_id="7", level=0)
    assert decode_para_props(_ppr("<w:numPr/>"), None).list is MISSING
    assert decode_para_props(_ppr('<w:shd w:fill="AABBCC"/>'), None).shd == "#aabbcc"


def test_para_props_decoder_section_variants_and_verbatim_extras() -> None:
    props = decode_para_props(
        _ppr(
            "<w:sectPr>"
            '<w:type w:val="nextColumn"/>'
            '<w:pgSz w:w="12240"/>'
            '<w:pgMar w:top="1" w:right="2" w:bottom="3" w:left="4" '
            'w:header="5" w:footer="6" w:gutter="0"/>'
            '<w:cols w:num="2"><w:col w:w="1440" w:space="100"/>'
            '<w:col w:w="2880" w:space="200"/></w:cols>'
            "<w:pgBorders><w:right/>"
            '<w:bottom w:val="double" w:sz="8" w:space="4" w:color="00FF00"/>'
            "<w:left/></w:pgBorders>"
            "<w:pgNumType/>"
            '<w:headerReference w:type="first" r:id="h1"/>'
            '<w:headerReference w:type="bogus" r:id="h2"/>'
            '<w:footerReference w:type="even" r:id="f1"/>'
            '<w:footerReference w:type="default" r:id=""/>'
            '<w:titlePg w:val="0"/><w:formProt/>'
            '<w:textDirection w:val="tbRl"/><w:vAlign w:val="center"/>'
            '<w:footnotePr w:pos="pageBottom"/><w:endnotePr w:pos="docEnd"/>'
            "<w:bidi/><w:rtlGutter/><w:paperSrc/><w:printerSettings/>"
            '<w:docGrid w:linePitch="abc"/>'
            "</w:sectPr>"
        ),
        None,
    )
    assert props.section_break == "continuous"
    assert props.section_break_type == "nextColumn"
    assert props.section_pg_size is None
    assert props.section_margin_twips == TwipsBox(top=1, right=2, bottom=3, left=4)
    assert props.section_header_dist_twips == 5
    assert props.section_footer_dist_twips == 6
    assert props.section_gutter_twips is None
    assert props.section_columns == IRColumns(
        count=2,
        space_twips=None,
        sep=None,
        cols=(
            IRColumnEntry(w_twips=1440, space_twips=100),
            IRColumnEntry(w_twips=2880, space_twips=200),
        ),
    )
    assert props.section_pg_borders == IRPageBorders(
        top=None,
        right=IRPageBorderEdge(style="single"),
        bottom=IRPageBorderEdge(style="double", sz=8, space=4, color="00FF00"),
        left=IRPageBorderEdge(style="single"),
        offset_from="page",
    )
    assert props.section_page_number_set is True
    assert props.section_page_number_start is None
    assert props.section_page_number_format is None
    assert props.section_has_bands is True
    assert props.section_header_refs == BandRefs(first="h1")
    assert props.section_footer_refs == BandRefs(even="f1")
    assert props.section_title_pg is False and props.section_form_prot is True
    assert props.section_text_direction == "tbRl" and props.section_valign == "center"
    assert props.section_footnote_pr_xml is not None
    assert "w:footnotePr" in props.section_footnote_pr_xml
    assert props.section_endnote_pr_xml is not None
    assert "w:endnotePr" in props.section_endnote_pr_xml
    assert props.section_doc_grid is None
    assert props.section_extra_xml is not None
    assert len(props.section_extra_xml) == 5
    joined = "".join(props.section_extra_xml)
    for tag in ("w:bidi", "w:rtlGutter", "w:paperSrc", "w:printerSettings", "w:docGrid"):
        assert tag in joined

    second = decode_para_props(
        _ppr(
            "<w:sectPr>"
            '<w:type w:val="evenPage"/>'
            '<w:pgMar w:top="1" w:left="2"/>'
            '<w:cols w:num="2"/>'
            "<w:pgBorders/>"
            '<w:headerReference w:type="bogus" r:id="x"/>'
            '<w:docGrid w:type="linesAndChars" w:linePitch="360" w:charSpace="40"/>'
            "</w:sectPr>"
        ),
        None,
    )
    assert second.section_break == "page" and second.section_break_type == "evenPage"
    assert second.section_margin_twips is None
    assert second.section_header_dist_twips is None
    assert second.section_columns is not None
    assert second.section_columns.count == 2 and second.section_columns.cols is None
    assert second.section_pg_borders is None
    assert second.section_has_bands is True and second.section_header_refs is None
    assert second.section_footer_refs is None
    assert second.section_doc_grid == IRDocGrid(
        type="linesAndChars",
        line_pitch_twips=360.0,
        char_space_twips=40.0,
        present=True,
    )
    assert second.section_extra_xml == ()

    shorthand = decode_para_props(
        _ppr(
            '<w:sectPr><w:cols><w:col w:w="100"/><w:col w:w="200"/></w:cols>'
            "<w:pgBorders/></w:sectPr>"
        ),
        None,
    )
    assert shorthand.section_columns is not None
    assert shorthand.section_columns.count == 2
    assert shorthand.section_columns.cols == (
        IRColumnEntry(w_twips=100.0, space_twips=0.0),
        IRColumnEntry(w_twips=200.0, space_twips=0.0),
    )
    default_break = decode_para_props(_ppr("<w:sectPr/>"), None)
    assert default_break.section_break == "page"
    assert default_break.section_break_type is None
    assert default_break.section_extra_xml == ()
    next_page = decode_para_props(
        _ppr('<w:sectPr><w:type w:val="nextPage"/></w:sectPr>'), None
    )
    assert next_page.section_break == "page"
    assert next_page.section_break_type is None
    assert decode_line_numbering(_node(f"<w:lnNumType {W}/>")) == IRLineNumbering()
    assert decode_doc_grid(
        _node(f'<w:docGrid {W} w:type="snapToGrid" w:linePitch="100" w:charSpace="20"/>')
    ) == IRDocGrid(
        type="snapToGrid",
        line_pitch_twips=100.0,
        char_space_twips=20.0,
        present=True,
    )
    assert decode_doc_grid(_node(f'<w:docGrid {W} w:charSpace="x"/>')) is None


def test_border_decoding_all_edges_and_malformed_shading() -> None:
    borders = decode_borders(
        _node(
            f"<w:borders {W}>"
            '<w:top w:val="single" w:color=""/>'
            '<w:left w:sz="4"/>'
            '<w:bottom w:val="nil"/>'
            '<w:right w:val="double" w:color="000000"/>'
            '<w:insideH w:val="dotted"/>'
            '<w:insideV w:val="dashed" w:sz="12"/>'
            "</w:borders>"
        )
    )
    assert borders == IRBorders(
        top=IRRawBorder(val="single", color=None),
        left=IRRawBorder(val="single", size_eighth_pt=4),
        bottom=IRRawBorder(val="nil"),
        right=IRRawBorder(val="double", color="000000"),
        inside_h=IRRawBorder(val="dotted"),
        inside_v=IRRawBorder(val="dashed", size_eighth_pt=12),
    )
    assert decode_shd_fill(_node(f'<w:shd {W} w:val="clear" w:fill="auto"/>')) is None
    assert (
        decode_shd_fill(
            _node(f'<w:shd {W} w:val="solid" w:fill="auto" w:color="AABBCC"/>')
        )
        == "#aabbcc"
    )
    assert decode_shd_fill(_node(f'<w:shd {W} w:fill="ABC"/>')) == "#abc"
    assert (
        decode_shd_fill(_node(f'<w:shd {W} w:val="pct50" w:fill="fff" w:color="f00"/>'))
        == "#ff8080"
    )
    assert (
        decode_shd_fill(
            _node(f'<w:shd {W} w:val="pct200" w:fill="auto" w:color="0000ff"/>')
        )
        == "#0000ff"
    )
    assert (
        decode_shd_fill(_node(f'<w:shd {W} w:val="pct0" w:fill="auto" w:color="0000ff"/>'))
        == "#ffffff"
    )
    for malformed in ("f_f", "+ff", "0x1"):
        assert (
            decode_shd_fill(
                _node(
                    f'<w:shd {W} w:val="pct50" w:fill="{malformed}" '
                    f'w:color="{malformed}"/>'
                )
            )
            == "#808080"
        )

    base = IRBorders(
        top=IRRawBorder(val="single"),
        left=IRRawBorder(val="single"),
        bottom=IRRawBorder(val="single"),
        right=IRRawBorder(val="single"),
        inside_h=IRRawBorder(val="single"),
        inside_v=IRRawBorder(val="single"),
    )
    over = IRBorders(
        top=IRRawBorder(val="double"),
        bottom=IRRawBorder(val="nil"),
        inside_v=IRRawBorder(val="dotted"),
    )
    merged = merge_borders(base, over)
    assert merged == IRBorders(
        top=IRRawBorder(val="double"),
        left=IRRawBorder(val="single"),
        bottom=IRRawBorder(val="nil"),
        right=IRRawBorder(val="single"),
        inside_h=IRRawBorder(val="single"),
        inside_v=IRRawBorder(val="dotted"),
    )


def test_styles_edge_cases_and_table_resolution_cascade() -> None:
    empty = parse_styles_xml(f"<w:styles {W}/>", None)
    assert empty.styles == {} and empty.default_para_style_id is None
    assert empty.doc_defaults_xml is None and empty.latent_styles_xml is None
    assert parse_styles_xml(f"<w:notStyles {W}/>", None).styles == {}

    minimal = parse_styles_xml(
        f"<w:styles {W}>"
        "<w:docDefaults/>"
        '<w:style w:styleId="NoType"/>'
        '<w:style w:type="paragraph"/>'
        '<w:style w:type="table" w:styleId="T"><w:tblStylePr/></w:style>'
        "</w:styles>",
        None,
    )
    assert minimal.doc_defaults_xml is not None
    assert minimal.doc_defaults_run == IRRunProps()
    assert minimal.doc_defaults_para == IRParaProps()
    assert list(minimal.styles) == ["T"]
    table_style = minimal.styles["T"]
    assert table_style.tbl_borders is None and table_style.tbl_shd is None
    assert table_style.tbl_style_pr is None
    assert table_style.row_band_size is None and table_style.col_band_size is None

    bands = parse_styles_xml(
        f"<w:styles {W}>"
        '<w:style w:type="table" w:styleId="Bands">'
        '<w:tblPr><w:tblStyleRowBandSize w:val="0"/>'
        '<w:tblStyleColBandSize w:val="bad"/></w:tblPr>'
        '<w:tblStylePr w:type="band1Horz"/>'
        '<w:tblStylePr w:type="firstCol">'
        '<w:tcPr><w:shd w:fill="auto"/></w:tcPr>'
        "</w:tblStylePr>"
        "</w:style>"
        "</w:styles>",
        None,
    )
    band = bands.styles["Bands"]
    assert band.row_band_size == 0 and band.col_band_size is None
    assert band.tbl_style_pr is not None
    assert band.tbl_style_pr["band1Horz"] == TblCondDef(
        r_pr=IRRunProps(), p_pr=IRParaProps(), borders=None, shd=None
    )
    assert band.tbl_style_pr["firstCol"].shd is None
    resolved_missing = resolve_table_style(bands, "missing")
    assert resolved_missing.borders is None and resolved_missing.shd is None

    cycle = parse_styles_xml(
        f"<w:styles {W}>"
        '<w:style w:type="table" w:styleId="A"><w:basedOn w:val="B"/>'
        '<w:tblPr><w:shd w:fill="AAAAAA"/></w:tblPr></w:style>'
        '<w:style w:type="table" w:styleId="B"><w:basedOn w:val="A"/>'
        '<w:tblPr><w:shd w:fill="BBBBBB"/></w:tblPr></w:style>'
        "</w:styles>",
        None,
    )
    resolved_cycle = resolve_table_style(cycle, "A")
    assert resolved_cycle.shd == "#aaaaaa"


def test_style_resolver_theme_slots_toggles_and_cell_precedence() -> None:
    styles_xml = (
        f"<w:styles {W}>"
        "<w:docDefaults><w:rPrDefault><w:rPr><w:b/><w:caps/></w:rPr>"
        "</w:rPrDefault></w:docDefaults>"
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
        '<w:name w:val="Normal"/><w:pPr><w:ind w:left="720"/></w:pPr>'
        "<w:rPr><w:b/>"
        '<w:highlight w:val="yellow"/>'
        '<w:rFonts w:asciiTheme="minorHAnsi" w:hAnsiTheme="majorHAnsi" '
        'w:cstheme="minorBidi" w:eastAsiaTheme="majorEastAsia"/>'
        '<w:color w:val="auto" w:themeColor="accent1" w:themeShade="80"/>'
        '<w:u w:themeColor="accent2"/>'
        "</w:rPr></w:style>"
        '<w:style w:type="paragraph" w:styleId="Toggles">'
        '<w:basedOn w:val="Normal"/><w:rPr><w:b/><w:caps/></w:rPr></w:style>'
        '<w:style w:type="character" w:styleId="Both">'
        "<w:rPr><w:b/><w:caps/></w:rPr></w:style>"
        '<w:style w:type="paragraph" w:styleId="Heading2"/>'
        '<w:style w:type="paragraph" w:styleId="TOCHead">'
        '<w:name w:val="TOC Heading Custom"/></w:style>'
        '<w:style w:type="paragraph" w:styleId="toc1">'
        '<w:name w:val="toc 1"/></w:style>'
        '<w:style w:type="table" w:styleId="CellTable">'
        '<w:pPr><w:jc w:val="right"/></w:pPr>'
        '<w:tblStylePr w:type="wholeTable">'
        '<w:pPr><w:jc w:val="center"/><w:ind w:firstLine="120"/>'
        '<w:spacing w:after="60"/></w:pPr>'
        "</w:tblStylePr></w:style>"
        "</w:styles>"
    )
    data = parse_styles_xml(styles_xml, None)
    theme = Theme(
        major_latin="Calibri Light",
        minor_latin="Calibri",
        major_east_asia="Yu Gothic Light",
        minor_east_asia="Yu Gothic",
        major_complex_script="Times New Roman",
        minor_complex_script="Arial",
        colors={"accent1": "4472C4", "accent2": "ED7D31"},
    )
    resolver = create_style_resolver(data, theme)
    merged = resolver.run(None, IRRunProps(highlight=None))
    assert merged.bold is False and merged.caps is True
    assert merged.highlight is None
    assert merged.font_ascii == "Calibri"
    assert merged.font_h_ansi == "Calibri Light"
    assert merged.font_cs == "Arial"
    assert merged.font_east_asia == "Yu Gothic Light"
    assert merged.color == ooxml.apply_tint_shade("4472C4", None, "80")
    assert merged.underline is True and merged.underline_color == "ED7D31"
    assert resolver.run(None, IRRunProps()).highlight == "yellow"
    toggled = resolver.run("Toggles", IRRunProps(style_id="Both"))
    assert toggled.bold is True and toggled.caps is True
    assert resolver.run("Toggles", IRRunProps(style_id="Both")) is toggled
    direct = resolver.run("Toggles", IRRunProps(style_id="Both", bold=False))
    assert direct.bold is False
    assert resolver.run("Unknown", IRRunProps()).bold is True

    para = resolver.para(IRParaProps())
    assert para.indent_left_twips == 720 and para.style_id is None
    cell_para = resolver.para_in_cell(IRParaProps(style_id="Normal"), "CellTable")
    assert cell_para.align == "center"
    assert cell_para.indent_first_line_twips == 120
    assert cell_para.indent_left_twips == 720
    assert cell_para.space_after_twips is None
    assert cell_para.style_id == "Normal"
    direct_cell = resolver.para_in_cell(
        IRParaProps(style_id="Normal", align="left", indent_first_line_twips=0),
        "CellTable",
    )
    assert direct_cell.align == "left"
    assert direct_cell.indent_first_line_twips == 0
    plain_cell = resolver.para_in_cell(IRParaProps(style_id="Normal"))
    assert plain_cell.align is None and plain_cell.indent_left_twips == 720
    assert resolver.is_heading("Heading2") is True
    assert resolver.is_heading("TOCHead") is True
    assert resolver.is_heading("toc1") is False


def test_merge_run_and_merge_props_identity_and_missing_semantics() -> None:
    base_para = IRParaProps(
        shd="#111111", list=IRParaListRef(num_id="2", level=0)
    )
    assert merge_props(base_para, IRParaProps()) is base_para
    assert merge_props(base_para, IRParaProps(shd=MISSING)).shd == "#111111"
    assert merge_props(base_para, IRParaProps(shd=None)).shd is None
    section_base = IRParaProps(
        section_page_number_set=True, section_extra_xml=("<w:bidi/>",)
    )
    unchanged = merge_props(section_base, IRParaProps())
    assert unchanged is section_base
    assert unchanged.section_page_number_set is True
    assert unchanged.section_extra_xml == ("<w:bidi/>",)
    overridden = merge_props(
        IRParaProps(),
        IRParaProps(section_page_number_set=True, section_extra_xml=("<w:p/>",)),
    )
    assert overridden.section_page_number_set is True
    assert overridden.section_extra_xml == ("<w:p/>",)
    partial = merge_props(
        IRParaProps(),
        IRParaProps(list=IRParaListRef(num_id="", level=1)),
    )
    assert partial.list == IRParaListRef(num_id="", level=1)

    base_run = IRRunProps(
        font_ascii="A",
        font_theme_ascii="minorHAnsi",
        font_h_ansi="B",
        font_theme_h_ansi="majorHAnsi",
        font_cs="C",
        font_theme_cs="minorBidi",
        font_east_asia="D",
        font_theme_east_asia="majorEastAsia",
        color="111111",
        color_theme="accent1",
        color_theme_tint="10",
        color_theme_shade="20",
        underline=True,
        underline_style="double",
        underline_color="222222",
        underline_color_theme="accent2",
        highlight="yellow",
    )
    assert merge_run(base_run, IRRunProps()) is base_run
    changed = merge_run(
        base_run,
        IRRunProps(
            font_h_ansi="E",
            color_theme="accent2",
            underline=True,
            highlight=None,
        ),
    )
    assert changed.font_ascii == "A" and changed.font_theme_ascii == "minorHAnsi"
    assert changed.font_cs == "C" and changed.font_theme_cs == "minorBidi"
    assert changed.font_east_asia == "D"
    assert changed.font_h_ansi == "E" and changed.font_theme_h_ansi is None
    assert changed.color is None and changed.color_theme == "accent2"
    assert changed.color_theme_tint is None and changed.color_theme_shade is None
    assert changed.underline is True and changed.underline_style is None
    assert changed.underline_color is None and changed.underline_color_theme is None
    assert changed.highlight is None


def test_numbering_edge_cases_sparse_levels_and_override_guards() -> None:
    assert EMPTY_NUMBERING == {}
    assert parse_numbering_xml(f"<w:numbering {W}/>") == EMPTY_NUMBERING
    numbering_xml = (
        f"<w:numbering {W}>"
        '<w:abstractNum w:abstractNumId="0">'
        '<w:lvl><w:numFmt w:val="bullet"/><w:lvlText/>'
        '<w:suff w:val="space"/><w:lvlJc w:val="left"/><w:isLgl/></w:lvl>'
        '<w:lvl w:ilvl="1"><w:start w:val="4"/><w:lvlText w:val="%2)"/></w:lvl>'
        '<w:lvl w:ilvl="9"><w:lvlText w:val="bad"/></w:lvl>'
        '<w:lvl w:ilvl="-1"><w:lvlText w:val="bad"/></w:lvl>'
        '<w:lvl w:ilvl="3"><w:pPr><w:ind w:start="900" w:hanging="100"/></w:pPr>'
        "<w:rPr><w:i/></w:rPr></w:lvl>"
        "</w:abstractNum>"
        '<w:abstractNum w:abstractNumId="1"><w:numStyleLink w:val="Other"/>'
        "</w:abstractNum>"
        '<w:abstractNum><w:lvl w:ilvl="0"/></w:abstractNum>'
        '<w:num w:numId="10"><w:abstractNumId w:val="0"/></w:num>'
        '<w:num w:numId="11"><w:abstractNumId w:val="0"/>'
        '<w:lvlOverride w:ilvl="-1"><w:startOverride w:val="99"/></w:lvlOverride>'
        '<w:lvlOverride w:ilvl="9"><w:lvl w:ilvl="9"/></w:lvlOverride>'
        '<w:lvlOverride><w:lvl><w:numFmt w:val="decimal"/>'
        '<w:lvlText w:val="%1."/></w:lvl>'
        '<w:startOverride w:val="6"/></w:lvlOverride>'
        '<w:lvlOverride w:ilvl="3"><w:startOverride w:val="8"/></w:lvlOverride>'
        '<w:lvlOverride w:ilvl="2"><w:startOverride w:val="5"/></w:lvlOverride>'
        "</w:num>"
        '<w:num w:numId="12"><w:abstractNumId w:val="1"/></w:num>'
        '<w:num w:numId="13"><w:abstractNumId w:val="99"/></w:num>'
        '<w:num w:numId="14"/>'
        '<w:num><w:abstractNumId w:val="0"/></w:num>'
        "</w:numbering>"
    )
    data = parse_numbering_xml(numbering_xml)
    assert list(data) == ["10", "11", "12"]
    first = data["10"]
    assert len(first.levels) == 4 and first.levels[2] is None
    level0 = first.levels[0]
    assert level0 is not None
    assert level0.format == "bullet" and level0.lvl_text == ""
    assert level0.start == 1 and level0.suffix == "space" and level0.jc == "left"
    assert level0.is_legal is True and level0.marker_run_props is None
    level1 = first.levels[1]
    assert level1 is not None and level1.start == 4 and level1.lvl_text == "%2)"
    level3 = first.levels[3]
    assert level3 is not None
    assert level3.format == "decimal" and level3.lvl_text == "%4."
    assert level3.indent_left_twips == 900 and level3.hanging_twips == 100
    assert level3.marker_run_props is not None and level3.marker_run_props.italic is True

    second = data["11"]
    assert second.counter_group == "10"
    assert second.start_overrides == ((0, 6), (3, 8))
    assert second.levels[0] is not None and second.levels[0].start == 6
    assert second.levels[1] is not None and second.levels[1].start == 4
    assert second.levels[2] is None
    assert second.levels[3] is not None and second.levels[3].start == 8
    assert second.base_levels is not None
    assert second.base_levels[0] is not None and second.base_levels[0].start == 1
    assert second.base_levels[3] is not None and second.base_levels[3].start == 1
    linked = data["12"]
    assert linked.levels == () and linked.style_link is None
    assert linked.num_style_link == "Other" and linked.counter_group == "12"

    lvl = _node(
        f'<w:lvl {W} w:ilvl="4"><w:pPr>'
        '<w:ind w:left="200" w:hanging="50"/></w:pPr></w:lvl>'
    )
    direct = parse_level(lvl, 4)
    assert direct.lvl_text == "%5." and direct.format == "decimal"
    assert direct.start == 1 and direct.suffix == "tab"
    assert direct.indent_left_twips == 200 and direct.hanging_twips == 50
    assert parse_level(_node(f'<w:lvl {W}><w:lvlText w:val=""/></w:lvl>'), 0).lvl_text == ""
    levels = parse_levels(
        _node(
            f'<w:abstractNum {W}><w:lvl w:ilvl="2">'
            '<w:numFmt w:val="bullet"/></w:lvl></w:abstractNum>'
        )
    )
    assert len(levels) == 3 and levels[0] is None and levels[1] is None
    assert levels[2] is not None and levels[2].format == "bullet"


def test_parse_wml_xml_error_contract_and_empty_input() -> None:
    with pytest.raises(WmlXmlError) as exc_info:
        parse_wml_xml("<w:p><w:r></w:p>", "word/document.xml")
    error = exc_info.value
    assert isinstance(error, XmlError)
    assert "Failed to parse word/document.xml" in str(error)
    assert error.__cause__ is None
    assert error.__suppress_context__ is True
    assert parse_wml_xml("", "empty.xml") == []
