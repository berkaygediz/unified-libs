# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Matrix rows follow OOXML/WC-measured line leading instead of a fixed grid gap."""

import pytest

from unified_libs.math.layout.layout_math import MathLayoutCtx, MathStyle, layout_math_node
from unified_libs.math.layout.math_font import create_math_font
from unified_libs.math.math_ast import (
    MathFenced,
    MathFrac,
    MathIdent,
    MathMatrix,
    MathScript,
)


def _ctx(size_px: float) -> MathLayoutCtx:
    return MathLayoutCtx(
        create_math_font("STIX Two Math"),
        MathStyle(size_px, False, False, True),
    )


def _baseline(box, text: str) -> float:
    return next(glyph.y for glyph in box.glyphs if glyph.text == text) * 0.75


def _matrix(rows: list[list]) -> MathMatrix:
    return MathMatrix(tuple(tuple(row) for row in rows))


def test_matrix_row_leading_plain_rows_keep_normal_line_height() -> None:
    for size_pt, expected in ((10.0, 11.80), (16.0, 18.88)):
        ctx = _ctx(size_pt * 4 / 3)
        box = layout_math_node(
            _matrix(
                [
                    [MathIdent("a"), MathIdent("b")],
                    [MathIdent("c"), MathIdent("d")],
                    [MathIdent("e"), MathIdent("f")],
                ]
            ),
            ctx,
        )
        first = _baseline(box, "𝑎")
        second = _baseline(box, "𝑐")
        third = _baseline(box, "𝑒")
        assert second - first == pytest.approx(expected, abs=0.02)
        assert third - second == pytest.approx(expected, abs=0.02)


def test_matrix_row_leading_script_rows_do_not_add_a_grid_gap() -> None:
    ctx = _ctx(40 / 3)
    box = layout_math_node(
        _matrix(
            [
                [
                    MathScript(MathIdent("c"), None, MathIdent("0")),
                    MathScript(MathIdent("d"), None, MathIdent("0")),
                ],
                [
                    MathScript(MathIdent("c"), None, MathIdent("1")),
                    MathScript(MathIdent("d"), None, MathIdent("1")),
                ],
                [
                    MathScript(MathIdent("c"), None, MathIdent("n")),
                    MathScript(MathIdent("d"), None, MathIdent("n")),
                ],
            ]
        ),
        ctx,
    )
    baselines = sorted({glyph.y * 0.75 for glyph in box.glyphs if glyph.text == "𝑐"})
    assert baselines[1] - baselines[0] == pytest.approx(11.80, abs=0.02)
    assert baselines[2] - baselines[1] == pytest.approx(11.80, abs=0.02)


def test_matrix_row_leading_script_shift_is_scoped_to_matrix_cells() -> None:
    ctx = _ctx(40 / 3)
    matrix = layout_math_node(
        _matrix([[MathScript(MathIdent("c"), None, MathIdent("0"))]]), ctx
    )
    matrix_sub = next(glyph.y for glyph in matrix.glyphs if glyph.text == "0")
    matrix_base = next(glyph.y for glyph in matrix.glyphs if glyph.text == "𝑐")
    assert (matrix_sub - matrix_base) * 0.75 == pytest.approx(2.10, abs=0.02)

    inline = layout_math_node(MathScript(MathIdent("c"), None, MathIdent("0")), ctx)
    inline_sub = next(glyph.y for glyph in inline.glyphs if glyph.text == "0")
    inline_base = next(glyph.y for glyph in inline.glyphs if glyph.text == "𝑐")
    assert (inline_sub - inline_base) * 0.75 == pytest.approx(3.65, abs=0.02)


def test_matrix_row_leading_rule_rows_match_word_measured_pitch() -> None:
    ctx = _ctx(40 / 3)
    box = layout_math_node(
        _matrix(
            [
                [
                    MathFrac(MathIdent("a"), MathIdent("b")),
                    MathFrac(MathIdent("c"), MathIdent("d")),
                ],
                [
                    MathFrac(MathIdent("e"), MathIdent("f")),
                    MathFrac(MathIdent("g"), MathIdent("h")),
                ],
                [
                    MathFrac(MathIdent("i"), MathIdent("j")),
                    MathFrac(MathIdent("k"), MathIdent("l")),
                ],
            ]
        ),
        ctx,
    )
    first = _baseline(box, "𝑎")
    second = _baseline(box, "𝑒")
    third = _baseline(box, "𝑖")
    assert second - first == pytest.approx(17.63, abs=0.02)
    assert third - second == pytest.approx(20.70, abs=0.02)


def test_matrix_row_leading_mixed_rows_match_word_control() -> None:
    ctx = _ctx(40 / 3)
    box = layout_math_node(
        _matrix(
            [
                [MathIdent("a"), MathFrac(MathIdent("b"), MathIdent("c"))],
                [
                    MathScript(MathIdent("d"), None, MathIdent("0")),
                    MathFrac(MathIdent("e"), MathIdent("f")),
                ],
                [
                    MathFrac(MathIdent("g"), MathIdent("h")),
                    MathScript(MathIdent("i"), None, MathIdent("1")),
                ],
            ]
        ),
        ctx,
    )
    first = _baseline(box, "𝑎")
    second = _baseline(box, "𝑑")
    third = _baseline(box, "𝑖")
    assert second - first == pytest.approx(17.64, abs=0.02)
    assert third - second == pytest.approx(19.12, abs=0.02)


def test_matrix_row_leading_fenced_matrix_matches_plain_pitch() -> None:
    ctx = _ctx(40 / 3)
    matrix = _matrix(
        [
            [MathIdent("a"), MathIdent("b")],
            [MathIdent("c"), MathIdent("d")],
            [MathIdent("e"), MathIdent("f")],
        ]
    )
    box = layout_math_node(MathFenced("[", "]", matrix), ctx)
    first = _baseline(box, "𝑎")
    second = _baseline(box, "𝑐")
    third = _baseline(box, "𝑒")
    assert second - first == pytest.approx(11.80, abs=0.02)
    assert third - second == pytest.approx(11.80, abs=0.02)
