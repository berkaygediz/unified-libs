# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Immutable vector drawing primitives decoded from WMF and EMF metafiles."""

from __future__ import annotations

from dataclasses import dataclass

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
]


@dataclass(frozen=True, slots=True)
class MetaStroke:
    """Line stroke style in logical metafile coordinates."""

    color: str
    width: float = 1.0
    dash: str | None = None


@dataclass(frozen=True, slots=True)
class MetaRect:
    """Axis-aligned rectangle."""

    x: float
    y: float
    width: float
    height: float
    fill: str | None = None
    stroke: MetaStroke | None = None


@dataclass(frozen=True, slots=True)
class MetaRoundRect:
    """Rounded rectangle."""

    x: float
    y: float
    width: float
    height: float
    rx: float = 0.0
    ry: float = 0.0
    fill: str | None = None
    stroke: MetaStroke | None = None


@dataclass(frozen=True, slots=True)
class MetaEllipse:
    """Ellipse bounded by ``(x, y, width, height)``."""

    x: float
    y: float
    width: float
    height: float
    fill: str | None = None
    stroke: MetaStroke | None = None


@dataclass(frozen=True, slots=True)
class MetaPolyline:
    """Open multi-segment line."""

    points: tuple[tuple[float, float], ...]
    stroke: MetaStroke


@dataclass(frozen=True, slots=True)
class MetaPolygon:
    """Closed polygon (single contour or poly-polygon contours)."""

    contours: tuple[tuple[tuple[float, float], ...], ...]
    fill: str | None = None
    stroke: MetaStroke | None = None


@dataclass(frozen=True, slots=True)
class MetaPathOp:
    """One path command: ``M`` (x,y), ``L`` (x,y), ``C`` (x1,y1,x2,y2,x,y), ``Z``."""

    kind: str
    coords: tuple[float, ...] = ()


@dataclass(frozen=True, slots=True)
class MetaPath:
    """General path containing lines and cubic Beziers."""

    ops: tuple[MetaPathOp, ...]
    fill: str | None = None
    stroke: MetaStroke | None = None


@dataclass(frozen=True, slots=True)
class MetaText:
    """Positioned text string inside a metafile."""

    x: float
    y: float
    text: str
    color: str = "#000000"
    font_name: str | None = None
    font_height: float = 12.0
    bold: bool = False
    italic: bool = False


@dataclass(frozen=True, slots=True)
class MetaImage:
    """Embedded raster bitmap (BMP/DIB/PNG/JPEG) blitted into a metafile."""

    x: float
    y: float
    width: float
    height: float
    data: bytes
    mime: str = "image/bmp"


MetaPrimitive = (
    MetaRect
    | MetaRoundRect
    | MetaEllipse
    | MetaPolyline
    | MetaPolygon
    | MetaPath
    | MetaText
    | MetaImage
)


@dataclass(frozen=True, slots=True)
class MetafileDrawing:
    """Decoded WMF or EMF vector drawing normalized to a logical bounding box."""

    format: str  # "wmf" or "emf"
    origin_x: float
    origin_y: float
    width: float
    height: float
    primitives: tuple[MetaPrimitive, ...]
