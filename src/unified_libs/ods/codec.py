# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-stdlib ODF 1.3 (.ods/.ots/.fods) spreadsheet reader and writer."""

from __future__ import annotations

import datetime
import io
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from unified_libs.ooxml_crypto import decrypt_odt, is_encrypted_odt
from unified_libs.sheet import (
    Cell,
    CellStyle,
    CellValue,
    MergedRange,
    Sheet,
    Workbook,
    datetime_to_serial,
)

__all__ = ["read_ods_bytes", "read_ods_file", "write_ods_bytes", "write_ods_file"]

_NS_OFFICE = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"
_NS_TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
_NS_TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
_NS_STYLE = "urn:oasis:names:tc:opendocument:xmlns:style:1.0"
_NS_FO = "urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0"
_NS_MANIFEST = "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"
_ODS_MIMETYPE = "application/vnd.oasis.opendocument.spreadsheet"
_XML_DECL = '<?xml version="1.0" encoding="UTF-8"?>'
_ZIP_DT = (2020, 1, 1, 0, 0, 0)
_OF_REF_RE = re.compile(r"\[\.([A-Z]+[0-9]+)(?::\.([A-Z]+[0-9]+))?\]")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[1] if "}" in tag else tag


def _odf_formula_to_a1(raw: str) -> str:
    f = raw.strip()
    if f.startswith("of:"):
        f = f[3:]
    elif f.startswith("oooc:"):
        f = f[5:]
    f = _OF_REF_RE.sub(
        lambda m: f"{m.group(1)}:{m.group(2)}" if m.group(2) else m.group(1),
        f,
    )
    f = f.replace(";", ",")
    return f if f.startswith("=") else f"={f}"


_OF_COMMA_RE = re.compile(r'"(?:[^"]|"")*"|,')


def _a1_formula_to_odf(raw: str) -> str:
    body = raw[1:] if raw.startswith("=") else raw
    body = re.sub(r"\b([A-Z]{1,3}[1-9][0-9]*):([A-Z]{1,3}[1-9][0-9]*)\b", r"[.\1:.\2]", body)
    body = re.sub(r"(?<!\.)(?<!\[)\b([A-Z]{1,3}[1-9][0-9]*)\b(?!\])", r"[.\1]", body)
    body = _OF_COMMA_RE.sub(lambda m: m.group(0) if m.group(0).startswith('"') else ";", body)
    return f"of:={body}"


def _parse_odf_date(raw: str) -> float | str:
    try:
        if "T" in raw:
            dt = datetime.datetime.fromisoformat(raw.replace("Z", ""))
        else:
            dt = datetime.datetime.fromisoformat(f"{raw}T00:00:00")
        return datetime_to_serial(dt)
    except ValueError:
        return raw


def _parse_content_xml(xml_bytes: bytes) -> Workbook:
    root = ET.fromstring(xml_bytes)
    wb = Workbook()
    style_map: dict[str, int] = {}

    auto_styles = root.find(f"{{{_NS_OFFICE}}}automatic-styles")
    if auto_styles is not None:
        for st_el in auto_styles:
            if _local(st_el.tag) != "style":
                continue
            if st_el.attrib.get(f"{{{_NS_STYLE}}}family") != "table-cell":
                continue
            sname = st_el.attrib.get(f"{{{_NS_STYLE}}}name")
            if not sname:
                continue
            tp = st_el.find(f"{{{_NS_STYLE}}}text-properties")
            cp = st_el.find(f"{{{_NS_STYLE}}}table-cell-properties")
            pp = st_el.find(f"{{{_NS_STYLE}}}paragraph-properties")
            bold = (
                tp is not None
                and tp.attrib.get(f"{{{_NS_FO}}}font-weight") in ("bold", "700")
            )
            italic = (
                tp is not None
                and tp.attrib.get(f"{{{_NS_FO}}}font-style") == "italic"
            )
            fcol = tp.attrib.get(f"{{{_NS_FO}}}color") if tp is not None else None
            fill = cp.attrib.get(f"{{{_NS_FO}}}background-color") if cp is not None else None
            if fill == "transparent":
                fill = None
            raw_align = pp.attrib.get(f"{{{_NS_FO}}}text-align") if pp is not None else None
            h_align = (
                "left"
                if raw_align == "start"
                else "right"
                if raw_align == "end"
                else raw_align
                if raw_align in ("left", "center", "right", "justify")
                else None
            )
            style_map[sname] = wb.intern_style(
                CellStyle(
                    bold=bold,
                    italic=italic,
                    font_color=fcol,
                    fill_color=fill,
                    h_align=h_align,  # type: ignore[arg-type]
                )
            )

    body = root.find(f"{{{_NS_OFFICE}}}body")
    spreadsheet = body.find(f"{{{_NS_OFFICE}}}spreadsheet") if body is not None else None
    if spreadsheet is None:
        return wb

    for tbl in spreadsheet.findall(f"{{{_NS_TABLE}}}table"):
        sname = tbl.attrib.get(f"{{{_NS_TABLE}}}name", f"Sheet{len(wb.sheets) + 1}")
        sheet = Sheet(name=sname)
        r_idx = 0
        for row_el in tbl.findall(f"{{{_NS_TABLE}}}table-row"):
            row_rep = int(row_el.attrib.get(f"{{{_NS_TABLE}}}number-rows-repeated", "1") or "1")
            if row_rep > 10000:
                row_rep = 1
            row_cells: list[tuple[int, Cell, int, int]] = []
            c_idx = 0
            for child in row_el:
                lt = _local(child.tag)
                if lt not in ("table-cell", "covered-table-cell"):
                    continue
                col_rep = int(
                    child.attrib.get(f"{{{_NS_TABLE}}}number-columns-repeated", "1") or "1"
                )
                if lt == "covered-table-cell":
                    c_idx += col_rep
                    continue
                c_span = int(child.attrib.get(f"{{{_NS_TABLE}}}number-columns-spanned", "1") or "1")
                r_span = int(child.attrib.get(f"{{{_NS_TABLE}}}number-rows-spanned", "1") or "1")
                vtype = child.attrib.get(f"{{{_NS_OFFICE}}}value-type")
                formula_raw = child.attrib.get(f"{{{_NS_TABLE}}}formula")
                st_name = child.attrib.get(f"{{{_NS_TABLE}}}style-name")
                style_id = style_map.get(st_name or "", 0)
                formula = _odf_formula_to_a1(formula_raw) if formula_raw else None
                val: CellValue = None
                if vtype in ("float", "percentage", "currency"):
                    raw_v = child.attrib.get(f"{{{_NS_OFFICE}}}value")
                    if raw_v is not None:
                        try:
                            fv = float(raw_v)
                            val = int(fv) if fv.is_integer() and "." not in raw_v else fv
                        except ValueError:
                            val = raw_v
                elif vtype == "boolean":
                    val = child.attrib.get(f"{{{_NS_OFFICE}}}boolean-value") == "true"
                elif vtype == "date":
                    raw_d = child.attrib.get(f"{{{_NS_OFFICE}}}date-value", "")
                    val = _parse_odf_date(raw_d) if raw_d else None
                    if style_id == 0:
                        style_id = wb.intern_style(CellStyle(num_fmt="yyyy-mm-dd"))
                else:
                    texts = [
                        "".join(p.itertext())
                        for p in child.findall(f"{{{_NS_TEXT}}}p")
                    ]
                    if texts:
                        val = "\n".join(texts)
                if val is not None or formula is not None or style_id != 0:
                    eff_rep = min(col_rep, 256)
                    for k in range(eff_rep):
                        row_cells.append(
                            (
                                c_idx + k,
                                Cell(value=val, formula=formula, style_id=style_id),
                                c_span,
                                r_span,
                            )
                        )
                c_idx += col_rep
            if row_cells:
                for rr in range(min(row_rep, 1024)):
                    for c_pos, cell, cs, rs in row_cells:
                        sheet.cells[(r_idx + rr, c_pos)] = cell
                        if cs > 1 or rs > 1:
                            sheet.merges.append(
                                MergedRange(r_idx + rr, c_pos, r_idx + rr + rs - 1, c_pos + cs - 1)
                            )
            r_idx += row_rep
        wb.sheets.append(sheet)
    return wb


def read_ods_bytes(data: bytes, *, password: str | None = None) -> Workbook:
    """Read an ODF 1.3 ``.ods`` / ``.ots`` / ``.fods`` payload into a :class:`Workbook`."""
    payload = data
    if payload.lstrip().startswith(b"<"):
        return _parse_content_xml(payload)
    if is_encrypted_odt(payload):
        payload = decrypt_odt(payload, password or "")
    with zipfile.ZipFile(io.BytesIO(payload), "r") as zf:
        if "content.xml" not in zf.namelist():
            return Workbook()
        return _parse_content_xml(zf.read("content.xml"))


def read_ods_file(path: str | Path, *, password: str | None = None) -> Workbook:
    """Read an ODF 1.3 ``.ods`` / ``.ots`` / ``.fods`` file from disk."""
    return read_ods_bytes(Path(path).read_bytes(), password=password)


def write_ods_bytes(wb: Workbook) -> bytes:
    """Serialize a :class:`Workbook` into a valid ODF 1.3 ``.ods`` package."""
    sheets = wb.sheets or [Sheet(name="Sheet1")]
    style_xmls: list[str] = []
    for idx, st in enumerate(wb.styles):
        if idx == 0:
            continue
        tp_attrs: list[str] = []
        cp_attrs: list[str] = []
        pp_attrs: list[str] = []
        if st.bold:
            tp_attrs.append('fo:font-weight="bold"')
        if st.italic:
            tp_attrs.append('fo:font-style="italic"')
        if st.font_color:
            tp_attrs.append(f'fo:color="{escape(st.font_color)}"')
        if st.fill_color:
            cp_attrs.append(f'fo:background-color="{escape(st.fill_color)}"')
        if st.h_align:
            align_val = (
                "start" if st.h_align == "left" else "end" if st.h_align == "right" else st.h_align
            )
            pp_attrs.append(f'fo:text-align="{align_val}"')
        inner = []
        if cp_attrs:
            inner.append(f'<style:table-cell-properties {" ".join(cp_attrs)}/>')
        if pp_attrs:
            inner.append(f'<style:paragraph-properties {" ".join(pp_attrs)}/>')
        if tp_attrs:
            inner.append(f'<style:text-properties {" ".join(tp_attrs)}/>')
        style_xmls.append(
            f'<style:style style:name="ce{idx}" style:family="table-cell">'
            f"{''.join(inner)}</style:style>"
        )

    table_xmls: list[str] = []
    for sh in sheets:
        n_rows, n_cols = sh.bounds()
        merge_map = {(m.r1, m.c1): m for m in sh.merges}
        covered: set[tuple[int, int]] = set()
        for m in sh.merges:
            for mr in range(m.r1, m.r2 + 1):
                for mc in range(m.c1, m.c2 + 1):
                    if (mr, mc) != (m.r1, m.c1):
                        covered.add((mr, mc))
        row_xmls: list[str] = []
        for r in range(n_rows):
            cell_xmls: list[str] = []
            for c in range(n_cols):
                if (r, c) in covered:
                    cell_xmls.append("<table:covered-table-cell/>")
                    continue
                cell = sh.cells.get((r, c))
                attrs: list[str] = []
                if (r, c) in merge_map:
                    m = merge_map[(r, c)]
                    if m.c2 > m.c1:
                        attrs.append(f'table:number-columns-spanned="{m.c2 - m.c1 + 1}"')
                    if m.r2 > m.r1:
                        attrs.append(f'table:number-rows-spanned="{m.r2 - m.r1 + 1}"')
                if cell is None:
                    cell_xmls.append(
                        f'<table:table-cell {" ".join(attrs)}/>'
                        if attrs
                        else "<table:table-cell/>"
                    )
                    continue
                if cell.style_id:
                    attrs.append(f'table:style-name="ce{cell.style_id}"')
                if cell.formula:
                    odf_f = escape(_a1_formula_to_odf(cell.formula), {'"': "&quot;"})
                    attrs.append(f'table:formula="{odf_f}"')
                val = cell.value
                text_inner = ""
                if isinstance(val, bool):
                    attrs.append('office:value-type="boolean"')
                    attrs.append(f'office:boolean-value="{"true" if val else "false"}"')
                    text_inner = f"<text:p>{'TRUE' if val else 'FALSE'}</text:p>"
                elif isinstance(val, (int, float)):
                    attrs.append('office:value-type="float"')
                    attrs.append(f'office:value="{val}"')
                    text_inner = f"<text:p>{val}</text:p>"
                elif isinstance(val, str):
                    attrs.append('office:value-type="string"')
                    text_inner = f"<text:p>{escape(val)}</text:p>"
                attr_s = (" " + " ".join(attrs)) if attrs else ""
                if text_inner:
                    cell_xmls.append(f"<table:table-cell{attr_s}>{text_inner}</table:table-cell>")
                else:
                    cell_xmls.append(f"<table:table-cell{attr_s}/>")
            row_xmls.append(f"<table:table-row>{''.join(cell_xmls)}</table:table-row>")
        table_xmls.append(
            f'<table:table table:name="{escape(sh.name)}">'
            f'<table:table-column table:number-columns-repeated="{max(1, n_cols)}"/>'
            f"{''.join(row_xmls)}</table:table>"
        )

    content_xml = (
        f"{_XML_DECL}"
        f'<office:document-content xmlns:office="{_NS_OFFICE}" '
        f'xmlns:table="{_NS_TABLE}" xmlns:text="{_NS_TEXT}" '
        f'xmlns:style="{_NS_STYLE}" xmlns:fo="{_NS_FO}" '
        'xmlns:of="urn:oasis:names:tc:opendocument:xmlns:of:1.2" office:version="1.3">'
        f"<office:automatic-styles>{''.join(style_xmls)}</office:automatic-styles>"
        f"<office:body><office:spreadsheet>{''.join(table_xmls)}"
        "</office:spreadsheet></office:body></office:document-content>"
    )
    styles_xml = (
        f"{_XML_DECL}"
        f'<office:document-styles xmlns:office="{_NS_OFFICE}" '
        f'xmlns:style="{_NS_STYLE}" office:version="1.3"/>'
    )
    manifest_xml = (
        f"{_XML_DECL}"
        f'<manifest:manifest xmlns:manifest="{_NS_MANIFEST}" manifest:version="1.3">'
        f'<manifest:file-entry manifest:full-path="/" manifest:media-type="{_ODS_MIMETYPE}"/>'
        '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
        '<manifest:file-entry manifest:full-path="styles.xml" manifest:media-type="text/xml"/>'
        "</manifest:manifest>"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        mt_info = zipfile.ZipInfo(filename="mimetype", date_time=_ZIP_DT)
        mt_info.compress_type = zipfile.ZIP_STORED
        zf.writestr(mt_info, _ODS_MIMETYPE.encode("ascii"))
        for name, xml_str in (
            ("META-INF/manifest.xml", manifest_xml),
            ("styles.xml", styles_xml),
            ("content.xml", content_xml),
        ):
            info = zipfile.ZipInfo(filename=name, date_time=_ZIP_DT)
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, xml_str.encode("utf-8"))
    return buf.getvalue()


def write_ods_file(wb: Workbook, path: str | Path) -> Path:
    """Write a :class:`Workbook` to ``path`` as an ODF 1.3 ``.ods`` file."""
    target = Path(path)
    target.write_bytes(write_ods_bytes(wb))
    return target
