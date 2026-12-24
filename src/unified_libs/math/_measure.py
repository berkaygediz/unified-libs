# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Standalone deterministic measurement seam for the math library.

Keeps a small owned font-family mapping and measurement protocol so the math
library does not import the application layout engine.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from typing import Protocol, runtime_checkable

from unified_libs.unicode_text.utf16 import u16_len

__all__ = [
    "FontMetrics",
    "MATH_FONT_FAMILY",
    "MeasureContext",
    "TextMetrics",
    "clone_family_for",
    "first_family_token",
    "font_metrics",
    "get_measure_context",
    "measure_text_width",
    "set_measure_context",
]

MATH_FONT_FAMILY = "STIX Two Math"

_CLONE_OF: dict[str, str] = {
    "calibri": "Carlito",
    "cambria": "Caladea",
    "georgia": "Gelasio",
    "arial": "Arimo",
    "helvetica": "Arimo",
    "times new roman": "Tinos",
    "times": "Tinos",
    "courier new": "Cousine",
    "courier": "Cousine",
    "consolas": "Cousine",
    "stix two math": "STIX Two Math",
    "stix twomath": "STIX Two Math",
}
_FALLBACK_CLONE = "Arimo"
_FULL_LINE_EM = 1.15
_FULL_LINE_MIN_PX = 16.0
_FULL_LINE_FAMILIES = frozenset({"Arimo", "Tinos"})
_CLONE_METRICS: dict[str, tuple[float, float]] = {
    "Carlito": (0.9375, 0.25),
    "Caladea": (0.9375, 0.25),
    "Gelasio": (0.9375, 0.3125),
    "Arimo": (1854 / 2048, 434 / 2048),
    "Tinos": (0.875, 0.1875),
    "Cousine": (1705 / 2048, 615 / 2048),
    "STIX Two Math": (0.762, 0.238),
}
_CLONE_LINE_GAP = {"Arimo": 0.025, "Cousine": 0.015}
_SIZE_RE = re.compile(r"(\d+(?:\.\d+)?)px")


@runtime_checkable
class TextMetrics(Protocol):
    width: float
    font_bounding_box_ascent: float
    font_bounding_box_descent: float


@runtime_checkable
class MeasureContext(Protocol):
    @property
    def font(self) -> str: ...

    @font.setter
    def font(self, value: str) -> None: ...

    def measure_text(self, text: str) -> TextMetrics: ...


class _SimpleMetrics:
    __slots__ = ("width", "font_bounding_box_ascent", "font_bounding_box_descent")

    def __init__(self, width: float, ascent: float, descent: float) -> None:
        self.width = width
        self.font_bounding_box_ascent = ascent
        self.font_bounding_box_descent = descent


class _DeterministicContext:
    __slots__ = ("_font",)

    def __init__(self) -> None:
        self._font = "16px sans-serif"

    @property
    def font(self) -> str:
        return self._font

    @font.setter
    def font(self, value: str) -> None:
        self._font = value

    def measure_text(self, text: str) -> _SimpleMetrics:
        match = _SIZE_RE.search(self._font)
        size = float(match.group(1)) if match else 16.0
        return _SimpleMetrics(u16_len(text) * size * 0.5, size * 0.8, size * 0.2)


_DEFAULT_CONTEXT: MeasureContext = _DeterministicContext()
_injected_context: MeasureContext | None = None
_measure_context_generation = 0
_measure_cache_clear_hooks: list[Callable[[], None]] = []


def _register_measure_cache_clear_hook(hook: Callable[[], None]) -> None:
    """Register a callback run whenever the measurement context changes."""
    _measure_cache_clear_hooks.append(hook)


def _current_measure_context_generation() -> int:
    """Revision number incremented by each :func:`set_measure_context` call."""
    return _measure_context_generation


def set_measure_context(context: MeasureContext | None) -> None:
    """Install a host measurement context, or restore the deterministic default.

    Passing ``None`` restores the built-in deterministic context. Every call
    advances the measurement generation and invokes registered cache-clear
    hooks, so equation boxes and fonts laid out under the previous context are
    not reused.
    """
    global _injected_context, _measure_context_generation
    _injected_context = context
    _measure_context_generation += 1
    for hook in _measure_cache_clear_hooks:
        hook()


def get_measure_context() -> MeasureContext:
    """Return the installed host measurement context or the deterministic default."""
    return _injected_context if _injected_context is not None else _DEFAULT_CONTEXT


def first_family_token(stack: str) -> str:
    parts = stack.split(",")
    return parts[0].strip() if parts else ""


def clone_family_for(family: str) -> tuple[str, bool]:
    key = family.strip().lower().removeprefix('"').removesuffix('"')
    key = key.removeprefix("'").removesuffix("'")
    mapped = _CLONE_OF.get(key)
    if mapped is not None:
        return mapped, False
    if any(word in key for word in ("mono", "monospace", "code", "console")):
        return "Cousine", True
    return _FALLBACK_CLONE, True


def measure_text_width(text: str, font: str) -> float:
    context = get_measure_context()
    context.font = font
    return context.measure_text(text).width


class FontMetrics:
    __slots__ = ("ascent", "descent", "gap")

    def __init__(self, ascent: float, descent: float, gap: float = 0.0) -> None:
        self.ascent = ascent
        self.descent = descent
        self.gap = gap


def font_metrics(font: str) -> FontMetrics:
    match = _SIZE_RE.search(font)
    size = float(match.group(1)) if match else 16.0
    family = font[font.index("px ") + 3 :].strip() if "px " in font else font
    resolved = clone_family_for(family)[0]
    ratio = _CLONE_METRICS.get(resolved, (0.9, 0.25))
    gap = _CLONE_LINE_GAP.get(resolved, 0.0) * size
    if resolved in _FULL_LINE_FAMILIES and size >= _FULL_LINE_MIN_PX:
        return FontMetrics(
            ratio[0] * size,
            ratio[1] * size,
            (_FULL_LINE_EM - ratio[0] - ratio[1]) * size,
        )
    return FontMetrics(
        math.floor(ratio[0] * size + 0.5),
        math.floor(ratio[1] * size + 0.5),
        gap,
    )
