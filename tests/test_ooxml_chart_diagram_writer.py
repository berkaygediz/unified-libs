# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for OOXML chart writer, ChartEx parser, embedded XLSX, and Diagram 5-part writer."""

from __future__ import annotations

from unified_libs.ooxml.chart_writer import (
    build_embedded_chart_xlsx,
    emit_chart_xml,
    parse_chartex_xml,
    parse_embedded_chart_xlsx,
    update_chart_spec_from_xlsx,
)
from unified_libs.ooxml.charts import ChartAxis, ChartSeries, ChartSpec, parse_chart_xml
from unified_libs.ooxml.diagram import (
    DiagramLayoutKind,
    DiagramNode,
    DiagramSpec,
    emit_diagram_parts,
    parse_diagram_data_xml,
)


def test_chart_emit_roundtrip_all_kinds() -> None:
    for kind in ("col", "bar", "line", "area", "pie", "doughnut", "scatter", "radar"):
        spec = ChartSpec(
            kind=kind,  # type: ignore[arg-type]
            grouping="clustered" if kind in ("col", "bar") else "standard",
            title=f"Sample {kind}",
            categories=("Q1", "Q2", "Q3"),
            series=(
                ChartSeries(
                    name="Alpha",
                    values=(10.0, 25.5, 18.0),
                    x_values=(1.0, 2.0, 3.0) if kind == "scatter" else (),
                    fill_color="#4472c4",
                    stroke_color="#4472c4",
                ),
                ChartSeries(
                    name="Beta",
                    values=(14.0, 19.0, 31.0),
                    x_values=(1.0, 2.0, 3.0) if kind == "scatter" else (),
                    fill_color="#ed7d31",
                    stroke_color="#ed7d31",
                ),
            ),
            legend_pos="b",
            cat_axis=ChartAxis(kind="cat", position="b"),
            val_axis=ChartAxis(kind="val", position="l", show_gridlines=True),
            show_data_labels=True,
        )
        xml = emit_chart_xml(spec, external_data_rid="rId1")
        assert 'c:externalData r:id="rId1"' in xml
        parsed = parse_chart_xml(xml)
        assert parsed is not None
        assert parsed.kind == kind
        assert parsed.title == f"Sample {kind}"
        assert parsed.legend_pos == "b"
        assert len(parsed.series) == 2
        assert parsed.series[0].name == "Alpha"
        assert parsed.series[0].values == (10.0, 25.5, 18.0)


def test_embedded_chart_xlsx_build_parse_and_update() -> None:
    spec = ChartSpec(
        kind="col",
        title="Revenue",
        categories=("Jan", "Feb", "Mar"),
        series=(
            ChartSeries(name="2025", values=(100.0, 120.0, 150.0)),
            ChartSeries(name="2026", values=(130.0, 145.0, 190.0)),
        ),
        legend_pos="b",
    )
    xlsx = build_embedded_chart_xlsx(spec)
    parsed = parse_embedded_chart_xlsx(xlsx)
    assert parsed is not None
    cats, sers = parsed
    assert cats == ("Jan", "Feb", "Mar")
    assert sers[0] == ("2025", (100.0, 120.0, 150.0))
    assert sers[1] == ("2026", (130.0, 145.0, 190.0))

    edited_spec = ChartSpec(
        kind="col",
        title="Revenue",
        categories=("Jan", "Feb", "Mar", "Apr"),
        series=(ChartSeries(name="Actual", values=(10.0, 20.0, 30.0, 40.0)),),
        legend_pos="b",
    )
    updated = update_chart_spec_from_xlsx(spec, build_embedded_chart_xlsx(edited_spec))
    assert updated is not None
    assert updated.categories == ("Jan", "Feb", "Mar", "Apr")
    assert len(updated.series) == 1
    assert updated.series[0].name == "Actual"
    assert updated.series[0].values == (10.0, 20.0, 30.0, 40.0)


def test_parse_chartex_waterfall_and_funnel() -> None:
    cx_xml = (
        '<cx:chartSpace xmlns:cx="http://schemas.microsoft.com/office/drawing/2014/chartex">'
        "<cx:chartData>"
        '<cx:data id="0">'
        '<cx:strDim type="cat"><cx:lvl ptCount="3">'
        '<cx:pt idx="0">Start</cx:pt><cx:pt idx="1">Delta</cx:pt><cx:pt idx="2">End</cx:pt>'
        "</cx:lvl></cx:strDim>"
        '<cx:numDim type="val"><cx:lvl ptCount="3">'
        '<cx:pt idx="0">100</cx:pt><cx:pt idx="1">40</cx:pt><cx:pt idx="2">140</cx:pt>'
        "</cx:lvl></cx:numDim>"
        "</cx:data>"
        "</cx:chartData>"
        "<cx:chart>"
        "<cx:title>Bridge</cx:title>"
        "<cx:plotArea><cx:plotAreaRegion>"
        '<cx:series layoutId="waterfall"><cx:tx>Cash</cx:tx><cx:dataId val="0"/></cx:series>'
        "</cx:plotAreaRegion></cx:plotArea>"
        '<cx:legend pos="b"/>'
        "</cx:chart></cx:chartSpace>"
    )
    spec = parse_chartex_xml(cx_xml)
    assert spec is not None
    assert spec.kind == "col"
    assert spec.title == "Bridge"
    assert spec.categories == ("Start", "Delta", "End")
    assert spec.series[0].values == (100.0, 40.0, 140.0)


def test_diagram_emit_and_parse_all_8_layouts() -> None:
    layouts: tuple[DiagramLayoutKind, ...] = (
        "list",
        "process",
        "cycle",
        "hierarchy",
        "pyramid",
        "radial",
        "matrix",
        "venn",
    )
    nodes = (
        DiagramNode(
            id="n1",
            text="Plan",
            children=(DiagramNode(id="n1a", text="Scope"),),
        ),
        DiagramNode(id="n2", text="Build"),
        DiagramNode(id="n3", text="Verify"),
    )
    for layout in layouts:
        spec = DiagramSpec(layout=layout, nodes=nodes)
        parts = emit_diagram_parts(spec)
        assert set(parts) == {"data", "layout", "quickStyle", "colors", "drawing"}
        assert "dsp:sp" in parts["drawing"]
        parsed = parse_diagram_data_xml(parts["data"])
        assert parsed is not None
        assert parsed.layout == layout
        assert [n.text for n in parsed.nodes] == ["Plan", "Build", "Verify"]
        assert [c.text for c in parsed.nodes[0].children] == ["Scope"]
