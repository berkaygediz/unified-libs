# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-stdlib OOXML .xlsx workbook reader with streaming XML parsing."""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Callable
from pathlib import Path
from xml.etree import ElementTree as ET

from unified_libs.numfmt import resolve_numfmt
from unified_libs.ooxml_crypto import decrypt_ooxml, is_encrypted_ooxml
from unified_libs.sheet import (
    Cell,
    CellStyle,
    CellValue,
    ConditionalFormatRule,
    MergedRange,
    Sheet,
    Workbook,
    parse_a1,
)

__all__ = ["read_xlsx_bytes", "read_xlsx_file"]

_XLFN_STRIP_RE = re.compile(
    r'"(?:[^"]|"")*"|(?:_xlfn\.|_xlws\.)(?=[A-Za-z_][A-Za-z0-9_.]*\s*\()'
)


def _strip_xlfn(formula: str) -> str:
    """Remove OOXML ``_xlfn.`` / ``_xlws.`` prefixes outside string literals."""
    return _XLFN_STRIP_RE.sub(lambda m: m.group(0) if m.group(0).startswith('"') else "", formula)

_S_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PR_NS = "http://schemas.openxmlformats.org/package/2006/relationships"


def _local(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _clean_rgb(raw: str | None) -> str | None:
    if not raw:
        return None
    val = raw.strip().lstrip("#").upper()
    if len(val) == 8:
        val = val[2:]
    if len(val) == 6 and all(c in "0123456789ABCDEF" for c in val):
        return f"#{val.lower()}"
    return None


def _parse_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    strings: list[str] = []
    with zf.open("xl/sharedStrings.xml") as handle:
        for _ev, elem in ET.iterparse(handle, events=("end",)):
            if _local(elem.tag) == "si":
                parts: list[str] = []
                for child in elem.iter():
                    if _local(child.tag) == "t" and child.text:
                        parts.append(child.text)
                strings.append("".join(parts))
                elem.clear()
    return strings


def _parse_styles(zf: zipfile.ZipFile) -> list[CellStyle]:
    if "xl/styles.xml" not in zf.namelist():
        return [CellStyle()]
    root = ET.fromstring(zf.read("xl/styles.xml"))
    custom_fmts: dict[int, str] = {}
    num_fmts_el = root.find(f"{{{_S_NS}}}numFmts")
    if num_fmts_el is not None:
        for nf in num_fmts_el:
            if _local(nf.tag) == "numFmt":
                try:
                    fid = int(nf.attrib.get("numFmtId", "-1"))
                except ValueError:
                    continue
                code = nf.attrib.get("formatCode")
                if fid >= 0 and code is not None:
                    custom_fmts[fid] = code

    fonts: list[dict[str, object]] = []
    fonts_el = root.find(f"{{{_S_NS}}}fonts")
    if fonts_el is not None:
        for f_el in fonts_el:
            if _local(f_el.tag) != "font":
                continue
            info: dict[str, object] = {}
            for ch in f_el:
                lt = _local(ch.tag)
                if lt == "b":
                    info["bold"] = ch.attrib.get("val", "1") not in ("0", "false")
                elif lt == "i":
                    info["italic"] = ch.attrib.get("val", "1") not in ("0", "false")
                elif lt == "u":
                    info["underline"] = ch.attrib.get("val", "single") != "none"
                elif lt == "strike":
                    info["strikethrough"] = ch.attrib.get("val", "1") not in ("0", "false")
                elif lt == "sz":
                    try:
                        info["font_size"] = float(ch.attrib.get("val", ""))
                    except ValueError:
                        pass
                elif lt == "name":
                    info["font_family"] = ch.attrib.get("val")
                elif lt == "color":
                    rgb = _clean_rgb(ch.attrib.get("rgb"))
                    if rgb:
                        info["font_color"] = rgb
            fonts.append(info)

    fills: list[str | None] = []
    fills_el = root.find(f"{{{_S_NS}}}fills")
    if fills_el is not None:
        for fill_el in fills_el:
            if _local(fill_el.tag) != "fill":
                continue
            color: str | None = None
            pf = fill_el.find(f"{{{_S_NS}}}patternFill")
            if pf is not None and pf.attrib.get("patternType") == "solid":
                fg = pf.find(f"{{{_S_NS}}}fgColor")
                if fg is not None:
                    color = _clean_rgb(fg.attrib.get("rgb"))
            fills.append(color)

    borders: list[tuple[str | None, str | None, str | None, str | None]] = []
    borders_el = root.find(f"{{{_S_NS}}}borders")
    if borders_el is not None:
        for b_el in borders_el:
            if _local(b_el.tag) != "border":
                continue
            sides: dict[str, str | None] = {
                "top": None,
                "right": None,
                "bottom": None,
                "left": None,
            }
            for side_name in sides:
                s_el = b_el.find(f"{{{_S_NS}}}{side_name}")
                if s_el is not None and s_el.attrib.get("style"):
                    sides[side_name] = s_el.attrib.get("style")
            borders.append((sides["top"], sides["right"], sides["bottom"], sides["left"]))

    styles: list[CellStyle] = []
    xfs_el = root.find(f"{{{_S_NS}}}cellXfs")
    if xfs_el is not None:
        for xf in xfs_el:
            if _local(xf.tag) != "xf":
                continue
            num_id = _int_attr(xf, "numFmtId", 0)
            font_id = _int_attr(xf, "fontId", 0)
            fill_id = _int_attr(xf, "fillId", 0)
            border_id = _int_attr(xf, "borderId", 0)
            f_info = fonts[font_id] if 0 <= font_id < len(fonts) else {}
            fill_col = fills[fill_id] if 0 <= fill_id < len(fills) else None
            b_sides = (
                borders[border_id]
                if 0 <= border_id < len(borders)
                else (None, None, None, None)
            )
            al = xf.find(f"{{{_S_NS}}}alignment")
            h_align = None
            v_align = None
            wrap = False
            indent = 0
            rotation = 0
            if al is not None:
                raw_h = al.attrib.get("horizontal", "")
                if raw_h in ("left", "center", "right", "justify"):
                    h_align = raw_h
                raw_v = al.attrib.get("vertical", "")
                if raw_v in ("top", "center", "bottom"):
                    v_align = raw_v
                wrap = al.attrib.get("wrapText") in ("1", "true")
                indent = _int_attr(al, "indent", 0)
                rotation = _int_attr(al, "textRotation", 0)
            num_fmt = resolve_numfmt(num_id, custom_fmts)
            styles.append(
                CellStyle(
                    font_family=(
                        str(f_info["font_family"]) if f_info.get("font_family") else None
                    ),
                    font_size=(
                        float(f_info["font_size"])
                        if isinstance(f_info.get("font_size"), (int, float))
                        else None
                    ),
                    bold=bool(f_info.get("bold", False)),
                    italic=bool(f_info.get("italic", False)),
                    underline=bool(f_info.get("underline", False)),
                    strikethrough=bool(f_info.get("strikethrough", False)),
                    font_color=(
                        str(f_info["font_color"]) if f_info.get("font_color") else None
                    ),
                    fill_color=fill_col,
                    h_align=h_align,  # type: ignore[arg-type]
                    v_align=v_align,  # type: ignore[arg-type]
                    wrap_text=wrap,
                    num_fmt=None if num_fmt == "General" else num_fmt,
                    border_top=b_sides[0],
                    border_right=b_sides[1],
                    border_bottom=b_sides[2],
                    border_left=b_sides[3],
                    indent=indent,
                    rotation=rotation,
                )
            )
    return styles or [CellStyle()]


def _int_attr(elem: ET.Element, name: str, default: int = 0) -> int:
    raw = elem.attrib.get(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _parse_workbook_rels(zf: zipfile.ZipFile) -> dict[str, str]:
    rels_name = "xl/_rels/workbook.xml.rels"
    if rels_name not in zf.namelist():
        return {}
    root = ET.fromstring(zf.read(rels_name))
    out: dict[str, str] = {}
    for rel in root:
        if _local(rel.tag) != "Relationship":
            continue
        rid = rel.attrib.get("Id")
        target = rel.attrib.get("Target")
        if rid and target:
            norm = target.lstrip("/")
            if not norm.startswith("xl/"):
                norm = f"xl/{norm}"
            out[rid] = norm
    return out


def _parse_sheet(
    zf: zipfile.ZipFile,
    part_path: str,
    name: str,
    shared_strings: list[str],
    progress_cb: Callable[[int], None] | None = None,
) -> Sheet:
    sheet = Sheet(name=name)
    if part_path not in zf.namelist():
        return sheet
    row_counter = 0
    cur_row_idx = -1
    cur_col_idx = 0
    with zf.open(part_path) as handle:
        for ev, elem in ET.iterparse(handle, events=("start", "end")):
            lt = _local(elem.tag)
            if ev == "start":
                if lt == "row":
                    r_attr = elem.attrib.get("r")
                    if r_attr:
                        try:
                            cur_row_idx = int(r_attr) - 1
                        except ValueError:
                            cur_row_idx += 1
                    else:
                        cur_row_idx += 1
                    cur_col_idx = 0
                    ht = elem.attrib.get("ht")
                    if ht:
                        try:
                            sheet.row_heights[cur_row_idx] = float(ht)
                        except ValueError:
                            pass
                    if elem.attrib.get("hidden") in ("1", "true"):
                        sheet.hidden_rows.add(cur_row_idx)
                continue

            # ev == "end"
            if lt == "c":
                ref = elem.attrib.get("r")
                if ref:
                    try:
                        r, c = parse_a1(ref)
                        cur_col_idx = c + 1
                    except ValueError:
                        r, c = max(0, cur_row_idx), cur_col_idx
                        cur_col_idx += 1
                else:
                    r, c = max(0, cur_row_idx), cur_col_idx
                    cur_col_idx += 1
                cell_type = elem.attrib.get("t", "n")
                style_id = _int_attr(elem, "s", 0)
                formula: str | None = None
                val: CellValue = None
                f_el = elem.find(f"{{{_S_NS}}}f")
                if f_el is not None and f_el.text:
                    ftxt = _strip_xlfn(f_el.text.strip())
                    formula = ftxt if ftxt.startswith("=") else f"={ftxt}"
                v_el = elem.find(f"{{{_S_NS}}}v")
                v_txt = v_el.text if v_el is not None else None
                if cell_type == "s":
                    if v_txt is not None:
                        try:
                            idx = int(v_txt)
                            val = shared_strings[idx] if 0 <= idx < len(shared_strings) else ""
                        except ValueError:
                            val = ""
                elif cell_type == "inlineStr":
                    is_el = elem.find(f"{{{_S_NS}}}is")
                    if is_el is not None:
                        val = "".join(
                            t.text for t in is_el.iter() if _local(t.tag) == "t" and t.text
                        )
                elif cell_type in ("str", "e"):
                    val = v_txt if v_txt is not None else ""
                elif cell_type == "b":
                    val = v_txt in ("1", "true", "TRUE")
                else:
                    if v_txt is not None and v_txt != "":
                        try:
                            fval = float(v_txt)
                            if fval.is_integer() and "." not in v_txt and "e" not in v_txt.lower():
                                val = int(fval)
                            else:
                                val = fval
                        except ValueError:
                            val = v_txt
                if val is not None or formula is not None or style_id != 0:
                    sheet.cells[(r, c)] = Cell(value=val, formula=formula, style_id=style_id)
                elem.clear()
            elif lt == "row":
                row_counter += 1
                if progress_cb is not None and row_counter % 2000 == 0:
                    progress_cb(row_counter)
                elem.clear()
            elif lt == "col":
                cmin = _int_attr(elem, "min", 0)
                cmax = _int_attr(elem, "max", cmin)
                w_raw = elem.attrib.get("width")
                hidden = elem.attrib.get("hidden") in ("1", "true")
                if cmin >= 1 and cmax >= cmin and (cmax - cmin) <= 1024:
                    width_val: float | None = None
                    if w_raw:
                        try:
                            width_val = float(w_raw)
                        except ValueError:
                            pass
                    for ci in range(cmin - 1, cmax):
                        if width_val is not None:
                            sheet.col_widths[ci] = width_val
                        if hidden:
                            sheet.hidden_cols.add(ci)
                elem.clear()
            elif lt == "mergeCell":
                ref = elem.attrib.get("ref")
                if ref:
                    try:
                        sheet.merges.append(MergedRange.from_a1(ref))
                    except ValueError:
                        pass
                elem.clear()
            elif lt == "conditionalFormatting":
                sqref = elem.attrib.get("sqref", "").strip()
                if sqref:
                    for rule_el in elem:
                        if _local(rule_el.tag) != "cfRule":
                            continue
                        rtype = rule_el.attrib.get("type", "")
                        if rtype not in (
                            "cellIs",
                            "dataBar",
                            "colorScale",
                            "iconSet",
                            "expression",
                        ):
                            continue
                        op = rule_el.attrib.get("operator")
                        prio = _int_attr(rule_el, "priority", 1)
                        formula_txt: str | None = None
                        colors: list[str] = []
                        icon_set: str | None = None
                        for sub in rule_el:
                            slt = _local(sub.tag)
                            if slt == "formula" and sub.text:
                                formula_txt = sub.text.strip()
                            elif slt in ("dataBar", "colorScale"):
                                for ch in sub:
                                    if _local(ch.tag) == "color":
                                        rgb = _clean_rgb(ch.attrib.get("rgb"))
                                        if rgb:
                                            colors.append(rgb)
                            elif slt == "iconSet":
                                icon_set = sub.attrib.get("iconSet")
                        sheet.conditional_formats.append(
                            ConditionalFormatRule(
                                sqref=sqref,
                                rule_type=rtype,  # type: ignore[arg-type]
                                operator=op,
                                formula=formula_txt,
                                colors=tuple(colors),
                                icon_set=icon_set,
                                priority=prio,
                            )
                        )
                elem.clear()
            elif lt == "pane":
                if elem.attrib.get("state") in ("frozen", "frozenSplit"):
                    ys = elem.attrib.get("ySplit")
                    xs = elem.attrib.get("xSplit")
                    if ys:
                        try:
                            sheet.frozen_rows = int(float(ys))
                        except ValueError:
                            pass
                    if xs:
                        try:
                            sheet.frozen_cols = int(float(xs))
                        except ValueError:
                            pass
                elem.clear()
            elif lt == "autoFilter":
                ref = elem.attrib.get("ref")
                if ref and ":" in ref:
                    try:
                        mr = MergedRange.from_a1(ref)
                        sheet.auto_filter = (mr.r1, mr.c1, mr.r2, mr.c2)
                    except ValueError:
                        pass
                elem.clear()
    return sheet


def read_xlsx_bytes(
    data: bytes,
    *,
    password: str | None = None,
    progress_cb: Callable[[int], None] | None = None,
) -> Workbook:
    """Read an OOXML ``.xlsx`` / ``.xlsm`` byte payload into a :class:`Workbook`."""
    payload = data
    if is_encrypted_ooxml(payload):
        payload = decrypt_ooxml(payload, password or "")
    wb = Workbook()
    with zipfile.ZipFile(io.BytesIO(payload), "r") as zf:
        wb.styles = _parse_styles(zf)
        shared_strings = _parse_shared_strings(zf)
        rels = _parse_workbook_rels(zf)
        if "xl/workbook.xml" not in zf.namelist():
            return wb
        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        wb_pr = wb_root.find(f"{{{_S_NS}}}workbookPr")
        if wb_pr is not None and wb_pr.attrib.get("date1904") in ("1", "true"):
            wb.date_1904 = True
        dn_el = wb_root.find(f"{{{_S_NS}}}definedNames")
        if dn_el is not None:
            for dn in dn_el:
                if _local(dn.tag) == "definedName":
                    dname = dn.attrib.get("name")
                    if dname and dn.text:
                        wb.defined_names[dname] = dn.text.strip()
        sheets_el = wb_root.find(f"{{{_S_NS}}}sheets")
        if sheets_el is not None:
            for idx, s_el in enumerate(sheets_el, start=1):
                if _local(s_el.tag) != "sheet":
                    continue
                sname = s_el.attrib.get("name", f"Sheet{idx}")
                rid = s_el.attrib.get(f"{{{_R_NS}}}id")
                target = rels.get(rid or "", f"xl/worksheets/sheet{idx}.xml")
                wb.sheets.append(
                    _parse_sheet(zf, target, sname, shared_strings, progress_cb=progress_cb)
                )
    return wb


def read_xlsx_file(
    path: str | Path,
    *,
    password: str | None = None,
    progress_cb: Callable[[int], None] | None = None,
) -> Workbook:
    """Read an OOXML ``.xlsx`` / ``.xlsm`` file from disk into a :class:`Workbook`."""
    return read_xlsx_bytes(
        Path(path).read_bytes(),
        password=password,
        progress_cb=progress_cb,
    )
