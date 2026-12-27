# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for pure-stdlib DrawingML chart XML parsing."""

from __future__ import annotations

from unified_libs.ooxml.charts import (
    DEFAULT_CHART_PALETTE,
    parse_chart_xml,
)
from unified_libs.ooxml.theme import Theme

_COL_CHART_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"
              xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <c:chart>
    <c:title><c:tx><c:rich>
      <a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>Quarterly Sales</a:t></a:r></a:p>
    </c:rich></c:tx></c:title>
    <c:plotArea>
      <c:barChart>
        <c:barDir val="col"/>
        <c:grouping val="clustered"/>
        <c:ser>
          <c:idx val="0"/><c:order val="0"/>
          <c:tx><c:strRef><c:strCache>
            <c:ptCount val="1"/><c:pt idx="0"><c:v>North</c:v></c:pt>
          </c:strCache></c:strRef></c:tx>
          <c:spPr><a:solidFill><a:srgbClr val="004586"/></a:solidFill></c:spPr>
          <c:cat><c:strRef><c:strCache><c:ptCount val="3"/>
            <c:pt idx="0"><c:v>Q1</c:v></c:pt>
            <c:pt idx="1"><c:v>Q2</c:v></c:pt>
            <c:pt idx="2"><c:v>Q3</c:v></c:pt>
          </c:strCache></c:strRef></c:cat>
          <c:val><c:numRef><c:numCache><c:ptCount val="3"/>
            <c:pt idx="0"><c:v>9.1</c:v></c:pt>
            <c:pt idx="1"><c:v>2.4</c:v></c:pt>
            <c:pt idx="2"><c:v>5.5</c:v></c:pt>
          </c:numCache></c:numRef></c:val>
        </c:ser>
        <c:ser>
          <c:idx val="1"/><c:order val="1"/>
          <c:tx><c:v>South</c:v></c:tx>
          <c:spPr><a:solidFill><a:schemeClr val="accent2"/></a:solidFill></c:spPr>
          <c:val><c:numRef><c:numCache><c:ptCount val="3"/>
            <c:pt idx="0"><c:v>3.2</c:v></c:pt>
            <c:pt idx="1"><c:v>8.8</c:v></c:pt>
            <c:pt idx="2"><c:v>4.0</c:v></c:pt>
          </c:numCache></c:numRef></c:val>
        </c:ser>
        <c:gapWidth val="100"/>
      </c:barChart>
      <c:catAx><c:axId val="1"/><c:axPos val="b"/><c:delete val="0"/></c:catAx>
      <c:valAx>
        <c:axId val="2"/><c:axPos val="l"/><c:delete val="0"/>
        <c:scaling><c:min val="0"/><c:max val="12"/></c:scaling>
        <c:majorUnit val="2"/>
        <c:majorGridlines><c:spPr><a:ln>
          <a:solidFill><a:srgbClr val="cccccc"/></a:solidFill>
        </a:ln></c:spPr></c:majorGridlines>
      </c:valAx>
    </c:plotArea>
    <c:legend><c:legendPos val="r"/></c:legend>
  </c:chart>
</c:chartSpace>"""


def test_parse_clustered_column_chart_with_theme_color() -> None:
    theme = Theme(colors={"accent2": "ED7D31"})
    spec = parse_chart_xml(_COL_CHART_XML, theme=theme)
    assert spec is not None
    assert spec.kind == "col"
    assert spec.grouping == "clustered"
    assert spec.title == "Quarterly Sales"
    assert spec.categories == ("Q1", "Q2", "Q3")
    assert spec.legend_pos == "r"
    assert spec.gap_width_pct == 100.0
    assert len(spec.series) == 2
    assert spec.series[0].name == "North"
    assert spec.series[0].fill_color == "#004586"
    assert spec.series[0].values == (9.1, 2.4, 5.5)
    assert spec.series[1].name == "South"
    assert spec.series[1].fill_color == "#ed7d31"
    assert spec.val_axis is not None
    assert spec.val_axis.min_value == 0.0
    assert spec.val_axis.max_value == 12.0
    assert spec.val_axis.major_unit == 2.0
    assert spec.val_axis.show_gridlines is True
    assert spec.val_axis.gridline_color == "#cccccc"


def test_parse_pie_and_scatter_and_horizontal_bar_charts() -> None:
    pie_xml = """<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"
        xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
      <c:chart><c:plotArea><c:doughnutChart>
        <c:holeSize val="60"/>
        <c:ser>
          <c:idx val="0"/>
          <c:dPt><c:idx val="1"/><c:spPr>
            <a:solidFill><a:srgbClr val="112233"/></a:solidFill>
          </c:spPr></c:dPt>
          <c:cat><c:strLit>
            <c:ptCount val="2"/>
            <c:pt idx="0"><c:v>A</c:v></c:pt><c:pt idx="1"><c:v>B</c:v></c:pt>
          </c:strLit></c:cat>
          <c:val><c:numLit>
            <c:ptCount val="2"/>
            <c:pt idx="0"><c:v>30</c:v></c:pt><c:pt idx="1"><c:v>70</c:v></c:pt>
          </c:numLit></c:val>
        </c:ser>
      </c:doughnutChart></c:plotArea></c:chart>
    </c:chartSpace>"""
    pie = parse_chart_xml(pie_xml)
    assert pie is not None
    assert pie.kind == "doughnut"
    assert pie.hole_size_pct == 60.0
    assert pie.series[0].point_colors == (DEFAULT_CHART_PALETTE[0], "#112233")

    scatter_xml = """<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart">
      <c:chart><c:plotArea><c:scatterChart><c:ser>
        <c:xVal><c:numLit>
          <c:ptCount val="2"/>
          <c:pt idx="0"><c:v>1</c:v></c:pt><c:pt idx="1"><c:v>2</c:v></c:pt>
        </c:numLit></c:xVal>
        <c:yVal><c:numLit>
          <c:ptCount val="2"/>
          <c:pt idx="0"><c:v>4</c:v></c:pt><c:pt idx="1"><c:v>9</c:v></c:pt>
        </c:numLit></c:yVal>
      </c:ser></c:scatterChart></c:plotArea></c:chart>
    </c:chartSpace>"""
    sc = parse_chart_xml(scatter_xml)
    assert sc is not None
    assert sc.kind == "scatter"
    assert sc.series[0].x_values == (1.0, 2.0)
    assert sc.series[0].values == (4.0, 9.0)

    hbar_xml = """<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart">
      <c:chart><c:plotArea><c:barChart><c:barDir val="bar"/><c:grouping val="stacked"/>
        <c:ser><c:val><c:numLit>
          <c:ptCount val="1"/><c:pt idx="0"><c:v>5</c:v></c:pt>
        </c:numLit></c:val></c:ser>
      </c:barChart></c:plotArea></c:chart>
    </c:chartSpace>"""
    hb = parse_chart_xml(hbar_xml)
    assert hb is not None
    assert hb.kind == "bar"
    assert hb.grouping == "stacked"


def test_parse_empty_or_non_chart_returns_none() -> None:
    empty = "<c:chartSpace xmlns:c='http://schemas.openxmlformats.org/drawingml/2006/chart'/>"
    assert parse_chart_xml(empty) is None


def test_parse_modern_chart_auto_title_overlap_and_nofill_axis() -> None:
    xml = """<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"
        xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
        xmlns:c14="http://schemas.microsoft.com/office/drawing/2007/8/2/chart">
      <c:lang val="tr-TR"/>
      <c14:style val="102"/>
      <c:chart>
        <c:title><c:overlay val="0"/></c:title>
        <c:autoTitleDeleted val="0"/>
        <c:plotArea>
          <c:barChart><c:barDir val="col"/><c:grouping val="clustered"/>
            <c:ser><c:idx val="0"/><c:val><c:numLit>
              <c:ptCount val="1"/><c:pt idx="0"><c:v>3</c:v></c:pt>
            </c:numLit></c:val></c:ser>
            <c:ser><c:idx val="1"/><c:val><c:numLit>
              <c:ptCount val="1"/><c:pt idx="0"><c:v>5</c:v></c:pt>
            </c:numLit></c:val></c:ser>
          </c:barChart>
          <c:valAx>
            <c:axPos val="l"/>
            <c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr>
          </c:valAx>
        </c:plotArea>
      </c:chart>
    </c:chartSpace>"""
    spec = parse_chart_xml(xml)
    assert spec is not None
    assert spec.title == "Grafik Başlığı"
    assert spec.overlap_pct == -27.0
    assert spec.gap_width_pct == 219.0
    assert spec.val_axis is not None and spec.val_axis.has_line is False
