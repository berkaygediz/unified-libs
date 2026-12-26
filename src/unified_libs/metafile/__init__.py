# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-stdlib Windows Metafile (WMF) and Enhanced Metafile (EMF) vector decoder."""

from __future__ import annotations

from .emf import parse_emf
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
from .wmf import dib_to_bmp, parse_wmf

__all__ = [
    "MetaEllipse",
    "MetaImage",
    "MetaPath",
    "MetaPathOp",
    "MetaPolygon",
    "MetaPolyline",
    "MetaPrimitive",
    "MetaRect",
    "MetaRoundRect",
    "MetaStroke",
    "MetaText",
    "MetafileDrawing",
    "dib_to_bmp",
    "parse_emf",
    "parse_metafile",
    "parse_wmf",
]


def parse_metafile(data: bytes) -> MetafileDrawing | None:
    """Auto-detect and decode an EMF, Aldus Placeable WMF, or raw WMF payload."""
    if len(data) < 18:
        return None
    if len(data) >= 44 and data[40:44] == b" EMF":
        return parse_emf(data)
    return parse_wmf(data)
