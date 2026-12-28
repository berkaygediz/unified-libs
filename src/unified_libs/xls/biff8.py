# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-stdlib BIFF8 (.xls) binary workbook decoder over ``unified_libs.cfb``."""

from __future__ import annotations

import struct
from pathlib import Path

from unified_libs.cfb import CfbError, CfbFile
from unified_libs.numfmt import resolve_numfmt
from unified_libs.sheet import Cell, CellStyle, CellValue, MergedRange, Sheet, Workbook

__all__ = ["read_xls_bytes", "read_xls_file"]

# BIFF8 record opcodes
_REC_BOF = 0x0809
_REC_EOF = 0x000A
_REC_CONTINUE = 0x003C
_REC_DATEMODE = 0x0022
_REC_BOUNDSHEET = 0x0085
_REC_SST = 0x00FC
_REC_FORMAT = 0x041E
_REC_XF = 0x00E0
_REC_NUMBER = 0x0203
_REC_RK = 0x027E
_REC_MULRK = 0x00BD
_REC_LABELSST = 0x00FD
_REC_LABEL = 0x0204
_REC_RSTRING = 0x00D6
_REC_BOOLERR = 0x0205
_REC_FORMULA = 0x0006
_REC_STRING = 0x0207
_REC_MERGEDCELLS = 0x00E5
_REC_COLINFO = 0x007D
_REC_ROW = 0x0208
_REC_FILEPASS = 0x002F

_BIFF_ERRORS: dict[int, str] = {
    0x00: "#NULL!",
    0x07: "#DIV/0!",
    0x0F: "#VALUE!",
    0x17: "#REF!",
    0x1D: "#NAME?",
    0x24: "#NUM!",
    0x2A: "#N/A",
}


def _decode_rk(rk: int) -> int | float:
    is_div100 = bool(rk & 0x01)
    is_int = bool(rk & 0x02)
    if is_int:
        raw_int = rk >> 2
        if raw_int & 0x20000000:
            raw_int -= 0x40000000
        val: int | float = raw_int
    else:
        packed = struct.pack("<II", 0, rk & 0xFFFFFFFC)
        val = struct.unpack("<d", packed)[0]
    if is_div100:
        val = val / 100.0
    if isinstance(val, float) and val.is_integer() and not is_div100:
        return int(val)
    return val


def _iter_records(stream: bytes, start: int = 0) -> list[tuple[int, int, bytes]]:
    records: list[tuple[int, int, bytes]] = []
    pos = start
    n = len(stream)
    while pos + 4 <= n:
        opcode, length = struct.unpack_from("<HH", stream, pos)
        data_start = pos + 4
        data_end = min(data_start + length, n)
        records.append((pos, opcode, stream[data_start:data_end]))
        pos = data_end
    return records


def _read_biff8_short_str(data: bytes, offset: int) -> tuple[str, int]:
    if offset + 2 > len(data):
        return "", len(data)
    char_count = data[offset]
    flags = data[offset + 1]
    pos = offset + 2
    high_byte = bool(flags & 0x01)
    if high_byte:
        end = pos + char_count * 2
        return data[pos:end].decode("utf-16le", errors="replace"), end
    end = pos + char_count
    return data[pos:end].decode("latin-1", errors="replace"), end


def _read_biff8_unicode_str(data: bytes, offset: int) -> tuple[str, int]:
    if offset + 3 > len(data):
        return "", len(data)
    char_count = struct.unpack_from("<H", data, offset)[0]
    flags = data[offset + 2]
    pos = offset + 3
    high_byte = bool(flags & 0x01)
    has_ext = bool(flags & 0x04)
    has_rich = bool(flags & 0x08)
    rich_runs = 0
    ext_len = 0
    if has_rich and pos + 2 <= len(data):
        rich_runs = struct.unpack_from("<H", data, pos)[0]
        pos += 2
    if has_ext and pos + 4 <= len(data):
        ext_len = struct.unpack_from("<I", data, pos)[0]
        pos += 4
    if high_byte:
        end = pos + char_count * 2
        text = data[pos:end].decode("utf-16le", errors="replace")
    else:
        end = pos + char_count
        text = data[pos:end].decode("latin-1", errors="replace")
    pos = end + rich_runs * 4 + ext_len
    return text, min(pos, len(data))


def _parse_sst(chunks: list[bytes]) -> list[str]:
    if not chunks or len(chunks[0]) < 8:
        return []
    unique_count = struct.unpack_from("<I", chunks[0], 4)[0]
    chunk_idx = 0
    pos = 8
    strings: list[str] = []

    def _read_bytes(count: int) -> bytes:
        nonlocal chunk_idx, pos
        out = bytearray()
        while len(out) < count and chunk_idx < len(chunks):
            avail = len(chunks[chunk_idx]) - pos
            if avail <= 0:
                chunk_idx += 1
                pos = 0
                continue
            take = min(count - len(out), avail)
            out.extend(chunks[chunk_idx][pos : pos + take])
            pos += take
        return bytes(out)

    for _ in range(unique_count):
        if chunk_idx >= len(chunks):
            break
        if pos >= len(chunks[chunk_idx]):
            chunk_idx += 1
            pos = 0
            if chunk_idx >= len(chunks):
                break
        hdr = _read_bytes(3)
        if len(hdr) < 3:
            break
        char_count = struct.unpack_from("<H", hdr, 0)[0]
        flags = hdr[2]
        high_byte = bool(flags & 0x01)
        has_ext = bool(flags & 0x04)
        has_rich = bool(flags & 0x08)
        rich_runs = struct.unpack_from("<H", _read_bytes(2), 0)[0] if has_rich else 0
        ext_len = struct.unpack_from("<I", _read_bytes(4), 0)[0] if has_ext else 0
        chars_left = char_count
        parts: list[str] = []
        while chars_left > 0 and chunk_idx < len(chunks):
            if pos >= len(chunks[chunk_idx]):
                chunk_idx += 1
                pos = 0
                if chunk_idx >= len(chunks):
                    break
                # First byte of a CONTINUE chunk splitting character data is the encoding flag.
                high_byte = bool(chunks[chunk_idx][0] & 0x01)
                pos = 1
            avail_bytes = len(chunks[chunk_idx]) - pos
            bpc = 2 if high_byte else 1
            take_chars = min(chars_left, avail_bytes // bpc)
            if take_chars <= 0:
                chunk_idx += 1
                pos = 0
                continue
            raw_slice = chunks[chunk_idx][pos : pos + take_chars * bpc]
            pos += take_chars * bpc
            chars_left -= take_chars
            parts.append(
                raw_slice.decode("utf-16le" if high_byte else "latin-1", errors="replace")
            )
        skip_bytes = rich_runs * 4 + ext_len
        if skip_bytes > 0:
            _read_bytes(skip_bytes)
        strings.append("".join(parts))
    return strings


def read_xls_bytes(data: bytes) -> Workbook:
    """Decode a legacy BIFF8 ``.xls`` binary workbook from bytes."""
    cfb = CfbFile(data)
    stream: bytes | None = None
    for candidate in ("Workbook", "Book"):
        try:
            stream = cfb.read(candidate)
            break
        except (CfbError, KeyError):
            continue
    if stream is None:
        raise ValueError("Missing Workbook stream in BIFF8 container.")

    wb = Workbook()
    records = _iter_records(stream)
    sst: list[str] = []
    custom_fmts: dict[int, str] = {}
    xf_numfmt_ids: list[int] = []
    bound_sheets: list[tuple[int, str]] = []

    # Pass 1: workbook globals (up to first EOF).
    i = 0
    while i < len(records):
        _off, opcode, body = records[i]
        if opcode == _REC_FILEPASS:
            raise ValueError("Encrypted BIFF8 (.xls) workbooks require decryption.")
        if opcode == _REC_DATEMODE and len(body) >= 2:
            wb.date_1904 = struct.unpack_from("<H", body, 0)[0] == 1
        elif opcode == _REC_FORMAT and len(body) >= 5:
            fid = struct.unpack_from("<H", body, 0)[0]
            fmt_str, _ = _read_biff8_unicode_str(body, 2)
            custom_fmts[fid] = fmt_str
        elif opcode == _REC_XF and len(body) >= 4:
            xf_numfmt_ids.append(struct.unpack_from("<H", body, 2)[0])
        elif opcode == _REC_BOUNDSHEET and len(body) >= 8:
            bof_pos = struct.unpack_from("<I", body, 0)[0]
            sheet_type = body[5]
            sname, _ = _read_biff8_short_str(body, 6)
            if sheet_type == 0x00:  # worksheet
                bound_sheets.append((bof_pos, sname))
        elif opcode == _REC_SST:
            chunks = [body]
            while i + 1 < len(records) and records[i + 1][1] == _REC_CONTINUE:
                i += 1
                chunks.append(records[i][2])
            sst = _parse_sst(chunks)
        elif opcode == _REC_EOF:
            break
        i += 1

    # Map XF indices to deduplicated CellStyle indices.
    xf_to_style: list[int] = []
    for fid in xf_numfmt_ids:
        fmt_str = resolve_numfmt(fid, custom_fmts)
        st = CellStyle(num_fmt=None if fmt_str == "General" else fmt_str)
        xf_to_style.append(wb.intern_style(st))

    def _style_for_xf(xf_idx: int) -> int:
        return xf_to_style[xf_idx] if 0 <= xf_idx < len(xf_to_style) else 0

    # Pass 2: each worksheet substream.
    for bof_pos, sname in bound_sheets:
        sheet = Sheet(name=sname)
        sub_recs = _iter_records(stream, start=bof_pos)
        pending_formula_coord: tuple[int, int] | None = None
        pending_formula_style = 0
        depth = 0
        for _off, opcode, body in sub_recs:
            if opcode == _REC_BOF:
                depth += 1
                continue
            if opcode == _REC_EOF:
                depth -= 1
                if depth <= 0:
                    break
                continue
            if depth != 1:
                continue
            if opcode == _REC_NUMBER and len(body) >= 14:
                r, c, xf = struct.unpack_from("<HHH", body, 0)
                val = struct.unpack_from("<d", body, 6)[0]
                v: CellValue = int(val) if val.is_integer() else val
                sheet.cells[(r, c)] = Cell(value=v, style_id=_style_for_xf(xf))
            elif opcode == _REC_RK and len(body) >= 10:
                r, c, xf, rk = struct.unpack_from("<HHHI", body, 0)
                sheet.cells[(r, c)] = Cell(value=_decode_rk(rk), style_id=_style_for_xf(xf))
            elif opcode == _REC_MULRK and len(body) >= 10:
                r, c_first = struct.unpack_from("<HH", body, 0)
                c_last = struct.unpack_from("<H", body, len(body) - 2)[0]
                pos = 4
                for c in range(c_first, c_last + 1):
                    if pos + 6 > len(body) - 2:
                        break
                    xf, rk = struct.unpack_from("<HI", body, pos)
                    pos += 6
                    sheet.cells[(r, c)] = Cell(
                        value=_decode_rk(rk), style_id=_style_for_xf(xf)
                    )
            elif opcode == _REC_LABELSST and len(body) >= 10:
                r, c, xf, sst_idx = struct.unpack_from("<HHHI", body, 0)
                txt = sst[sst_idx] if 0 <= sst_idx < len(sst) else ""
                sheet.cells[(r, c)] = Cell(value=txt, style_id=_style_for_xf(xf))
            elif opcode in (_REC_LABEL, _REC_RSTRING) and len(body) >= 9:
                r, c, xf = struct.unpack_from("<HHH", body, 0)
                txt, _ = _read_biff8_unicode_str(body, 6)
                sheet.cells[(r, c)] = Cell(value=txt, style_id=_style_for_xf(xf))
            elif opcode == _REC_BOOLERR and len(body) >= 8:
                r, c, xf, raw_val, is_err = struct.unpack_from("<HHHBB", body, 0)
                val_be: CellValue = (
                    _BIFF_ERRORS.get(raw_val, "#VALUE!") if is_err else bool(raw_val)
                )
                sheet.cells[(r, c)] = Cell(value=val_be, style_id=_style_for_xf(xf))
            elif opcode == _REC_FORMULA and len(body) >= 14:
                r, c, xf = struct.unpack_from("<HHH", body, 0)
                res_bytes = body[6:14]
                st_id = _style_for_xf(xf)
                if res_bytes[6] == 0xFF and res_bytes[7] == 0xFF:
                    kind = res_bytes[0]
                    if kind == 0:
                        pending_formula_coord = (r, c)
                        pending_formula_style = st_id
                    elif kind == 1:
                        sheet.cells[(r, c)] = Cell(value=bool(res_bytes[2]), style_id=st_id)
                    elif kind == 2:
                        sheet.cells[(r, c)] = Cell(
                            value=_BIFF_ERRORS.get(res_bytes[2], "#VALUE!"),
                            style_id=st_id,
                        )
                    else:
                        sheet.cells[(r, c)] = Cell(value="", style_id=st_id)
                else:
                    fval = struct.unpack_from("<d", res_bytes, 0)[0]
                    fv: CellValue = int(fval) if fval.is_integer() else fval
                    sheet.cells[(r, c)] = Cell(value=fv, style_id=st_id)
            elif opcode == _REC_STRING and pending_formula_coord is not None:
                txt, _ = _read_biff8_unicode_str(body, 0)
                sheet.cells[pending_formula_coord] = Cell(
                    value=txt, style_id=pending_formula_style
                )
                pending_formula_coord = None
            elif opcode == _REC_MERGEDCELLS and len(body) >= 2:
                cnt = struct.unpack_from("<H", body, 0)[0]
                pos = 2
                for _ in range(cnt):
                    if pos + 8 > len(body):
                        break
                    r1, r2, c1, c2 = struct.unpack_from("<HHHH", body, pos)
                    pos += 8
                    sheet.merges.append(MergedRange(r1, c1, r2, c2))
            elif opcode == _REC_COLINFO and len(body) >= 10:
                c1, c2, w_256, _xf, opts = struct.unpack_from("<HHHHH", body, 0)
                width_chars = w_256 / 256.0
                hidden = bool(opts & 0x0001)
                if c2 >= c1 and (c2 - c1) <= 1024:
                    for ci in range(c1, c2 + 1):
                        sheet.col_widths[ci] = width_chars
                        if hidden:
                            sheet.hidden_cols.add(ci)
            elif opcode == _REC_ROW and len(body) >= 14:
                r_idx = struct.unpack_from("<H", body, 0)[0]
                ht_twips = struct.unpack_from("<H", body, 6)[0] & 0x7FFF
                opts = struct.unpack_from("<H", body, 12)[0]
                if ht_twips > 0:
                    sheet.row_heights[r_idx] = ht_twips / 20.0
                if opts & 0x0020:
                    sheet.hidden_rows.add(r_idx)
        wb.sheets.append(sheet)
    return wb


def read_xls_file(path: str | Path) -> Workbook:
    """Decode a legacy BIFF8 ``.xls`` file from disk into a :class:`Workbook`."""
    return read_xls_bytes(Path(path).read_bytes())
