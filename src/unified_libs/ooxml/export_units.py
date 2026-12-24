# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Length conversions from 96-dpi layout pixels to OOXML units."""

from __future__ import annotations

import math

from .units import _round_half_up

__all__ = [
    "multiplier_to_line",
    "px_to_eighth_points",
    "px_to_emu",
    "px_to_half_points",
    "px_to_points",
    "px_to_twips",
]


def _finite(n: float) -> float:
    """Return ``n`` unchanged unless it is non-finite or non-numeric.

    A non-finite value (NaN or infinity from an unset style field) would
    serialize to an invalid ``w:val="NaN"`` and corrupt the .docx. Python's
    ``math.isfinite`` instead of coercing raises ``TypeError`` for non-numeric
    values, such as ``None``, and ``OverflowError`` for integers too large to
    convert to a float; both map to the safe default of ``0.0``.
    """
    try:
        return n if math.isfinite(n) else 0.0
    except (OverflowError, TypeError):
        return 0.0


def px_to_twips(px: float) -> int:
    """Convert pixels to twips (1/20 pt)."""
    return _round_half_up(_finite(px) * 15)


def px_to_half_points(px: float) -> int:
    """Convert pixels to half-points."""
    return _round_half_up(_finite(px) * 1.5)


def px_to_points(px: float) -> int:
    """Convert pixels to whole points."""
    return _round_half_up(_finite(px) * 0.75)


def px_to_emu(px: float) -> int:
    """Convert pixels to English Metric Units."""
    return _round_half_up(_finite(px) * 9525)


def px_to_eighth_points(px: float) -> int:
    """Convert pixels to eighth-points, clamped to a minimum of 2."""
    return max(2, _round_half_up(_finite(px) * 6))


def multiplier_to_line(m: float) -> int:
    """Convert a line-height multiplier to 240ths of a line."""
    return _round_half_up(_finite(m) * 240)
