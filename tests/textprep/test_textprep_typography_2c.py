# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for Word 2024 line-break exceptions and Arabic cross-run joining helpers."""

from __future__ import annotations

from unified_libs.textprep import (
    ZWJ,
    AnalysisProfile,
    PrepareOptions,
    analyze_text,
    arabic_joining_type,
    arabic_run_join_flags,
    bridge_arabic_runs,
    deterministic_context,
    joins_with_following,
    joins_with_preceding,
    layout_with_lines,
    prepare_with_segments,
    set_measure_context,
)


def test_word_line_break_exceptions_slash_hyphen_digit_and_guillemets() -> None:
    profile = AnalysisProfile(
        carry_cjk_after_closing_quote=False,
        break_keep_all_after_punctuation=False,
        word_line_break_exceptions=True,
    )

    # Break after '/' in prose paths, but keep URLs and numeric fractions intact.
    path_analysis = analyze_text("alpha/beta/gamma", profile, "pre-wrap")
    assert path_analysis.texts == ("alpha/", "beta/", "gamma")

    url_analysis = analyze_text("https://example.com/a", profile, "pre-wrap")
    assert "https://example.com/" in url_analysis.texts

    frac_analysis = analyze_text("1/2", profile, "pre-wrap")
    assert frac_analysis.texts == ("1/2",)

    # Negative number keeps '-' glued to the following digit.
    neg_analysis = analyze_text("value -12345 degrees", profile, "pre-wrap")
    assert "-12345" in neg_analysis.texts

    # Guillemets with French spacing never orphan '«' at line end or '»' at line start.
    guil = analyze_text("« bonjour monde »", profile, "pre-wrap")
    assert guil.texts[0] == "« bonjour"
    assert guil.texts[-1] == "monde »"


def test_trailing_preserved_spaces_hang_without_overflowing_line() -> None:
    set_measure_context(deterministic_context())
    prepared = prepare_with_segments(
        "Alpha     Beta",
        "14px Arimo",
        PrepareOptions(white_space="pre-wrap", hang_preserved_space_paint=True),
    )
    # 5 letters * 7px = 35px; 5 trailing spaces would be +35px = 70px if not hanging.
    # At max_width=40px, "Alpha" fits on line 1 with trailing spaces hanging and "Beta" on line 2.
    res = layout_with_lines(prepared, 40.0, 20.0)
    assert len(res.lines) == 2
    assert res.lines[0].text.strip() == "Alpha"
    assert res.lines[1].text.strip() == "Beta"


def test_arabic_cross_run_joining_detection_and_zwj_bridging() -> None:
    # Seen (س) and Lam (ل) are dual-joining; Alef (ا) and Reh (ر) are right-joining.
    assert arabic_joining_type("س") == "D"
    assert arabic_joining_type("ل") == "D"
    assert arabic_joining_type("ا") == "R"
    assert arabic_joining_type("ر") == "R"
    assert arabic_joining_type("\u0640") == "C"  # Tatweel
    assert arabic_joining_type("\u064E") == "T"  # Fatha (transparent)
    assert arabic_joining_type("A") == "U"

    # "سلام" split into "سل" + "ام": Lam joins forward, Alef joins backward -> bridged!
    assert joins_with_following("سل") is True
    assert joins_with_preceding("ام") is True
    assert arabic_run_join_flags(["سل", "ام"]) == ((False, True), (True, False))
    assert bridge_arabic_runs(["سل", "ام"]) == (f"سل{ZWJ}", f"{ZWJ}ام")

    # Diacritic (Fatha) is transparent across the boundary.
    assert bridge_arabic_runs(["سل\u064E", "\u064Eام"]) == (f"سل\u064E{ZWJ}", f"{ZWJ}\u064Eام")

    # "درس" split into "در" + "س": Reh (ر) is right-joining -> does NOT join forward!
    assert arabic_run_join_flags(["در", "س"]) == ((False, False), (False, False))
    assert bridge_arabic_runs(["در", "س"]) == ("در", "س")

    # Non-Arabic Latin runs remain untouched.
    assert bridge_arabic_runs(["Hel", "lo"]) == ("Hel", "lo")
