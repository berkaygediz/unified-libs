# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Equation box/font caches follow measurement-context changes."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from unified_libs.math._measure import set_measure_context
from unified_libs.math.layout import equation_layout
from unified_libs.math.layout.equation_layout import equation_box
from unified_libs.math.math_ast import MathEquation, MathIdent, MathRow


class _Metrics:
    __slots__ = ("width", "font_bounding_box_ascent", "font_bounding_box_descent")

    def __init__(self, width: float, scale: float) -> None:
        self.width = width
        self.font_bounding_box_ascent = scale * 0.8
        self.font_bounding_box_descent = scale * 0.2


class _ScaledContext:
    def __init__(self, scale: float) -> None:
        self.scale = scale
        self.font = "16px sans-serif"

    def measure_text(self, text: str) -> _Metrics:
        return _Metrics(len(text) * self.scale, self.scale)


@pytest.fixture(autouse=True)
def _restore_measure_context() -> Iterator[None]:
    set_measure_context(None)
    try:
        yield
    finally:
        set_measure_context(None)


def test_equation_box_tracks_measurement_context_scale_changes() -> None:
    eq = MathEquation(root=MathRow(children=(MathIdent(text="x"),)), display=False)

    first_context = _ScaledContext(scale=4.0)
    set_measure_context(first_context)
    first = equation_box(eq, "serif", 20.0)
    assert equation_box(eq, "serif", 20.0) is first  # cache hit under same context

    second_context = _ScaledContext(scale=12.0)
    set_measure_context(second_context)
    second = equation_box(eq, "serif", 20.0)
    assert second is not first
    assert second.width == pytest.approx(first.width * 3.0)
    assert equation_layout._BOX_CACHE  # repopulated for the new context

    # Mutating the context object in place also changes the cache key.
    second_context.scale = 16.0
    fourth = equation_box(eq, "serif", 20.0)
    assert fourth is not second
    assert fourth.width == pytest.approx(first.width * 4.0)

    # Re-installing the same mutated context also invalidates via the setter.
    set_measure_context(second_context)
    fifth = equation_box(eq, "serif", 20.0)
    assert fifth is not fourth
    assert fifth.width == pytest.approx(first.width * 4.0)


def test_set_measure_context_clears_font_and_box_caches() -> None:
    eq = MathEquation(root=MathRow(children=(MathIdent(text="x"),)), display=False)
    set_measure_context(_ScaledContext(scale=5.0))
    equation_box(eq, "serif", 18.0)
    assert equation_layout._BOX_CACHE
    assert equation_layout._FONT_CACHE

    set_measure_context(_ScaledContext(scale=7.0))
    assert not equation_layout._BOX_CACHE
    assert not equation_layout._FONT_CACHE
