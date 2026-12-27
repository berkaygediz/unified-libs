# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""SVG path data (``d`` attribute) parser normalizing all commands to M/L/C/Z."""

from __future__ import annotations

import math

from .model import SvgPathOp, SvgTransform

__all__ = ["arc_to_cubics", "parse_svg_path", "transform_path_ops"]

_COMMANDS = frozenset("MmLlHhVvCcSsQqTtAaZz")


def _vector_angle(ux: float, uy: float, vx: float, vy: float) -> float:
    dot = ux * vx + uy * vy
    denom = math.hypot(ux, uy) * math.hypot(vx, vy)
    if denom <= 1e-12:
        return 0.0
    ratio = max(-1.0, min(1.0, dot / denom))
    ang = math.acos(ratio)
    return -ang if (ux * vy - uy * vx) < 0.0 else ang


def arc_to_cubics(
    x1: float,
    y1: float,
    rx_in: float,
    ry_in: float,
    phi_deg: float,
    large_arc: bool,
    sweep: bool,
    x2: float,
    y2: float,
) -> list[SvgPathOp]:
    """Convert an SVG elliptical arc (F.6.5/F.6.6) into cubic Bezier ``C`` ops."""
    if abs(x1 - x2) < 1e-9 and abs(y1 - y2) < 1e-9:
        return []
    rx = abs(rx_in)
    ry = abs(ry_in)
    if rx < 1e-9 or ry < 1e-9:
        return [SvgPathOp("L", (x2, y2))]

    phi = math.radians(phi_deg % 360.0)
    cos_p = math.cos(phi)
    sin_p = math.sin(phi)

    dx2 = (x1 - x2) * 0.5
    dy2 = (y1 - y2) * 0.5
    x1p = cos_p * dx2 + sin_p * dy2
    y1p = -sin_p * dx2 + cos_p * dy2

    lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
    if lam > 1.0:
        s = math.sqrt(lam)
        rx *= s
        ry *= s

    rx2 = rx * rx
    ry2 = ry * ry
    x1p2 = x1p * x1p
    y1p2 = y1p * y1p
    denom = rx2 * y1p2 + ry2 * x1p2
    if denom <= 1e-12:
        return [SvgPathOp("L", (x2, y2))]
    num = max(0.0, rx2 * ry2 - denom)
    coef = math.sqrt(num / denom)
    if large_arc == sweep:
        coef = -coef
    cxp = coef * (rx * y1p / ry)
    cyp = coef * (-ry * x1p / rx)

    cx = cos_p * cxp - sin_p * cyp + (x1 + x2) * 0.5
    cy = sin_p * cxp + cos_p * cyp + (y1 + y2) * 0.5

    ux = (x1p - cxp) / rx
    uy = (y1p - cyp) / ry
    vx = (-x1p - cxp) / rx
    vy = (-y1p - cyp) / ry
    theta1 = _vector_angle(1.0, 0.0, ux, uy)
    dtheta = _vector_angle(ux, uy, vx, vy)
    if not sweep and dtheta > 0.0:
        dtheta -= 2.0 * math.pi
    elif sweep and dtheta < 0.0:
        dtheta += 2.0 * math.pi

    segs = max(1, int(math.ceil(abs(dtheta) / (math.pi * 0.5))))
    step = dtheta / segs
    alpha = (4.0 / 3.0) * math.tan(step * 0.25)

    out: list[SvgPathOp] = []
    t = theta1
    for _ in range(segs):
        t_next = t + step
        c1, s1 = math.cos(t), math.sin(t)
        c2, s2 = math.cos(t_next), math.sin(t_next)
        # Unit-circle cubic control points mapped back through ellipse + rotation.
        p1x = c1 - alpha * s1
        p1y = s1 + alpha * c1
        p2x = c2 + alpha * s2
        p2y = s2 - alpha * c2
        pts: list[float] = []
        for qx, qy in ((p1x, p1y), (p2x, p2y), (c2, s2)):
            ex = rx * qx
            ey = ry * qy
            pts.append(cos_p * ex - sin_p * ey + cx)
            pts.append(sin_p * ex + cos_p * ey + cy)
        out.append(SvgPathOp("C", tuple(pts)))
        t = t_next
    return out


class _PathReader:
    """Streaming SVG path tokenizer supporting compact numbers and arc flags."""

    def __init__(self, d: str) -> None:
        self.d = d
        self.n = len(d)
        self.i = 0

    def skip_sep(self) -> None:
        d = self.d
        n = self.n
        i = self.i
        while i < n and (d[i] in " \t\r\n,"):
            i += 1
        self.i = i

    def peek_cmd(self) -> str | None:
        self.skip_sep()
        if self.i < self.n and self.d[self.i] in _COMMANDS:
            return self.d[self.i]
        return None

    def read_cmd(self) -> str | None:
        ch = self.peek_cmd()
        if ch is not None:
            self.i += 1
        return ch

    def has_number(self) -> bool:
        self.skip_sep()
        return self.i < self.n and self.d[self.i] in "0123456789+-."

    def read_flag(self) -> bool | None:
        self.skip_sep()
        if self.i < self.n and self.d[self.i] in ("0", "1"):
            val = self.d[self.i] == "1"
            self.i += 1
            return val
        return None

    def read_number(self) -> float | None:
        self.skip_sep()
        d = self.d
        n = self.n
        i = self.i
        start = i
        if i < n and d[i] in "+-":
            i += 1
        has_digits = False
        while i < n and d[i].isdigit():
            has_digits = True
            i += 1
        if i < n and d[i] == ".":
            i += 1
            while i < n and d[i].isdigit():
                has_digits = True
                i += 1
        if not has_digits:
            return None
        if i < n and d[i] in "eE":
            exp_start = i
            i += 1
            if i < n and d[i] in "+-":
                i += 1
            exp_digits = False
            while i < n and d[i].isdigit():
                exp_digits = True
                i += 1
            if not exp_digits:
                i = exp_start
        self.i = i
        try:
            val = float(d[start:i])
        except ValueError:
            return None
        return val if math.isfinite(val) else None


def parse_svg_path(d: str) -> tuple[SvgPathOp, ...]:
    """Parse an SVG ``d`` path attribute into normalized absolute M/L/C/Z ops."""
    if not d:
        return ()
    reader = _PathReader(d)
    ops: list[SvgPathOp] = []
    cx = cy = 0.0
    sx = sy = 0.0
    last_c_x: float | None = None
    last_c_y: float | None = None
    last_q_x: float | None = None
    last_q_y: float | None = None
    cmd: str | None = None

    while True:
        next_cmd = reader.read_cmd()
        if next_cmd is not None:
            cmd = next_cmd
        elif cmd is None or not reader.has_number():
            break

        if cmd in ("M", "m"):
            x = reader.read_number()
            y = reader.read_number()
            if x is None or y is None:
                break
            if cmd == "m":
                x += cx
                y += cy
            cx = sx = x
            cy = sy = y
            ops.append(SvgPathOp("M", (cx, cy)))
            last_c_x = last_c_y = last_q_x = last_q_y = None
            cmd = "L" if cmd == "M" else "l"
        elif cmd in ("L", "l"):
            x = reader.read_number()
            y = reader.read_number()
            if x is None or y is None:
                break
            if cmd == "l":
                x += cx
                y += cy
            cx, cy = x, y
            ops.append(SvgPathOp("L", (cx, cy)))
            last_c_x = last_c_y = last_q_x = last_q_y = None
        elif cmd in ("H", "h"):
            x = reader.read_number()
            if x is None:
                break
            cx = (cx + x) if cmd == "h" else x
            ops.append(SvgPathOp("L", (cx, cy)))
            last_c_x = last_c_y = last_q_x = last_q_y = None
        elif cmd in ("V", "v"):
            y = reader.read_number()
            if y is None:
                break
            cy = (cy + y) if cmd == "v" else y
            ops.append(SvgPathOp("L", (cx, cy)))
            last_c_x = last_c_y = last_q_x = last_q_y = None
        elif cmd in ("C", "c"):
            vals = [reader.read_number() for _ in range(6)]
            if any(v is None for v in vals):
                break
            x1, y1, x2, y2, x, y = (float(v) for v in vals if v is not None)
            if cmd == "c":
                x1 += cx
                y1 += cy
                x2 += cx
                y2 += cy
                x += cx
                y += cy
            ops.append(SvgPathOp("C", (x1, y1, x2, y2, x, y)))
            last_c_x, last_c_y = x2, y2
            last_q_x = last_q_y = None
            cx, cy = x, y
        elif cmd in ("S", "s"):
            vals = [reader.read_number() for _ in range(4)]
            if any(v is None for v in vals):
                break
            x2, y2, x, y = (float(v) for v in vals if v is not None)
            if cmd == "s":
                x2 += cx
                y2 += cy
                x += cx
                y += cy
            x1 = (2.0 * cx - last_c_x) if last_c_x is not None else cx
            y1 = (2.0 * cy - last_c_y) if last_c_y is not None else cy
            ops.append(SvgPathOp("C", (x1, y1, x2, y2, x, y)))
            last_c_x, last_c_y = x2, y2
            last_q_x = last_q_y = None
            cx, cy = x, y
        elif cmd in ("Q", "q"):
            vals = [reader.read_number() for _ in range(4)]
            if any(v is None for v in vals):
                break
            qx, qy, x, y = (float(v) for v in vals if v is not None)
            if cmd == "q":
                qx += cx
                qy += cy
                x += cx
                y += cy
            c1x = cx + (2.0 / 3.0) * (qx - cx)
            c1y = cy + (2.0 / 3.0) * (qy - cy)
            c2x = x + (2.0 / 3.0) * (qx - x)
            c2y = y + (2.0 / 3.0) * (qy - y)
            ops.append(SvgPathOp("C", (c1x, c1y, c2x, c2y, x, y)))
            last_q_x, last_q_y = qx, qy
            last_c_x = last_c_y = None
            cx, cy = x, y
        elif cmd in ("T", "t"):
            x = reader.read_number()
            y = reader.read_number()
            if x is None or y is None:
                break
            if cmd == "t":
                x += cx
                y += cy
            qx = (2.0 * cx - last_q_x) if last_q_x is not None else cx
            qy = (2.0 * cy - last_q_y) if last_q_y is not None else cy
            c1x = cx + (2.0 / 3.0) * (qx - cx)
            c1y = cy + (2.0 / 3.0) * (qy - cy)
            c2x = x + (2.0 / 3.0) * (qx - x)
            c2y = y + (2.0 / 3.0) * (qy - y)
            ops.append(SvgPathOp("C", (c1x, c1y, c2x, c2y, x, y)))
            last_q_x, last_q_y = qx, qy
            last_c_x = last_c_y = None
            cx, cy = x, y
        elif cmd in ("A", "a"):
            rx = reader.read_number()
            ry = reader.read_number()
            rot = reader.read_number()
            large = reader.read_flag()
            sweep = reader.read_flag()
            x = reader.read_number()
            y = reader.read_number()
            if (
                rx is None
                or ry is None
                or rot is None
                or large is None
                or sweep is None
                or x is None
                or y is None
            ):
                break
            if cmd == "a":
                x += cx
                y += cy
            ops.extend(arc_to_cubics(cx, cy, rx, ry, rot, large, sweep, x, y))
            cx, cy = x, y
            last_c_x = last_c_y = last_q_x = last_q_y = None
        elif cmd in ("Z", "z"):
            ops.append(SvgPathOp("Z", ()))
            cx, cy = sx, sy
            last_c_x = last_c_y = last_q_x = last_q_y = None
            cmd = None
        else:
            break
    return tuple(ops)


def transform_path_ops(
    ops: tuple[SvgPathOp, ...], transform: SvgTransform
) -> tuple[SvgPathOp, ...]:
    """Apply an affine :class:`SvgTransform` to normalized path operations."""
    if transform.is_identity():
        return ops
    out: list[SvgPathOp] = []
    for op in ops:
        if op.kind == "Z":
            out.append(op)
            continue
        pts: list[float] = []
        for idx in range(0, len(op.coords) - 1, 2):
            tx, ty = transform.apply(op.coords[idx], op.coords[idx + 1])
            pts.append(tx)
            pts.append(ty)
        out.append(SvgPathOp(op.kind, tuple(pts)))
    return tuple(out)
