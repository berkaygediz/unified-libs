# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Shared geometry records for DrawingML custom shape paths."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

__all__ = [
    "PathClose",
    "PathCubicBezierTo",
    "PathLineTo",
    "PathMoveTo",
    "ShapePath",
    "ShapePathSegment",
]


@dataclass(frozen=True, slots=True)
class PathMoveTo:
    """Start a DrawingML custom path at (``x``, ``y``)."""

    x: float
    y: float
    type: Literal["moveTo"] = "moveTo"


@dataclass(frozen=True, slots=True)
class PathLineTo:
    """Draw a straight line segment to (``x``, ``y``)."""

    x: float
    y: float
    type: Literal["lineTo"] = "lineTo"


@dataclass(frozen=True, slots=True)
class PathCubicBezierTo:
    """Draw a cubic Bezier segment using two control points and an endpoint."""

    x1: float
    y1: float
    x2: float
    y2: float
    x: float
    y: float
    type: Literal["cubicBezierTo"] = "cubicBezierTo"


@dataclass(frozen=True, slots=True)
class PathClose:
    """Close the current DrawingML custom path subpath."""

    type: Literal["close"] = "close"


ShapePathSegment = PathMoveTo | PathLineTo | PathCubicBezierTo | PathClose


@dataclass(frozen=True, slots=True)
class ShapePath:
    """A DrawingML custom geometry path as an ordered tuple of segments."""

    segments: tuple[ShapePathSegment, ...] = ()
