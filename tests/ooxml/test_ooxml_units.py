# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Conversion between OOXML units and layout pixels."""

from __future__ import annotations

import pytest

from unified_libs.ooxml.units import (
    TwipsBox,
    _round_half_up,
    emu_to_px,
    half_points_to_px,
    line_auto_to_multiplier,
    margin_twips_to_px,
    round2,
    round4,
    twips_to_px,
)


def test_converts_twips_to_px_96dpi() -> None:
    assert twips_to_px(1440) == 96  # 1 inch
    assert twips_to_px(720) == 48  # 0.5 inch
    assert twips_to_px(240) == 16  # 12pt


def test_converts_half_points_to_px() -> None:
    assert half_points_to_px(24) == 16  # 12pt
    assert half_points_to_px(22) == pytest.approx(14.6667, rel=0.0, abs=0.5 * 10**-3)


def test_converts_emu_to_px() -> None:
    assert emu_to_px(914400) == 96  # 1 inch


def test_converts_auto_line_spacing_to_a_multiplier() -> None:
    assert line_auto_to_multiplier(240) == 1
    assert line_auto_to_multiplier(360) == 1.5
    assert line_auto_to_multiplier(480) == 2


def test_rounds_to_2_decimals() -> None:
    assert round2(14.66666) == 14.67
    assert round2(96) == 96


def test_rounds_to_4_decimals() -> None:
    assert round4(0.123456) == 0.1235
    assert round4(0.5) == 0.5


def test_round_half_up_rounds_halves_upward() -> None:
    assert _round_half_up(0.5) == 1
    assert _round_half_up(1.5) == 2
    assert _round_half_up(2.5) == 3
    assert _round_half_up(-0.5) == 0
    assert _round_half_up(2.4999) == 2


def test_margin_twips_to_px_converts_every_edge() -> None:
    box = margin_twips_to_px(TwipsBox(top=1440, right=720, bottom=0, left=240))
    assert box == TwipsBox(top=96, right=48, bottom=0, left=16)


def test_margin_twips_to_px_rounds_each_edge_to_two_decimals() -> None:
    box = margin_twips_to_px(TwipsBox(top=1, right=2, bottom=3, left=4))
    assert box == TwipsBox(top=0.07, right=0.13, bottom=0.2, left=0.27)
