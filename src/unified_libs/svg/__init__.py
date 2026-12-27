# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-stdlib Scalable Vector Graphics (SVG / SVGZ) vector decoder."""

from __future__ import annotations

from .model import (
    SvgDrawing,
    SvgEllipse,
    SvgFill,
    SvgGradientStop,
    SvgLine,
    SvgLinearGradient,
    SvgPath,
    SvgPathOp,
    SvgPolygon,
    SvgPolyline,
    SvgPrimitive,
    SvgRadialGradient,
    SvgRect,
    SvgStroke,
    SvgText,
    SvgTransform,
    parse_transform,
)
from .parser import MAX_SVG_BYTES, is_svg_bytes, parse_svg
from .path import arc_to_cubics, parse_svg_path, transform_path_ops

__all__ = [
    "MAX_SVG_BYTES",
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
    "arc_to_cubics",
    "is_svg_bytes",
    "parse_svg",
    "parse_svg_path",
    "parse_transform",
    "transform_path_ops",
]
