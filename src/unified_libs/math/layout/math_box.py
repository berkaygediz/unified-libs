# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""The typesetter's output boxes: flattened, absolutely-positioned glyph/rule lists."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal

__all__ = [
    "MathCaretStop",
    "MathBox",
    "PlacedGlyph",
    "PlacedRule",
    "box_height",
    "empty_box",
    "hbox",
    "overlay_centered",
    "rule_box",
    "shift_box",
    "space_box",
]


@dataclass(frozen=True, slots=True)
class MathCaretStop:
    """An editable insertion point in a typeset equation.

    ``path`` addresses the source node through ``math_slots``; ``offset`` is a
    Python string index within a text atom. The baseline is box-local and
    positive y points down.
    """

    path: tuple[int, ...]
    offset: int
    x: float
    y: float
    ascent: float
    descent: float


@dataclass(frozen=True, slots=True)
class PlacedGlyph:
    """A single glyph to paint at its baseline origin.

    ``scale_x`` stretches the glyph horizontally about its origin; accents
    such as the vector arrow use it to span their base.
    """

    x: float
    y: float
    text: str
    size_px: float
    italic: bool
    bold: bool
    scale_x: float = 1.0


@dataclass(frozen=True, slots=True)
class PlacedRule:
    """A filled rectangle (fraction/radical rule, bar).

    """

    x: float
    y: float
    w: float
    h: float


@dataclass(frozen=True, slots=True)
class MathBox:
    """A laid-out box: metrics + flattened paint lists (box-local coordinates).

    ``italic_correction`` is the italic correction of the box's LAST glyph -
    used when attaching a superscript so it clears a slanted base (e.g. f');
    0 for upright content.
    """

    width: float
    ascent: float
    descent: float
    glyphs: tuple[PlacedGlyph, ...]
    rules: tuple[PlacedRule, ...]
    italic_correction: float
    caret_stops: tuple[MathCaretStop, ...] = ()


def empty_box() -> MathBox:
    """A zero-sized empty box.

    """
    return MathBox(width=0.0, ascent=0.0, descent=0.0, glyphs=(), rules=(), italic_correction=0.0)


def shift_box(b: MathBox, dx: float, dy: float) -> MathBox:
    """Translate a box by (dx, dy); dy > 0 moves content DOWN. New box.

    with the ink: ascent shrinks by dy, descent grows by dy.
    """
    return MathBox(
        width=b.width,
        ascent=b.ascent - dy,
        descent=b.descent + dy,
        italic_correction=b.italic_correction,
        glyphs=tuple(replace(g, x=g.x + dx, y=g.y + dy) for g in b.glyphs),
        rules=tuple(replace(r, x=r.x + dx, y=r.y + dy) for r in b.rules),
        caret_stops=tuple(
            replace(stop, x=stop.x + dx, y=stop.y + dy) for stop in b.caret_stops
        ),
    )


def hbox(boxes: Sequence[MathBox], gaps: Sequence[float] = ()) -> MathBox:
    """Place boxes left-to-right on a shared baseline.

    horizontal space inserted BEFORE box i (defaults 0); metrics are the union
    (max ascent/descent); ``italic_correction`` comes from the LAST box.
    """
    x = 0.0
    ascent = 0.0
    descent = 0.0
    glyphs: list[PlacedGlyph] = []
    rules: list[PlacedRule] = []
    caret_stops: list[MathCaretStop] = []
    for i, b in enumerate(boxes):
        x += gaps[i] if i < len(gaps) else 0.0
        glyphs.extend(replace(g, x=g.x + x) for g in b.glyphs)
        rules.extend(replace(r, x=r.x + x) for r in b.rules)
        caret_stops.extend(replace(stop, x=stop.x + x) for stop in b.caret_stops)
        ascent = max(ascent, b.ascent)
        descent = max(descent, b.descent)
        x += b.width
    last = boxes[-1] if boxes else None
    return MathBox(
        width=x,
        ascent=ascent,
        descent=descent,
        glyphs=tuple(glyphs),
        rules=tuple(rules),
        italic_correction=last.italic_correction if last is not None else 0.0,
        caret_stops=tuple(caret_stops),
    )


def overlay_centered(
    boxes: Sequence[MathBox], align: Literal["left", "center"] = "left"
) -> MathBox:
    """Overlay already-positioned boxes at a shared origin (no horizontal advance).
    the vertically-shifted parts of a fraction / script / radical into one box.
    Metrics and width are the union (width = max); ``italic_correction`` is the
    LAST box's; ``align`` is reserved for future use."""
    glyphs: list[PlacedGlyph] = []
    rules: list[PlacedRule] = []
    caret_stops: list[MathCaretStop] = []
    ascent = 0.0
    descent = 0.0
    width = 0.0
    italic_correction = 0.0
    for b in boxes:
        glyphs.extend(b.glyphs)
        rules.extend(b.rules)
        caret_stops.extend(b.caret_stops)
        ascent = max(ascent, b.ascent)
        descent = max(descent, b.descent)
        width = max(width, b.width)
        italic_correction = b.italic_correction
    return MathBox(
        width=width,
        ascent=ascent,
        descent=descent,
        glyphs=tuple(glyphs),
        rules=tuple(rules),
        italic_correction=italic_correction,
        caret_stops=tuple(caret_stops),
    )


def rule_box(width: float, thickness: float, top_above_baseline: float) -> MathBox:
    """A bare horizontal rule (e.g. a fraction bar).

    ``top_above_baseline`` is the distance from the baseline to the rule's
    BOTTOM edge (positive = up); the rule occupies
    ``[-top_above_baseline - thickness, -top_above_baseline]``. ascent/descent
    stay non-negative per the box contract, so a rule entirely above the
    baseline never reports a negative descent into overlayCentered.
    """
    rule_top = -top_above_baseline - thickness
    rule_bottom = -top_above_baseline
    return MathBox(
        width=width,
        ascent=max(0.0, -rule_top),
        descent=max(0.0, rule_bottom),
        glyphs=(),
        rules=(PlacedRule(x=0.0, y=rule_top, w=width, h=thickness),),
        italic_correction=0.0,
    )


def space_box(width: float) -> MathBox:
    """Horizontal padding box (no ink).

    """
    return MathBox(
        width=width, ascent=0.0, descent=0.0, glyphs=(), rules=(), italic_correction=0.0
    )


def box_height(b: MathBox) -> float:
    """Overall pixel height of a laid-out box (ascent + descent).

    """
    return b.ascent + b.descent
