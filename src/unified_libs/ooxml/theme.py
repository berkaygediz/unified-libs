# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Read and write theme fonts, colours and effects.

This module depends one way on :mod:`unified_libs.xml` for node helpers and
parsing, and on :mod:`unified_libs.ooxml.units` for half-up rounding.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from unified_libs.xml.fastparse import parse_with_expat
from unified_libs.xml.model import XmlNode, is_element_node
from unified_libs.xml.nodes import attr, children, el, num_attr, root_el
from unified_libs.xml.reader import XmlError, parse_strict

from .units import _round_half_up

__all__ = [
    "EMPTY_THEME",
    "Theme",
    "apply_tint_shade",
    "outline_width_emu",
    "parse_theme_xml",
    "theme_color",
    "theme_font",
]


@dataclass(frozen=True, slots=True)
class Theme:
    """Parsed theme fonts, colour scheme slots and outline widths."""

    # a:majorFont a:latin typeface - headings ("majorHAnsi" etc.).
    major_latin: str | None = None
    # a:minorFont a:latin typeface - body text ("minorHAnsi" etc.).
    minor_latin: str | None = None
    # a:majorFont a:ea typeface - East-Asian headings ("majorEastAsia").
    major_east_asia: str | None = None
    # a:minorFont a:ea typeface - East-Asian body ("minorEastAsia").
    minor_east_asia: str | None = None
    # a:majorFont a:cs typeface - complex-script headings ("majorBidi").
    major_complex_script: str | None = None
    # a:minorFont a:cs typeface - complex-script body ("minorBidi").
    minor_complex_script: str | None = None
    # Scheme color slot -> hex (no '#'), e.g. "accent1" -> "4472C4".
    colors: dict[str, str] = field(default_factory=dict)
    # Outline widths in EMUs, indexed by the one-based DrawingML style reference.
    line_widths_emu: tuple[float | None, ...] = ()


EMPTY_THEME = Theme()

# w:themeColor names -> clrScheme element names. text/background map onto dk/lt
# (the standard clrMap; we assume OOXML's default mapping).
_THEME_COLOR_ALIASES = {
    "dark1": "dk1",
    "light1": "lt1",
    "dark2": "dk2",
    "light2": "lt2",
    "text1": "dk1",
    "background1": "lt1",
    "text2": "dk2",
    "background2": "lt2",
    "hyperlink": "hlink",
    "followedHyperlink": "folHlink",
}


def theme_color(theme: Theme, name: str) -> str | None:
    """Resolve a theme colour name or alias to its scheme hex value."""
    return theme.colors.get(_THEME_COLOR_ALIASES.get(name, name))


def outline_width_emu(line: XmlNode | None) -> float | None:
    """Return a DrawingML outline width within the range of ST_LineWidth."""
    width = num_attr(line, "w")
    return width if width is not None and 0 <= width <= 20116800 else None


def theme_font(theme: Theme, slot: str) -> str | None:
    """Resolve a WordprocessingML theme font slot to its typeface.

    Slots are ``major`` or ``minor`` followed by ``HAnsi`` or ``Ascii``
    (Latin), ``EastAsia`` (``a:ea``), or ``Bidi`` (``a:cs``). Unknown or
    malformed slot names return ``None``.
    """
    if slot.startswith("major"):
        major = True
        suffix = slot[5:]
    elif slot.startswith("minor"):
        major = False
        suffix = slot[5:]
    else:
        return None
    if suffix in ("HAnsi", "Ascii"):
        return theme.major_latin if major else theme.minor_latin
    if suffix == "EastAsia":
        return theme.major_east_asia if major else theme.minor_east_asia
    if suffix == "Bidi":
        return theme.major_complex_script if major else theme.minor_complex_script
    return None


_HEX6 = re.compile(r"[0-9a-fA-F]{6}")
_HEX12 = re.compile(r"[0-9a-fA-F]{1,2}")


def _parse_hex(hex_str: str) -> tuple[int, int, int] | None:
    """Parse a six-digit hex colour into 0-255 channels, or return ``None``."""
    if _HEX6.fullmatch(hex_str) is None:
        return None
    return (int(hex_str[0:2], 16), int(hex_str[2:4], 16), int(hex_str[4:6], 16))


def _parse_byte_fraction(v: str | None) -> float | None:
    """Convert a one- or two-digit hex byte to a 0..1 fraction, or ``None``."""
    if not v or _HEX12.fullmatch(v) is None:
        return None
    return int(v, 16) / 255


def _to_hex_byte(c: int) -> str:
    """Format a channel value as a clamped two-digit lowercase hex byte."""
    return f"{max(0, min(255, c)):02x}"


def apply_tint_shade(hex_str: str, tint: str | None = None, shade: str | None = None) -> str:
    """Apply an OOXML hex-byte tint or shade to a six-digit hex colour."""
    rgb = _parse_hex(hex_str)
    if rgb is None:
        return hex_str
    r, g, b = rgb
    tint_f = _parse_byte_fraction(tint)
    shade_f = _parse_byte_fraction(shade)
    if tint_f is not None:
        r, g, b = (_round_half_up(c * tint_f + 255 * (1 - tint_f)) for c in rgb)
    elif shade_f is not None:
        r, g, b = (_round_half_up(c * shade_f) for c in rgb)
    return _to_hex_byte(r) + _to_hex_byte(g) + _to_hex_byte(b)


def _parse_theme_nodes(xml_text: str) -> list[XmlNode]:
    """Parse theme XML into top-level element nodes, preferring expat."""
    try:
        parsed = parse_with_expat(xml_text)
        if parsed is None:
            parsed = parse_strict(xml_text)
    except (RecursionError, RuntimeError) as exc:
        raise XmlError(f"Failed to parse theme XML: {exc}") from None
    return [node for node in parsed if is_element_node(node)]


def parse_theme_xml(xml_text: str) -> Theme:
    """Parse a ``theme1.xml`` part into a :class:`Theme`.

    Malformed XML raises :class:`unified_libs.xml.XmlError`. Absent or invalid
    sections leave the corresponding fields at their defaults.
    """
    root = root_el(_parse_theme_nodes(xml_text), "a:theme")
    elements = el(root, "a:themeElements") if root is not None else None
    if elements is None:
        return Theme()

    def font_face(font: XmlNode | None, child_tag: str) -> str | None:
        return _typeface(el(font, child_tag)) if font is not None else None

    major_latin: str | None = None
    minor_latin: str | None = None
    major_east_asia: str | None = None
    minor_east_asia: str | None = None
    major_complex_script: str | None = None
    minor_complex_script: str | None = None

    font_scheme = el(elements, "a:fontScheme")
    if font_scheme is not None:
        major = el(font_scheme, "a:majorFont")
        minor = el(font_scheme, "a:minorFont")
        major_latin = font_face(major, "a:latin")
        major_east_asia = font_face(major, "a:ea")
        major_complex_script = font_face(major, "a:cs")
        minor_latin = font_face(minor, "a:latin")
        minor_east_asia = font_face(minor, "a:ea")
        minor_complex_script = font_face(minor, "a:cs")

    colors: dict[str, str] = {}
    clr_scheme = el(elements, "a:clrScheme")
    if clr_scheme is not None:
        for slot in children(clr_scheme):
            name = slot.tagName.rsplit(":", 1)[-1]
            if not name:
                continue
            srgb = el(slot, "a:srgbClr")
            srgb_val = attr(srgb, "val") if srgb is not None else None
            valid_val = (
                srgb_val
                if srgb_val is not None and _parse_hex(srgb_val) is not None
                else None
            )
            if valid_val is None:
                sys_clr = el(slot, "a:sysClr")
                sys_val = attr(sys_clr, "lastClr") if sys_clr is not None else None
                if sys_val is not None and _parse_hex(sys_val) is not None:
                    valid_val = sys_val
            if valid_val is not None:
                colors[name] = valid_val

    line_widths: tuple[float | None, ...] = ()
    fmt_scheme = el(elements, "a:fmtScheme")
    line_styles = el(fmt_scheme, "a:lnStyleLst") if fmt_scheme is not None else None
    if line_styles is not None:
        line_widths = tuple(
            outline_width_emu(line)
            for line in children(line_styles)
            if line.tagName == "a:ln"
        )

    return Theme(
        major_latin=major_latin,
        minor_latin=minor_latin,
        major_east_asia=major_east_asia,
        minor_east_asia=minor_east_asia,
        major_complex_script=major_complex_script,
        minor_complex_script=minor_complex_script,
        colors=colors,
        line_widths_emu=line_widths,
    )


def _typeface(face: XmlNode | None) -> str | None:
    """Return a non-empty typeface attribute from a font face node."""
    if face is None:
        return None
    t = attr(face, "typeface")
    return t or None
