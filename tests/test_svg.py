# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for unified_libs.svg pure-stdlib SVG/SVGZ decoder."""

from __future__ import annotations

import gzip
import math

from unified_libs.svg import (
    SvgEllipse,
    SvgLine,
    SvgLinearGradient,
    SvgPath,
    SvgPolygon,
    SvgPolyline,
    SvgRect,
    SvgText,
    is_svg_bytes,
    parse_svg,
    parse_svg_path,
    parse_transform,
)


def test_svg_sniff_plain_and_svgz() -> None:
    raw = b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"/>'
    assert is_svg_bytes(raw)
    assert is_svg_bytes(gzip.compress(raw))
    assert not is_svg_bytes(b"\x89PNG\r\n\x1a\n")
    assert not is_svg_bytes(b"<html><body>not svg</body></html>")


def test_svg_path_all_commands_including_arcs_and_compact_flags() -> None:
    ops = parse_svg_path(
        "M0 0 h10 v10 l-5 5 q5 5 10 0 t10 0 c1 2 3 4 5 6 s3 4 5 6 a10 10 0 0120 0 Z"
    )
    kinds = [op.kind for op in ops]
    assert kinds[0] == "M"
    assert kinds[-1] == "Z"
    assert "L" in kinds
    assert "C" in kinds
    # Final point before Z should land at (55, 27).
    last_curve = [op for op in ops if op.kind == "C"][-1]
    assert math.isclose(last_curve.coords[4], 55.0, abs_tol=1e-4)
    assert math.isclose(last_curve.coords[5], 27.0, abs_tol=1e-4)


def test_svg_transform_composition() -> None:
    xf = parse_transform("translate(10, 20) rotate(90) scale(2)")
    x, y = xf.apply(3.0, 0.0)
    # scale(2) -> (6,0); rotate(90) -> (0,6); translate(10,20) -> (10,26)
    assert math.isclose(x, 10.0, abs_tol=1e-6)
    assert math.isclose(y, 26.0, abs_tol=1e-6)


def test_svg_css_style_gradients_use_shapes_and_text() -> None:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
        ' viewBox="0 0 200 100" width="200" height="100">'
        "<defs>"
        '<linearGradient id="g1" x1="0%" y1="0%" x2="100%" y2="0%">'
        '<stop offset="0%" stop-color="#ff0000"/>'
        '<stop offset="100%" stop-color="#0000ff" stop-opacity="0.5"/>'
        "</linearGradient>"
        '<circle id="dot" cx="5" cy="5" r="4" fill="green"/>'
        "</defs>"
        "<style>.cls { fill: #218ae3; stroke: crimson; stroke-width: 2; }</style>"
        '<rect class="cls" x="10" y="10" width="50" height="30" rx="5"/>'
        '<rect x="70" y="10" width="40" height="30" fill="url(#g1)"/>'
        '<line x1="0" y1="50" x2="100" y2="50" stroke="#333" stroke-dasharray="4 2"/>'
        '<polyline points="0,60 20,70 40,60" fill="none" stroke="navy"/>'
        '<polygon points="60,60 80,60 70,80" fill="gold"/>'
        '<use xlink:href="#dot" x="120" y="20"/>'
        '<rect x="140" y="10" width="20" height="20" transform="rotate(45 150 20)" fill="#abc"/>'
        '<text x="10" y="95" font-family="Arial" font-size="14" font-weight="bold">Hello SVG</text>'
        "</svg>"
    )
    drawing = parse_svg(gzip.compress(svg.encode("utf-8")))
    assert drawing is not None
    assert drawing.width == 200.0 and drawing.height == 100.0
    assert len(drawing.primitives) == 8

    r0 = drawing.primitives[0]
    assert isinstance(r0, SvgRect)
    assert r0.fill is not None and r0.fill.color == "#218ae3"
    assert r0.stroke is not None and r0.stroke.color == "#dc143c"

    r1 = drawing.primitives[1]
    assert isinstance(r1, SvgRect)
    assert r1.fill is not None and isinstance(r1.fill.gradient, SvgLinearGradient)
    assert len(r1.fill.gradient.stops) == 2

    ln = drawing.primitives[2]
    assert isinstance(ln, SvgLine) and ln.stroke is not None and ln.stroke.dash == (4.0, 2.0)

    assert isinstance(drawing.primitives[3], SvgPolyline)
    assert isinstance(drawing.primitives[4], SvgPolygon)

    el = drawing.primitives[5]
    assert isinstance(el, SvgEllipse)
    assert math.isclose(el.cx, 125.0) and math.isclose(el.cy, 25.0)
    assert el.fill is not None and el.fill.color == "#008000"

    # Rotated rect becomes a transformed SvgPath.
    rot_p = drawing.primitives[6]
    assert isinstance(rot_p, SvgPath) and len(rot_p.ops) == 5

    txt = drawing.primitives[7]
    assert isinstance(txt, SvgText) and txt.text == "Hello SVG" and txt.bold is True
