# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Roundtrip and malformed-input tests for the owned XML core."""

from __future__ import annotations

import pytest

from unified_libs.xml import XmlNode, parse_strict, stringify_verbatim
from unified_libs.xml.reader import XmlError


@pytest.mark.parametrize(
    ("source", "tag", "attrs"),
    [
        (
            "<?xml-stylesheet type='text/xsl' href='style.xsl'?>",
            "?xml-stylesheet",
            {"type": "text/xsl", "href": "style.xsl"},
        ),
        ("<?xmlfoo a=b?>", "?xmlfoo", {"a": "b"}),
        ("<?XML version='1.0'?>", "?XML", {"version": "1.0"}),
    ],
)
def test_xml_prefixed_targets_that_are_not_declarations_parse_as_pis(
    source: str, tag: str, attrs: dict[str, str]
) -> None:
    parsed = parse_strict(source)
    assert len(parsed) == 1
    node = parsed[0]
    assert isinstance(node, XmlNode)
    assert node.tagName == tag
    assert node.attributes == attrs
    assert node.children == ()


def test_declaration_detection_accepts_whitespace_and_immediate_close() -> None:
    for source in (
        "<?xml version='1.0'?><a/>",
        "<?xml\tversion='1.0'?><a/>",
        "<?xml\nversion='1.0'?><a/>",
        "<?xml?><a/>",
    ):
        parsed = parse_strict(source)
        decl = parsed[0]
        assert isinstance(decl, XmlNode)
        assert decl.tagName == "?xml"
        assert isinstance(parsed[1], XmlNode)
        assert parsed[1].tagName == "a"


def test_empty_processing_instruction_roundtrips_without_extra_question_mark() -> None:
    parsed = parse_strict("<?pi?>")
    assert parsed == [XmlNode("?pi", {}, ())]
    emitted = stringify_verbatim(parsed)
    assert emitted == "<?pi?>"
    assert parse_strict(emitted) == parsed


def test_pi_text_and_unquoted_attributes_do_not_corrupt_names_or_content() -> None:
    text = parse_strict("<?pi hello world?>")[0]
    assert isinstance(text, XmlNode)
    assert text.tagName == "?pi"
    assert text.attributes == {}
    assert text.children == ("hello world",)
    assert stringify_verbatim(text) == "<?pi hello world?>"

    unquoted = parse_strict("<?pi key=value?>")[0]
    assert isinstance(unquoted, XmlNode)
    assert unquoted.attributes == {"key": "value"}
    assert unquoted.children == ()
    assert stringify_verbatim(unquoted) == '<?pi key="value"?>'

    mixed = parse_strict("<?pi key=value tail?>")[0]
    assert isinstance(mixed, XmlNode)
    assert mixed.attributes == {"key": "value"}
    assert mixed.children == ("tail",)
    assert stringify_verbatim(mixed) == '<?pi key="value" tail?>'
    assert parse_strict(stringify_verbatim(mixed)) == [mixed]


def test_pi_and_declaration_content_roundtrips_stably() -> None:
    parsed = parse_strict('<?xml version="1.0"?><?pi key="value" tail?><a b="1"/>')
    emitted = stringify_verbatim(parsed)
    assert parse_strict(emitted) == parsed
    assert "??" not in emitted


def test_comment_is_dropped_and_surrounding_text_roundtrips_as_escaped_text() -> None:
    parsed = parse_strict("<a>x<!--note-->y</a>")
    assert parsed == [XmlNode("a", {}, ("x", "y"))]
    emitted = stringify_verbatim(parsed)
    assert emitted == "<a>xy</a>"
    assert parse_strict(emitted) == [XmlNode("a", {}, ("xy",))]


def test_top_level_cdata_roundtrips_through_escaped_text() -> None:
    parsed = parse_strict("<![CDATA[top < & >]]><a/>")
    assert parsed[0] == "top < & >"
    emitted = stringify_verbatim(parsed)
    assert emitted == "top &lt; &amp; &gt;<a></a>"
    assert parse_strict(emitted) == parsed


@pytest.mark.parametrize(
    "source",
    [
        "</a>",
        "<a></a></b>",
        "<!ENTITY x 'y'>",
        "<a><!ENTITY x 'y'></a>",
        "<!DOCTYPE a><a/>",
        "<a><!DOCTYPE a></a>",
        "<1a/>",
        "<-a/>",
        "< a/>",
        "<>",
        "<?1pi?>",
        "<a x=1/>",
        "<a x='1/>",
        '<a x="1/>',
        "<?pi data",
        "<?xml version='1.0'",
        "<?xml",
    ],
)
def test_malformed_markup_raises_xml_error(source: str) -> None:
    with pytest.raises(XmlError):
        parse_strict(source)
