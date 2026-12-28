# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for pure-stdlib sheet, numfmt, xlsx, xls, and ods packages."""

from __future__ import annotations

import datetime
import struct

import pytest

from unified_libs.numfmt import format_value, is_date_format, resolve_numfmt
from unified_libs.ods import read_ods_bytes, write_ods_bytes
from unified_libs.sheet import (
    Cell,
    CellStyle,
    MergedRange,
    Sheet,
    Workbook,
    col_to_letter,
    datetime_to_serial,
    format_a1,
    letter_to_col,
    parse_a1,
    serial_to_datetime,
)
from unified_libs.xls.biff8 import _decode_rk, _parse_sst
from unified_libs.xlsx import read_xlsx_bytes, write_xlsx_bytes


def test_sheet_a1_and_serial_dates() -> None:
    assert col_to_letter(0) == "A"
    assert col_to_letter(25) == "Z"
    assert col_to_letter(26) == "AA"
    assert letter_to_col("AA") == 26
    assert parse_a1("$C$12") == (11, 2)
    assert format_a1(11, 2) == "C12"

    dt = datetime.datetime(2026, 6, 15, 12, 0, 0)
    ser = datetime_to_serial(dt)
    assert serial_to_datetime(ser) == dt
    ser_1904 = datetime_to_serial(dt, date_1904=True)
    assert serial_to_datetime(ser_1904, date_1904=True) == dt


def test_numfmt_numbers_currency_percent_and_dates() -> None:
    assert resolve_numfmt(14) == "yyyy-mm-dd"
    assert is_date_format("yyyy-mm-dd") is True
    assert is_date_format("#,##0.00") is False
    assert format_value(1234.5, "#,##0.00") == "1,234.50"
    assert format_value(-42.5, "#,##0.00;(#,##0.00)") == "(42.50)"
    assert format_value(0.256, "0.0%") == "25.6%"
    assert format_value(1500.0, "$#,##0") == "$1,500"
    assert format_value(12345.0, "0.00E+00") == "1.23E+04"
    ser = datetime_to_serial(datetime.date(2026, 12, 28))
    assert format_value(ser, "yyyy-mm-dd") == "2026-12-28"
    assert format_value(ser, "d-mmm-yy") == "28-Dec-26"


def test_xlsx_full_roundtrip_styles_formulas_merges_freeze_and_filter() -> None:
    wb = Workbook()
    hdr_style = wb.intern_style(
        CellStyle(
            font_family="Liberation Sans",
            font_size=12.0,
            bold=True,
            font_color="#ffffff",
            fill_color="#1f4e79",
            h_align="center",
        )
    )
    money_style = wb.intern_style(CellStyle(num_fmt="$#,##0.00"))
    sh = Sheet(
        name="Budget",
        frozen_rows=1,
        frozen_cols=1,
        auto_filter=(0, 0, 2, 2),
        merges=[MergedRange(3, 0, 3, 1)],
        col_widths={0: 22.0, 1: 14.5},
        row_heights={0: 24.0},
    )
    sh.cells[(0, 0)] = Cell(value="Item", style_id=hdr_style)
    sh.cells[(0, 1)] = Cell(value="Amount", style_id=hdr_style)
    sh.cells[(1, 0)] = Cell(value="Cloud")
    sh.cells[(1, 1)] = Cell(value=1250.5, style_id=money_style)
    sh.cells[(2, 0)] = Cell(value="Total")
    sh.cells[(2, 1)] = Cell(value=1250.5, formula="=SUM(B2:B2)", style_id=money_style)
    sh.cells[(3, 0)] = Cell(value="Notes")
    sh.cells[(4, 0)] = Cell(value=True)
    wb.sheets.append(sh)
    wb.defined_names["TotalBudget"] = "Budget!$B$3"

    raw = write_xlsx_bytes(wb)
    rt = read_xlsx_bytes(raw)
    assert len(rt.sheets) == 1
    rsh = rt.sheets[0]
    assert rsh.name == "Budget"
    assert rsh.frozen_rows == 1 and rsh.frozen_cols == 1
    assert rsh.auto_filter == (0, 0, 2, 2)
    assert rsh.merges == [MergedRange(3, 0, 3, 1)]
    assert rsh.cells[(0, 0)].value == "Item"
    assert rt.styles[rsh.cells[(0, 0)].style_id].bold is True
    assert rt.styles[rsh.cells[(0, 0)].style_id].fill_color == "#1f4e79"
    assert rsh.cells[(1, 1)].value == pytest.approx(1250.5)
    assert rt.styles[rsh.cells[(1, 1)].style_id].num_fmt == "$#,##0.00"
    assert rsh.cells[(2, 1)].formula == "=SUM(B2:B2)"
    assert rsh.cells[(4, 0)].value is True
    assert rt.defined_names["TotalBudget"] == "Budget!$B$3"


def test_ods_full_roundtrip_styles_formulas_and_merges() -> None:
    wb = Workbook()
    bold_st = wb.intern_style(CellStyle(bold=True, fill_color="#eef3f8", h_align="center"))
    sh = Sheet(name="Summary", merges=[MergedRange(0, 0, 0, 1)])
    sh.cells[(0, 0)] = Cell(value="Q4 Summary", style_id=bold_st)
    sh.cells[(1, 0)] = Cell(value=10)
    sh.cells[(1, 1)] = Cell(value=20)
    sh.cells[(2, 0)] = Cell(value=30, formula="=SUM(A2:B2)")
    sh.cells[(2, 1)] = Cell(value=False)
    wb.sheets.append(sh)

    raw = write_ods_bytes(wb)
    rt = read_ods_bytes(raw)
    assert len(rt.sheets) == 1
    rsh = rt.sheets[0]
    assert rsh.name == "Summary"
    assert rsh.cells[(0, 0)].value == "Q4 Summary"
    assert rt.styles[rsh.cells[(0, 0)].style_id].bold is True
    assert rsh.cells[(1, 0)].value == 10
    assert rsh.cells[(2, 0)].formula == "=SUM(A2:B2)"
    assert rsh.cells[(2, 1)].value is False
    assert MergedRange(0, 0, 0, 1) in rsh.merges


def test_xls_biff8_rk_and_sst_decoders() -> None:
    # Integer RK: 42 << 2 | 0x02
    assert _decode_rk((42 << 2) | 0x02) == 42
    # Integer RK divided by 100: 12345 -> 123.45
    assert _decode_rk((12345 << 2) | 0x03) == pytest.approx(123.45)
    # SST across CONTINUE chunk
    s1 = struct.pack("<HB", 5, 0) + b"Hello"
    s2_part1 = struct.pack("<HB", 6, 0) + b"Wor"
    s2_part2 = b"\x00ld!"
    chunk0 = struct.pack("<II", 2, 2) + s1 + s2_part1
    assert _parse_sst([chunk0, s2_part2]) == ["Hello", "World!"]


def test_xlsx_xlfn_extension_formula_roundtrip() -> None:
    import io
    import zipfile

    sh = Sheet(name="Ext")
    sh.cells[(0, 0)] = Cell(formula='=IFS(A2>10,"IFS(literal)",TRUE,"low")')
    sh.cells[(0, 1)] = Cell(formula="=ISOWEEKNUM(DATE(2025,1,15))")
    sh.cells[(0, 2)] = Cell(formula='=XLOOKUP("k",A1:A2,B1:B2,"none")')
    wb = Workbook(sheets=[sh])
    data = write_xlsx_bytes(wb)

    with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
        xml_txt = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert "_xlfn.IFS(" in xml_txt
    assert '"IFS(literal)"' in xml_txt
    assert "_xlfn.ISOWEEKNUM(" in xml_txt
    assert "_xlfn.XLOOKUP(" in xml_txt

    rt = read_xlsx_bytes(data)
    rt_sh = rt.sheets[0]
    assert rt_sh.cells[(0, 0)].formula == '=IFS(A2>10,"IFS(literal)",TRUE,"low")'
    assert rt_sh.cells[(0, 1)].formula == "=ISOWEEKNUM(DATE(2025,1,15))"
    assert rt_sh.cells[(0, 2)].formula == '=XLOOKUP("k",A1:A2,B1:B2,"none")'


def test_xlsx_conditional_formatting_roundtrip() -> None:
    from unified_libs.sheet import ConditionalFormatRule

    sh = Sheet(name="CF")
    for r, v in enumerate((10, 25, 50, 90)):
        sh.cells[(r, 0)] = Cell(value=v)
    sh.conditional_formats.extend(
        [
            ConditionalFormatRule(
                sqref="A1:A4", rule_type="dataBar", colors=("#2563EB",), priority=1
            ),
            ConditionalFormatRule(
                sqref="A1:A4",
                rule_type="colorScale",
                colors=("#DC2626", "#FACC15", "#16A34A"),
                priority=2,
            ),
            ConditionalFormatRule(
                sqref="A1:A4", rule_type="iconSet", icon_set="3Arrows", priority=3
            ),
            ConditionalFormatRule(
                sqref="A1:A4",
                rule_type="cellIs",
                operator="greaterThan",
                formula="40",
                priority=4,
            ),
        ]
    )
    wb = Workbook(sheets=[sh])
    rt = read_xlsx_bytes(write_xlsx_bytes(wb))
    cfs = rt.sheets[0].conditional_formats
    assert len(cfs) == 4
    assert cfs[0].rule_type == "dataBar" and cfs[0].colors == ("#2563eb",)
    assert cfs[1].rule_type == "colorScale" and len(cfs[1].colors) == 3
    assert cfs[2].rule_type == "iconSet" and cfs[2].icon_set == "3Arrows"
    assert (
        cfs[3].rule_type == "cellIs"
        and cfs[3].operator == "greaterThan"
        and cfs[3].formula == "40"
    )


def test_ods_openformula_quoted_args_and_namespace_roundtrip() -> None:
    import io
    import zipfile

    sh = Sheet(name="OF")
    sh.cells[(0, 0)] = Cell(formula='=SUMIF(A2:A5,"Eng,North",B2:B5)')
    wb = Workbook(sheets=[sh])
    raw = write_ods_bytes(wb)
    with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
        xml_txt = zf.read("content.xml").decode("utf-8")
    assert 'xmlns:of="urn:oasis:names:tc:opendocument:xmlns:of:1.2"' in xml_txt
    assert "&quot;Eng,North&quot;" in xml_txt
    assert ";[." in xml_txt
    rt = read_ods_bytes(raw)
    assert rt.sheets[0].cells[(0, 0)].formula == '=SUMIF(A2:A5,"Eng,North",B2:B5)'
