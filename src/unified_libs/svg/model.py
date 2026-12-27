# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Data structures and 2D affine transforms for decoded SVG drawings."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Literal

__all__ = [
    "SvgDrawing",
    "SvgEllipse",
    "SvgFill",
    "SvgGradientStop",
    "SvgLine",
    "SvgLinearGradient",
    "SvgPath",
    "SvgPathOp",
    "SvgPolygon",
    "SvgPolyline",
    "SvgPrimitive",
    "SvgRadialGradient",
    "SvgRect",
    "SvgStroke",
    "SvgText",
    "SvgTransform",
    "parse_transform",
]

_TRANSFORM_RE = re.compile(r"([a-zA-Z]+)\s*\(([^)]*)\)")
_NUM_RE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")


@dataclass(frozen=True, slots=True)
class SvgTransform:
    """2D affine matrix ``[[a, c, e], [b, d, f], [0, 0, 1]]``."""

    a: float = 1.0
    b: float = 0.0
    c: float = 0.0
    d: float = 1.0
    e: float = 0.0
    f: float = 0.0

    def is_identity(self) -> bool:
        return (
            self.a == 1.0
            and self.b == 0.0
            and self.c == 0.0
            and self.d == 1.0
            and self.e == 0.0
            and self.f == 0.0
        )

    def is_axis_aligned(self) -> bool:
        return abs(self.b) < 1e-9 and abs(self.c) < 1e-9

    def multiply(self, other: SvgTransform) -> SvgTransform:
        """Return ``self * other`` (applying ``other`` first, then ``self``)."""
        return SvgTransform(
            a=self.a * other.a + self.c * other.b,
            b=self.b * other.a + self.d * other.b,
            c=self.a * other.c + self.c * other.d,
            d=self.b * other.c + self.d * other.d,
            e=self.a * other.e + self.c * other.f + self.e,
            f=self.b * other.e + self.d * other.f + self.f,
        )

    def apply(self, x: float, y: float) -> tuple[float, float]:
        return (self.a * x + self.c * y + self.e, self.b * x + self.d * y + self.f)

    def stroke_scale(self) -> float:
        sx = math.hypot(self.a, self.b)
        sy = math.hypot(self.c, self.d)
        return (sx + sy) * 0.5 if (sx > 0.0 or sy > 0.0) else 1.0


def parse_transform(raw: str | None) -> SvgTransform:
    """Parse an SVG ``transform`` attribute string into a single :class:`SvgTransform`."""
    if not raw:
        return SvgTransform()
    acc = SvgTransform()
    for match in _TRANSFORM_RE.finditer(raw):
        op = match.group(1).lower()
        nums = [float(n) for n in _NUM_RE.findall(match.group(2))]
        if op == "matrix" and len(nums) >= 6:
            acc = acc.multiply(SvgTransform(*nums[:6]))
        elif op == "translate" and nums:
            tx = nums[0]
            ty = nums[1] if len(nums) >= 2 else 0.0
            acc = acc.multiply(SvgTransform(1.0, 0.0, 0.0, 1.0, tx, ty))
        elif op == "scale" and nums:
            sx = nums[0]
            sy = nums[1] if len(nums) >= 2 else sx
            acc = acc.multiply(SvgTransform(sx, 0.0, 0.0, sy, 0.0, 0.0))
        elif op == "rotate" and nums:
            rad = math.radians(nums[0])
            cos_a = math.cos(rad)
            sin_a = math.sin(rad)
            rot = SvgTransform(cos_a, sin_a, -sin_a, cos_a, 0.0, 0.0)
            if len(nums) >= 3:
                cx, cy = nums[1], nums[2]
                acc = acc.multiply(SvgTransform(1.0, 0.0, 0.0, 1.0, cx, cy))
                acc = acc.multiply(rot)
                acc = acc.multiply(SvgTransform(1.0, 0.0, 0.0, 1.0, -cx, -cy))
            else:
                acc = acc.multiply(rot)
        elif op == "skewx" and nums:
            acc = acc.multiply(SvgTransform(1.0, 0.0, math.tan(math.radians(nums[0])), 1.0))
        elif op == "skewy" and nums:
            acc = acc.multiply(SvgTransform(1.0, math.tan(math.radians(nums[0])), 0.0, 1.0))
    return acc


@dataclass(frozen=True, slots=True)
class SvgGradientStop:
    offset: float  # 0.0..1.0
    color: str  # #rrggbb
    opacity: float = 1.0


@dataclass(frozen=True, slots=True)
class SvgLinearGradient:
    x1: float = 0.0
    y1: float = 0.0
    x2: float = 1.0
    y2: float = 0.0
    stops: tuple[SvgGradientStop, ...] = ()
    units: Literal["objectBoundingBox", "userSpaceOnUse"] = "objectBoundingBox"


@dataclass(frozen=True, slots=True)
class SvgRadialGradient:
    cx: float = 0.5
    cy: float = 0.5
    r: float = 0.5
    stops: tuple[SvgGradientStop, ...] = ()
    units: Literal["objectBoundingBox", "userSpaceOnUse"] = "objectBoundingBox"


@dataclass(frozen=True, slots=True)
class SvgFill:
    color: str | None = None
    opacity: float = 1.0
    gradient: SvgLinearGradient | SvgRadialGradient | None = None
    fill_rule: Literal["nonzero", "evenodd"] = "nonzero"


@dataclass(frozen=True, slots=True)
class SvgStroke:
    color: str
    width: float = 1.0
    opacity: float = 1.0
    dash: tuple[float, ...] = ()
    linecap: Literal["butt", "round", "square"] = "butt"
    linejoin: Literal["miter", "round", "bevel"] = "miter"


@dataclass(frozen=True, slots=True)
class SvgPathOp:
    """Normalized path segment in absolute root coordinates."""

    kind: Literal["M", "L", "C", "Z"]
    coords: tuple[float, ...] = ()


@dataclass(frozen=True, slots=True)
class SvgPath:
    ops: tuple[SvgPathOp, ...]
    fill: SvgFill | None = None
    stroke: SvgStroke | None = None
    opacity: float = 1.0


@dataclass(frozen=True, slots=True)
class SvgRect:
    x: float
    y: float
    width: float
    height: float
    rx: float = 0.0
    ry: float = 0.0
    fill: SvgFill | None = None
    stroke: SvgStroke | None = None
    opacity: float = 1.0


@dataclass(frozen=True, slots=True)
class SvgEllipse:
    cx: float
    cy: float
    rx: float
    ry: float
    fill: SvgFill | None = None
    stroke: SvgStroke | None = None
    opacity: float = 1.0


@dataclass(frozen=True, slots=True)
class SvgLine:
    x1: float
    y1: float
    x2: float
    y2: float
    stroke: SvgStroke | None = None
    opacity: float = 1.0


@dataclass(frozen=True, slots=True)
class SvgPolyline:
    points: tuple[tuple[float, float], ...]
    fill: SvgFill | None = None
    stroke: SvgStroke | None = None
    opacity: float = 1.0


@dataclass(frozen=True, slots=True)
class SvgPolygon:
    points: tuple[tuple[float, float], ...]
    fill: SvgFill | None = None
    stroke: SvgStroke | None = None
    opacity: float = 1.0


@dataclass(frozen=True, slots=True)
class SvgText:
    x: float
    y: float
    text: str
    font_family: str = "sans-serif"
    font_size: float = 12.0
    bold: bool = False
    italic: bool = False
    anchor: Literal["start", "middle", "end"] = "start"
    fill: SvgFill | None = None
    opacity: float = 1.0


SvgPrimitive = (
    SvgPath | SvgRect | SvgEllipse | SvgLine | SvgPolyline | SvgPolygon | SvgText
)


@dataclass(frozen=True, slots=True)
class SvgDrawing:
    """Decoded vector drawing normalized into its root viewBox coordinates."""

    view_x: float
    view_y: float
    width: float
    height: float
    primitives: tuple[SvgPrimitive, ...]
