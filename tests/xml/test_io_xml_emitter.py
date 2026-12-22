# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Byte-level serialization tests for the owned XML core."""

from __future__ import annotations

from collections.abc import Sequence

from unified_libs.xml.emitter import stringify_verbatim
from unified_libs.xml.model import XmlNode


def node(
    tag: str,
    attributes: dict[str, str] | None = None,
    children: Sequence[XmlNode | str] = (),
) -> XmlNode:
    return XmlNode(tag, attributes or {}, tuple(children))


def test_text_children_keep_edge_whitespace() -> None:
    tree = node("w:t", {"xml:space": "preserve"}, ("  alpha  ",))
    assert stringify_verbatim(tree) == '<w:t xml:space="preserve">  alpha  </w:t>'


def test_whitespace_only_text_children_are_kept() -> None:
    tree = node("w:p", {}, ("   ", node("w:r", {}, ("x",)), "\n  "))
    assert stringify_verbatim(tree) == "<w:p>   <w:r>x</w:r>\n  </w:p>"


def test_attribute_values_keep_edge_whitespace() -> None:
    tree = node("w:ins", {"w:author": " Ada & Co ", "w:id": "7"})
    assert stringify_verbatim(tree) == '<w:ins w:author=" Ada &amp; Co " w:id="7"></w:ins>'


def test_attribute_with_double_quote_is_encoded_not_requoted() -> None:
    tree = node("w:x", {"w:quote": 'a "quoted" value'})
    assert stringify_verbatim(tree) == '<w:x w:quote="a &quot;quoted&quot; value"></w:x>'


def test_empty_attribute_value_stays_double_quoted() -> None:
    tree = node("w:x", {"w:empty": ""})
    assert stringify_verbatim(tree) == '<w:x w:empty=""></w:x>'


def test_attribute_ampersand_is_encoded_once() -> None:
    tree = node("w:x", {"w:author": "Ada & Co"})
    assert stringify_verbatim(tree) == '<w:x w:author="Ada &amp; Co"></w:x>'


def test_unknown_entity_reference_is_reencoded_as_ampersand_entity() -> None:
    tree = node("w:x", {"w:unknown": "&unknown;"})
    assert stringify_verbatim(tree) == '<w:x w:unknown="&amp;unknown;"></w:x>'


def test_processing_instruction_content_is_untouched() -> None:
    tree = node(
        "?xml",
        {"version": "1.0", "encoding": "UTF-8", "standalone": "yes"},
        ("  spaced content  ",),
    )
    assert (
        stringify_verbatim(tree)
        == '<?xml version="1.0" encoding="UTF-8" standalone="yes"   spaced content  ?>'
    )


def test_comment_nodes_are_dropped() -> None:
    tree = node("w:p", {}, (node("!--", {}, ("note",)), node("w:r", {}, ("x",))))
    assert stringify_verbatim(tree) == "<w:p><w:r>x</w:r></w:p>"


def test_bare_declaration_serializes_as_xml_prolog() -> None:
    tree = node("?xml", {"version": "1.0"}, ())
    assert stringify_verbatim(tree) == '<?xml version="1.0"?>'
