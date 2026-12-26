# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-stdlib Windows Metafile (WMF and Aldus Placeable WMF) decoder."""

from __future__ import annotations

import struct
from dataclasses import dataclass

from .types import (
    MetaEllipse,
    MetafileDrawing,
    MetaImage,
    MetaPolygon,
    MetaPolyline,
    MetaPrimitive,
    MetaRect,
    MetaRoundRect,
    MetaStroke,
    MetaText,
)

__all__ = ["dib_to_bmp", "parse_wmf"]

_PLACEABLE_MAGIC = 0x9AC6CDD7

# WMF record types (MS-WMF 2.1.1.1)
_META_EOF = 0x0000
_META_SAVEDC = 0x001E
_META_SETBKMODE = 0x0102
_META_SETMAPMODE = 0x0103
_META_SETPOLYFILLMODE = 0x0106
_META_RESTOREDC = 0x0127
_META_SELECTOBJECT = 0x012D
_META_DELETEOBJECT = 0x01F0
_META_SETBKCOLOR = 0x0201
_META_SETTEXTCOLOR = 0x0209
_META_SETWINDOWORG = 0x020B
_META_SETWINDOWEXT = 0x020C
_META_SETVIEWPORTORG = 0x020D
_META_SETVIEWPORTEXT = 0x020E
_META_OFFSETWINDOWORG = 0x020F
_META_LINETO = 0x0213
_META_MOVETO = 0x0214
_META_CREATEPENINDIRECT = 0x02FA
_META_CREATEFONTINDIRECT = 0x02FB
_META_CREATEBRUSHINDIRECT = 0x02FC
_META_POLYGON = 0x0324
_META_POLYLINE = 0x0325
_META_SCALEWINDOWEXT = 0x0410
_META_ELLIPSE = 0x0418
_META_RECTANGLE = 0x041B
_META_TEXTOUT = 0x0521
_META_POLYPOLYGON = 0x0538
_META_ROUNDRECT = 0x061C
_META_EXTTEXTOUT = 0x0A32
_META_DIBSTRETCHBLT = 0x0B41
_META_STRETCHDIB = 0x0F43

_PEN_DASH: dict[int, str | None] = {
    0: None,      # PS_SOLID
    1: "dash",    # PS_DASH
    2: "dot",     # PS_DOT
    3: "dashDot", # PS_DASHDOT
    4: "lgDashDotDot",  # PS_DASHDOTDOT
    5: "null",    # PS_NULL
}


def _colorref(raw: int) -> str:
    return f"#{raw & 0xFF:02x}{(raw >> 8) & 0xFF:02x}{(raw >> 16) & 0xFF:02x}"


def dib_to_bmp(dib: bytes) -> bytes | None:
    """Wrap a raw Device-Independent Bitmap (BITMAPINFOHEADER + pixels) in a BMP header."""
    if len(dib) < 40:
        return None
    hdr_size, width, height, _planes, bpp = struct.unpack_from("<IiiHH", dib, 0)
    if hdr_size < 40 or width <= 0 or abs(height) <= 0 or bpp not in (1, 4, 8, 16, 24, 32):
        return None
    clr_used = struct.unpack_from("<I", dib, 32)[0]
    if bpp <= 8:
        palette_entries = clr_used if clr_used > 0 else (1 << bpp)
        palette_bytes = palette_entries * 4
    elif bpp in (16, 32) and struct.unpack_from("<I", dib, 16)[0] == 3:
        palette_bytes = 12  # BI_BITFIELDS masks
    else:
        palette_bytes = 0
    bf_off_bits = 14 + hdr_size + palette_bytes
    bf_size = 14 + len(dib)
    bmp_header = struct.pack("<2sIHHI", b"BM", bf_size, 0, 0, bf_off_bits)
    return bmp_header + dib


@dataclass
class _Pen:
    color: str | None
    width: float
    dash: str | None


@dataclass
class _Brush:
    color: str | None


@dataclass
class _Font:
    name: str | None
    height: float
    bold: bool
    italic: bool


@dataclass
class _WmfDc:
    win_x: float = 0.0
    win_y: float = 0.0
    win_w: float = 0.0
    win_h: float = 0.0
    cur_x: float = 0.0
    cur_y: float = 0.0
    pen: _Pen | None = None
    brush: _Brush | None = None
    font: _Font | None = None
    text_color: str = "#000000"


def _copy_dc(dc: _WmfDc) -> _WmfDc:
    return _WmfDc(
        win_x=dc.win_x,
        win_y=dc.win_y,
        win_w=dc.win_w,
        win_h=dc.win_h,
        cur_x=dc.cur_x,
        cur_y=dc.cur_y,
        pen=dc.pen,
        brush=dc.brush,
        font=dc.font,
        text_color=dc.text_color,
    )


def parse_wmf(data: bytes) -> MetafileDrawing | None:
    """Decode an Aldus Placeable WMF or raw WMF binary payload."""
    if len(data) < 18:
        return None
    offset = 0
    placeable_bounds: tuple[float, float, float, float] | None = None
    magic = struct.unpack_from("<I", data, 0)[0]
    if magic == _PLACEABLE_MAGIC:
        if len(data) < 40:
            return None
        left, top, right, bottom = struct.unpack_from("<hhhh", data, 6)
        placeable_bounds = (float(left), float(top), float(right - left), float(bottom - top))
        offset = 22

    if offset + 18 > len(data):
        return None
    mt_type, mt_hdr_size, mt_version = struct.unpack_from("<HHH", data, offset)
    if mt_type not in (1, 2) or mt_hdr_size != 9 or mt_version not in (0x0100, 0x0300):
        return None
    pos = offset + 18

    dc = _WmfDc(
        pen=_Pen(color="#000000", width=1.0, dash=None),
        brush=_Brush(color="#ffffff"),
        font=_Font(name=None, height=12.0, bold=False, italic=False),
    )
    dc_stack: list[_WmfDc] = []
    objects: list[object | None] = []
    primitives: list[MetaPrimitive] = []
    min_x = float("inf")
    min_y = float("inf")
    max_x = float("-inf")
    max_y = float("-inf")

    def note_pt(px: float, py: float) -> None:
        nonlocal min_x, min_y, max_x, max_y
        if px < min_x:
            min_x = px
        if py < min_y:
            min_y = py
        if px > max_x:
            max_x = px
        if py > max_y:
            max_y = py

    def alloc_obj(obj: object) -> None:
        for i, slot in enumerate(objects):
            if slot is None:
                objects[i] = obj
                return
        objects.append(obj)

    def current_stroke() -> MetaStroke | None:
        if dc.pen is None or dc.pen.color is None:
            return None
        return MetaStroke(color=dc.pen.color, width=max(dc.pen.width, 0.5), dash=dc.pen.dash)

    def current_fill() -> str | None:
        return dc.brush.color if dc.brush is not None else None

    while pos + 6 <= len(data):
        rec_words, rec_fn = struct.unpack_from("<IH", data, pos)
        rec_bytes = rec_words * 2
        if rec_words < 3 or pos + rec_bytes > len(data):
            break
        params = data[pos + 6 : pos + rec_bytes]
        pos += rec_bytes

        if rec_fn == _META_EOF:
            break
        if rec_fn == _META_SAVEDC:
            dc_stack.append(_copy_dc(dc))
        elif rec_fn == _META_RESTOREDC:
            if dc_stack:
                dc = dc_stack.pop()
        elif rec_fn == _META_SETWINDOWORG and len(params) >= 4:
            wy, wx = struct.unpack_from("<hh", params, 0)
            dc.win_x, dc.win_y = float(wx), float(wy)
        elif rec_fn == _META_SETWINDOWEXT and len(params) >= 4:
            wh, ww = struct.unpack_from("<hh", params, 0)
            dc.win_w, dc.win_h = float(ww), float(wh)
        elif rec_fn == _META_OFFSETWINDOWORG and len(params) >= 4:
            dy, dx = struct.unpack_from("<hh", params, 0)
            dc.win_x += float(dx)
            dc.win_y += float(dy)
        elif rec_fn == _META_SCALEWINDOWEXT and len(params) >= 8:
            y_den, y_num, x_den, x_num = struct.unpack_from("<hhhh", params, 0)
            if x_den:
                dc.win_w = dc.win_w * x_num / x_den
            if y_den:
                dc.win_h = dc.win_h * y_num / y_den
        elif rec_fn == _META_SETTEXTCOLOR and len(params) >= 4:
            dc.text_color = _colorref(struct.unpack_from("<I", params, 0)[0])
        elif rec_fn == _META_CREATEPENINDIRECT and len(params) >= 10:
            style, width_x, _width_y, cref = struct.unpack_from("<HhhI", params, 0)
            dash = _PEN_DASH.get(style & 0x0F)
            if dash == "null":
                alloc_obj(_Pen(color=None, width=0.0, dash=None))
            else:
                pen = _Pen(color=_colorref(cref), width=max(1.0, float(abs(width_x))), dash=dash)
                alloc_obj(pen)
        elif rec_fn == _META_CREATEBRUSHINDIRECT and len(params) >= 8:
            bstyle, cref = struct.unpack_from("<HI", params, 0)
            # BS_SOLID = 0, BS_NULL/HOLLOW = 1
            alloc_obj(_Brush(color=None if bstyle == 1 else _colorref(cref)))
        elif rec_fn == _META_CREATEFONTINDIRECT and len(params) >= 18:
            lf_height, _w, _esc, _ori, lf_weight, lf_italic = struct.unpack_from(
                "<hhhhhB", params, 0
            )
            raw_name = params[18:].split(b"\x00", 1)[0]
            fname = raw_name.decode("latin-1", errors="ignore").strip() or None
            alloc_obj(
                _Font(
                    name=fname,
                    height=float(abs(lf_height)) or 12.0,
                    bold=lf_weight >= 600,
                    italic=bool(lf_italic),
                )
            )
        elif rec_fn == _META_SELECTOBJECT and len(params) >= 2:
            idx = struct.unpack_from("<H", params, 0)[0]
            if idx < len(objects) and objects[idx] is not None:
                obj = objects[idx]
                if isinstance(obj, _Pen):
                    dc.pen = obj
                elif isinstance(obj, _Brush):
                    dc.brush = obj
                elif isinstance(obj, _Font):
                    dc.font = obj
        elif rec_fn == _META_DELETEOBJECT and len(params) >= 2:
            idx = struct.unpack_from("<H", params, 0)[0]
            if idx < len(objects):
                objects[idx] = None
        elif rec_fn == _META_MOVETO and len(params) >= 4:
            py, px = struct.unpack_from("<hh", params, 0)
            dc.cur_x, dc.cur_y = float(px), float(py)
        elif rec_fn == _META_LINETO and len(params) >= 4:
            py, px = struct.unpack_from("<hh", params, 0)
            nx, ny = float(px), float(py)
            st = current_stroke()
            if st is not None:
                note_pt(dc.cur_x, dc.cur_y)
                note_pt(nx, ny)
                primitives.append(MetaPolyline(points=((dc.cur_x, dc.cur_y), (nx, ny)), stroke=st))
            dc.cur_x, dc.cur_y = nx, ny
        elif rec_fn in (_META_RECTANGLE, _META_ELLIPSE) and len(params) >= 8:
            bottom, right, top, left = struct.unpack_from("<hhhh", params, 0)
            x0, y0 = float(min(left, right)), float(min(top, bottom))
            x1, y1 = float(max(left, right)), float(max(top, bottom))
            note_pt(x0, y0)
            note_pt(x1, y1)
            fill, st = current_fill(), current_stroke()
            if fill is not None or st is not None:
                if rec_fn == _META_RECTANGLE:
                    primitives.append(
                        MetaRect(x=x0, y=y0, width=x1 - x0, height=y1 - y0, fill=fill, stroke=st)
                    )
                else:
                    primitives.append(
                        MetaEllipse(x=x0, y=y0, width=x1 - x0, height=y1 - y0, fill=fill, stroke=st)
                    )
        elif rec_fn == _META_ROUNDRECT and len(params) >= 12:
            eh, ew, bottom, right, top, left = struct.unpack_from("<hhhhhh", params, 0)
            x0, y0 = float(min(left, right)), float(min(top, bottom))
            x1, y1 = float(max(left, right)), float(max(top, bottom))
            note_pt(x0, y0)
            note_pt(x1, y1)
            fill, st = current_fill(), current_stroke()
            if fill is not None or st is not None:
                primitives.append(
                    MetaRoundRect(
                        x=x0, y=y0, width=x1 - x0, height=y1 - y0,
                        rx=abs(ew) / 2.0, ry=abs(eh) / 2.0, fill=fill, stroke=st,
                    )
                )
        elif rec_fn in (_META_POLYGON, _META_POLYLINE) and len(params) >= 2:
            n = struct.unpack_from("<H", params, 0)[0]
            if n >= 2 and 2 + n * 4 <= len(params):
                pts = tuple(
                    (float(x), float(y))
                    for x, y in struct.iter_unpack("<hh", params[2 : 2 + n * 4])
                )
                for px, py in pts:
                    note_pt(px, py)
                if rec_fn == _META_POLYLINE:
                    st = current_stroke()
                    if st is not None:
                        primitives.append(MetaPolyline(points=pts, stroke=st))
                else:
                    fill, st = current_fill(), current_stroke()
                    if fill is not None or st is not None:
                        primitives.append(MetaPolygon(contours=(pts,), fill=fill, stroke=st))
        elif rec_fn == _META_POLYPOLYGON and len(params) >= 2:
            n_polys = struct.unpack_from("<H", params, 0)[0]
            if 2 + n_polys * 2 <= len(params):
                counts = struct.unpack_from(f"<{n_polys}H", params, 2)
                off = 2 + n_polys * 2
                contours: list[tuple[tuple[float, float], ...]] = []
                for cnt in counts:
                    if off + cnt * 4 > len(params):
                        break
                    pts = tuple(
                        (float(x), float(y))
                        for x, y in struct.iter_unpack("<hh", params[off : off + cnt * 4])
                    )
                    off += cnt * 4
                    for px, py in pts:
                        note_pt(px, py)
                    if len(pts) >= 2:
                        contours.append(pts)
                fill, st = current_fill(), current_stroke()
                if contours and (fill is not None or st is not None):
                    primitives.append(MetaPolygon(contours=tuple(contours), fill=fill, stroke=st))
        elif rec_fn == _META_TEXTOUT and len(params) >= 6:
            str_len = struct.unpack_from("<H", params, 0)[0]
            padded = str_len + (str_len & 1)
            if 2 + padded + 4 <= len(params):
                txt = params[2 : 2 + str_len].decode("cp1252", errors="replace").strip("\x00")
                py, px = struct.unpack_from("<hh", params, 2 + padded)
                if txt:
                    note_pt(float(px), float(py))
                    f = dc.font
                    primitives.append(
                        MetaText(
                            x=float(px), y=float(py), text=txt, color=dc.text_color,
                            font_name=f.name if f else None,
                            font_height=f.height if f else 12.0,
                            bold=f.bold if f else False,
                            italic=f.italic if f else False,
                        )
                    )
        elif rec_fn == _META_EXTTEXTOUT and len(params) >= 8:
            py, px, str_len, fw_opts = struct.unpack_from("<hhHH", params, 0)
            text_off = 8 + (8 if (fw_opts & 0x0006) else 0)
            if text_off + str_len <= len(params):
                raw_s = params[text_off : text_off + str_len]
                txt = raw_s.decode("cp1252", errors="replace").strip("\x00")
                if txt:
                    note_pt(float(px), float(py))
                    f = dc.font
                    primitives.append(
                        MetaText(
                            x=float(px), y=float(py), text=txt, color=dc.text_color,
                            font_name=f.name if f else None,
                            font_height=f.height if f else 12.0,
                            bold=f.bold if f else False,
                            italic=f.italic if f else False,
                        )
                    )
        elif rec_fn == _META_STRETCHDIB and len(params) >= 22 + 40:
            # rop(4), usage(2), src(8), dst(8), DIB
            dst_h, dst_w, dst_y, dst_x = struct.unpack_from("<hhhh", params, 14)
            bmp = dib_to_bmp(params[22:])
            if bmp is not None and dst_w != 0 and dst_h != 0:
                x0, y0 = float(dst_x), float(dst_y)
                w, h = float(abs(dst_w)), float(abs(dst_h))
                note_pt(x0, y0)
                note_pt(x0 + w, y0 + h)
                primitives.append(
                    MetaImage(x=x0, y=y0, width=w, height=h, data=bmp, mime="image/bmp")
                )
        elif rec_fn == _META_DIBSTRETCHBLT and len(params) >= 20 + 40:
            dst_h, dst_w, dst_y, dst_x = struct.unpack_from("<hhhh", params, 12)
            bmp = dib_to_bmp(params[20:])
            if bmp is not None and dst_w != 0 and dst_h != 0:
                x0, y0 = float(dst_x), float(dst_y)
                w, h = float(abs(dst_w)), float(abs(dst_h))
                note_pt(x0, y0)
                note_pt(x0 + w, y0 + h)
                primitives.append(
                    MetaImage(x=x0, y=y0, width=w, height=h, data=bmp, mime="image/bmp")
                )

    if not primitives:
        return None

    if dc.win_w > 0 and dc.win_h > 0:
        ox, oy, bw, bh = dc.win_x, dc.win_y, abs(dc.win_w), abs(dc.win_h)
    elif placeable_bounds is not None and placeable_bounds[2] > 0 and placeable_bounds[3] > 0:
        ox, oy, bw, bh = placeable_bounds
    else:
        ox, oy = min_x, min_y
        bw = max(max_x - min_x, 1.0)
        bh = max(max_y - min_y, 1.0)

    return MetafileDrawing(
        format="wmf",
        origin_x=ox,
        origin_y=oy,
        width=bw,
        height=bh,
        primitives=tuple(primitives),
    )
