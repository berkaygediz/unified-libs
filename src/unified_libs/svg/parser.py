# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-stdlib SVG / SVGZ parser into geometric primitives."""

from __future__ import annotations

import gzip
import re
from typing import Literal, cast

from unified_libs.xml.fastparse import parse_with_expat
from unified_libs.xml.model import XmlNode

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
from .path import parse_svg_path, transform_path_ops

__all__ = ["MAX_SVG_BYTES", "is_svg_bytes", "parse_svg"]

MAX_SVG_BYTES = 16 * 1024 * 1024
_MAX_USE_DEPTH = 8
_MAX_PRIMITIVES = 50_000
_KAPPA = 0.5522847498307936

_CSS_COLORS: dict[str, str] = {
    "aliceblue": "#f0f8ff",
    "antiquewhite": "#faebd7",
    "aqua": "#00ffff",
    "aquamarine": "#7fffd4",
    "azure": "#f0ffff",
    "beige": "#f5f5dc",
    "bisque": "#ffe4c4",
    "black": "#000000",
    "blanchedalmond": "#ffebcd",
    "blue": "#0000ff",
    "blueviolet": "#8a2be2",
    "brown": "#a52a2a",
    "burlywood": "#deb887",
    "cadetblue": "#5f9ea0",
    "chartreuse": "#7fff00",
    "chocolate": "#d2691e",
    "coral": "#ff7f50",
    "cornflowerblue": "#6495ed",
    "cornsilk": "#fff8dc",
    "crimson": "#dc143c",
    "cyan": "#00ffff",
    "darkblue": "#00008b",
    "darkcyan": "#008b8b",
    "darkgoldenrod": "#b8860b",
    "darkgray": "#a9a9a9",
    "darkgreen": "#006400",
    "darkgrey": "#a9a9a9",
    "darkkhaki": "#bdb76b",
    "darkmagenta": "#8b008b",
    "darkolivegreen": "#556b2f",
    "darkorange": "#ff8c00",
    "darkorchid": "#9932cc",
    "darkred": "#8b0000",
    "darksalmon": "#e9967a",
    "darkseagreen": "#8fbc8f",
    "darkslateblue": "#483d8b",
    "darkslategray": "#2f4f4f",
    "darkslategrey": "#2f4f4f",
    "darkturquoise": "#00ced1",
    "darkviolet": "#9400d3",
    "deeppink": "#ff1493",
    "deepskyblue": "#00bfff",
    "dimgray": "#696969",
    "dimgrey": "#696969",
    "dodgerblue": "#1e90ff",
    "firebrick": "#b22222",
    "floralwhite": "#fffaf0",
    "forestgreen": "#228b22",
    "fuchsia": "#ff00ff",
    "gainsboro": "#dcdcdc",
    "ghostwhite": "#f8f8ff",
    "gold": "#ffd700",
    "goldenrod": "#daa520",
    "gray": "#808080",
    "green": "#008000",
    "greenyellow": "#adff2f",
    "grey": "#808080",
    "honeydew": "#f0fff0",
    "hotpink": "#ff69b4",
    "indianred": "#cd5c5c",
    "indigo": "#4b0082",
    "ivory": "#fffff0",
    "khaki": "#f0e68c",
    "lavender": "#e6e6fa",
    "lavenderblush": "#fff0f5",
    "lawngreen": "#7cfc00",
    "lemonchiffon": "#fffacd",
    "lightblue": "#add8e6",
    "lightcoral": "#f08080",
    "lightcyan": "#e0ffff",
    "lightgoldenrodyellow": "#fafad2",
    "lightgray": "#d3d3d3",
    "lightgreen": "#90ee90",
    "lightgrey": "#d3d3d3",
    "lightpink": "#ffb6c1",
    "lightsalmon": "#ffa07a",
    "lightseagreen": "#20b2aa",
    "lightskyblue": "#87cefa",
    "lightslategray": "#778899",
    "lightslategrey": "#778899",
    "lightsteelblue": "#b0c4de",
    "lightyellow": "#ffffe0",
    "lime": "#00ff00",
    "limegreen": "#32cd32",
    "linen": "#faf0e6",
    "magenta": "#ff00ff",
    "maroon": "#800000",
    "mediumaquamarine": "#66cdaa",
    "mediumblue": "#0000cd",
    "mediumorchid": "#ba55d3",
    "mediumpurple": "#9370db",
    "mediumseagreen": "#3cb371",
    "mediumslateblue": "#7b68ee",
    "mediumspringgreen": "#00fa9a",
    "mediumturquoise": "#48d1cc",
    "mediumvioletred": "#c71585",
    "midnightblue": "#191970",
    "mintcream": "#f5fffa",
    "mistyrose": "#ffe4e1",
    "moccasin": "#ffe4b5",
    "navajowhite": "#ffdead",
    "navy": "#000080",
    "oldlace": "#fdf5e6",
    "olive": "#808000",
    "olivedrab": "#6b8e23",
    "orange": "#ffa500",
    "orangered": "#ff4500",
    "orchid": "#da70d6",
    "palegoldenrod": "#eee8aa",
    "palegreen": "#98fb98",
    "paleturquoise": "#afeeee",
    "palevioletred": "#db7093",
    "papayawhip": "#ffefd5",
    "peachpuff": "#ffdab9",
    "peru": "#cd853f",
    "pink": "#ffc0cb",
    "plum": "#dda0dd",
    "powderblue": "#b0e0e6",
    "purple": "#800080",
    "rebeccapurple": "#663399",
    "red": "#ff0000",
    "rosybrown": "#bc8f8f",
    "royalblue": "#4169e1",
    "saddlebrown": "#8b4513",
    "salmon": "#fa8072",
    "sandybrown": "#f4a460",
    "seagreen": "#2e8b57",
    "seashell": "#fff5ee",
    "sienna": "#a0522d",
    "silver": "#c0c0c0",
    "skyblue": "#87ceeb",
    "slateblue": "#6a5acd",
    "slategray": "#708090",
    "slategrey": "#708090",
    "snow": "#fffafa",
    "springgreen": "#00ff7f",
    "steelblue": "#4682b4",
    "tan": "#d2b48c",
    "teal": "#008080",
    "thistle": "#d8bfd8",
    "tomato": "#ff6347",
    "turquoise": "#40e0d0",
    "violet": "#ee82ee",
    "wheat": "#f5deb3",
    "white": "#ffffff",
    "whitesmoke": "#f5f5f5",
    "yellow": "#ffff00",
    "yellowgreen": "#9acd32",
}

_LEN_RE = re.compile(
    r"^\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*(px|pt|pc|mm|cm|in|%)?\s*$",
    re.IGNORECASE,
)
_NUM_RE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_URL_ID_RE = re.compile(r"url\(\s*['\"]?#([^)'\"]+)['\"]?\s*\)", re.IGNORECASE)
_RGB_RE = re.compile(
    r"rgba?\(\s*([0-9.]+%?)\s*[,\s]\s*([0-9.]+%?)\s*[,\s]\s*([0-9.]+%?)"
    r"(?:\s*[,/]\s*([0-9.]+%?))?\s*\)",
    re.IGNORECASE,
)
_CSS_RULE_RE = re.compile(r"([^{]+)\{([^}]*)\}", re.DOTALL)
_CSS_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)

_UNIT_PX = {
    "": 1.0,
    "px": 1.0,
    "pt": 96.0 / 72.0,
    "pc": 16.0,
    "in": 96.0,
    "cm": 96.0 / 2.54,
    "mm": 96.0 / 25.4,
}

_STYLE_PROPS = frozenset(
    {
        "fill",
        "fill-opacity",
        "fill-rule",
        "stroke",
        "stroke-width",
        "stroke-opacity",
        "stroke-dasharray",
        "stroke-linecap",
        "stroke-linejoin",
        "opacity",
        "color",
        "display",
        "visibility",
        "font-family",
        "font-size",
        "font-weight",
        "font-style",
        "text-anchor",
    }
)


def _local(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1].lower()
    if ":" in tag:
        return tag.rsplit(":", 1)[1].lower()
    return tag.lower()


def _attr(node: XmlNode, *names: str) -> str | None:
    for name in names:
        val = node.attributes.get(name)
        if val is not None:
            return val
    # Fall back to suffix matching for namespaced attributes like xlink:href.
    for k, v in node.attributes.items():
        lk = _local(k)
        if lk in names:
            return v
    return None


def _gunzip_bounded(data: bytes, limit: int = MAX_SVG_BYTES) -> bytes | None:
    try:
        with gzip.GzipFile(fileobj=_BytesView(data)) as gz:
            out = gz.read(limit + 1)
    except Exception:
        return None
    if len(out) > limit:
        return None
    return out


class _BytesView:
    """Minimal readable file-like wrapper over ``bytes`` for ``gzip.GzipFile``."""

    def __init__(self, data: bytes) -> None:
        self._data = data
        self._pos = 0

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            chunk = self._data[self._pos :]
            self._pos = len(self._data)
            return chunk
        chunk = self._data[self._pos : self._pos + size]
        self._pos += len(chunk)
        return chunk


def is_svg_bytes(data: bytes) -> bool:
    """Return True if ``data`` looks like raw SVG XML or gzipped SVGZ."""
    if not data or len(data) > MAX_SVG_BYTES:
        return False
    raw = data
    if raw[:2] == b"\x1f\x8b":
        unpacked = _gunzip_bounded(raw)
        if unpacked is None:
            return False
        raw = unpacked
    head = raw[:1024].lstrip(b"\xef\xbb\xbf \t\r\n")
    lower = head.lower()
    if lower.startswith(b"<svg"):
        return True
    if lower.startswith(b"<?xml") or lower.startswith(b"<!doctype") or lower.startswith(b"<!--"):
        return b"<svg" in lower
    return False


def _parse_len(raw: str | None, ref: float = 100.0, default: float = 0.0) -> float:
    if not raw:
        return default
    m = _LEN_RE.match(raw)
    if not m:
        return default
    val = float(m.group(1))
    unit = (m.group(2) or "").lower()
    if unit == "%":
        return val * 0.01 * ref
    return val * _UNIT_PX.get(unit, 1.0)


def _parse_opacity(raw: str | None, default: float = 1.0) -> float:
    if not raw:
        return default
    s = raw.strip()
    try:
        if s.endswith("%"):
            v = float(s[:-1]) * 0.01
        else:
            v = float(s)
    except ValueError:
        return default
    return max(0.0, min(1.0, v))


def _parse_color(raw: str | None, current_color: str = "#000000") -> tuple[str | None, float]:
    """Return ``(hex_rrggbb_or_none, alpha)`` for a CSS color string."""
    if not raw:
        return None, 1.0
    s = raw.strip().lower()
    if s in ("none", "transparent"):
        return None, 0.0
    if s == "currentcolor":
        return current_color, 1.0
    if s in _CSS_COLORS:
        return _CSS_COLORS[s], 1.0
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 3 and all(c in "0123456789abcdef" for c in h):
            return f"#{h[0]*2}{h[1]*2}{h[2]*2}", 1.0
        if len(h) == 4 and all(c in "0123456789abcdef" for c in h):
            alpha = int(h[3] * 2, 16) / 255.0
            return f"#{h[0]*2}{h[1]*2}{h[2]*2}", alpha
        if len(h) == 6 and all(c in "0123456789abcdef" for c in h):
            return f"#{h}", 1.0
        if len(h) == 8 and all(c in "0123456789abcdef" for c in h):
            alpha = int(h[6:8], 16) / 255.0
            return f"#{h[:6]}", alpha
        return None, 1.0
    m = _RGB_RE.match(s)
    if m:
        comps: list[int] = []
        for idx in (1, 2, 3):
            tok = m.group(idx)
            if tok.endswith("%"):
                v = round(float(tok[:-1]) * 2.55)
            else:
                v = round(float(tok))
            comps.append(max(0, min(255, v)))
        alpha = _parse_opacity(m.group(4), 1.0) if m.group(4) else 1.0
        return f"#{comps[0]:02x}{comps[1]:02x}{comps[2]:02x}", alpha
    return None, 1.0


def _parse_style_decls(raw: str | None) -> dict[str, str]:
    out: dict[str, str] = {}
    if not raw:
        return out
    for part in raw.split(";"):
        if ":" not in part:
            continue
        k, v = part.split(":", 1)
        key = k.strip().lower()
        val = v.strip()
        if key and val:
            if val.lower().endswith("!important"):
                val = val[:-10].strip()
            out[key] = val
    return out


def _collect_text(node: XmlNode) -> str:
    parts: list[str] = []
    for ch in node.children:
        if isinstance(ch, str):
            parts.append(ch)
        else:
            parts.append(_collect_text(ch))
    return "".join(parts)


def _rect_to_ops(
    x: float, y: float, w: float, h: float, rx: float, ry: float
) -> tuple[SvgPathOp, ...]:
    if rx <= 1e-6 or ry <= 1e-6:
        return (
            SvgPathOp("M", (x, y)),
            SvgPathOp("L", (x + w, y)),
            SvgPathOp("L", (x + w, y + h)),
            SvgPathOp("L", (x, y + h)),
            SvgPathOp("Z", ()),
        )
    rx = min(rx, w * 0.5)
    ry = min(ry, h * 0.5)
    kx = rx * _KAPPA
    ky = ry * _KAPPA
    x0, x1 = x, x + w
    y0, y1 = y, y + h
    return (
        SvgPathOp("M", (x0 + rx, y0)),
        SvgPathOp("L", (x1 - rx, y0)),
        SvgPathOp("C", (x1 - rx + kx, y0, x1, y0 + ry - ky, x1, y0 + ry)),
        SvgPathOp("L", (x1, y1 - ry)),
        SvgPathOp("C", (x1, y1 - ry + ky, x1 - rx + kx, y1, x1 - rx, y1)),
        SvgPathOp("L", (x0 + rx, y1)),
        SvgPathOp("C", (x0 + rx - kx, y1, x0, y1 - ry + ky, x0, y1 - ry)),
        SvgPathOp("L", (x0, y0 + ry)),
        SvgPathOp("C", (x0, y0 + ry - ky, x0 + rx - kx, y0, x0 + rx, y0)),
        SvgPathOp("Z", ()),
    )


def _ellipse_to_ops(cx: float, cy: float, rx: float, ry: float) -> tuple[SvgPathOp, ...]:
    kx = rx * _KAPPA
    ky = ry * _KAPPA
    return (
        SvgPathOp("M", (cx + rx, cy)),
        SvgPathOp("C", (cx + rx, cy + ky, cx + kx, cy + ry, cx, cy + ry)),
        SvgPathOp("C", (cx - kx, cy + ry, cx - rx, cy + ky, cx - rx, cy)),
        SvgPathOp("C", (cx - rx, cy - ky, cx - kx, cy - ry, cx, cy - ry)),
        SvgPathOp("C", (cx + kx, cy - ry, cx + rx, cy - ky, cx + rx, cy)),
        SvgPathOp("Z", ()),
    )


def _parse_points(raw: str | None) -> tuple[tuple[float, float], ...]:
    if not raw:
        return ()
    nums = [float(n) for n in _NUM_RE.findall(raw)]
    return tuple((nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2))


def parse_svg(data: bytes | str) -> SvgDrawing | None:
    """Parse an SVG or SVGZ payload into a normalized :class:`SvgDrawing`."""
    if isinstance(data, bytes):
        if not data or len(data) > MAX_SVG_BYTES:
            return None
        if data[:2] == b"\x1f\x8b":
            unpacked = _gunzip_bounded(data)
            if unpacked is None:
                return None
            data = unpacked
        try:
            xml_text = data.decode("utf-8", errors="replace")
        except Exception:
            return None
    else:
        if not data or len(data) > MAX_SVG_BYTES:
            return None
        xml_text = data

    nodes = parse_with_expat(xml_text)
    if not nodes:
        return None
    svg_root = next(
        (n for n in nodes if isinstance(n, XmlNode) and _local(n.tagName) == "svg"),
        None,
    )
    if svg_root is None:
        return None

    # Determine root viewport & viewBox.
    vb_raw = _attr(svg_root, "viewbox", "viewBox")
    w_attr = _attr(svg_root, "width")
    h_attr = _attr(svg_root, "height")
    vx = vy = 0.0
    vw = vh = 0.0
    if vb_raw:
        vb_nums = [float(x) for x in _NUM_RE.findall(vb_raw)]
        if len(vb_nums) >= 4 and vb_nums[2] > 0.0 and vb_nums[3] > 0.0:
            vx, vy, vw, vh = vb_nums[0], vb_nums[1], vb_nums[2], vb_nums[3]
    if vw <= 0.0:
        vw = _parse_len(w_attr, 300.0, 300.0)
    if vh <= 0.0:
        vh = _parse_len(h_attr, 150.0, 150.0)
    if vw <= 0.0:
        vw = 300.0
    if vh <= 0.0:
        vh = 150.0

    # First pass: index IDs, <style> CSS rules, and gradients.
    id_map: dict[str, XmlNode] = {}
    css_rules: list[tuple[str, dict[str, str]]] = []
    raw_grads: dict[str, XmlNode] = {}

    def _index(node: XmlNode) -> None:
        tag = _local(node.tagName)
        nid = node.attributes.get("id")
        if nid:
            id_map[nid] = node
            if tag in ("lineargradient", "radialgradient"):
                raw_grads[nid] = node
        if tag == "style":
            css_text = _CSS_COMMENT_RE.sub("", _collect_text(node))
            for m in _CSS_RULE_RE.finditer(css_text):
                decls = _parse_style_decls(m.group(2))
                if not decls:
                    continue
                for sel in m.group(1).split(","):
                    s = sel.strip()
                    if s:
                        css_rules.append((s, decls))
        for ch in node.children:
            if isinstance(ch, XmlNode):
                _index(ch)

    _index(svg_root)

    grad_cache: dict[str, SvgLinearGradient | SvgRadialGradient | None] = {}

    def _resolve_gradient(
        gid: str, seen: set[str] | None = None
    ) -> SvgLinearGradient | SvgRadialGradient | None:
        if gid in grad_cache:
            return grad_cache[gid]
        node = raw_grads.get(gid)
        if node is None:
            return None
        visited = set(seen or ())
        if gid in visited:
            return None
        visited.add(gid)
        tag = _local(node.tagName)
        href = _attr(node, "href")
        base_grad: SvgLinearGradient | SvgRadialGradient | None = None
        if href and href.startswith("#"):
            base_grad = _resolve_gradient(href[1:], visited)

        stops: list[SvgGradientStop] = []
        for ch in node.children:
            if isinstance(ch, XmlNode) and _local(ch.tagName) == "stop":
                s_decls = _parse_style_decls(ch.attributes.get("style"))
                raw_off = ch.attributes.get("offset") or s_decls.get("offset") or "0"
                off = _parse_opacity(raw_off, 0.0)
                raw_col = s_decls.get("stop-color") or ch.attributes.get("stop-color") or "#000000"
                col, col_a = _parse_color(raw_col)
                raw_op = s_decls.get("stop-opacity") or ch.attributes.get("stop-opacity")
                op = _parse_opacity(raw_op, 1.0) * col_a
                if col:
                    stops.append(SvgGradientStop(offset=off, color=col, opacity=op))
        final_stops = tuple(stops) if stops else (base_grad.stops if base_grad else ())
        units_raw = node.attributes.get("gradientUnits")
        units: Literal["objectBoundingBox", "userSpaceOnUse"] = (
            "userSpaceOnUse"
            if units_raw == "userSpaceOnUse"
            else (
                "objectBoundingBox"
                if units_raw == "objectBoundingBox"
                else (base_grad.units if base_grad else "objectBoundingBox")
            )
        )
        if tag == "lineargradient":
            ref_x = vw if units == "userSpaceOnUse" else 1.0
            ref_y = vh if units == "userSpaceOnUse" else 1.0
            base_lin = base_grad if isinstance(base_grad, SvgLinearGradient) else None
            x1 = _parse_len(
                node.attributes.get("x1"), ref_x, base_lin.x1 if base_lin else 0.0
            )
            y1 = _parse_len(
                node.attributes.get("y1"), ref_y, base_lin.y1 if base_lin else 0.0
            )
            x2 = _parse_len(
                node.attributes.get("x2"), ref_x, base_lin.x2 if base_lin else ref_x
            )
            y2 = _parse_len(
                node.attributes.get("y2"), ref_y, base_lin.y2 if base_lin else 0.0
            )
            grad: SvgLinearGradient | SvgRadialGradient = SvgLinearGradient(
                x1=x1, y1=y1, x2=x2, y2=y2, stops=final_stops, units=units
            )
        else:
            ref_r = max(vw, vh) if units == "userSpaceOnUse" else 1.0
            base_rad = base_grad if isinstance(base_grad, SvgRadialGradient) else None
            cx = _parse_len(
                node.attributes.get("cx"), ref_r, base_rad.cx if base_rad else 0.5 * ref_r
            )
            cy = _parse_len(
                node.attributes.get("cy"), ref_r, base_rad.cy if base_rad else 0.5 * ref_r
            )
            r = _parse_len(
                node.attributes.get("r"), ref_r, base_rad.r if base_rad else 0.5 * ref_r
            )
            grad = SvgRadialGradient(cx=cx, cy=cy, r=r, stops=final_stops, units=units)
        grad_cache[gid] = grad
        return grad

    def _compute_style(node: XmlNode, parent_style: dict[str, str]) -> dict[str, str]:
        # Inheritable CSS properties from parent (non-inheritable opacity/display reset).
        style = {
            k: v
            for k, v in parent_style.items()
            if k not in ("opacity", "display")
        }
        tag = _local(node.tagName)
        nid = node.attributes.get("id")
        classes = set((node.attributes.get("class") or "").split())
        # 1. Presentation attributes (lowest specificity in SVG/CSS).
        for k, v in node.attributes.items():
            lk = k.lower()
            if lk in _STYLE_PROPS:
                style[lk] = v
        # 2. Matching <style> CSS rules (tag, .class, #id).
        if css_rules:
            for sel, decls in css_rules:
                if (
                    sel.lower() == tag
                    or (sel.startswith(".") and sel[1:] in classes)
                    or (sel.startswith("#") and nid and sel[1:] == nid)
                ):
                    style.update(decls)
        # 3. Inline style="..." (highest specificity).
        if "style" in node.attributes:
            style.update(_parse_style_decls(node.attributes.get("style")))
        return style

    def _build_fill(style: dict[str, str]) -> SvgFill | None:
        cur_col, _ = _parse_color(style.get("color"), "#000000")
        cur_hex = cur_col or "#000000"
        raw_fill = style.get("fill", "#000000").strip()
        if raw_fill.lower() in ("none", "transparent"):
            return None
        fill_op = _parse_opacity(style.get("fill-opacity"), 1.0)
        rule_raw = style.get("fill-rule", "nonzero").strip().lower()
        rule: Literal["nonzero", "evenodd"] = "evenodd" if rule_raw == "evenodd" else "nonzero"
        um = _URL_ID_RE.search(raw_fill)
        if um:
            grad = _resolve_gradient(um.group(1))
            if grad is not None and grad.stops:
                return SvgFill(
                    color=grad.stops[0].color,
                    opacity=fill_op,
                    gradient=grad,
                    fill_rule=rule,
                )
            return None
        col, alpha = _parse_color(raw_fill, cur_hex)
        if col is None:
            return None
        return SvgFill(color=col, opacity=fill_op * alpha, fill_rule=rule)

    def _build_stroke(style: dict[str, str], xf: SvgTransform) -> SvgStroke | None:
        raw_stroke = style.get("stroke", "none").strip()
        if not raw_stroke or raw_stroke.lower() in ("none", "transparent"):
            return None
        cur_col, _ = _parse_color(style.get("color"), "#000000")
        cur_hex = cur_col or "#000000"
        um = _URL_ID_RE.search(raw_stroke)
        if um:
            grad = _resolve_gradient(um.group(1))
            col = grad.stops[0].color if (grad and grad.stops) else None
            alpha = 1.0
        else:
            col, alpha = _parse_color(raw_stroke, cur_hex)
        if col is None:
            return None
        sw = _parse_len(style.get("stroke-width"), max(vw, vh), 1.0) * xf.stroke_scale()
        if sw <= 0.0:
            return None
        so = _parse_opacity(style.get("stroke-opacity"), 1.0) * alpha
        dash_raw = style.get("stroke-dasharray", "").strip().lower()
        dash: tuple[float, ...] = ()
        if dash_raw and dash_raw != "none":
            scale = xf.stroke_scale()
            dash = tuple(max(0.0, float(x) * scale) for x in _NUM_RE.findall(dash_raw))
        lc_raw = style.get("stroke-linecap", "butt").strip().lower()
        lc = cast(
            Literal["butt", "round", "square"],
            lc_raw if lc_raw in ("butt", "round", "square") else "butt",
        )
        lj_raw = style.get("stroke-linejoin", "miter").strip().lower()
        lj = cast(
            Literal["miter", "round", "bevel"],
            lj_raw if lj_raw in ("miter", "round", "bevel") else "miter",
        )
        return SvgStroke(
            color=col, width=sw, opacity=so, dash=dash, linecap=lc, linejoin=lj
        )

    primitives: list[SvgPrimitive] = []

    def _walk(
        node: XmlNode,
        parent_xf: SvgTransform,
        parent_style: dict[str, str],
        parent_opacity: float,
        use_depth: int,
    ) -> None:
        if len(primitives) >= _MAX_PRIMITIVES:
            return
        tag = _local(node.tagName)
        if tag in (
            "defs",
            "clippath",
            "mask",
            "pattern",
            "marker",
            "filter",
            "style",
            "title",
            "desc",
            "metadata",
            "lineargradient",
            "radialgradient",
            "symbol",
            "script",
        ):
            return
        style = _compute_style(node, parent_style)
        if style.get("display", "").strip().lower() == "none":
            return
        local_op = _parse_opacity(style.get("opacity"), 1.0)
        eff_op = parent_opacity * local_op
        if eff_op <= 0.0:
            return

        xf = parent_xf
        raw_xf = node.attributes.get("transform")
        if raw_xf:
            xf = xf.multiply(parse_transform(raw_xf))

        if tag in ("svg", "g", "a", "switch"):
            if tag == "svg" and node is not svg_root:
                nx = _parse_len(node.attributes.get("x"), vw, 0.0)
                ny = _parse_len(node.attributes.get("y"), vh, 0.0)
                if nx != 0.0 or ny != 0.0:
                    xf = xf.multiply(SvgTransform(1.0, 0.0, 0.0, 1.0, nx, ny))
            for ch in node.children:
                if isinstance(ch, XmlNode):
                    _walk(ch, xf, style, eff_op, use_depth)
            return

        if tag == "use":
            if use_depth >= _MAX_USE_DEPTH:
                return
            href = _attr(node, "href")
            if not href or not href.startswith("#"):
                return
            target = id_map.get(href[1:])
            if target is None:
                return
            ux = _parse_len(node.attributes.get("x"), vw, 0.0)
            uy = _parse_len(node.attributes.get("y"), vh, 0.0)
            use_xf = (
                xf.multiply(SvgTransform(1.0, 0.0, 0.0, 1.0, ux, uy))
                if (ux != 0.0 or uy != 0.0)
                else xf
            )
            if _local(target.tagName) == "symbol":
                for ch in target.children:
                    if isinstance(ch, XmlNode):
                        _walk(ch, use_xf, style, eff_op, use_depth + 1)
            else:
                _walk(target, use_xf, style, eff_op, use_depth + 1)
            return

        if style.get("visibility", "visible").strip().lower() in ("hidden", "collapse"):
            return

        fill = _build_fill(style)
        stroke = _build_stroke(style, xf)
        if fill is None and stroke is None and tag != "text":
            return

        if tag == "path":
            d = node.attributes.get("d")
            if not d:
                return
            ops = transform_path_ops(parse_svg_path(d), xf)
            if ops:
                primitives.append(SvgPath(ops=ops, fill=fill, stroke=stroke, opacity=eff_op))
        elif tag == "rect":
            x = _parse_len(node.attributes.get("x"), vw, 0.0)
            y = _parse_len(node.attributes.get("y"), vh, 0.0)
            w = _parse_len(node.attributes.get("width"), vw, 0.0)
            h = _parse_len(node.attributes.get("height"), vh, 0.0)
            if w <= 0.0 or h <= 0.0:
                return
            rx_raw = node.attributes.get("rx")
            ry_raw = node.attributes.get("ry")
            rx = _parse_len(rx_raw, vw, 0.0) if rx_raw else 0.0
            ry = _parse_len(ry_raw, vh, rx) if ry_raw else rx
            if rx_raw is None and ry_raw is not None:
                rx = ry
            if xf.is_axis_aligned() and xf.a > 0.0 and xf.d > 0.0:
                tx, ty = xf.apply(x, y)
                primitives.append(
                    SvgRect(
                        x=tx,
                        y=ty,
                        width=w * xf.a,
                        height=h * xf.d,
                        rx=rx * xf.a,
                        ry=ry * xf.d,
                        fill=fill,
                        stroke=stroke,
                        opacity=eff_op,
                    )
                )
            else:
                ops = transform_path_ops(_rect_to_ops(x, y, w, h, rx, ry), xf)
                primitives.append(SvgPath(ops=ops, fill=fill, stroke=stroke, opacity=eff_op))
        elif tag in ("circle", "ellipse"):
            cx = _parse_len(node.attributes.get("cx"), vw, 0.0)
            cy = _parse_len(node.attributes.get("cy"), vh, 0.0)
            if tag == "circle":
                r = _parse_len(node.attributes.get("r"), min(vw, vh), 0.0)
                rx = ry = r
            else:
                rx = _parse_len(node.attributes.get("rx"), vw, 0.0)
                ry = _parse_len(node.attributes.get("ry"), vh, 0.0)
            if rx <= 0.0 or ry <= 0.0:
                return
            if xf.is_axis_aligned():
                tcx, tcy = xf.apply(cx, cy)
                primitives.append(
                    SvgEllipse(
                        cx=tcx,
                        cy=tcy,
                        rx=abs(rx * xf.a),
                        ry=abs(ry * xf.d),
                        fill=fill,
                        stroke=stroke,
                        opacity=eff_op,
                    )
                )
            else:
                ops = transform_path_ops(_ellipse_to_ops(cx, cy, rx, ry), xf)
                primitives.append(SvgPath(ops=ops, fill=fill, stroke=stroke, opacity=eff_op))
        elif tag == "line":
            if stroke is None:
                return
            x1 = _parse_len(node.attributes.get("x1"), vw, 0.0)
            y1 = _parse_len(node.attributes.get("y1"), vh, 0.0)
            x2 = _parse_len(node.attributes.get("x2"), vw, 0.0)
            y2 = _parse_len(node.attributes.get("y2"), vh, 0.0)
            tx1, ty1 = xf.apply(x1, y1)
            tx2, ty2 = xf.apply(x2, y2)
            primitives.append(
                SvgLine(x1=tx1, y1=ty1, x2=tx2, y2=ty2, stroke=stroke, opacity=eff_op)
            )
        elif tag in ("polyline", "polygon"):
            pts = _parse_points(node.attributes.get("points"))
            if len(pts) < 2:
                return
            tpts = tuple(xf.apply(px, py) for px, py in pts)
            if tag == "polygon":
                primitives.append(
                    SvgPolygon(points=tpts, fill=fill, stroke=stroke, opacity=eff_op)
                )
            else:
                primitives.append(
                    SvgPolyline(points=tpts, fill=fill, stroke=stroke, opacity=eff_op)
                )
        elif tag == "text":
            txt = " ".join(_collect_text(node).split())
            if not txt:
                return
            x = _parse_len(node.attributes.get("x"), vw, 0.0)
            y = _parse_len(node.attributes.get("y"), vh, 0.0)
            tx, ty = xf.apply(x, y)
            fsize = _parse_len(style.get("font-size"), vh, 12.0) * xf.stroke_scale()
            ffam = (style.get("font-family") or "sans-serif").split(",")[0].strip(" '\"")
            fw = style.get("font-weight", "normal").strip().lower()
            bold = fw in ("bold", "bolder", "600", "700", "800", "900")
            italic = style.get("font-style", "normal").strip().lower() in ("italic", "oblique")
            ta_raw = style.get("text-anchor", "start").strip().lower()
            ta = cast(
                Literal["start", "middle", "end"],
                ta_raw if ta_raw in ("start", "middle", "end") else "start",
            )
            primitives.append(
                SvgText(
                    x=tx,
                    y=ty,
                    text=txt,
                    font_family=ffam or "sans-serif",
                    font_size=max(1.0, fsize),
                    bold=bold,
                    italic=italic,
                    anchor=ta,
                    fill=fill or SvgFill(color="#000000"),
                    opacity=eff_op,
                )
            )

    _walk(svg_root, SvgTransform(), {}, 1.0, 0)
    return SvgDrawing(
        view_x=vx,
        view_y=vy,
        width=vw,
        height=vh,
        primitives=tuple(primitives),
    )
