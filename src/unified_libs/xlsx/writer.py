# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-stdlib OOXML .xlsx workbook writer."""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from unified_libs.sheet import CellStyle, Sheet, Workbook, col_to_letter, format_a1

# OOXML extension functions that require an ``_xlfn.`` prefix inside ``<f>``
# elements for interoperable workbook calculation.
_XLFN_FUNCTIONS: frozenset[str] = frozenset(
    {
        "CEILING.MATH",
        "CONCAT",
        "DAYS",
        "FLOOR.MATH",
        "FORECAST.LINEAR",
        "IFNA",
        "IFS",
        "ISOWEEKNUM",
        "MAXIFS",
        "MINIFS",
        "MODE.SNGL",
        "NORM.DIST",
        "NORM.S.DIST",
        "PERCENTILE.EXC",
        "PERCENTILE.INC",
        "QUARTILE.EXC",
        "QUARTILE.INC",
        "RANK.AVG",
        "RANK.EQ",
        "STDEV.P",
        "STDEV.S",
        "SWITCH",
        "TEXTJOIN",
        "UNICHAR",
        "UNICODE",
        "VAR.P",
        "VAR.S",
        "XLOOKUP",
        "XMATCH",
        "XOR",
    }
)
_FORMULA_TOKEN_RE = re.compile(
    r'"(?:[^"]|"")*"|(?<![A-Za-z0-9_.])([A-Za-z_][A-Za-z0-9_.]*)\s*(?=\()'
)


def _prefix_xlfn(formula: str) -> str:
    """Prefix OOXML extension functions with ``_xlfn.`` outside string literals."""

    def _repl(match: re.Match[str]) -> str:
        name = match.group(1)
        if name is None:
            return match.group(0)
        if name.upper() in _XLFN_FUNCTIONS:
            return f"_xlfn.{match.group(0)}"
        return match.group(0)

    return _FORMULA_TOKEN_RE.sub(_repl, formula)

__all__ = ["write_xlsx_bytes", "write_xlsx_file"]

_S_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PR_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
_CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
_XML_DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
_ZIP_DT = (2020, 1, 1, 0, 0, 0)


def _argb(color: str | None) -> str | None:
    if not color:
        return None
    raw = color.strip().lstrip("#").upper()
    if len(raw) == 6 and all(c in "0123456789ABCDEF" for c in raw):
        return f"FF{raw}"
    if len(raw) == 8 and all(c in "0123456789ABCDEF" for c in raw):
        return raw
    return None


def _build_styles_xml(styles: list[CellStyle]) -> str:
    effective = styles or [CellStyle()]
    custom_fmts: dict[str, int] = {}
    fonts: list[tuple[object, ...]] = []
    font_index: dict[tuple[object, ...], int] = {}
    fills: list[str | None] = [None, "__gray125__"]
    fill_index: dict[str | None, int] = {None: 0}
    borders: list[tuple[str | None, str | None, str | None, str | None]] = [
        (None, None, None, None)
    ]
    border_index: dict[tuple[str | None, str | None, str | None, str | None], int] = {
        (None, None, None, None): 0
    }

    def _intern_font(st: CellStyle) -> int:
        key = (
            st.font_family or "Liberation Sans",
            st.font_size or 11.0,
            st.bold,
            st.italic,
            st.underline,
            st.strikethrough,
            _argb(st.font_color),
        )
        hit = font_index.get(key)
        if hit is not None:
            return hit
        idx = len(fonts)
        fonts.append(key)
        font_index[key] = idx
        return idx

    def _intern_fill(color: str | None) -> int:
        argb = _argb(color)
        hit = fill_index.get(argb)
        if hit is not None:
            return hit
        idx = len(fills)
        fills.append(argb)
        fill_index[argb] = idx
        return idx

    def _intern_border(st: CellStyle) -> int:
        key = (st.border_top, st.border_right, st.border_bottom, st.border_left)
        hit = border_index.get(key)
        if hit is not None:
            return hit
        idx = len(borders)
        borders.append(key)
        border_index[key] = idx
        return idx

    # Always ensure font 0 exists.
    _intern_font(CellStyle())

    xf_xml_parts: list[str] = []
    for st in effective:
        num_fmt_id = 0
        if st.num_fmt and st.num_fmt != "General":
            if st.num_fmt not in custom_fmts:
                custom_fmts[st.num_fmt] = 164 + len(custom_fmts)
            num_fmt_id = custom_fmts[st.num_fmt]
        fid = _intern_font(st)
        flid = _intern_fill(st.fill_color)
        bid = _intern_border(st)
        attrs = [
            f'numFmtId="{num_fmt_id}"',
            f'fontId="{fid}"',
            f'fillId="{flid}"',
            f'borderId="{bid}"',
            'xfId="0"',
        ]
        if num_fmt_id:
            attrs.append('applyNumberFormat="1"')
        if fid:
            attrs.append('applyFont="1"')
        if flid:
            attrs.append('applyFill="1"')
        if bid:
            attrs.append('applyBorder="1"')
        al_attrs: list[str] = []
        if st.h_align:
            al_attrs.append(f'horizontal="{st.h_align}"')
        if st.v_align:
            al_attrs.append(f'vertical="{st.v_align}"')
        if st.wrap_text:
            al_attrs.append('wrapText="1"')
        if st.indent:
            al_attrs.append(f'indent="{st.indent}"')
        if st.rotation:
            al_attrs.append(f'textRotation="{st.rotation}"')
        if al_attrs:
            attrs.append('applyAlignment="1"')
            xf_xml_parts.append(f'<xf {" ".join(attrs)}><alignment {" ".join(al_attrs)}/></xf>')
        else:
            xf_xml_parts.append(f'<xf {" ".join(attrs)}/>')

    nf_xml = ""
    if custom_fmts:
        items = "".join(
            f'<numFmt numFmtId="{fid}" formatCode="{escape(code)}"/>'
            for code, fid in custom_fmts.items()
        )
        nf_xml = f'<numFmts count="{len(custom_fmts)}">{items}</numFmts>'

    font_parts: list[str] = []
    for fam, sz, bold, ital, und, strike, col in fonts:
        inner = []
        if bold:
            inner.append("<b/>")
        if ital:
            inner.append("<i/>")
        if und:
            inner.append("<u/>")
        if strike:
            inner.append("<strike/>")
        inner.append(f'<sz val="{sz}"/>')
        if col:
            inner.append(f'<color rgb="{col}"/>')
        inner.append(f'<name val="{escape(str(fam))}"/>')
        font_parts.append(f"<font>{''.join(inner)}</font>")

    fill_parts: list[str] = []
    for fl in fills:
        if fl is None:
            fill_parts.append('<fill><patternFill patternType="none"/></fill>')
        elif fl == "__gray125__":
            fill_parts.append('<fill><patternFill patternType="gray125"/></fill>')
        else:
            fill_parts.append(
                f'<fill><patternFill patternType="solid"><fgColor rgb="{fl}"/>'
                '<bgColor indexed="64"/></patternFill></fill>'
            )

    border_parts: list[str] = []
    for top, right, bottom, left in borders:
        b_in = []
        for side_name, side_style in (
            ("left", left),
            ("right", right),
            ("top", top),
            ("bottom", bottom),
        ):
            if side_style:
                b_in.append(f'<{side_name} style="{escape(side_style)}"/>')
            else:
                b_in.append(f"<{side_name}/>")
        border_parts.append(f"<border>{''.join(b_in)}<diagonal/></border>")

    return (
        f'{_XML_DECL}<styleSheet xmlns="{_S_NS}">'
        f"{nf_xml}"
        f'<fonts count="{len(font_parts)}">{"".join(font_parts)}</fonts>'
        f'<fills count="{len(fill_parts)}">{"".join(fill_parts)}</fills>'
        f'<borders count="{len(border_parts)}">{"".join(border_parts)}</borders>'
        '<cellStyleXfs count="1">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        f'<cellXfs count="{len(xf_xml_parts)}">{"".join(xf_xml_parts)}</cellXfs>'
        "</styleSheet>"
    )


def _build_sheet_xml(
    sheet: Sheet,
    shared_strings: list[str],
    ss_map: dict[str, int],
) -> str:
    def _intern_str(text: str) -> int:
        hit = ss_map.get(text)
        if hit is not None:
            return hit
        idx = len(shared_strings)
        shared_strings.append(text)
        ss_map[text] = idx
        return idx

    views_xml = ""
    if sheet.frozen_rows > 0 or sheet.frozen_cols > 0:
        tl = format_a1(sheet.frozen_rows, sheet.frozen_cols)
        pane_attrs = ['state="frozen"', f'topLeftCell="{tl}"']
        if sheet.frozen_cols > 0:
            pane_attrs.append(f'xSplit="{sheet.frozen_cols}"')
        if sheet.frozen_rows > 0:
            pane_attrs.append(f'ySplit="{sheet.frozen_rows}"')
        views_xml = (
            '<sheetViews><sheetView workbookViewId="0">'
            f'<pane {" ".join(pane_attrs)}/>'
            "</sheetView></sheetViews>"
        )

    cols_xml = ""
    col_indices = sorted(set(sheet.col_widths) | set(sheet.hidden_cols))
    if col_indices:
        col_items: list[str] = []
        for ci in col_indices:
            attrs = [f'min="{ci + 1}"', f'max="{ci + 1}"']
            if ci in sheet.col_widths:
                attrs.append(f'width="{sheet.col_widths[ci]:.2f}"')
                attrs.append('customWidth="1"')
            if ci in sheet.hidden_cols:
                attrs.append('hidden="1"')
            col_items.append(f'<col {" ".join(attrs)}/>')
        cols_xml = f"<cols>{''.join(col_items)}</cols>"

    rows_by_idx: dict[int, list[tuple[int, object]]] = {}
    for (r, c), cell in sheet.cells.items():
        rows_by_idx.setdefault(r, []).append((c, cell))
    all_rows = sorted(set(rows_by_idx) | set(sheet.row_heights) | set(sheet.hidden_rows))
    row_parts: list[str] = []
    for r in all_rows:
        r_attrs = [f'r="{r + 1}"']
        if r in sheet.row_heights:
            r_attrs.append(f'ht="{sheet.row_heights[r]:.2f}"')
            r_attrs.append('customHeight="1"')
        if r in sheet.hidden_rows:
            r_attrs.append('hidden="1"')
        cell_parts: list[str] = []
        for c, cell in sorted(rows_by_idx.get(r, ()), key=lambda pair: pair[0]):
            ref = f"{col_to_letter(c)}{r + 1}"
            c_attrs = [f'r="{ref}"']
            if cell.style_id:
                c_attrs.append(f's="{cell.style_id}"')
            val = cell.value
            f_xml = ""
            if cell.formula:
                ftxt = cell.formula[1:] if cell.formula.startswith("=") else cell.formula
                f_xml = f"<f>{escape(_prefix_xlfn(ftxt))}</f>"
            v_xml = ""
            if isinstance(val, bool):
                c_attrs.append('t="b"')
                v_xml = f"<v>{1 if val else 0}</v>"
            elif isinstance(val, (int, float)):
                v_xml = f"<v>{val}</v>"
            elif isinstance(val, str):
                if cell.formula:
                    c_attrs.append('t="str"')
                    v_xml = f"<v>{escape(val)}</v>"
                else:
                    c_attrs.append('t="s"')
                    v_xml = f"<v>{_intern_str(val)}</v>"
            if f_xml or v_xml:
                cell_parts.append(f'<c {" ".join(c_attrs)}>{f_xml}{v_xml}</c>')
            else:
                cell_parts.append(f'<c {" ".join(c_attrs)}/>')
        row_parts.append(f'<row {" ".join(r_attrs)}>{"".join(cell_parts)}</row>')

    af_xml = ""
    if sheet.auto_filter is not None:
        r1, c1, r2, c2 = sheet.auto_filter
        af_xml = f'<autoFilter ref="{format_a1(r1, c1)}:{format_a1(r2, c2)}"/>'

    merges_xml = ""
    if sheet.merges:
        m_items = "".join(f'<mergeCell ref="{m.to_a1()}"/>' for m in sheet.merges)
        merges_xml = f'<mergeCells count="{len(sheet.merges)}">{m_items}</mergeCells>'

    cf_xml = ""
    if sheet.conditional_formats:
        cf_parts: list[str] = []
        for idx, cf in enumerate(sheet.conditional_formats, start=1):
            prio = cf.priority if cf.priority > 0 else idx
            r_attrs = [f'type="{escape(cf.rule_type)}"', f'priority="{prio}"']
            if cf.operator:
                r_attrs.append(f'operator="{escape(cf.operator)}"')
            inner = ""
            if cf.rule_type == "dataBar":
                col = _argb(cf.colors[0]) if cf.colors else "FF2563EB"
                inner = (
                    '<dataBar><cfvo type="min"/><cfvo type="max"/>'
                    f'<color rgb="{col or "FF2563EB"}"/></dataBar>'
                )
            elif cf.rule_type == "colorScale":
                cols = [_argb(c) or "FF2563EB" for c in cf.colors] or ["FFDC2626", "FF16A34A"]
                if len(cols) >= 3:
                    cfvos = (
                        '<cfvo type="min"/><cfvo type="percentile" val="50"/>'
                        '<cfvo type="max"/>'
                    )
                    c_tags = "".join(f'<color rgb="{c}"/>' for c in cols[:3])
                else:
                    cfvos = '<cfvo type="min"/><cfvo type="max"/>'
                    c_tags = "".join(f'<color rgb="{c}"/>' for c in cols[:2])
                inner = f"<colorScale>{cfvos}{c_tags}</colorScale>"
            elif cf.rule_type == "iconSet":
                iset = f' iconSet="{escape(cf.icon_set)}"' if cf.icon_set else ""
                inner = (
                    f"<iconSet{iset}>"
                    '<cfvo type="percent" val="0"/>'
                    '<cfvo type="percent" val="33"/>'
                    '<cfvo type="percent" val="67"/>'
                    "</iconSet>"
                )
            elif cf.formula:
                inner = f"<formula>{escape(cf.formula)}</formula>"
            cf_parts.append(
                f'<conditionalFormatting sqref="{escape(cf.sqref)}">'
                f'<cfRule {" ".join(r_attrs)}>{inner}</cfRule>'
                "</conditionalFormatting>"
            )
        cf_xml = "".join(cf_parts)

    return (
        f'{_XML_DECL}<worksheet xmlns="{_S_NS}">'
        f"{views_xml}{cols_xml}"
        f"<sheetData>{''.join(row_parts)}</sheetData>"
        f"{af_xml}{merges_xml}{cf_xml}"
        "</worksheet>"
    )


def _write_zip_entry(zf: zipfile.ZipFile, name: str, text: str) -> None:
    info = zipfile.ZipInfo(filename=name, date_time=_ZIP_DT)
    info.compress_type = zipfile.ZIP_DEFLATED
    zf.writestr(info, text.encode("utf-8"))


def write_xlsx_bytes(wb: Workbook) -> bytes:
    """Serialize a :class:`Workbook` into a valid OOXML ``.xlsx`` byte payload."""
    sheets = wb.sheets or [Sheet(name="Sheet1")]
    shared_strings: list[str] = []
    ss_map: dict[str, int] = {}
    sheet_xmls = [
        _build_sheet_xml(sh, shared_strings, ss_map) for sh in sheets
    ]
    styles_xml = _build_styles_xml(wb.styles)

    wb_sheets_xml = "".join(
        f'<sheet name="{escape(sh.name)}" sheetId="{i}" r:id="rId{i}"/>'
        for i, sh in enumerate(sheets, start=1)
    )
    wb_pr = '<workbookPr date1904="1"/>' if wb.date_1904 else ""
    dn_xml = ""
    if wb.defined_names:
        dn_items = "".join(
            f'<definedName name="{escape(k)}">{escape(v)}</definedName>'
            for k, v in wb.defined_names.items()
        )
        dn_xml = f"<definedNames>{dn_items}</definedNames>"
    workbook_xml = (
        f'{_XML_DECL}<workbook xmlns="{_S_NS}" xmlns:r="{_R_NS}">'
        f"{wb_pr}<sheets>{wb_sheets_xml}</sheets>{dn_xml}</workbook>"
    )

    wb_rels: list[str] = []
    ct_overrides: list[str] = [
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
    ]
    for i in range(1, len(sheets) + 1):
        wb_rels.append(
            f'<Relationship Id="rId{i}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{i}.xml"/>'
        )
        ct_overrides.append(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.worksheet+xml"/>'
        )
    style_rid = len(sheets) + 1
    wb_rels.append(
        f'<Relationship Id="rId{style_rid}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
    )
    ss_xml: str | None = None
    if shared_strings:
        ss_rid = style_rid + 1
        wb_rels.append(
            f'<Relationship Id="rId{ss_rid}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/sharedStrings" Target="sharedStrings.xml"/>'
        )
        ct_overrides.append(
            '<Override PartName="/xl/sharedStrings.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.sharedStrings+xml"/>'
        )
        si_parts = []
        for text in shared_strings:
            space_attr = (
                ' xml:space="preserve"'
                if (text.startswith(" ") or text.endswith(" ") or "\n" in text)
                else ""
            )
            si_parts.append(f"<si><t{space_attr}>{escape(text)}</t></si>")
        ss_xml = (
            f'{_XML_DECL}<sst xmlns="{_S_NS}" count="{len(shared_strings)}" '
            f'uniqueCount="{len(shared_strings)}">{"".join(si_parts)}</sst>'
        )

    wb_rels_xml = f'{_XML_DECL}<Relationships xmlns="{_PR_NS}">{"".join(wb_rels)}</Relationships>'
    root_rels_xml = (
        f'{_XML_DECL}<Relationships xmlns="{_PR_NS}">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    ct_xml = (
        f'{_XML_DECL}<Types xmlns="{_CT_NS}">'
        '<Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f"{''.join(ct_overrides)}</Types>"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        _write_zip_entry(zf, "[Content_Types].xml", ct_xml)
        _write_zip_entry(zf, "_rels/.rels", root_rels_xml)
        _write_zip_entry(zf, "xl/workbook.xml", workbook_xml)
        _write_zip_entry(zf, "xl/_rels/workbook.xml.rels", wb_rels_xml)
        _write_zip_entry(zf, "xl/styles.xml", styles_xml)
        if ss_xml is not None:
            _write_zip_entry(zf, "xl/sharedStrings.xml", ss_xml)
        for i, sxml in enumerate(sheet_xmls, start=1):
            _write_zip_entry(zf, f"xl/worksheets/sheet{i}.xml", sxml)
    return buf.getvalue()


def write_xlsx_file(wb: Workbook, path: str | Path) -> Path:
    """Write a :class:`Workbook` to ``path`` as an OOXML ``.xlsx`` file."""
    target = Path(path)
    target.write_bytes(write_xlsx_bytes(wb))
    return target
