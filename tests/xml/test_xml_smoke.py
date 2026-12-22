# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from unified_libs.xml import (
    XmlNode,
    el,
    escape_text,
    parse_strict,
    parse_with_expat,
    stringify_verbatim,
    xml_value_text,
)


def test_strict_parse_and_write() -> None:
    nodes = parse_strict("<p a='1'>hello &amp; world</p>")
    assert len(nodes) == 1
    node = nodes[0]
    assert isinstance(node, XmlNode) and node.tagName == "p"
    assert nodes == parse_with_expat("<p a='1'>hello &amp; world</p>")
    assert "hello &amp; world" in stringify_verbatim(nodes)
    assert escape_text("a < b") == "a &lt; b"
    assert xml_value_text(True) == "true"
    assert el("w:p", {"id": 1}, "x") == '<w:p id="1">x</w:p>'
