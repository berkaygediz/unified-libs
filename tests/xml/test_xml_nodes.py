# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for the generic node query helpers in ``unified_libs.xml.nodes``."""

from __future__ import annotations

from unified_libs.xml import el as writer_el
from unified_libs.xml import nodes
from unified_libs.xml.model import XmlNode
from unified_libs.xml.nodes import (
    attr,
    children,
    el,
    els,
    find_deep,
    index_children,
    num_attr,
    on_off,
    parse_number,
    root_el,
    text_of,
    val,
)


def node(
    tag: str,
    attributes: dict[str, str] | None = None,
    children_: tuple[XmlNode | str, ...] = (),
) -> XmlNode:
    return XmlNode(tag, attributes or {}, children_)


def test_package_exports_nodes_without_shadowing_the_writer_el() -> None:
    assert nodes.el is el
    assert writer_el("w:p") == "<w:p/>"
    assert el(node("w:p"), "w:p") is None


def test_root_el_finds_the_first_matching_top_level_node() -> None:
    first = node("w:document")
    other = node("w:document")
    assert root_el([node("w:body"), first, other], "w:document") is first
    assert root_el([node("w:body")], "w:document") is None
    assert root_el([], "w:document") is None


def test_children_drops_text_nodes_and_keeps_order() -> None:
    first = node("w:r")
    second = node("w:r", {"w:val": "1"})
    parent = node("w:p", {}, ("text", first, "more text", second))
    assert children(parent) == (first, second)
    assert children(node("w:p")) == ()


def test_el_returns_the_first_matching_child_or_none() -> None:
    first = node("w:r")
    second = node("w:r")
    parent = node("w:p", {}, ("text", node("w:pPr"), first, second))
    assert el(parent, "w:r") is first
    assert el(parent, "w:pPr") is not None
    assert el(parent, "w:missing") is None
    assert el(node("w:p"), "w:r") is None


def test_els_returns_all_matching_children_in_order() -> None:
    first = node("w:r")
    second = node("w:r", {"w:val": "2"})
    parent = node("w:p", {}, (first, "text", node("w:pPr"), second))
    assert els(parent, "w:r") == (first, second)
    assert els(parent, "w:missing") == ()


def test_index_children_keeps_the_first_occurrence_of_each_tag() -> None:
    first = node("w:b")
    second = node("w:b")
    italic = node("w:i")
    bag = index_children(node("w:rPr", {}, ("text", first, second, italic)))
    assert bag == {"w:b": first, "w:i": italic}
    assert bag["w:b"] is first


def test_attr_distinguishes_absent_empty_and_present_values() -> None:
    item = node("w:jc", {"w:val": "center", "w:empty": ""})
    assert attr(item, "w:val") == "center"
    assert attr(item, "w:empty") == ""
    assert attr(item, "w:missing") is None
    weird = XmlNode("w:x", {"w:none": None}, ())  # type: ignore[dict-item]
    assert attr(weird, "w:none") == ""


def test_deep_trees_update_find_deep_iteratively() -> None:
    target = node("a:blip", {"r:embed": "rId1"})
    deep = target
    for _ in range(1500):
        deep = node("w:level", {}, (deep,))
    root = node("w:p", {}, (node("w:r"), deep))
    assert find_deep(root, "a:blip") is target
    assert find_deep(root, "a:missing") is None


def test_find_deep_searches_depth_first_and_skips_text() -> None:
    target = node("a:blip", {"r:embed": "rId1"})
    graphic = node("a:graphic", {}, (target,))
    deep = node("w:drawing", {}, ("text", node("wp:inline", {}, (graphic,))))
    root = node("w:p", {}, (deep, node("a:blip")))
    assert find_deep(root, "a:blip") is target
    assert find_deep(root, "a:missing") is None
    assert find_deep(node("w:p"), "a:blip") is None


def test_text_of_concatenates_only_direct_text_children() -> None:
    parent = node("w:t", {}, ("a", node("w:r", {}, ("nested",)), "b", "c"))
    assert text_of(parent) == "abc"
    assert text_of(node("w:t")) == ""
    many = node("w:t", {}, tuple(str(i % 10) for i in range(500)))
    assert text_of(many) == "".join(str(i % 10) for i in range(500))


def test_val_reads_w_val_from_the_named_child() -> None:
    parent = node(
        "w:pPr",
        {},
        (node("w:jc", {"w:val": "center"}), node("w:b", {"w:val": ""})),
    )
    assert val(parent, "w:jc") == "center"
    assert val(parent, "w:b") == ""
    assert val(parent, "w:missing") is None
    assert val(node("w:pPr"), "w:jc") is None


def test_on_off_handles_valueless_and_valued_flags() -> None:
    assert on_off(None) is None
    assert on_off(node("w:b")) is True
    assert on_off(node("w:b", {"w:val": "1"})) is True
    assert on_off(node("w:b", {"w:val": "true"})) is True
    assert on_off(node("w:b", {"w:val": ""})) is True
    assert on_off(node("w:b", {"w:val": "False"})) is True
    for off in ("0", "false", "none", "off"):
        assert on_off(node("w:b", {"w:val": off})) is False


def test_parse_number_accepts_decimal_and_prefixed_numbers() -> None:
    assert parse_number("") == 0.0
    assert parse_number(" \t\n\r ") == 0.0
    assert parse_number("\u00a0 12 \u00a0") == 12.0
    assert parse_number("42") == 42.0
    assert parse_number(" -3.5 ") == -3.5
    assert parse_number("1e3") == 1000.0
    assert parse_number("0x10") == 16.0
    assert parse_number("0XFF") == 255.0
    assert parse_number("0b101") == 5.0
    assert parse_number("0B11") == 3.0
    assert parse_number("0o17") == 15.0
    assert parse_number("0O10") == 8.0


def test_parse_number_rejects_invalid_and_non_finite_values() -> None:
    for raw in (
        "abc",
        "0x",
        "0xGG",
        "0b102",
        "0o18",
        "+0x10",
        "-0x10",
        "1_000",
        "١٢",
        "nan",
        "NaN",
        "inf",
        "-inf",
        "Infinity",
    ):
        assert parse_number(raw) is None, raw


def test_parse_number_returns_none_for_huge_prefixed_numbers() -> None:
    for raw in (
        "0x" + "f" * 300,
        "0X" + "F" * 300,
        "0b" + "1" * 1100,
        "0o" + "7" * 400,
    ):
        assert parse_number(raw) is None, raw[:12]
    assert parse_number("0x" + "0" * 300 + "10") == 16.0
    assert parse_number("0b" + "0" * 1100 + "101") == 5.0
    assert parse_number("0o" + "0" * 400 + "17") == 15.0


def test_private_parse_number_alias_matches_public_helper() -> None:
    assert nodes._parse_number is parse_number


def test_num_attr_handles_missing_nodes_attributes_and_values() -> None:
    assert num_attr(None, "w:val") is None
    assert num_attr(node("w:sz"), "w:val") is None
    assert num_attr(node("w:sz", {"w:val": "24"}), "w:val") == 24.0
    assert num_attr(node("w:sz", {"w:val": ""}), "w:val") == 0.0
    assert num_attr(node("w:sz", {"w:val": "0x18"}), "w:val") == 24.0
    assert num_attr(node("w:sz", {"w:val": "nan"}), "w:val") is None
    assert num_attr(node("w:sz", {"w:val": "abc"}), "w:val") is None
