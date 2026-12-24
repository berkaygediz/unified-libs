# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from __future__ import annotations

import unified_libs.ooxml as ooxml


def test_ooxml_public_exports_and_smoke() -> None:
    for name in ooxml.__all__:
        assert hasattr(ooxml, name), name
    assert ooxml.twips_to_px(1440) == 96
    assert ooxml.px_to_twips(96) == 1440
    assert ooxml.tag_of("<w:p/>") == "w:p"
    assert ooxml.order_children(["<w:jc/>", "<w:tabs/>"], ooxml.PPR_ORDER) == [
        "<w:tabs/>",
        "<w:jc/>",
    ]
    assert ooxml.theme_color(ooxml.EMPTY_THEME, "accent1") is None
    assert ooxml.font_table_xml().startswith('<?xml version="1.0"')
    assert ooxml.ODTTF_CONTENT_TYPE == (
        "application/vnd.openxmlformats-officedocument.obfuscatedFont"
    )


def test_ooxml_empty_shape_path_and_missing_sentinel_copy() -> None:
    import copy

    assert ooxml.ShapePath().segments == ()
    assert ooxml.PathClose().type == "close"
    assert copy.deepcopy(ooxml.MISSING) is ooxml.MISSING
