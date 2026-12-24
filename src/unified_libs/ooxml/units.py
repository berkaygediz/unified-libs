# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Length conversions between OOXML units and 96-dpi layout pixels.

All functions are pure. Twips are 1/20 pt (margins, indents, spacing);
half-points are w:sz font size; EMU is 914400/inch (image extents); w:line is
240ths of a line when lineRule="auto".
"""

from __future__ import annotations

import math
from dataclasses import dataclass

__all__ = [
    "TwipsBox",
    "emu_to_px",
    "half_points_to_px",
    "line_auto_to_multiplier",
    "margin_twips_to_px",
    "round2",
    "round4",
    "twips_to_px",
]


@dataclass(frozen=True, slots=True)
class TwipsBox:
    """Top, right, bottom, and left measurements in twips."""

    top: float
    right: float
    bottom: float
    left: float


def _round_half_up(v: float) -> int:
    """Round to the nearest integer with halves going up."""
    return math.floor(v + 0.5)


def twips_to_px(tw: float) -> float:
    """Convert twips to pixels at 96 dpi."""
    return tw / 15


def half_points_to_px(hp: float) -> float:
    """Convert half-points to pixels at 96 dpi."""
    return (hp * 2) / 3


def emu_to_px(emu: float) -> float:
    """Convert English Metric Units to pixels at 96 dpi."""
    return emu / 9525


def line_auto_to_multiplier(line: float) -> float:
    """Convert an auto-spacing w:line value (240ths) to a line-height multiplier."""
    return line / 240


def round2(v: float) -> float:
    """
    Keeps layout math in floats but model JSON readable.
    """
    return _round_half_up(v * 100) / 100


def round4(v: float) -> float:
    """
    For 0..1 fractions (e.g. image crop insets) that need finer precision than
    round2 to survive a round-trip.
    """
    return _round_half_up(v * 10000) / 10000


def margin_twips_to_px(m: TwipsBox) -> TwipsBox:
    """Convert every edge of a twip box to two-decimal pixels."""
    return TwipsBox(
        top=round2(twips_to_px(m.top)),
        right=round2(twips_to_px(m.right)),
        bottom=round2(twips_to_px(m.bottom)),
        left=round2(twips_to_px(m.left)),
    )
