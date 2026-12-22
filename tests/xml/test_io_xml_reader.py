# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Strict-reader tests for the owned XML core."""

from __future__ import annotations

import pytest

from unified_libs.xml import reader as reader_module
from unified_libs.xml.model import XmlNode
from unified_libs.xml.reader import XmlError, parse_strict


def parse_one(text: str) -> XmlNode:
    out = [n for n in parse_strict(text) if isinstance(n, XmlNode)]
    assert len(out) == 1
    return out[0]


def names(text: str) -> list[str]:
    return [n.tagName for n in parse_strict(text) if isinstance(n, XmlNode)]


def test_declaration_preserved_in_order() -> None:
    out = parse_strict('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><a/>')
    decl = out[0]
    assert isinstance(decl, XmlNode)
    assert decl.tagName == "?xml"
    assert list(decl.attributes.items()) == [
        ("version", "1.0"),
        ("encoding", "UTF-8"),
        ("standalone", "yes"),
    ]
    assert out[1] == XmlNode("a", {}, ())


def test_empty_attribute_value_is_empty_string() -> None:
    assert parse_one('<a empty=""/>').attributes == {"empty": ""}


def test_valueless_attribute_becomes_empty_string() -> None:
    assert parse_one("<a standalone/>").attributes == {"standalone": ""}


def test_unknown_entities_in_text_stay_verbatim() -> None:
    node = parse_one("<a>&unknown;</a>")
    assert node.children == ("&unknown;",)


def test_unknown_entities_in_attributes_stay_verbatim() -> None:
    node = parse_one('<a w:x="&unknown;"/>')
    assert node.attributes == {"w:x": "&unknown;"}


def test_text_without_a_character_reference_skips_entity_decoding(monkeypatch) -> None:
    """The ``&`` pre-check is a fast path, so decoding must not run without one.

    Every text run and attribute value of a ``.docx`` part crosses the reader,
    and almost none of them carries a reference; the guard exists only to skip
    that work, so the parsed result is unchanged either way.
    """

    def reject(raw: str) -> str:
        raise AssertionError(f"decoded {raw!r} although it holds no reference")

    monkeypatch.setattr(reader_module, "decode_entities", reject)
    node = parse_one('<a plain="value">body text</a>')
    assert node.attributes == {"plain": "value"}
    assert node.children == ("body text",)
    pi = parse_one('<?target key="value"?>')
    assert pi.attributes == {"key": "value"}


def test_numeric_reference_decodes() -> None:
    node = parse_one("<a>&#x41;&#66;&#x1F600;</a>")
    assert node.children == ("AB\U0001F600",)


def test_numeric_reference_outside_char_set_is_rejected() -> None:
    with pytest.raises(XmlError):
        parse_strict("<a>&#xD800;</a>")
    with pytest.raises(XmlError):
        parse_strict("<a>&#xFFFF;</a>")


def test_cdata_is_verbatim() -> None:
    node = parse_one("<a><![CDATA[<z>&amp;]]></a>")
    assert node.children == ("<z>&amp;",)


def test_empty_cdata_is_kept() -> None:
    node = parse_one("<a><![CDATA[]]></a>")
    assert node.children == ("",)


def test_comment_is_dropped_and_text_splits() -> None:
    node = parse_one("<a>x<!--note-->y</a>")
    assert node.children == ("x", "y")


def test_comment_inside_element_is_dropped_at_depth() -> None:
    node = parse_one("<a><b>x<!--keep--></b></a>")
    assert node.children == (XmlNode("b", {}, ("x",)),)


def test_doctype_is_rejected() -> None:
    with pytest.raises(XmlError):
        parse_strict('<!DOCTYPE html><a/>')


def test_duplicate_attribute_is_rejected() -> None:
    with pytest.raises(XmlError):
        parse_strict('<a x="1" x="2"/>')


def test_mismatched_end_tag_is_rejected() -> None:
    with pytest.raises(XmlError):
        parse_strict("<a></b>")


def test_unterminated_tag_is_rejected() -> None:
    with pytest.raises(XmlError):
        parse_strict("<a")


def test_unterminated_comment_is_rejected() -> None:
    with pytest.raises(XmlError):
        parse_strict("<a><!-- x </a>")


def test_double_hyphen_in_comment_is_rejected() -> None:
    with pytest.raises(XmlError):
        parse_strict("<a><!-- a--b --></a>")


def test_less_than_in_attribute_value_is_rejected() -> None:
    with pytest.raises(XmlError):
        parse_strict('<a x="<"/>')


def test_processing_instruction_parses() -> None:
    out = parse_strict("<a/><?mso-application progid='Word.Document'?>tail")
    names_ = [n.tagName for n in out if isinstance(n, XmlNode)]
    assert names_ == ["a", "?mso-application"]
    pi = out[1]
    assert isinstance(pi, XmlNode)
    assert pi.attributes == {"progid": "Word.Document"}
    assert out[2] == "tail"


def test_bom_skipped_only_at_position_zero() -> None:
    out = parse_strict("\ufeff<a/>tail\ufeff<b/>")
    assert out[0] == XmlNode("a", {}, ())
    assert out[1] == "tail\ufeff"
    assert out[2] == XmlNode("b", {}, ())


def test_declaration_elsewhere_is_rejected() -> None:
    with pytest.raises(XmlError):
        parse_strict('<a/><?xml version="1.0"?>')


def test_fragment_stream_is_allowed() -> None:
    out = parse_strict("<a/>text<b/>")
    assert [n.tagName if isinstance(n, XmlNode) else n for n in out] == ["a", "text", "b"]


def test_invalid_character_reference_inside_attribute_is_rejected() -> None:
    with pytest.raises(XmlError):
        parse_strict('<a x="&#xD800;"/>')
