# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from unified_libs.textprep import (
    AnalysisProfile,
    PrepareOptions,
    analyze_text,
    compute_segment_levels,
    layout,
    layout_with_lines,
    prepare,
    prepare_with_segments,
    set_measure_context,
)


def test_textprep_public_behavior() -> None:
    set_measure_context(None)
    prepared = prepare("hello world", "16px sans-serif")
    assert layout(prepared, 100.0, 12.5).line_count == 1
    rich = prepare_with_segments("hello world", "16px sans-serif", PrepareOptions(letter_spacing=0))
    assert rich.segments == ["hello", " ", "world"]
    result = analyze_text("hello world", AnalysisProfile(False, True))
    assert result.texts == ("hello", " ", "world")
    assert layout_with_lines(rich, 40.0, 12.5).line_count == 2
    assert compute_segment_levels("שלום", [0, 1, 2, 3]) == [1, 1, 1, 1]
