# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Bridge from a stored :class:`MathEquation` (model) to a typeset box (geometry)."""

from __future__ import annotations

from unified_libs.math._measure import (
    _current_measure_context_generation,
    _register_measure_cache_clear_hook,
    get_measure_context,
)
from unified_libs.math.math_ast import MathEquation

from .layout_math import MathLayoutCtx, MathStyle, layout_math_row
from .math_box import (
    MathBox,
    MathCaretStop,
    PlacedGlyph,
    PlacedRule,
)
from .math_font import MathFont, create_math_font

__all__ = [
    "EQUATION_DISPLAY_PX",
    "equation_box",
    "scale_box",
]

#: Display equations lay out a touch larger than body text for prominence.
EQUATION_DISPLAY_PX: float = 22.0

_FONT_CACHE: dict[str, MathFont] = {}
_BOX_CACHE: dict[MathEquation, dict[str, MathBox]] = {}


def _clear_layout_caches() -> None:
    """Drop cached fonts and boxes after a measurement-context change."""
    _FONT_CACHE.clear()
    _BOX_CACHE.clear()


_register_measure_cache_clear_hook(_clear_layout_caches)


def _context_state(ctx: object) -> tuple[tuple[str, object], ...]:
    """Hashable primitive attributes that may configure a custom context.

    ``font`` is excluded because measurement temporarily assigns it and leaves
    the last used shorthand behind; including it would defeat the memo. Custom
    scale-like slotted/dict attributes are included so mutating them in place
    also misses the cache.
    """
    names: set[str] = set()
    raw_dict = getattr(ctx, "__dict__", None)
    if isinstance(raw_dict, dict):
        names.update(raw_dict)
    for cls in type(ctx).__mro__:
        slots = cls.__dict__.get("__slots__", ())
        if isinstance(slots, str):
            slots = (slots,)
        names.update(slots)
    state: list[tuple[str, object]] = []
    for name in sorted(names):
        if name in ("font", "_font") or name.startswith("__"):
            continue
        try:
            value = getattr(ctx, name)
        except Exception:
            continue
        if callable(value):
            continue
        if isinstance(value, (int, float, str, bool, bytes, tuple, frozenset, type(None))):
            try:
                hash(value)
            except TypeError:
                continue
            state.append((name, value))
    return tuple(state)


def _context_key() -> str:
    """Identity token for the live measurement context and its revision/state."""
    ctx = get_measure_context()
    return (
        f"{_current_measure_context_generation()}:{id(ctx)}:"
        f"{_context_state(ctx)!r}"
    )


def _font_for(family: str) -> MathFont:
    """Return the memoized ``create_math_font(family)`` for this context."""
    key = f"{family}|{_context_key()}"
    f = _FONT_CACHE.get(key)
    if f is None:
        f = create_math_font(family)
        _FONT_CACHE[key] = f
    return f


def equation_box(
    eq: MathEquation, family: str, size_px: float, *, compact_fraction: bool = False
) -> MathBox:
    """Typeset an equation to a positioned box.

    Uses the installed measurement context, or the deterministic default shim
    when none is installed; callers install a host context with
    :func:`unified_libs.math._measure.set_measure_context`. Inline and display
    equations differ only in the ``size_px`` chosen by the caller. Cached boxes
    carry the context identity/revision in their key and are also cleared when
    the context changes, so updated metrics produce a fresh box.
    """
    key = f"{family}|{size_px}|{compact_fraction}|{_context_key()}"
    by_key = _BOX_CACHE.get(eq)
    if by_key is not None:
        hit = by_key.get(key)
        if hit is not None:
            return hit
    else:
        by_key = {}
        _BOX_CACHE[eq] = by_key
    box = layout_math_row(
        eq.root.children,
        MathLayoutCtx(
            font=_font_for(family),
            style=MathStyle(
                size_px=size_px, cramped=False, display=eq.display,
                compact_fraction=compact_fraction,
            ),
        ),
    )
    by_key[key] = box
    return box


def scale_box(box: MathBox, factor: float) -> MathBox:
    """Uniformly scale a typeset box (engine-only helper).

    OOXML shrinks an over-wide inline object down to the text column (the rule
    its inline pictures follow); painting the formula at natural size would
    push its tail into the margin, and our painter has no content-box clip, so
    the BOX itself scales instead. Every geometry field - glyphs, rules,
    metrics, the italic correction - multiplies by the same factor, keeping
    the formula's proportions exactly.
    """
    return MathBox(
        width=box.width * factor,
        ascent=box.ascent * factor,
        descent=box.descent * factor,
        glyphs=tuple(
            PlacedGlyph(
                x=g.x * factor,
                y=g.y * factor,
                text=g.text,
                size_px=g.size_px * factor,
                italic=g.italic,
                bold=g.bold,
            )
            for g in box.glyphs
        ),
        rules=tuple(
            PlacedRule(
                x=r.x * factor,
                y=r.y * factor,
                w=r.w * factor,
                h=r.h * factor,
            )
            for r in box.rules
        ),
        italic_correction=box.italic_correction * factor,
        caret_stops=tuple(
            MathCaretStop(
                path=stop.path,
                offset=stop.offset,
                x=stop.x * factor,
                y=stop.y * factor,
                ascent=stop.ascent * factor,
                descent=stop.descent * factor,
            )
            for stop in box.caret_stops
        ),
    )
