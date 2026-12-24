# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""The metric/constant provider the math typesetter depends on.

``MathConstants``, ``MathFont``, ``default_math_constants``,
``stix_math_constants``, and ``create_math_font``.

Abstracted behind :class:`MathFont` (a ``Protocol``) so the engine is pure
(testable with a stub) and so the real STIX Two Math OpenType MATH-table data
can replace the defaults without touching layout_math. ``constants`` are
scaled per call by font size; the TeX-derived defaults remain the fallback for
stub or clone fonts while STIX uses its extracted MATH constants. No Qt, no I/O.
"""

from __future__ import annotations

import base64
import struct
import unicodedata
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

from unified_libs.math._measure import (
    MATH_FONT_FAMILY,
    clone_family_for,
    first_family_token,
    font_metrics,
    measure_text_width,
)

from .stix_constants import STIX_MATH_CONSTANTS

__all__ = [
    "GlyphMetrics",
    "MathConstants",
    "MathFont",
    "create_math_font",
    "default_math_constants",
    "stix_ink_extents",
    "stix_math_constants",
]


@dataclass(frozen=True, slots=True)
class GlyphMetrics:
    """Measured metrics for one glyph string at a size (px).

    ``italic_correction`` is the extra advance past the visual right edge of a
    slanted glyph, so an attached superscript clears it.
    """

    width: float
    ascent: float
    descent: float
    italic_correction: float


@dataclass(frozen=True, slots=True)
class MathConstants:
    """Layout constants in PIXELS for a given font size (TeX-style names).

    ``script_percent`` / ``script_script_percent`` / ``radical_degree_raise``
    are RATIOS (not px); ``thin_space``/``med_space``/``thick_space`` are the
    math spacing quanta (1mu = size/18; thin=3mu, med=4mu, thick=5mu).
    """

    axis_height: float
    rule_thickness: float
    script_percent: float
    script_script_percent: float
    frac_num_shift_up: float
    frac_den_shift_down: float
    frac_num_gap_min: float
    frac_den_gap_min: float
    sup_shift_up: float
    sub_shift_down: float
    sup_sub_gap_min: float
    space_after_script: float
    radical_rule_thickness: float
    radical_vertical_gap: float
    radical_extra_ascender: float
    radical_degree_raise: float
    thin_space: float
    med_space: float
    thick_space: float
    display_operator_min_height: float
    upper_limit_gap_min: float
    lower_limit_gap_min: float
    upper_limit_baseline_rise: float
    lower_limit_baseline_drop: float


class MathFont(Protocol):
    """The provider seam: a family name + measure + constants.

    """

    family: str

    def measure(self, text: str, size_px: float, italic: bool, bold: bool) -> GlyphMetrics:
        """Measure a glyph string at a size; ``italic``/``bold`` select the face."""
        ...

    def constants(self, size_px: float) -> MathConstants:
        """Layout constants in PIXELS for a given font size."""
        ...


def default_math_constants(size_px: float) -> MathConstants:
    """TeX-derived fallback constants used when no STIX MATH table applies."""
    mu = size_px / 18
    rule = max(0.5, 0.04 * size_px)
    return MathConstants(
        axis_height=0.25 * size_px,
        rule_thickness=rule,
        script_percent=0.7,
        script_script_percent=0.5,
        frac_num_shift_up=0.45 * size_px,
        frac_den_shift_down=0.55 * size_px,
        frac_num_gap_min=3 * rule,
        frac_den_gap_min=3 * rule,
        sup_shift_up=0.42 * size_px,
        sub_shift_down=0.2 * size_px,
        sup_sub_gap_min=4 * rule,
        space_after_script=0.5 * mu,
        radical_rule_thickness=rule,
        radical_vertical_gap=1.5 * rule,
        radical_extra_ascender=rule,
        radical_degree_raise=0.6,
        thin_space=3 * mu,
        med_space=4 * mu,
        thick_space=5 * mu,
        display_operator_min_height=1.8 * size_px,
        upper_limit_gap_min=0.2 * size_px,
        lower_limit_gap_min=0.2 * size_px,
        upper_limit_baseline_rise=0.3 * size_px,
        lower_limit_baseline_drop=0.6 * size_px,
    )


def stix_math_constants(size_px: float) -> MathConstants:
    """Real STIX Two Math constants extracted from its OpenType MATH table.

    Used for the bundled math font so positioning matches a professional math
    renderer; the TeX defaults remain the fallback for stub/clone fonts.
    """
    s = STIX_MATH_CONSTANTS
    mu = size_px / 18
    return MathConstants(
        axis_height=s.axis_height * size_px,
        rule_thickness=s.rule_thickness * size_px,
        script_percent=s.script_percent,
        script_script_percent=s.script_script_percent,
        frac_num_shift_up=s.frac_num_shift_up * size_px,
        frac_den_shift_down=s.frac_den_shift_down * size_px,
        frac_num_gap_min=s.frac_num_gap_min * size_px,
        frac_den_gap_min=s.frac_den_gap_min * size_px,
        sup_shift_up=s.sup_shift_up * size_px,
        sub_shift_down=s.sub_shift_down * size_px,
        sup_sub_gap_min=s.sup_sub_gap_min * size_px,
        space_after_script=s.space_after_script * size_px,
        radical_rule_thickness=s.radical_rule_thickness * size_px,
        radical_vertical_gap=s.radical_vertical_gap * size_px,
        radical_extra_ascender=s.radical_extra_ascender * size_px,
        radical_degree_raise=s.radical_degree_raise,
        thin_space=3 * mu,
        med_space=4 * mu,
        thick_space=5 * mu,
        display_operator_min_height=s.display_operator_min_height * size_px,
        upper_limit_gap_min=s.upper_limit_gap_min * size_px,
        lower_limit_gap_min=s.lower_limit_gap_min * size_px,
        upper_limit_baseline_rise=s.upper_limit_baseline_rise_min * size_px,
        lower_limit_baseline_drop=s.lower_limit_baseline_drop_min * size_px,
    )


class _CloneMathFont:
    """Default measurement-backed provider using the clone metric surface.

    Uses the bundled metric clone of ``family`` so the editor, screen paint and
    PDF export measure identically. Ascent/descent come from the font's overall
    metrics and italic correction is a small estimate; STIX ink bounds are
    applied by the fraction/limit layout helpers where available.
    """

    __slots__ = ("_constants", "family")

    def __init__(self, family: str) -> None:
        clone = clone_family_for(first_family_token(family))[0]
        self.family = clone
        # The bundled math font carries real MATH-table constants; anything
        # else (a clone fallback) uses the TeX defaults.
        pick: Callable[[float], MathConstants] = (
            stix_math_constants if clone == MATH_FONT_FAMILY else default_math_constants
        )
        self._constants = pick

    def measure(self, text: str, size_px: float, italic: bool, bold: bool) -> GlyphMetrics:
        face = "italic " if italic else ""
        weight = "700" if bold else "400"
        font = f"{face}{weight} {size_px}px {self.family}"
        width = measure_text_width(text, font)
        fm = font_metrics(font)
        # Estimate italic correction from the slant when the glyph is italic.
        italic_correction = min(0.12 * size_px, 0.15 * width) if italic else 0.0
        return GlyphMetrics(
            width=width,
            ascent=fm.ascent,
            descent=fm.descent,
            italic_correction=italic_correction,
        )

    def constants(self, size_px: float) -> MathConstants:
        return self._constants(size_px)


def create_math_font(family: str) -> MathFont:
    """Create the default provider backed by the clone-metric measurement surface."""
    return _CloneMathFont(family)


@lru_cache(maxsize=1)
def _stix_ink_bounds() -> dict[int, tuple[int, int]]:
    """Load the generated bounds without requiring a font parser at runtime."""
    from .stix_ink_data import BOUNDS

    data = zlib.decompress(base64.b85decode(BOUNDS))
    return {cp: (low, high) for cp, low, high in struct.iter_unpack(">Ihh", data)}


class _FractionInkFont:
    """Measure STIX ink inside a fraction while preserving advances and constants."""

    __slots__ = ("base", "family")

    def __init__(self, base: MathFont) -> None:
        self.base = base
        self.family = base.family

    def constants(self, size_px: float) -> MathConstants:
        return self.base.constants(size_px)

    def measure(self, text: str, size_px: float, italic: bool, bold: bool) -> GlyphMetrics:
        from .stix_ink_data import UNITS_PER_EM

        original = self.base.measure(text, size_px, italic, bold)
        if italic or bold:
            return original
        bounds = _stix_ink_bounds()
        found: list[tuple[int, int]] = []
        for char in text:
            if unicodedata.combining(char) or char in ("\u200c", "\u200d", "\ufe0f"):
                return original
            pair = bounds.get(ord(char))
            if pair is None:
                if char.isspace():
                    continue
                return original
            found.append(pair)
        if not found:
            return original
        scale = size_px / UNITS_PER_EM
        return GlyphMetrics(
            original.width,
            max(0, max(high for _, high in found)) * scale,
            max(0, -min(low for low, _ in found)) * scale,
            original.italic_correction,
        )


def stix_ink_extents(text: str, size_px: float) -> tuple[float, float] | None:
    """Ink extents of ``text`` about its baseline in px: ``(low, high)``.

    Positive values sit above the baseline, negative below. Returns ``None``
    when the bundled STIX bounds do not cover every character, so callers keep
    the font's ascent/descent untouched.
    """
    from .stix_ink_data import UNITS_PER_EM

    bounds = _stix_ink_bounds()
    low: int | None = None
    high: int | None = None
    for char in text:
        if char in ("\u200c", "\u200d", "\ufe0f"):
            return None
        pair = bounds.get(ord(char))
        if pair is None:
            if char.isspace():
                continue
            return None
        low = pair[0] if low is None else min(low, pair[0])
        high = pair[1] if high is None else max(high, pair[1])
    if low is None or high is None:
        return None
    scale = size_px / UNITS_PER_EM
    return low * scale, high * scale


def fraction_ink_font(font: MathFont) -> MathFont:
    """Use bundled STIX ink only for its own regular clone; keep other fonts unchanged."""
    if isinstance(font, _FractionInkFont):
        return font
    if isinstance(font, _CloneMathFont) and font.family == MATH_FONT_FAMILY:
        return _FractionInkFont(font)
    return font
