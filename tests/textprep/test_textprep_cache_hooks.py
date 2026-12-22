# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from unified_libs.textprep import clear_cache, set_measure_context
from unified_libs.textprep.rich_inline import (
    RichInlineItem,
    _collapsed_space_width_cache,
    prepare_rich_inline,
)


def test_textprep_clear_cache_clears_rich_inline_memo() -> None:
    set_measure_context(None)
    clear_cache()
    prepare_rich_inline([RichInlineItem(text=" A", font="16px sans-serif")])
    assert _collapsed_space_width_cache
    clear_cache()
    assert not _collapsed_space_width_cache
