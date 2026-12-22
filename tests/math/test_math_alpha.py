# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for ``unified_libs.math.layout.math_alpha`` - Mathematical Alphanumeric remapping.

single upright math font render true italic/bold/blackboard/script glyphs.
Translated case-for-case (8 tests); the astral expectations are written as
``chr()`` escapes so the source stays pure ASCII."""

from __future__ import annotations

from unified_libs.math.layout.math_alpha import (
    styled_math_code_point,
    styled_math_identifier,
    styled_math_text,
)


def _mi(ch: str) -> str:
    """Mi."""
    return styled_math_text(ch, None)


class TestStyledMathText:

    def test_maps_ascii_letters_to_math_italic_by_default(self) -> None:
        assert _mi("x") == chr(0x1D465)  # 𝑥
        assert _mi("A") == chr(0x1D434)  # 𝐴

    def test_applies_the_italic_h_planck_constant_exception(self) -> None:
        assert _mi("h") == "ℎ"  # ℎ

    def test_maps_bold_and_bold_italic(self) -> None:
        assert styled_math_text("A", "bold") == chr(0x1D400)
        assert styled_math_text("a", "bold-italic") == chr(0x1D482)

    def test_uses_letterlike_holes_for_blackboard_letters(self) -> None:
        assert styled_math_text("R", "double-struck") == "ℝ"  # ℝ
        assert styled_math_text("D", "double-struck") == chr(0x1D53B)  # contiguous

    def test_keeps_normal_variant_ascii_upright(self) -> None:
        assert styled_math_text("x", "normal") == "x"

    def test_leaves_multi_character_identifiers_unchanged(self) -> None:
        assert styled_math_text("sin", None) == "sin"
        assert styled_math_text("log", "bold") == "log"

    def test_maps_greek_to_math_italic_greek(self) -> None:
        assert styled_math_text("α", None) == chr(0x1D6FC)  # 𝛼

    def test_passes_operators_and_digits_through(self) -> None:
        assert styled_math_text("+", None) == "+"
        assert styled_math_text("2", None) == "2"


def test_code_point_entry_point_matches_text() -> None:
    """``styledMathCodePoint`` is the single-char engine behind ``styledMathText``."""
    assert chr(styled_math_code_point("R", "double-struck")) == "ℝ"
    # Unmapped/non-letters return their own code point.
    assert styled_math_code_point("≥", "bold") == ord("≥")
    assert styled_math_code_point("", None) == 0


def test_identifier_maps_every_character_to_the_math_alphabet() -> None:
    assert styled_math_identifier("MT", None) == chr(0x1D440) + chr(0x1D447)
    assert styled_math_identifier("MR", None) == chr(0x1D440) + chr(0x1D445)
    assert styled_math_identifier("s", None) == chr(0x1D460)


def test_identifier_paints_a_hyphen_as_the_math_minus() -> None:
    assert styled_math_identifier("1-s", None) == "1\u2212" + chr(0x1D460)


def test_identifier_keeps_the_normal_variant_upright() -> None:
    assert styled_math_identifier("sin", "normal") == "sin"
