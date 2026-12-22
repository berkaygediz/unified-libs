# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from unified_libs.hyphenation import (
    MIN_LEFT,
    MIN_RIGHT,
    SOFT_HYPHEN,
    break_positions,
    hyphenate_text,
    table_word_count,
)


def test_hyphenation_public_behavior() -> None:
    assert table_word_count() == 158713
    assert break_positions("position") == (4,)
    assert break_positions("zzqxjv") == ()
    assert hyphenate_text("no anchor position.") == f"no anchor posi{SOFT_HYPHEN}tion."
    assert MIN_LEFT == 3 and MIN_RIGHT == 3
