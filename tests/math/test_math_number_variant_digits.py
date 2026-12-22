# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Math number styles select Unicode mathematical digit glyphs."""

import pytest

from unified_libs.math.layout.layout_math import layout_math_node
from unified_libs.math.layout.math_alpha import styled_math_number
from unified_libs.math.math_ast import MathNumber

from .test_layout_math import _CTX


@pytest.mark.parametrize(
    ("variant", "base"),
    [
        ("bold", 0x1D7CE),
        ("bold-italic", 0x1D7CE),
        ("double-struck", 0x1D7D8),
        ("sans-serif", 0x1D7E2),
        ("sans-serif-italic", 0x1D7E2),
        ("bold-sans-serif", 0x1D7EC),
        ("sans-serif-bold-italic", 0x1D7EC),
        ("monospace", 0x1D7F6),
    ],
)
def test_math_number_variant_digits(variant, base) -> None:
    expected = chr(base + 1) + chr(base + 2) + "." + chr(base + 3)
    assert styled_math_number("12.3", variant) == expected
    box = layout_math_node(MathNumber(text="12.3", variant=variant), _CTX)
    assert "".join(g.text for g in box.glyphs) == expected


def test_math_number_variant_digits_fallback() -> None:
    assert styled_math_number("12.3", None) == "12.3"
    assert styled_math_number("12.3", "italic") == "12.3"
