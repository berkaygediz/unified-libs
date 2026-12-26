# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Numbering-definition IR records."""

from __future__ import annotations

from dataclasses import dataclass

from ._run import IRRunProps

__all__ = [
    "IRListDefinition",
    "IRListLevel",
]


@dataclass(frozen=True, slots=True)
class IRListLevel:
    """One level of a WordprocessingML list definition."""

    # Raw w:numFmt w:val ("decimal", "bullet", "lowerRoman", "none", …).
    format: str
    # Raw w:lvlText w:val - "%1." pattern, or the bullet glyph for bullets.
    lvl_text: str
    start: int
    indent_left_twips: float | None = None
    hanging_twips: float | None = None
    # w:lvl/w:rPr - marker glyph styling (esp. the bullet font).
    marker_run_props: IRRunProps | None = None
    # w:lvlRestart w:val - this level restarts counting after level N.
    restart: int | None = None
    # w:isLgl - OOXML's "legal view": render this field during a legal-number display.
    is_legal: bool = False
    # w:lvlJc w:val - marker justification ("start" / "center" / "end").
    jc: str | None = None
    suffix: str | None = None


@dataclass(frozen=True, slots=True)
class IRListDefinition:
    """A list definition keyed by the ``numId`` paragraphs reference."""

    # numId (the id space paragraphs reference via w:numPr/w:numId).
    id: str
    levels: tuple[IRListLevel | None, ...]
    # w:abstractNum/w:styleLink w:val - paragraph style this abstract num
    # definition belongs to, verbatim. Kept as a raw style id; None when the
    # source had none. Round-trip-only.
    style_link: str | None = None
    # w:abstractNum/w:numStyleLink w:val - same treatment.
    num_style_link: str | None = None
    counter_group: str | None = None
    base_levels: tuple[IRListLevel | None, ...] | None = None
    start_overrides: tuple[tuple[int, int], ...] = ()
