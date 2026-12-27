# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-stdlib DrawingML chart writer, ChartEx reader, and embedded XLSX helper."""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass
from xml.sax.saxutils import escape

from unified_libs.ooxml.charts import (
    DEFAULT_CHART_PALETTE,
    ChartAxis,
    ChartKind,
    ChartSeries,
    ChartSpec,
    LegendPosition,
)
from unified_libs.ooxml.theme import EMPTY_THEME, Theme
from unified_libs.xml.fastparse import parse_with_expat
from unified_libs.xml.model import XmlNode
from unified_libs.xml.nodes import attr, el, els, root_el, text_of

__all__ = [
    "ChartPayload",
    "build_embedded_chart_xlsx",
    "emit_chart_xml",
    "parse_chartex_xml",
    "parse_embedded_chart_xlsx",
    "update_chart_spec_from_xlsx",
]


@dataclass(frozen=True, slots=True)
class ChartPayload:
    """Preserved/editable OOXML chart parts for lossless DOCX round-trip."""

    chart_xml: str
    style_xml: str | None = None
    colors_xml: str | None = None
    xlsx_bytes: bytes | None = None
    chart_id: str | None = None

_C_NS = "http://schemas.openxmlformats.org/drawingml/2006/chart"
_A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
_R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_XML_DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
_ZIP_DT = (2020, 1, 1, 0, 0, 0)


def _col_letter(index: int) -> str:
    """0-indexed column -> spreadsheet column letters (0 -> 'A', 26 -> 'AA')."""
    n = index + 1
    out = ""
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out = chr(ord("A") + rem) + out
    return out


def _clean_hex(color: str | None, fallback: str) -> str:
    raw = (color or fallback).lstrip("#").strip().upper()
    if len(raw) == 6 and all(c in "0123456789ABCDEF" for c in raw):
        return raw
    return fallback.lstrip("#").upper()


def _str_cache_xml(values: tuple[str, ...]) -> str:
    pts = "".join(
        f'<c:pt idx="{i}"><c:v>{escape(v)}</c:v></c:pt>' for i, v in enumerate(values)
    )
    return f'<c:strCache><c:ptCount val="{len(values)}"/>{pts}</c:strCache>'


def _num_cache_xml(values: tuple[float | None, ...]) -> str:
    pts = "".join(
        f'<c:pt idx="{i}"><c:v>{v:g}</c:v></c:pt>'
        for i, v in enumerate(values)
        if v is not None
    )
    return (
        f'<c:numCache><c:formatCode>General</c:formatCode>'
        f'<c:ptCount val="{len(values)}"/>{pts}</c:numCache>'
    )


def _series_sp_pr(series: ChartSeries, idx: int, kind: ChartKind) -> str:
    fallback = DEFAULT_CHART_PALETTE[idx % len(DEFAULT_CHART_PALETTE)]
    fill_hex = _clean_hex(series.fill_color, fallback)
    stroke_hex = _clean_hex(series.stroke_color or series.fill_color, fallback)
    if kind in ("line", "scatter", "radar"):
        return (
            f'<c:spPr><a:ln w="28575"><a:solidFill><a:srgbClr val="{stroke_hex}"/>'
            f"</a:solidFill></a:ln></c:spPr>"
        )
    return f'<c:spPr><a:solidFill><a:srgbClr val="{fill_hex}"/></a:solidFill></c:spPr>'


def _title_xml(title: str) -> str:
    return (
        "<c:title><c:tx><c:rich>"
        "<a:bodyPr/><a:lstStyle/>"
        "<a:p><a:pPr><a:defRPr/></a:pPr>"
        f"<a:r><a:rPr lang=\"en-US\"/><a:t>{escape(title)}</a:t></a:r>"
        "</a:p></c:rich></c:tx><c:overlay val=\"0\"/></c:title>"
    )


def emit_chart_xml(
    spec: ChartSpec,
    *,
    external_data_rid: str | None = None,
) -> str:
    """Serialize a :class:`ChartSpec` to valid OOXML ``c:chartSpace`` XML."""
    cats = spec.categories
    n_cats = max(len(cats), max((len(s.values) for s in spec.series), default=0))
    if not cats and n_cats > 0:
        cats = tuple(f"Category {i + 1}" for i in range(n_cats))

    cat_end_row = max(2, n_cats + 1)
    cat_ref = f"Sheet1!$A$2:$A${cat_end_row}"

    series_xml_parts: list[str] = []
    for idx, s in enumerate(spec.series):
        col = _col_letter(idx + 1)
        tx_xml = (
            f"<c:tx><c:strRef><c:f>Sheet1!${col}$1</c:f>"
            f"{_str_cache_xml((s.name,))}</c:strRef></c:tx>"
        )
        sp_pr = _series_sp_pr(s, idx, spec.kind)
        dpt_xml = ""
        if spec.kind in ("pie", "doughnut"):
            dpts: list[str] = []
            for pi in range(len(s.values)):
                pt_col = (
                    s.point_colors[pi]
                    if pi < len(s.point_colors) and s.point_colors[pi]
                    else DEFAULT_CHART_PALETTE[pi % len(DEFAULT_CHART_PALETTE)]
                )
                dpts.append(
                    f'<c:dPt><c:idx val="{pi}"/>'
                    f'<c:spPr><a:solidFill><a:srgbClr val="{_clean_hex(pt_col, "#4472c4")}"/>'
                    "</a:solidFill></c:spPr></c:dPt>"
                )
            dpt_xml = "".join(dpts)

        val_end_row = max(2, len(s.values) + 1)
        val_ref = f"Sheet1!${col}$2:${col}${val_end_row}"
        if spec.kind == "scatter":
            xs = s.x_values or tuple(float(i + 1) for i in range(len(s.values)))
            x_ref = f"Sheet1!$A$2:$A${max(2, len(xs) + 1)}"
            data_xml = (
                f"<c:xVal><c:numRef><c:f>{x_ref}</c:f>{_num_cache_xml(xs)}</c:numRef></c:xVal>"
                f"<c:yVal><c:numRef><c:f>{val_ref}</c:f>"
                f"{_num_cache_xml(s.values)}</c:numRef></c:yVal>"
            )
        else:
            data_xml = (
                f"<c:cat><c:strRef><c:f>{cat_ref}</c:f>{_str_cache_xml(cats)}</c:strRef></c:cat>"
                f"<c:val><c:numRef><c:f>{val_ref}</c:f>"
                f"{_num_cache_xml(s.values)}</c:numRef></c:val>"
            )
        series_xml_parts.append(
            f'<c:ser><c:idx val="{idx}"/><c:order val="{idx}"/>'
            f"{tx_xml}{sp_pr}{dpt_xml}{data_xml}</c:ser>"
        )

    dlbls_xml = (
        '<c:dLbls><c:showLegendKey val="0"/><c:showVal val="1"/>'
        '<c:showCatName val="0"/><c:showSerName val="0"/>'
        '<c:showPercent val="0"/></c:dLbls>'
        if spec.show_data_labels
        else ""
    )
    series_xml = "".join(series_xml_parts)
    cat_ax_id = "1001"
    val_ax_id = "1002"
    ax_ids = f'<c:axId val="{cat_ax_id}"/><c:axId val="{val_ax_id}"/>'

    if spec.kind in ("col", "bar"):
        bar_dir = "bar" if spec.kind == "bar" else "col"
        grp = (
            spec.grouping
            if spec.grouping in ("clustered", "stacked", "percentStacked")
            else "clustered"
        )
        gap = max(0, min(500, round(spec.gap_width_pct)))
        ov = max(-100, min(100, round(spec.overlap_pct)))
        ov_xml = f'<c:overlap val="{ov}"/>' if ov != 0 else ""
        plot_inner = (
            f'<c:barChart><c:barDir val="{bar_dir}"/><c:grouping val="{grp}"/>'
            f'<c:varyColors val="0"/>{series_xml}{dlbls_xml}'
            f'<c:gapWidth val="{gap}"/>{ov_xml}{ax_ids}</c:barChart>'
        )
    elif spec.kind == "line":
        grp = (
            spec.grouping
            if spec.grouping in ("standard", "stacked", "percentStacked")
            else "standard"
        )
        plot_inner = (
            f'<c:lineChart><c:grouping val="{grp}"/><c:varyColors val="0"/>'
            f"{series_xml}{dlbls_xml}{ax_ids}</c:lineChart>"
        )
    elif spec.kind == "area":
        grp = (
            spec.grouping
            if spec.grouping in ("standard", "stacked", "percentStacked")
            else "standard"
        )
        plot_inner = (
            f'<c:areaChart><c:grouping val="{grp}"/><c:varyColors val="0"/>'
            f"{series_xml}{dlbls_xml}{ax_ids}</c:areaChart>"
        )
    elif spec.kind == "pie":
        plot_inner = (
            f'<c:pieChart><c:varyColors val="1"/>{series_xml}{dlbls_xml}</c:pieChart>'
        )
    elif spec.kind == "doughnut":
        hole = max(10, min(90, round(spec.hole_size_pct)))
        plot_inner = (
            f'<c:doughnutChart><c:varyColors val="1"/>{series_xml}{dlbls_xml}'
            f'<c:holeSize val="{hole}"/></c:doughnutChart>'
        )
    elif spec.kind == "scatter":
        plot_inner = (
            f'<c:scatterChart><c:scatterStyle val="lineMarker"/><c:varyColors val="0"/>'
            f"{series_xml}{dlbls_xml}{ax_ids}</c:scatterChart>"
        )
    else:  # radar
        plot_inner = (
            f'<c:radarChart><c:radarStyle val="marker"/><c:varyColors val="0"/>'
            f"{series_xml}{dlbls_xml}{ax_ids}</c:radarChart>"
        )

    axes_xml = ""
    if spec.kind not in ("pie", "doughnut"):
        cat_pos = "l" if spec.kind == "bar" else "b"
        val_pos = "b" if spec.kind == "bar" else "l"
        cat_del = "1" if (spec.cat_axis and spec.cat_axis.deleted) else "0"
        val_del = "1" if (spec.val_axis and spec.val_axis.deleted) else "0"
        show_grid = True if spec.val_axis is None else spec.val_axis.show_gridlines
        grid_xml = (
            '<c:majorGridlines><c:spPr><a:ln w="9525">'
            '<a:solidFill><a:srgbClr val="D9D9D9"/></a:solidFill></a:ln></c:spPr>'
            "</c:majorGridlines>"
            if show_grid
            else ""
        )
        val_scaling = '<c:orientation val="minMax"/>'
        if spec.val_axis is not None:
            if spec.val_axis.min_value is not None:
                val_scaling += f'<c:min val="{spec.val_axis.min_value:g}"/>'
            if spec.val_axis.max_value is not None:
                val_scaling += f'<c:max val="{spec.val_axis.max_value:g}"/>'
        val_sp = (
            '<c:spPr><a:ln><a:noFill/></a:ln></c:spPr>'
            if (spec.val_axis is not None and not spec.val_axis.has_line)
            else ""
        )
        cat_tag = "c:valAx" if spec.kind == "scatter" else "c:catAx"
        axes_xml = (
            f'<{cat_tag}><c:axId val="{cat_ax_id}"/>'
            '<c:scaling><c:orientation val="minMax"/></c:scaling>'
            f'<c:delete val="{cat_del}"/><c:axPos val="{cat_pos}"/>'
            f'<c:tickLblPos val="nextTo"/><c:crossAx val="{val_ax_id}"/>'
            f'<c:crosses val="autoZero"/></{cat_tag}>'
            f'<c:valAx><c:axId val="{val_ax_id}"/>'
            f"<c:scaling>{val_scaling}</c:scaling>"
            f'<c:delete val="{val_del}"/><c:axPos val="{val_pos}"/>'
            f'{grid_xml}<c:tickLblPos val="nextTo"/>{val_sp}'
            f'<c:crossAx val="{cat_ax_id}"/><c:crosses val="autoZero"/></c:valAx>'
        )

    title_block = _title_xml(spec.title) if spec.title else '<c:autoTitleDeleted val="1"/>'
    legend_block = (
        f'<c:legend><c:legendPos val="{spec.legend_pos}"/><c:overlay val="0"/></c:legend>'
        if spec.legend_pos != "none"
        else ""
    )
    ext_data_block = (
        f'<c:externalData r:id="{escape(external_data_rid)}"><c:autoUpdate val="0"/>'
        "</c:externalData>"
        if external_data_rid
        else ""
    )
    lang_block = f'<c:lang val="{escape(spec.lang)}"/>' if spec.lang else '<c:lang val="en-US"/>'

    return (
        f"{_XML_DECL}"
        f'<c:chartSpace xmlns:c="{_C_NS}" xmlns:a="{_A_NS}" xmlns:r="{_R_NS}">'
        f"{lang_block}"
        "<c:chart>"
        f"{title_block}"
        f"<c:plotArea><c:layout/>{plot_inner}{axes_xml}</c:plotArea>"
        f"{legend_block}"
        '<c:plotVisOnly val="1"/>'
        "</c:chart>"
        f"{ext_data_block}"
        "</c:chartSpace>"
    )


def parse_chartex_xml(xml: str, theme: Theme = EMPTY_THEME) -> ChartSpec | None:
    """Parse OOXML ChartEx (``cx:chartSpace``) into a compatible :class:`ChartSpec`."""
    _ = theme
    if not xml or "chartSpace" not in xml:
        return None
    nodes = parse_with_expat(xml)
    if not nodes:
        return None
    root = root_el([n for n in nodes if isinstance(n, XmlNode)], "cx:chartSpace")
    if root is None:
        return None
    data_root = el(root, "cx:chartData")
    chart_el = el(root, "cx:chart")
    if data_root is None or chart_el is None:
        return None

    # Read cached category/numeric dimensions from cx:data elements.
    data_by_id: dict[str, tuple[tuple[str, ...], tuple[float | None, ...]]] = {}
    for dnode in els(data_root, "cx:data"):
        did = attr(dnode, "id") or "0"
        cats: list[str] = []
        vals: list[float | None] = []
        for sdim in els(dnode, "cx:strDim"):
            lvl = el(sdim, "cx:lvl")
            if lvl is not None:
                for pt in els(lvl, "cx:pt"):
                    cats.append(text_of(pt).strip())
        for ndim in els(dnode, "cx:numDim"):
            lvl = el(ndim, "cx:lvl")
            if lvl is not None:
                for pt in els(lvl, "cx:pt"):
                    raw = text_of(pt).strip()
                    try:
                        vals.append(float(raw))
                    except ValueError:
                        vals.append(None)
        data_by_id[did] = (tuple(cats), tuple(vals))

    plot_area = el(chart_el, "cx:plotArea")
    plot_region = el(plot_area, "cx:plotAreaRegion") if plot_area is not None else None
    if plot_region is None:
        return None

    kind: ChartKind = "col"
    categories: tuple[str, ...] = ()
    series_list: list[ChartSeries] = []
    for idx, ser in enumerate(els(plot_region, "cx:series")):
        layout_id = (attr(ser, "layoutId") or "").lower()
        if layout_id in ("funnel",):
            kind = "bar"
        elif layout_id in ("sunburst",):
            kind = "doughnut"
        elif layout_id in ("treemap",):
            kind = "pie"
        elif layout_id in ("waterfall", "clusteredcolumn", "boxwhisker", "paretoline"):
            kind = "col"
        did_el = el(ser, "cx:dataId")
        did = attr(did_el, "val") if did_el is not None else str(idx)
        c_vals, n_vals = data_by_id.get(did or str(idx), ((), ()))
        if c_vals and len(c_vals) > len(categories):
            categories = c_vals
        tx_el = el(ser, "cx:tx")
        name = text_of(tx_el).strip() if tx_el is not None else f"Series {idx + 1}"
        if n_vals:
            series_list.append(
                ChartSeries(
                    name=name or f"Series {idx + 1}",
                    values=n_vals,
                    fill_color=DEFAULT_CHART_PALETTE[idx % len(DEFAULT_CHART_PALETTE)],
                )
            )
    if not series_list:
        return None

    title_el = el(chart_el, "cx:title")
    title = text_of(title_el).strip() if title_el is not None else None
    legend_el = el(chart_el, "cx:legend")
    leg_pos: LegendPosition = "none"
    if legend_el is not None:
        raw_p = attr(legend_el, "pos") or "b"
        if raw_p in ("r", "l", "t", "b", "tr"):
            leg_pos = raw_p  # type: ignore[assignment]
        else:
            leg_pos = "b"

    return ChartSpec(
        kind=kind,
        grouping="clustered",
        title=title or None,
        categories=categories,
        series=tuple(series_list),
        legend_pos=leg_pos,
        cat_axis=ChartAxis(kind="cat", position="b", has_line=True),
        val_axis=ChartAxis(kind="val", position="l", show_gridlines=True, has_line=False),
    )


def build_embedded_chart_xlsx(spec: ChartSpec) -> bytes:
    """Build a minimal, standards-compliant embedded ``.xlsx`` workbook for a chart."""
    cats = spec.categories
    n_rows = max(len(cats), max((len(s.values) for s in spec.series), default=0))
    if not cats and n_rows > 0:
        cats = tuple(f"Category {i + 1}" for i in range(n_rows))

    rows_xml: list[str] = []
    # Header row (row 1): A1 empty, B1.. = series names.
    hdr_cells = ['<c r="A1" t="inlineStr"><is><t></t></is></c>']
    for si, s in enumerate(spec.series):
        col = _col_letter(si + 1)
        hdr_cells.append(f'<c r="{col}1" t="inlineStr"><is><t>{escape(s.name)}</t></is></c>')
    rows_xml.append(f'<row r="1">{"".join(hdr_cells)}</row>')

    # Data rows (row 2..): A = category (or X for scatter), B.. = numeric values.
    for ri in range(n_rows):
        rnum = ri + 2
        if spec.kind == "scatter" and spec.series and ri < len(spec.series[0].x_values):
            xv = spec.series[0].x_values[ri]
            c0 = f'<c r="A{rnum}"><v>{xv:g}</v></c>' if xv is not None else f'<c r="A{rnum}"/>'
        else:
            cat_txt = cats[ri] if ri < len(cats) else f"Category {ri + 1}"
            c0 = f'<c r="A{rnum}" t="inlineStr"><is><t>{escape(cat_txt)}</t></is></c>'
        cells = [c0]
        for si, s in enumerate(spec.series):
            col = _col_letter(si + 1)
            val = s.values[ri] if ri < len(s.values) else None
            if val is not None:
                cells.append(f'<c r="{col}{rnum}"><v>{val:g}</v></c>')
            else:
                cells.append(f'<c r="{col}{rnum}"/>')
        rows_xml.append(f'<row r="{rnum}">{"".join(cells)}</row>')

    sheet_xml = (
        f"{_XML_DECL}"
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<sheetData>{''.join(rows_xml)}</sheetData>"
        "</worksheet>"
    )
    workbook_xml = (
        f"{_XML_DECL}"
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        f'xmlns:r="{_R_NS}">'
        '<sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )
    wb_rels = (
        f"{_XML_DECL}"
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
        "</Relationships>"
    )
    styles_xml = (
        f"{_XML_DECL}"
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="1"><fill><patternFill patternType="none"/></fill></fills>'
        '<borders count="1"><border/></borders>'
        '<cellStyleXfs count="1">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="1">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>'
        "</styleSheet>"
    )
    root_rels = (
        f"{_XML_DECL}"
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    content_types = (
        f"{_XML_DECL}"
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        "</Types>"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in (
            ("[Content_Types].xml", content_types),
            ("_rels/.rels", root_rels),
            ("xl/workbook.xml", workbook_xml),
            ("xl/_rels/workbook.xml.rels", wb_rels),
            ("xl/worksheets/sheet1.xml", sheet_xml),
            ("xl/styles.xml", styles_xml),
        ):
            info = zipfile.ZipInfo(name, date_time=_ZIP_DT)
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, content.encode("utf-8"))
    return buf.getvalue()


def _deep_text(node: XmlNode | None) -> str:
    if node is None:
        return ""
    parts: list[str] = []
    for ch in node.children:
        if isinstance(ch, str):
            parts.append(ch)
        else:
            parts.append(_deep_text(ch))
    return "".join(parts)


def _parse_cell_ref(ref: str) -> tuple[int, int] | None:
    col = 0
    i = 0
    while i < len(ref) and ref[i].isalpha():
        col = col * 26 + (ord(ref[i].upper()) - ord("A") + 1)
        i += 1
    if col <= 0 or i >= len(ref) or not ref[i:].isdigit():
        return None
    return col - 1, int(ref[i:]) - 1


def parse_embedded_chart_xlsx(
    data: bytes,
) -> tuple[tuple[str, ...], tuple[tuple[str, tuple[float | None, ...]], ...]] | None:
    """Read categories and series ``(name, values)`` from an embedded chart ``.xlsx``."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = set(zf.namelist())
            sheet_name = next(
                (
                    n
                    for n in sorted(names)
                    if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
                ),
                None,
            )
            if sheet_name is None:
                return None
            sst: list[str] = []
            if "xl/sharedStrings.xml" in names:
                sst_raw = zf.read("xl/sharedStrings.xml").decode("utf-8", "replace")
                s_nodes = parse_with_expat(sst_raw)
                if s_nodes:
                    sst_root = next((n for n in s_nodes if isinstance(n, XmlNode)), None)
                    if sst_root is not None:
                        for si in els(sst_root, "si"):
                            sst.append(_deep_text(si))
            sheet_xml = zf.read(sheet_name).decode("utf-8", "replace")
    except Exception:
        return None

    nodes = parse_with_expat(sheet_xml)
    if not nodes:
        return None
    ws_root = next((n for n in nodes if isinstance(n, XmlNode)), None)
    if ws_root is None:
        return None
    sdata = el(ws_root, "sheetData")
    if sdata is None:
        return None

    grid: dict[tuple[int, int], tuple[str, float | None]] = {}
    max_r = -1
    max_c = -1
    for row_el in els(sdata, "row"):
        for c_el in els(row_el, "c"):
            ref = attr(c_el, "r") or ""
            pos = _parse_cell_ref(ref)
            if pos is None:
                continue
            ci, ri = pos
            max_c = max(max_c, ci)
            max_r = max(max_r, ri)
            ctype = attr(c_el, "t") or ""
            if ctype == "s":
                v_el = el(c_el, "v")
                v_raw = text_of(v_el).strip() if v_el is not None else ""
                idx = int(v_raw) if v_raw.isdigit() else -1
                txt = sst[idx] if 0 <= idx < len(sst) else ""
                grid[(ri, ci)] = (txt, None)
            elif ctype == "inlineStr":
                is_el = el(c_el, "is")
                txt = _deep_text(is_el)
                grid[(ri, ci)] = (txt, None)
            elif ctype == "str":
                v_el = el(c_el, "v")
                txt = text_of(v_el) if v_el is not None else ""
                grid[(ri, ci)] = (txt, None)
            else:
                v_el = el(c_el, "v")
                raw = text_of(v_el).strip() if v_el is not None else ""
                try:
                    num: float | None = float(raw) if raw else None
                except ValueError:
                    num = None
                grid[(ri, ci)] = (raw, num)

    if max_r < 1 or max_c < 1:
        return None

    cats: list[str] = []
    for ri in range(1, max_r + 1):
        txt, num = grid.get((ri, 0), ("", None))
        cats.append(txt if txt else (f"{num:g}" if num is not None else f"Category {ri}"))

    series_out: list[tuple[str, tuple[float | None, ...]]] = []
    for ci in range(1, max_c + 1):
        hdr_txt, hdr_num = grid.get((0, ci), ("", None))
        name = hdr_txt if hdr_txt else (f"{hdr_num:g}" if hdr_num is not None else f"Series {ci}")
        vals: list[float | None] = []
        for ri in range(1, max_r + 1):
            t_v, n_v = grid.get((ri, ci), ("", None))
            if n_v is None and t_v:
                try:
                    n_v = float(t_v)
                except ValueError:
                    n_v = None
            vals.append(n_v)
        if any(v is not None for v in vals):
            series_out.append((name, tuple(vals)))

    if not series_out:
        return None
    return tuple(cats), tuple(series_out)


def update_chart_spec_from_xlsx(spec: ChartSpec, xlsx_bytes: bytes) -> ChartSpec | None:
    """Apply edited categories and series from ``xlsx_bytes`` onto an existing ``ChartSpec``."""
    parsed = parse_embedded_chart_xlsx(xlsx_bytes)
    if parsed is None:
        return None
    cats, raw_series = parsed
    new_series: list[ChartSeries] = []
    for idx, (name, vals) in enumerate(raw_series):
        prev = spec.series[idx] if idx < len(spec.series) else None
        fill_c = (
            prev.fill_color
            if prev is not None and prev.fill_color
            else DEFAULT_CHART_PALETTE[idx % len(DEFAULT_CHART_PALETTE)]
        )
        stroke_c = prev.stroke_color if prev is not None else fill_c
        pt_colors = prev.point_colors if prev is not None else ()
        if spec.kind in ("pie", "doughnut") and len(pt_colors) < len(vals):
            pt_colors = tuple(
                (
                    pt_colors[i]
                    if i < len(pt_colors) and pt_colors[i]
                    else DEFAULT_CHART_PALETTE[i % len(DEFAULT_CHART_PALETTE)]
                )
                for i in range(len(vals))
            )
        new_series.append(
            ChartSeries(
                name=name,
                values=vals,
                x_values=prev.x_values if prev is not None else (),
                fill_color=fill_c,
                stroke_color=stroke_c,
                point_colors=pt_colors,
            )
        )
    return ChartSpec(
        kind=spec.kind,
        grouping=spec.grouping,
        title=spec.title,
        categories=cats,
        series=tuple(new_series),
        legend_pos=spec.legend_pos,
        cat_axis=spec.cat_axis,
        val_axis=spec.val_axis,
        gap_width_pct=spec.gap_width_pct,
        overlap_pct=spec.overlap_pct,
        hole_size_pct=spec.hole_size_pct,
        show_data_labels=spec.show_data_labels,
        plot_fill=spec.plot_fill,
        plot_stroke=spec.plot_stroke,
        chart_fill=spec.chart_fill,
        chart_stroke=spec.chart_stroke,
        lang=spec.lang,
        style_id=spec.style_id,
    )
