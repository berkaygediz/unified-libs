# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Decode OOXML border/shading elements and merge border cascades."""

from __future__ import annotations

import re
from dataclasses import dataclass

from unified_libs.xml.model import XmlNode
from unified_libs.xml.nodes import attr, el, num_attr

from ..missing import MISSING, MissingType
from ._values import hex_color
from .types import IRBorders, IRRawBorder

__all__ = [
    "BorderSources",
    "CellPosition",
    "EDGES",
    "decode_borders",
    "decode_shd_fill",
    "merge_borders",
]


#: Border-edge field names paired with their OOXML child tag names.
EDGES: tuple[tuple[str, str], ...] = (
    ("top", "w:top"),
    ("left", "w:left"),
    ("bottom", "w:bottom"),
    ("right", "w:right"),
    ("inside_h", "w:insideH"),
    ("inside_v", "w:insideV"),
)


def decode_borders(borders_el: XmlNode | None) -> IRBorders | None:
    """Decode a border container element into :class:`IRBorders`.

    Returns ``None`` when the element is absent or declares no edge.
    """
    if borders_el is None:
        return None
    kwargs: dict[str, IRRawBorder] = {}
    for key, tag in EDGES:
        e = el(borders_el, tag)
        if e is None:
            continue
        edge_val = attr(e, "w:val")
        kwargs[key] = IRRawBorder(
            val="single" if edge_val is None else edge_val,
            size_eighth_pt=num_attr(e, "w:sz"),
            color=hex_color(attr(e, "w:color")),
        )
    if not kwargs:
        return None
    return IRBorders(**kwargs)


_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
_PCT_RE = re.compile(r"pct([0-9]{1,3})\Z")


def _hex_rgb(value: str | None) -> tuple[int, int, int] | None:
    """Return ``(r, g, b)`` for a 3- or 6-digit hex string, else ``None``.

    ``"auto"``, a theme name, and truncated or non-hex tokens all return
    ``None`` so callers can fall back.
    """
    if not value or len(value) not in (3, 6):
        return None
    if any(ch not in _HEX_DIGITS for ch in value):
        return None
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def decode_shd_fill(shd: XmlNode | None) -> str | None | MissingType:
    """Tri-state shading value.

    Returns a fill colour string when the element carries a real fill (or a
    pattern with a concrete foreground colour), ``None`` when the element is
    present but resolves to no fill (``w:val="clear"/"nil"`` with
    ``w:fill="auto"`` - OOXML's "Shading → No Color", an explicit override that
    clears an inherited style fill), and :data:`MISSING` when the element is
    absent (inherit from the cascade). Cell and table callers use a truthiness
    check and treat ``None`` as "no shading here"; the paragraph path keeps
    ``None`` (via an ``is not MISSING`` check) so an explicit clear can override
    an inherited fill.
    """
    if shd is None:
        return MISSING
    fill = attr(shd, "w:fill")
    val = attr(shd, "w:val")
    color = attr(shd, "w:color")
    # Percent patterns (w:val="pct5" … "pct95"): OOXML paints N% FOREGROUND dots
    # over the background fill, so the VISIBLE color is the blend - pct5 on
    # white renders as #f2f2f2, not the raw solid fill (#ffffff) and not "no
    # fill". Default fg = black, default bg = white (OOXML's automatics).
    pct_match = _PCT_RE.fullmatch(val) if val else None
    if pct_match is not None:
        pct = int(pct_match.group(1))
        if pct <= 100:
            ratio = pct / 100.0
            bg = _hex_rgb(fill) if fill and fill != "auto" else None
            fg = _hex_rgb(color) if color and color != "auto" else None
            bg = bg if bg is not None else (255, 255, 255)
            fg = fg if fg is not None else (0, 0, 0)
            return "#" + "".join(
                f"{round(b + (f - b) * ratio):02x}" for f, b in zip(fg, bg, strict=True)
            )
    valid_fill = hex_color(fill, allow_auto=False)
    if valid_fill is not None:
        return f"#{valid_fill.lower()}"
    # Pattern shading with a foreground color but "auto" fill - approximate with
    # the pattern color so e.g. a solid-color cell still shows.
    valid_color = hex_color(color, allow_auto=False)
    if val and val not in ("clear", "nil") and valid_color is not None:
        return f"#{valid_color.lower()}"
    return None  # element present but no effective fill → explicit clear


def merge_borders(base: IRBorders | None, over: IRBorders | None) -> IRBorders | None:
    """Merge two border sets, with defined edges in ``over`` replacing ``base``.

    Only defined edges are own keys in the OOXML source; the IR carries all six
    fields with ``None`` meaning "not defined", so "absent key" maps to ``None``
    and the merge keeps ``base``'s edge unless ``over`` defines one.
    """
    if base is None:
        return over
    if over is None:
        return base
    return IRBorders(
        top=over.top if over.top is not None else base.top,
        left=over.left if over.left is not None else base.left,
        bottom=over.bottom if over.bottom is not None else base.bottom,
        right=over.right if over.right is not None else base.right,
        inside_h=over.inside_h if over.inside_h is not None else base.inside_h,
        inside_v=over.inside_v if over.inside_v is not None else base.inside_v,
    )


@dataclass(frozen=True, slots=True)
class BorderSources:
    """Border layers from a cell through its table style, in cascade order."""

    cell: IRBorders | None = None
    # w:tr/w:tblPrEx - the row's own table-property exceptions, between the
    # cell's direct borders and the table's own defaults.
    row: IRBorders | None = None
    # w:tblStylePr conditional band (firstRow/...). Conditional band borders
    # resolve OVER the table's own borders: e.g. a header row's top/left
    # w:val="nil" cancels the table's outer edges and its bottom single adds
    # a header underline - so this layer sits above `table`.
    cond: IRBorders | None = None
    table: IRBorders | None = None
    style: IRBorders | None = None


@dataclass(frozen=True, slots=True)
class CellPosition:
    """Which outer cell edges are exposed for border merging."""

    top: bool
    bottom: bool
    left: bool
    right: bool
