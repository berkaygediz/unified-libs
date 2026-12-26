# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-stdlib Enhanced Metafile (EMF) binary vector decoder."""

from __future__ import annotations

import struct
from dataclasses import dataclass

from .types import (
    MetaEllipse,
    MetafileDrawing,
    MetaImage,
    MetaPath,
    MetaPathOp,
    MetaPolygon,
    MetaPolyline,
    MetaPrimitive,
    MetaRect,
    MetaRoundRect,
    MetaStroke,
    MetaText,
)
from .wmf import dib_to_bmp

__all__ = ["parse_emf"]

_EMF_SIGNATURE = 0x464D4520  # " EMF"

# EMF record types (MS-EMF 2.1.1)
_EMR_HEADER = 1
_EMR_POLYBEZIER = 2
_EMR_POLYGON = 3
_EMR_POLYLINE = 4
_EMR_POLYBEZIERTO = 5
_EMR_POLYLINETO = 6
_EMR_POLYPOLYLINE = 7
_EMR_POLYPOLYGON = 8
_EMR_SETWINDOWEXTEX = 9
_EMR_SETWINDOWORGEX = 10
_EMR_EOF = 14
_EMR_SETTEXTCOLOR = 24
_EMR_MOVETOEX = 27
_EMR_SAVEDC = 33
_EMR_RESTOREDC = 34
_EMR_SETWORLDTRANSFORM = 35
_EMR_MODIFYWORLDTRANSFORM = 36
_EMR_SELECTOBJECT = 37
_EMR_CREATEPEN = 38
_EMR_CREATEBRUSHINDIRECT = 39
_EMR_DELETEOBJECT = 40
_EMR_ELLIPSE = 42
_EMR_RECTANGLE = 43
_EMR_ROUNDRECT = 44
_EMR_LINETO = 54
_EMR_BEGINPATH = 59
_EMR_ENDPATH = 60
_EMR_CLOSEFIGURE = 61
_EMR_FILLPATH = 62
_EMR_STROKEANDFILLPATH = 63
_EMR_STROKEPATH = 64
_EMR_BITBLT = 76
_EMR_STRETCHDIBITS = 81
_EMR_EXTCREATEFONTINDIRECTW = 82
_EMR_EXTTEXTOUTA = 83
_EMR_EXTTEXTOUTW = 84
_EMR_POLYBEZIER16 = 85
_EMR_POLYGON16 = 86
_EMR_POLYLINE16 = 87
_EMR_POLYBEZIERTO16 = 88
_EMR_POLYLINETO16 = 89
_EMR_POLYPOLYLINE16 = 90
_EMR_POLYPOLYGON16 = 91
_EMR_EXTCREATEPEN = 95

_STOCK_OBJECT_FLAG = 0x80000000
_PEN_DASH: dict[int, str | None] = {
    0: None,
    1: "dash",
    2: "dot",
    3: "dashDot",
    4: "lgDashDotDot",
    5: "null",
}


def _colorref(raw: int) -> str:
    return f"#{raw & 0xFF:02x}{(raw >> 8) & 0xFF:02x}{(raw >> 16) & 0xFF:02x}"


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
class _EmfDc:
    cur_x: float = 0.0
    cur_y: float = 0.0
    pen: _Pen | None = None
    brush: _Brush | None = None
    font: _Font | None = None
    text_color: str = "#000000"
    # 2D affine world transform: x' = m11*x + m21*y + dx, y' = m12*x + m22*y + dy
    m11: float = 1.0
    m12: float = 0.0
    m21: float = 0.0
    m22: float = 1.0
    dx: float = 0.0
    dy: float = 0.0

    def xform(self, x: float, y: float) -> tuple[float, float]:
        return (
            self.m11 * x + self.m21 * y + self.dx,
            self.m12 * x + self.m22 * y + self.dy,
        )


def _copy_dc(dc: _EmfDc) -> _EmfDc:
    return _EmfDc(
        cur_x=dc.cur_x,
        cur_y=dc.cur_y,
        pen=dc.pen,
        brush=dc.brush,
        font=dc.font,
        text_color=dc.text_color,
        m11=dc.m11,
        m12=dc.m12,
        m21=dc.m21,
        m22=dc.m22,
        dx=dc.dx,
        dy=dc.dy,
    )


def _stock_object(idx: int) -> object | None:
    if idx == 0:
        return _Brush(color="#ffffff")  # WHITE_BRUSH
    if idx == 1:
        return _Brush(color="#c0c0c0")  # LTGRAY_BRUSH
    if idx == 2:
        return _Brush(color="#808080")  # GRAY_BRUSH
    if idx == 3:
        return _Brush(color="#404040")  # DKGRAY_BRUSH
    if idx == 4:
        return _Brush(color="#000000")  # BLACK_BRUSH
    if idx == 5:
        return _Brush(color=None)       # NULL_BRUSH
    if idx == 6:
        return _Pen(color="#ffffff", width=1.0, dash=None)  # WHITE_PEN
    if idx == 7:
        return _Pen(color="#000000", width=1.0, dash=None)  # BLACK_PEN
    if idx == 8:
        return _Pen(color=None, width=0.0, dash=None)       # NULL_PEN
    return None


def _read_pts(buf: bytes, off: int, count: int, is_16: bool) -> tuple[tuple[float, float], ...]:
    fmt = "<hh" if is_16 else "<ii"
    step = 4 if is_16 else 8
    if off + count * step > len(buf):
        return ()
    return tuple(
        (float(x), float(y)) for x, y in struct.iter_unpack(fmt, buf[off : off + count * step])
    )


def parse_emf(data: bytes) -> MetafileDrawing | None:
    """Decode an Enhanced Metafile (EMF) binary payload."""
    if len(data) < 88:
        return None
    rec_type, rec_size = struct.unpack_from("<II", data, 0)
    if rec_type != _EMR_HEADER or rec_size < 88 or rec_size > len(data):
        return None
    sig = struct.unpack_from("<I", data, 40)[0]
    if sig != _EMF_SIGNATURE:
        return None
    b_left, b_top, b_right, b_bottom = struct.unpack_from("<iiii", data, 8)
    hdr_bounds = (float(b_left), float(b_top), float(b_right - b_left), float(b_bottom - b_top))

    dc = _EmfDc(
        pen=_Pen(color="#000000", width=1.0, dash=None),
        brush=_Brush(color="#ffffff"),
        font=_Font(name=None, height=12.0, bold=False, italic=False),
    )
    dc_stack: list[_EmfDc] = []
    objects: dict[int, object] = {}
    primitives: list[MetaPrimitive] = []
    in_path = False
    path_ops: list[MetaPathOp] = []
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

    def current_stroke() -> MetaStroke | None:
        if dc.pen is None or dc.pen.color is None:
            return None
        return MetaStroke(color=dc.pen.color, width=max(dc.pen.width, 0.5), dash=dc.pen.dash)

    def current_fill() -> str | None:
        return dc.brush.color if dc.brush is not None else None

    pos = rec_size
    while pos + 8 <= len(data):
        rt, rsz = struct.unpack_from("<II", data, pos)
        if rsz < 8 or pos + rsz > len(data):
            break
        body = data[pos + 8 : pos + rsz]
        pos += rsz

        if rt == _EMR_EOF:
            break
        if rt == _EMR_SAVEDC:
            dc_stack.append(_copy_dc(dc))
        elif rt == _EMR_RESTOREDC:
            if dc_stack:
                dc = dc_stack.pop()
        elif rt == _EMR_SETWORLDTRANSFORM and len(body) >= 24:
            dc.m11, dc.m12, dc.m21, dc.m22, dc.dx, dc.dy = struct.unpack_from("<ffffff", body, 0)
        elif rt == _EMR_MODIFYWORLDTRANSFORM and len(body) >= 28:
            m11, m12, m21, m22, dx, dy, mode = struct.unpack_from("<ffffffI", body, 0)
            if mode == 1:  # MWT_IDENTITY
                dc.m11, dc.m12, dc.m21, dc.m22, dc.dx, dc.dy = 1.0, 0.0, 0.0, 1.0, 0.0, 0.0
            elif mode == 2:  # MWT_LEFTMULTIPLY
                nm11 = m11 * dc.m11 + m12 * dc.m21
                nm12 = m11 * dc.m12 + m12 * dc.m22
                nm21 = m21 * dc.m11 + m22 * dc.m21
                nm22 = m21 * dc.m12 + m22 * dc.m22
                ndx = dx * dc.m11 + dy * dc.m21 + dc.dx
                ndy = dx * dc.m12 + dy * dc.m22 + dc.dy
                dc.m11, dc.m12, dc.m21, dc.m22, dc.dx, dc.dy = nm11, nm12, nm21, nm22, ndx, ndy
            elif mode == 3:  # MWT_RIGHTMULTIPLY
                nm11 = dc.m11 * m11 + dc.m12 * m21
                nm12 = dc.m11 * m12 + dc.m12 * m22
                nm21 = dc.m21 * m11 + dc.m22 * m21
                nm22 = dc.m21 * m12 + dc.m22 * m22
                ndx = dc.dx * m11 + dc.dy * m21 + dx
                ndy = dc.dx * m12 + dc.dy * m22 + dy
                dc.m11, dc.m12, dc.m21, dc.m22, dc.dx, dc.dy = nm11, nm12, nm21, nm22, ndx, ndy
        elif rt == _EMR_SETTEXTCOLOR and len(body) >= 4:
            dc.text_color = _colorref(struct.unpack_from("<I", body, 0)[0])
        elif rt == _EMR_CREATEPEN and len(body) >= 20:
            ih, style, wx, _wy, cref = struct.unpack_from("<IIiiI", body, 0)
            dash = _PEN_DASH.get(style & 0x0F)
            objects[ih] = (
                _Pen(color=None, width=0.0, dash=None)
                if dash == "null"
                else _Pen(color=_colorref(cref), width=max(1.0, float(abs(wx))), dash=dash)
            )
        elif rt == _EMR_EXTCREATEPEN and len(body) >= 44:
            ih = struct.unpack_from("<I", body, 0)[0]
            style, width, _bstyle, cref = struct.unpack_from("<IIII", body, 20)
            dash = _PEN_DASH.get(style & 0x0F)
            objects[ih] = (
                _Pen(color=None, width=0.0, dash=None)
                if dash == "null"
                else _Pen(color=_colorref(cref), width=max(1.0, float(width)), dash=dash)
            )
        elif rt == _EMR_CREATEBRUSHINDIRECT and len(body) >= 16:
            ih, bstyle, cref = struct.unpack_from("<III", body, 0)
            objects[ih] = _Brush(color=None if bstyle == 1 else _colorref(cref))
        elif rt == _EMR_EXTCREATEFONTINDIRECTW and len(body) >= 96:
            ih = struct.unpack_from("<I", body, 0)[0]
            lf_height, _w, _esc, _ori, lf_weight, lf_italic = struct.unpack_from("<iiiiib", body, 4)
            raw_name = body[32:96].decode("utf-16-le", errors="ignore").split("\x00", 1)[0].strip()
            objects[ih] = _Font(
                name=raw_name or None,
                height=float(abs(lf_height)) or 12.0,
                bold=lf_weight >= 600,
                italic=bool(lf_italic),
            )
        elif rt == _EMR_SELECTOBJECT and len(body) >= 4:
            ih = struct.unpack_from("<I", body, 0)[0]
            obj = (
                _stock_object(ih & 0x7FFFFFFF)
                if (ih & _STOCK_OBJECT_FLAG)
                else objects.get(ih)
            )
            if isinstance(obj, _Pen):
                dc.pen = obj
            elif isinstance(obj, _Brush):
                dc.brush = obj
            elif isinstance(obj, _Font):
                dc.font = obj
        elif rt == _EMR_DELETEOBJECT and len(body) >= 4:
            ih = struct.unpack_from("<I", body, 0)[0]
            objects.pop(ih, None)
        elif rt == _EMR_BEGINPATH:
            in_path = True
            path_ops = []
        elif rt == _EMR_ENDPATH:
            in_path = False
        elif rt == _EMR_CLOSEFIGURE:
            if in_path:
                path_ops.append(MetaPathOp("Z"))
        elif rt in (_EMR_FILLPATH, _EMR_STROKEPATH, _EMR_STROKEANDFILLPATH):
            if path_ops:
                fill = current_fill() if rt in (_EMR_FILLPATH, _EMR_STROKEANDFILLPATH) else None
                st = current_stroke() if rt in (_EMR_STROKEPATH, _EMR_STROKEANDFILLPATH) else None
                if fill is not None or st is not None:
                    primitives.append(MetaPath(ops=tuple(path_ops), fill=fill, stroke=st))
                path_ops = []
        elif rt == _EMR_MOVETOEX and len(body) >= 8:
            x, y = struct.unpack_from("<ii", body, 0)
            tx, ty = dc.xform(float(x), float(y))
            dc.cur_x, dc.cur_y = tx, ty
            if in_path:
                note_pt(tx, ty)
                path_ops.append(MetaPathOp("M", (tx, ty)))
        elif rt == _EMR_LINETO and len(body) >= 8:
            x, y = struct.unpack_from("<ii", body, 0)
            tx, ty = dc.xform(float(x), float(y))
            note_pt(dc.cur_x, dc.cur_y)
            note_pt(tx, ty)
            if in_path:
                path_ops.append(MetaPathOp("L", (tx, ty)))
            else:
                st = current_stroke()
                if st is not None:
                    primitives.append(
                        MetaPolyline(points=((dc.cur_x, dc.cur_y), (tx, ty)), stroke=st)
                    )
            dc.cur_x, dc.cur_y = tx, ty
        elif rt in (_EMR_RECTANGLE, _EMR_ELLIPSE) and len(body) >= 16:
            left, top, right, bottom = struct.unpack_from("<iiii", body, 0)
            x0, y0 = dc.xform(float(left), float(top))
            x1, y1 = dc.xform(float(right), float(bottom))
            rx0, ry0, rx1, ry1 = min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)
            note_pt(rx0, ry0)
            note_pt(rx1, ry1)
            fill, st = current_fill(), current_stroke()
            if fill is not None or st is not None:
                if rt == _EMR_RECTANGLE:
                    primitives.append(
                        MetaRect(
                            x=rx0, y=ry0, width=rx1 - rx0, height=ry1 - ry0, fill=fill, stroke=st
                        )
                    )
                else:
                    primitives.append(
                        MetaEllipse(
                            x=rx0, y=ry0, width=rx1 - rx0, height=ry1 - ry0, fill=fill, stroke=st
                        )
                    )
        elif rt == _EMR_ROUNDRECT and len(body) >= 24:
            left, top, right, bottom, cw, ch = struct.unpack_from("<iiiiii", body, 0)
            x0, y0 = dc.xform(float(left), float(top))
            x1, y1 = dc.xform(float(right), float(bottom))
            rx0, ry0, rx1, ry1 = min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)
            note_pt(rx0, ry0)
            note_pt(rx1, ry1)
            fill, st = current_fill(), current_stroke()
            if fill is not None or st is not None:
                primitives.append(
                    MetaRoundRect(
                        x=rx0, y=ry0, width=rx1 - rx0, height=ry1 - ry0,
                        rx=abs(cw) / 2.0, ry=abs(ch) / 2.0, fill=fill, stroke=st,
                    )
                )
        elif rt in (
            _EMR_POLYGON,
            _EMR_POLYGON16,
            _EMR_POLYLINE,
            _EMR_POLYLINE16,
            _EMR_POLYLINETO,
            _EMR_POLYLINETO16,
        ) and len(body) >= 20:
            count = struct.unpack_from("<I", body, 16)[0]
            is_16 = rt in (_EMR_POLYGON16, _EMR_POLYLINE16, _EMR_POLYLINETO16)
            raw_pts = _read_pts(body, 20, count, is_16)
            pts = tuple(dc.xform(px, py) for px, py in raw_pts)
            for px, py in pts:
                note_pt(px, py)
            if in_path:
                if rt in (_EMR_POLYLINETO, _EMR_POLYLINETO16):
                    for px, py in pts:
                        path_ops.append(MetaPathOp("L", (px, py)))
                elif pts:
                    path_ops.append(MetaPathOp("M", pts[0]))
                    for px, py in pts[1:]:
                        path_ops.append(MetaPathOp("L", (px, py)))
                    if rt in (_EMR_POLYGON, _EMR_POLYGON16):
                        path_ops.append(MetaPathOp("Z"))
            elif len(pts) >= 2:
                if rt in (_EMR_POLYGON, _EMR_POLYGON16):
                    fill, st = current_fill(), current_stroke()
                    if fill is not None or st is not None:
                        primitives.append(MetaPolygon(contours=(pts,), fill=fill, stroke=st))
                else:
                    st = current_stroke()
                    if st is not None:
                        if rt in (_EMR_POLYLINETO, _EMR_POLYLINETO16):
                            primitives.append(
                                MetaPolyline(points=((dc.cur_x, dc.cur_y),) + pts, stroke=st)
                            )
                        else:
                            primitives.append(MetaPolyline(points=pts, stroke=st))
            if pts:
                dc.cur_x, dc.cur_y = pts[-1]
        elif rt in (
            _EMR_POLYBEZIER,
            _EMR_POLYBEZIER16,
            _EMR_POLYBEZIERTO,
            _EMR_POLYBEZIERTO16,
        ) and len(body) >= 20:
            count = struct.unpack_from("<I", body, 16)[0]
            is_16 = rt in (_EMR_POLYBEZIER16, _EMR_POLYBEZIERTO16)
            raw_pts = _read_pts(body, 20, count, is_16)
            pts = tuple(dc.xform(px, py) for px, py in raw_pts)
            for px, py in pts:
                note_pt(px, py)
            is_to = rt in (_EMR_POLYBEZIERTO, _EMR_POLYBEZIERTO16)
            ops: list[MetaPathOp] = []
            start_i = 0
            if not is_to and pts:
                ops.append(MetaPathOp("M", pts[0]))
                start_i = 1
            elif is_to and not in_path:
                ops.append(MetaPathOp("M", (dc.cur_x, dc.cur_y)))
            i = start_i
            while i + 2 < len(pts):
                c1, c2, end = pts[i], pts[i + 1], pts[i + 2]
                ops.append(MetaPathOp("C", (c1[0], c1[1], c2[0], c2[1], end[0], end[1])))
                i += 3
            if in_path:
                path_ops.extend(ops)
            elif ops:
                st = current_stroke()
                if st is not None:
                    primitives.append(MetaPath(ops=tuple(ops), stroke=st))
            if pts:
                dc.cur_x, dc.cur_y = pts[-1]
        elif rt in (
            _EMR_POLYPOLYGON,
            _EMR_POLYPOLYGON16,
            _EMR_POLYPOLYLINE,
            _EMR_POLYPOLYLINE16,
        ) and len(body) >= 24:
            n_polys, _total = struct.unpack_from("<II", body, 16)
            is_16 = rt in (_EMR_POLYPOLYGON16, _EMR_POLYPOLYLINE16)
            if 24 + n_polys * 4 <= len(body):
                counts = struct.unpack_from(f"<{n_polys}I", body, 24)
                off = 24 + n_polys * 4
                step = 4 if is_16 else 8
                contours: list[tuple[tuple[float, float], ...]] = []
                for cnt in counts:
                    raw_pts = _read_pts(body, off, cnt, is_16)
                    off += cnt * step
                    pts = tuple(dc.xform(px, py) for px, py in raw_pts)
                    for px, py in pts:
                        note_pt(px, py)
                    if len(pts) >= 2:
                        contours.append(pts)
                if contours:
                    if rt in (_EMR_POLYPOLYGON, _EMR_POLYPOLYGON16):
                        fill, st = current_fill(), current_stroke()
                        if fill is not None or st is not None:
                            primitives.append(
                                MetaPolygon(contours=tuple(contours), fill=fill, stroke=st)
                            )
                    else:
                        st = current_stroke()
                        if st is not None:
                            for contour in contours:
                                primitives.append(MetaPolyline(points=contour, stroke=st))
        elif rt in (_EMR_EXTTEXTOUTW, _EMR_EXTTEXTOUTA) and len(body) >= 68:
            # rclBounds(16), iGraphicsMode(4), exScale(4), eyScale(4), EmrText: refX/Y/nChars/off
            ref_x, ref_y, n_chars, off_str = struct.unpack_from("<iiII", body, 28)
            # offString is from start of the EMR record (8 bytes before body).
            str_off = off_str - 8
            if n_chars > 0 and str_off >= 0:
                if rt == _EMR_EXTTEXTOUTW and str_off + n_chars * 2 <= len(body):
                    raw_s = body[str_off : str_off + n_chars * 2]
                    txt = raw_s.decode("utf-16-le", errors="replace").strip("\x00")
                elif rt == _EMR_EXTTEXTOUTA and str_off + n_chars <= len(body):
                    raw_s = body[str_off : str_off + n_chars]
                    txt = raw_s.decode("cp1252", errors="replace").strip("\x00")
                else:
                    txt = ""
                if txt:
                    tx, ty = dc.xform(float(ref_x), float(ref_y))
                    note_pt(tx, ty)
                    f = dc.font
                    primitives.append(
                        MetaText(
                            x=tx, y=ty, text=txt, color=dc.text_color,
                            font_name=f.name if f else None,
                            font_height=f.height if f else 12.0,
                            bold=f.bold if f else False,
                            italic=f.italic if f else False,
                        )
                    )
        elif rt == _EMR_STRETCHDIBITS and len(body) >= 72:
            # rclBounds(16), xDest/yDest/xSrc/ySrc/cxSrc/cySrc,
            # offBmi/cbBmi/offBits/cbBits/iUsage/dwRop/cxDest/cyDest
            x_d, y_d = struct.unpack_from("<ii", body, 16)
            off_bmi, cb_bmi, off_bits, cb_bits = struct.unpack_from("<IIII", body, 40)
            cx_d, cy_d = struct.unpack_from("<ii", body, 64)
            b_bmi = off_bmi - 8
            b_bits = off_bits - 8
            if (
                cb_bmi >= 40
                and cb_bits > 0
                and b_bmi >= 0
                and b_bits >= 0
                and b_bmi + cb_bmi <= len(body)
                and b_bits + cb_bits <= len(body)
                and cx_d != 0
                and cy_d != 0
            ):
                bmp = dib_to_bmp(body[b_bmi : b_bmi + cb_bmi] + body[b_bits : b_bits + cb_bits])
                if bmp is not None:
                    tx0, ty0 = dc.xform(float(x_d), float(y_d))
                    tx1, ty1 = dc.xform(float(x_d + cx_d), float(y_d + cy_d))
                    rx0, ry0 = min(tx0, tx1), min(ty0, ty1)
                    rw, rh = max(abs(tx1 - tx0), 1.0), max(abs(ty1 - ty0), 1.0)
                    note_pt(rx0, ry0)
                    note_pt(rx0 + rw, ry0 + rh)
                    primitives.append(
                        MetaImage(x=rx0, y=ry0, width=rw, height=rh, data=bmp, mime="image/bmp")
                    )

    if not primitives:
        return None

    if hdr_bounds[2] > 0 and hdr_bounds[3] > 0:
        ox, oy, bw, bh = hdr_bounds
    else:
        ox, oy = min_x, min_y
        bw = max(max_x - min_x, 1.0)
        bh = max(max_y - min_y, 1.0)

    return MetafileDrawing(
        format="emf",
        origin_x=ox,
        origin_y=oy,
        width=bw,
        height=bh,
        primitives=tuple(primitives),
    )
