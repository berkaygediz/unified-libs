# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-stdlib DrawingML chart (``c:chartSpace``) parser."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from unified_libs.ooxml.theme import EMPTY_THEME, Theme, apply_tint_shade, theme_color
from unified_libs.xml.fastparse import parse_with_expat
from unified_libs.xml.model import XmlNode, is_element_node
from unified_libs.xml.nodes import attr, children, el, els, find_deep, root_el, text_of

__all__ = [
    "DEFAULT_CHART_PALETTE",
    "ChartAxis",
    "ChartKind",
    "ChartSeries",
    "ChartSpec",
    "LegendPosition",
    "parse_chart_xml",
]

ChartKind = Literal["col", "bar", "line", "area", "pie", "doughnut", "scatter", "radar"]
LegendPosition = Literal["r", "l", "t", "b", "tr", "none"]

# Default accent palette when a chart series declares neither explicit srgbClr
# nor theme color.
DEFAULT_CHART_PALETTE: tuple[str, ...] = (
    "#4472c4",
    "#ed7d31",
    "#a5a5a5",
    "#ffc000",
    "#5b9bd5",
    "#70ad47",
    "#264478",
    "#9e480e",
    "#636363",
    "#997300",
)

_SCHEME_ALIASES: dict[str, str] = {
    "tx1": "dk1",
    "tx2": "dk2",
    "bg1": "lt1",
    "bg2": "lt2",
}


@dataclass(frozen=True, slots=True)
class ChartSeries:
    """One data series inside a DrawingML chart."""

    name: str
    values: tuple[float | None, ...]
    x_values: tuple[float | None, ...] = ()
    fill_color: str | None = None
    stroke_color: str | None = None
    point_colors: tuple[str | None, ...] = ()


@dataclass(frozen=True, slots=True)
class ChartAxis:
    """Parsed category or value axis metadata."""

    kind: Literal["cat", "val"]
    position: Literal["l", "r", "t", "b"]
    deleted: bool = False
    min_value: float | None = None
    max_value: float | None = None
    major_unit: float | None = None
    show_gridlines: bool = False
    gridline_color: str = "#d9d9d9"
    line_color: str = "#b3b3b3"
    has_line: bool = True
    title: str | None = None


@dataclass(frozen=True, slots=True)
class ChartSpec:
    """Normalized chart specification decoupled from any UI or PDF backend."""

    kind: ChartKind
    grouping: str = "clustered"
    title: str | None = None
    categories: tuple[str, ...] = ()
    series: tuple[ChartSeries, ...] = ()
    legend_pos: LegendPosition = "none"
    cat_axis: ChartAxis | None = None
    val_axis: ChartAxis | None = None
    gap_width_pct: float = 150.0
    overlap_pct: float = 0.0
    hole_size_pct: float = 50.0
    show_data_labels: bool = False
    plot_fill: str | None = None
    plot_stroke: str | None = None
    chart_fill: str | None = None
    chart_stroke: str | None = None
    lang: str | None = None
    style_id: int | None = None


def _resolve_color_node(node: XmlNode | None, theme: Theme) -> str | None:
    if node is None:
        return None
    srgb = el(node, "a:srgbClr")
    if srgb is not None:
        val = attr(srgb, "val")
        if val and len(val) == 6:
            return f"#{val.lower()}"
    scheme = el(node, "a:schemeClr")
    if scheme is not None:
        slot = attr(scheme, "val")
        if slot:
            mapped = _SCHEME_ALIASES.get(slot, slot)
            base = theme_color(theme, mapped)
            if base:
                tint_el = el(scheme, "a:tint")
                shade_el = el(scheme, "a:shade")
                lum_mod = el(scheme, "a:lumMod")
                lum_off = el(scheme, "a:lumOff")
                tint = _parse_pct_byte(attr(tint_el, "val")) if tint_el is not None else None
                shade = _parse_pct_byte(attr(shade_el, "val")) if shade_el is not None else None
                if tint is None and shade is None and lum_mod is not None:
                    mod = _parse_float(attr(lum_mod, "val"))
                    off = _parse_float(attr(lum_off, "val")) if lum_off is not None else 0.0
                    if mod is not None and off is not None:
                        if off > 0:
                            tint = _clamp_byte(round(mod / 100000.0 * 255))
                        elif mod < 100000.0:
                            shade = _clamp_byte(round(mod / 100000.0 * 255))
                return f"#{apply_tint_shade(base, tint, shade).lower()}"
    return None


def _clamp_byte(n: int) -> str:
    return f"{max(0, min(255, n)):02X}"


def _parse_pct_byte(raw: str | None) -> str | None:
    val = _parse_float(raw)
    if val is None:
        return None
    return _clamp_byte(round(val / 100000.0 * 255))


def _parse_float(raw: str | None) -> float | None:
    if raw is None:
        return None
    try:
        return float(raw.strip())
    except ValueError:
        return None


def _parse_int(raw: str | None) -> int | None:
    if raw is None:
        return None
    try:
        return int(raw.strip())
    except ValueError:
        return None


def _sp_pr_colors(sp_pr: XmlNode | None, theme: Theme) -> tuple[str | None, str | None]:
    if sp_pr is None:
        return None, None
    fill: str | None = None
    if el(sp_pr, "a:noFill") is None:
        solid = el(sp_pr, "a:solidFill")
        fill = _resolve_color_node(solid, theme)
    stroke: str | None = None
    ln = el(sp_pr, "a:ln")
    if ln is not None and el(ln, "a:noFill") is None:
        stroke = _resolve_color_node(el(ln, "a:solidFill"), theme)
    return fill, stroke


def _extract_rich_text(node: XmlNode | None) -> str | None:
    if node is None:
        return None
    parts: list[str] = []
    for sub in _walk(node):
        if sub.tagName in ("a:t", "c:v"):
            t = text_of(sub)
            if t:
                parts.append(t)
    joined = "".join(parts).strip()
    return joined or None


def _walk(node: XmlNode) -> list[XmlNode]:
    out: list[XmlNode] = []
    stack = [node]
    while stack:
        cur = stack.pop()
        out.append(cur)
        kids = children(cur)
        for k in reversed(kids):
            stack.append(k)
    return out


def _read_str_cache(container: XmlNode | None) -> tuple[str, ...]:
    if container is None:
        return ()
    cache = find_deep(container, "c:strCache")
    if cache is None:
        cache = find_deep(container, "c:strLit")
    if cache is None:
        # Category axes can also carry numeric caches (e.g. years 2020..2025).
        cache = find_deep(container, "c:numCache") or find_deep(container, "c:numLit")
    if cache is None:
        return ()
    pt_count_el = el(cache, "c:ptCount")
    count = _parse_int(attr(pt_count_el, "val")) if pt_count_el is not None else None
    pts: dict[int, str] = {}
    max_idx = -1
    for pt in els(cache, "c:pt"):
        idx = _parse_int(attr(pt, "idx"))
        if idx is None or idx < 0:
            continue
        v_el = el(pt, "c:v")
        pts[idx] = text_of(v_el).strip() if v_el is not None else ""
        if idx > max_idx:
            max_idx = idx
    total = max(count or 0, max_idx + 1)
    if total <= 0:
        return ()
    return tuple(pts.get(i, "") for i in range(total))


def _read_num_cache(container: XmlNode | None) -> tuple[float | None, ...]:
    if container is None:
        return ()
    cache = find_deep(container, "c:numCache")
    if cache is None:
        cache = find_deep(container, "c:numLit")
    if cache is None:
        return ()
    pt_count_el = el(cache, "c:ptCount")
    count = _parse_int(attr(pt_count_el, "val")) if pt_count_el is not None else None
    pts: dict[int, float | None] = {}
    max_idx = -1
    for pt in els(cache, "c:pt"):
        idx = _parse_int(attr(pt, "idx"))
        if idx is None or idx < 0:
            continue
        v_el = el(pt, "c:v")
        pts[idx] = _parse_float(text_of(v_el)) if v_el is not None else None
        if idx > max_idx:
            max_idx = idx
    total = max(count or 0, max_idx + 1)
    if total <= 0:
        return ()
    return tuple(pts.get(i) for i in range(total))


def _theme_accent_color(theme: Theme, idx: int) -> str:
    slot = f"accent{(idx % 6) + 1}"
    hex_val = theme_color(theme, slot)
    if hex_val:
        return f"#{hex_val.lower()}"
    return DEFAULT_CHART_PALETTE[idx % len(DEFAULT_CHART_PALETTE)]


def _parse_axis(ax: XmlNode, kind: Literal["cat", "val"], theme: Theme) -> ChartAxis:
    pos_el = el(ax, "c:axPos")
    raw_pos = attr(pos_el, "val") if pos_el is not None else None
    pos: Literal["l", "r", "t", "b"] = (
        raw_pos if raw_pos in ("l", "r", "t", "b") else ("b" if kind == "cat" else "l")
    )
    del_el = el(ax, "c:delete")
    deleted = del_el is not None and attr(del_el, "val") in ("1", "true")
    scaling = el(ax, "c:scaling")
    min_el = el(scaling, "c:min") if scaling is not None else None
    max_el = el(scaling, "c:max") if scaling is not None else None
    unit_el = el(ax, "c:majorUnit")
    grid_el = el(ax, "c:majorGridlines")
    grid_color = "#d9d9d9"
    if grid_el is not None:
        _, gc = _sp_pr_colors(el(grid_el, "c:spPr"), theme)
        if gc:
            grid_color = gc
    sp_pr = el(ax, "c:spPr")
    ln_el = el(sp_pr, "a:ln") if sp_pr is not None else None
    has_line = not (ln_el is not None and el(ln_el, "a:noFill") is not None)
    _, line_color = _sp_pr_colors(sp_pr, theme)
    title_el = el(ax, "c:title")
    return ChartAxis(
        kind=kind,
        position=pos,
        deleted=deleted,
        min_value=_parse_float(attr(min_el, "val")) if min_el is not None else None,
        max_value=_parse_float(attr(max_el, "val")) if max_el is not None else None,
        major_unit=_parse_float(attr(unit_el, "val")) if unit_el is not None else None,
        show_gridlines=grid_el is not None,
        gridline_color=grid_color,
        line_color=line_color or "#b3b3b3",
        has_line=has_line,
        title=_extract_rich_text(title_el),
    )


_AUTO_CHART_TITLES: dict[str, str] = {
    "tr": "Grafik Başlığı",
    "de": "Diagrammtitel",
    "fr": "Titre du graphique",
    "es": "Título del gráfico",
    "it": "Titolo del grafico",
    "pt": "Título do Gráfico",
    "ru": "Название диаграммы",
    "ja": "グラフ タイトル",
    "zh": "图表标题",
    "ko": "차트 제목",
    "ar": "عنوان المخطط",
}


def _default_chart_title(lang: str | None) -> str:
    if lang:
        primary = lang.strip().lower().split("-", 1)[0]
        if primary in _AUTO_CHART_TITLES:
            return _AUTO_CHART_TITLES[primary]
    return "Chart Title"


_PLOT_TAG_MAP: dict[str, ChartKind] = {
    "c:barChart": "col",
    "c:bar3DChart": "col",
    "c:lineChart": "line",
    "c:line3DChart": "line",
    "c:areaChart": "area",
    "c:area3DChart": "area",
    "c:pieChart": "pie",
    "c:pie3DChart": "pie",
    "c:ofPieChart": "pie",
    "c:doughnutChart": "doughnut",
    "c:scatterChart": "scatter",
    "c:bubbleChart": "scatter",
    "c:radarChart": "radar",
}


def parse_chart_xml(xml_text: str, *, theme: Theme = EMPTY_THEME) -> ChartSpec | None:
    """Parse an OOXML ``word/charts/chart*.xml`` payload into a :class:`ChartSpec`."""
    nodes = [n for n in parse_with_expat(xml_text) if is_element_node(n)]
    root = root_el(nodes, "c:chartSpace")
    if root is None:
        return None
    chart_el = el(root, "c:chart")
    if chart_el is None:
        return None
    plot_area = el(chart_el, "c:plotArea")
    if plot_area is None:
        return None

    plot_node: XmlNode | None = None
    kind: ChartKind = "col"
    for child in children(plot_area):
        mapped = _PLOT_TAG_MAP.get(child.tagName)
        if mapped is not None:
            plot_node = child
            kind = mapped
            break
    if plot_node is None:
        return None

    if plot_node.tagName in ("c:barChart", "c:bar3DChart"):
        bar_dir = el(plot_node, "c:barDir")
        if bar_dir is not None and attr(bar_dir, "val") == "bar":
            kind = "bar"
        else:
            kind = "col"

    grouping_el = el(plot_node, "c:grouping")
    grouping = attr(grouping_el, "val") if grouping_el is not None else None
    if not grouping:
        grouping = "clustered" if kind in ("col", "bar") else "standard"

    lang_el = el(root, "c:lang")
    lang = attr(lang_el, "val") if lang_el is not None else None
    style_el = find_deep(root, "c14:style") or el(root, "c:style")
    style_id = _parse_int(attr(style_el, "val")) if style_el is not None else None
    modern_style = style_id is not None and style_id >= 100

    gap_el = el(plot_node, "c:gapWidth")
    gap_width = _parse_float(attr(gap_el, "val")) if gap_el is not None else None
    overlap_el = el(plot_node, "c:overlap")
    overlap = _parse_float(attr(overlap_el, "val")) if overlap_el is not None else None
    hole_el = el(plot_node, "c:holeSize")
    hole_size = _parse_float(attr(hole_el, "val")) if hole_el is not None else None

    d_lbls = el(plot_node, "c:dLbls")
    show_val_el = el(d_lbls, "c:showVal") if d_lbls is not None else None
    show_data_labels = show_val_el is not None and attr(show_val_el, "val") in ("1", "true")

    categories: tuple[str, ...] = ()
    series_list: list[ChartSeries] = []
    for idx, ser in enumerate(els(plot_node, "c:ser")):
        tx_el = el(ser, "c:tx")
        tx_vals = _read_str_cache(tx_el)
        if tx_vals:
            name = tx_vals[0]
        else:
            v_direct = el(tx_el, "c:v") if tx_el is not None else None
            name = text_of(v_direct).strip() if v_direct is not None else f"Series {idx + 1}"

        cat_vals = _read_str_cache(el(ser, "c:cat"))
        if cat_vals and len(cat_vals) > len(categories):
            categories = cat_vals

        if kind == "scatter":
            x_values = _read_num_cache(el(ser, "c:xVal"))
            values = _read_num_cache(el(ser, "c:yVal"))
        else:
            x_values = ()
            values = _read_num_cache(el(ser, "c:val"))

        fill_c, stroke_c = _sp_pr_colors(el(ser, "c:spPr"), theme)
        default_c = _theme_accent_color(theme, idx)
        if fill_c is None and kind != "line":
            fill_c = default_c
        if stroke_c is None and kind in ("line", "scatter", "radar"):
            stroke_c = fill_c or default_c

        # Per-point color overrides (used by pie/doughnut charts).
        pt_colors_map: dict[int, str] = {}
        for dpt in els(ser, "c:dPt"):
            idx_el = el(dpt, "c:idx")
            p_idx = _parse_int(attr(idx_el, "val")) if idx_el is not None else None
            if p_idx is None or p_idx < 0:
                continue
            p_fill, _ = _sp_pr_colors(el(dpt, "c:spPr"), theme)
            if p_fill:
                pt_colors_map[p_idx] = p_fill
        point_colors: tuple[str | None, ...] = ()
        if kind in ("pie", "doughnut"):
            point_colors = tuple(
                pt_colors_map.get(i, _theme_accent_color(theme, i))
                for i in range(len(values))
            )
        elif pt_colors_map:
            point_colors = tuple(pt_colors_map.get(i) for i in range(len(values)))

        series_list.append(
            ChartSeries(
                name=name,
                values=values,
                x_values=x_values,
                fill_color=fill_c,
                stroke_color=stroke_c,
                point_colors=point_colors,
            )
        )

    if not series_list:
        return None

    cat_ax_el = el(plot_area, "c:catAx") or el(plot_area, "c:dateAx")
    val_ax_el = el(plot_area, "c:valAx")
    cat_axis = _parse_axis(cat_ax_el, "cat", theme) if cat_ax_el is not None else None
    val_axis = _parse_axis(val_ax_el, "val", theme) if val_ax_el is not None else None

    title_el = el(chart_el, "c:title")
    title = _extract_rich_text(title_el)
    auto_del_el = el(chart_el, "c:autoTitleDeleted")
    auto_deleted = auto_del_el is not None and attr(auto_del_el, "val") in ("1", "true")
    if title is None and not auto_deleted:
        if len(series_list) == 1 and title_el is not None:
            title = series_list[0].name
        elif title_el is not None:
            title = _default_chart_title(lang)

    legend_el = el(chart_el, "c:legend")
    legend_pos: LegendPosition = "none"
    if legend_el is not None:
        pos_el = el(legend_el, "c:legendPos")
        raw_lp = attr(pos_el, "val") if pos_el is not None else "r"
        if raw_lp in ("r", "l", "t", "b", "tr"):
            legend_pos = raw_lp  # type: ignore[assignment]
        else:
            legend_pos = "r"

    plot_fill, plot_stroke = _sp_pr_colors(el(plot_area, "c:spPr"), theme)
    chart_fill, chart_stroke = _sp_pr_colors(el(root, "c:spPr"), theme)

    is_modern_clustered = modern_style and kind in ("col", "bar") and grouping == "clustered"
    default_gap = 219.0 if is_modern_clustered else 150.0
    default_overlap = -27.0 if is_modern_clustered else 0.0

    return ChartSpec(
        kind=kind,
        grouping=grouping,
        title=title,
        categories=categories,
        series=tuple(series_list),
        legend_pos=legend_pos,
        cat_axis=cat_axis,
        val_axis=val_axis,
        gap_width_pct=default_gap if gap_width is None else gap_width,
        overlap_pct=default_overlap if overlap is None else overlap,
        hole_size_pct=50.0 if hole_size is None else hole_size,
        show_data_labels=show_data_labels,
        plot_fill=plot_fill,
        plot_stroke=plot_stroke,
        chart_fill=chart_fill,
        chart_stroke=chart_stroke,
        lang=lang,
        style_id=style_id,
    )
