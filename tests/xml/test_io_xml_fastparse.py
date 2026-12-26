# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for the expat fast path in front of the owned strict reader.

The fast path must build exactly the tree the owned reader builds for a part it
accepts, and must decline (return ``None``) for every shape where the owned
reader is deliberately more tolerant, so ``parse_xml`` keeps its behaviour.
"""

from __future__ import annotations

from unified_libs.xml.fastparse import parse_with_expat
from unified_libs.xml.limits import MAX_ELEMENT_COUNT
from unified_libs.xml.model import XmlNode
from unified_libs.xml.reader import parse_strict


def owned_elements(text: str) -> list[XmlNode]:
    return [
        node
        for node in parse_strict(text)
        if isinstance(node, XmlNode) and node.tagName != "?xml"
    ]


def test_builds_the_same_tree_as_the_owned_reader_on_a_representative_part() -> None:
    text = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="urn:w"><w:body>'
        '<w:p w:rsidR="00A1" w:rsidRDefault="00A1"><w:r><w:t xml:space="preserve">'
        "Tom &amp; Jerry &#x41;</w:t></w:r></w:p>"
        '<w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:t>x</w:t></w:r>'
        "<w:r><w:t>y</w:t></w:r></w:p>"
        "</w:body></w:document>"
    )
    assert parse_with_expat(text) == owned_elements(text)


def test_keeps_text_split_at_element_boundaries() -> None:
    fast = parse_with_expat("<a><b>x</b>y<c/>tail</a>")
    assert fast == [
        XmlNode(
            "a",
            {},
            (XmlNode("b", {}, ("x",)), "y", XmlNode("c", {}, ()), "tail"),
        )
    ]


def test_merges_adjacent_character_data_into_one_child() -> None:
    # Expat hands out text in buffer-sized chunks; the tree must still hold one
    # string per contiguous run, which is what the owned reader produces.
    text = "<a>" + ("chunk " * 5000) + "</a>"
    fast = parse_with_expat(text)
    assert fast == owned_elements(text)
    root = fast[0]
    assert isinstance(root, XmlNode)
    assert len(root.children) == 1


def test_declines_parts_the_owned_reader_treats_specially() -> None:
    # A comment splits the text run; CDATA and processing instructions become
    # their own nodes. Expat would merge or drop them, so the owned reader runs.
    assert parse_with_expat("<a>x<!--note-->y</a>") is None
    assert parse_with_expat("<a><![CDATA[<z>&amp;]]></a>") is None
    assert parse_with_expat("<a/><?mso-application progid='Word.Document'?>") is None


def test_parses_a_chunk_of_sibling_elements_like_the_owned_reader() -> None:
    # The body importer hands the parser a chunk of several hundred sibling
    # blocks in one call, so several top-level elements are the normal case.
    text = (
        '<w:p xmlns:w="urn:w"><w:r><w:t>one</w:t></w:r></w:p>'
        '<w:p xmlns:w="urn:w"><w:r><w:t>two</w:t></w:r></w:p>'
        '<w:tbl xmlns:w="urn:w"/>'
    )
    fast = parse_with_expat(text)
    assert fast is not None
    assert [node.tagName for node in fast if isinstance(node, XmlNode)] == [
        "w:p",
        "w:p",
        "w:tbl",
    ]
    assert fast == owned_elements(text)


def test_declines_shapes_expat_rejects_but_the_owned_reader_accepts() -> None:
    assert parse_with_expat("<a>&unknown;</a>") is None
    assert parse_with_expat("<a standalone/>") is None


def test_declines_a_document_that_is_not_well_formed() -> None:
    assert parse_with_expat("<a></b>") is None
    assert parse_with_expat("<a") is None
    assert parse_with_expat('<!DOCTYPE html><a/>') is None


def test_skips_a_byte_order_mark_and_the_declaration() -> None:
    fast = parse_with_expat('\ufeff<?xml version="1.0"?><a b="1"/>')
    assert fast == [XmlNode("a", {"b": "1"}, ())]


def test_declines_xml_prefixed_targets_that_are_not_declarations() -> None:
    for source in (
        "<?xml-stylesheet type='text/xsl' href='a.xsl'?><a/>",
        "<?xmlfoo a=b?><a/>",
        "<?XML version='1.0'?><a/>",
    ):
        assert parse_with_expat(source) is None
        parsed = parse_strict(source)
        assert any(isinstance(n, XmlNode) and n.tagName != "?xml" for n in parsed)


def test_declaration_followed_by_whitespace_or_close_is_skipped() -> None:
    assert parse_with_expat('<?xml version="1.0"?><a/>') == [XmlNode("a", {}, ())]
    assert parse_with_expat("<?xml?><a/>") == [XmlNode("a", {}, ())]
    assert parse_with_expat("<?xml\nversion='1.0'?><a/>") == [XmlNode("a", {}, ())]


def test_declines_deep_trees_and_excessive_counts() -> None:
    assert MAX_ELEMENT_COUNT == 5_000_000
    assert parse_with_expat("<a>" * 1200 + "</a>" * 1200) is None
    assert parse_with_expat("<a/>" * 50, max_elements=50) is not None
    assert parse_with_expat("<a/>" * 51, max_elements=50) is None


def test_declines_invalid_declarations_before_they_can_be_skipped() -> None:
    assert parse_with_expat('<?xml version="1.0" \x01?><a/>') is None
    assert parse_with_expat('<?xml version="&#xD800;"?><a/>') is None
    assert parse_with_expat("<?xml version='1.0'") is None


def test_declines_entity_declarations_without_expanding_them() -> None:
    bomb = (
        '<!DOCTYPE a [<!ENTITY x "lol"><!ENTITY y "&x;&x;&x;&x;">]>'
        "<a>&y;</a>"
    )
    assert parse_with_expat(bomb) is None
