# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for strict OOXML child order helpers."""

from __future__ import annotations

from unified_libs.ooxml.schema_order import (
    PPR_ORDER,
    RPR_ORDER,
    SECTPR_ORDER,
    TCPR_ORDER,
    order_children,
    tag_of,
)


def test_tag_of_reads_only_the_leading_qualified_tag() -> None:
    assert tag_of('<w:spacing w:val="20"/>') == "w:spacing"
    assert tag_of("<w15:docId/>") == "w15:docId"
    assert tag_of("<w:p><w:r/></w:p>") == "w:p"
    assert tag_of("<unqualified/>") == ""
    assert tag_of("not xml") == ""
    assert tag_of("") == ""


def test_schema_order_tables_are_non_empty_tuples() -> None:
    assert PPR_ORDER[0] == "w:pStyle"
    assert RPR_ORDER[0] == "w:rStyle"
    assert TCPR_ORDER[0] == "w:cnfStyle"
    assert SECTPR_ORDER[0] == "w:headerReference"
    assert SECTPR_ORDER[-1] == "w:sectPrChange"


def test_stably_reorders_to_the_given_schema_order() -> None:
    # tabs(11) < bidi(19) < spacing(22) < jc(27): pushed out of order, sorted in.
    sorted_tags = order_children(["<w:jc/>", "<w:spacing/>", "<w:tabs/>", "<w:bidi/>"], PPR_ORDER)
    assert sorted_tags == ["<w:tabs/>", "<w:bidi/>", "<w:spacing/>", "<w:jc/>"]


def test_keeps_equal_rank_elements_in_insertion_order_stable() -> None:
    a = '<w:headerReference w:type="default"/>'
    b = '<w:headerReference w:type="first"/>'
    assert order_children([b, a], SECTPR_ORDER) == [b, a]


def test_sorts_unrecognized_tags_to_the_end_preserving_order() -> None:
    assert order_children(["<w:zzz/>", "<w:jc/>", "<w:aaa/>"], PPR_ORDER) == [
        "<w:jc/>",
        "<w:zzz/>",
        "<w:aaa/>",
    ]


def test_empty_input_returns_empty_list() -> None:
    assert order_children([], PPR_ORDER) == []


def test_tag_of_ignores_leading_whitespace_and_accepts_xml_name_punctuation() -> None:
    assert tag_of(' \n\t<w:jc w:val="center"/>') == "w:jc"
    assert tag_of("<w:foo-bar.baz/>") == "w:foo-bar.baz"
    assert tag_of("</w:jc>") == ""


def test_order_children_caches_rank_map_per_order_tuple() -> None:
    from unified_libs.ooxml import schema_order

    order = ("w:tabs", "w:jc")
    schema_order._RANK_CACHE.pop(order, None)
    assert order_children(["<w:jc/>", "<w:tabs/>"], order) == ["<w:tabs/>", "<w:jc/>"]
    cached = schema_order._RANK_CACHE[order]
    assert cached == {"w:tabs": 0, "w:jc": 1}
    assert order_children(["<w:jc/>", "<w:tabs/>"], order) == ["<w:tabs/>", "<w:jc/>"]
    assert schema_order._RANK_CACHE[order] is cached
    # A mutable sequence works too and is snapshot as a tuple key.
    mutable = ["w:jc", "w:tabs"]
    assert order_children(["<w:tabs/>", "<w:jc/>"], mutable) == ["<w:jc/>", "<w:tabs/>"]
    assert tuple(mutable) in schema_order._RANK_CACHE
