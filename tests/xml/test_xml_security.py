# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Security and resource-limit regression tests for the owned XML core."""

from __future__ import annotations

import pytest

from unified_libs.xml import XmlError, parse_strict, parse_with_expat
from unified_libs.xml import reader as reader_module
from unified_libs.xml.limits import MAX_ELEMENT_COUNT


@pytest.mark.parametrize(
    "source",
    [
        '<a x="\x00"/>',
        '<a x="\x01"/>',
        '<a x="\x0b"/>',
        '<a x="\ufffe"/>',
        '<a x="\uffff"/>',
        "<a><![CDATA[\x01]]></a>",
        "<a><![CDATA[\ud800]]></a>",
        "<!--\x01--><a/>",
        "<!--\x00--><a/>",
        "<?pi \x01?><a/>",
        '<?xml version="1.0" \x0b?><a/>',
        "<a>\x01</a>",
    ],
)
def test_raw_invalid_xml_chars_are_rejected(source: str) -> None:
    with pytest.raises(XmlError):
        parse_strict(source)


@pytest.mark.parametrize(
    "source",
    [
        '<?pi x="&#xD800;"?><a/>',
        "<?pi x='&#xFFFF;'?><a/>",
        '<?pi x="&#1_0;"?><a/>',
        '<?xml version="&#xD800;"?><a/>',
        '<?xml version="&#+65;"?><a/>',
    ],
)
def test_invalid_character_references_in_pi_and_declaration_raise_xml_error(
    source: str,
) -> None:
    with pytest.raises(XmlError):
        parse_strict(source)


def test_plain_value_error_from_entities_is_wrapped_in_pi_and_declaration_paths(
    monkeypatch,
) -> None:
    def reject(raw: str) -> str:
        raise ValueError(f"bad reference in {raw!r}")

    monkeypatch.setattr(reader_module, "decode_entities", reject)
    with pytest.raises(XmlError):
        parse_strict('<?pi x="&#1;"?><a/>')
    with pytest.raises(XmlError):
        parse_strict('<?xml version="&#1;"?><a/>')
    assert parse_with_expat('<?xml version="&#1;"?><a/>') is None


def test_parse_strict_rejects_deep_nesting_with_xml_error_not_recursion_error() -> None:
    source = "<a>" * 1200 + "</a>" * 1200
    with pytest.raises(XmlError):
        parse_strict(source)


def test_parse_strict_rejects_excessive_element_count() -> None:
    assert MAX_ELEMENT_COUNT == 5_000_000
    assert len(parse_strict("<a/>" * 50, max_elements=50)) == 50
    with pytest.raises(XmlError, match="maximum element count exceeded"):
        parse_strict("<a/>" * 51, max_elements=50)
    with pytest.raises(ValueError, match="max_elements"):
        parse_strict("<a/>", max_elements=0)


def test_fastparse_declines_deep_trees_and_excessive_element_counts() -> None:
    assert parse_with_expat("<a>" * 1200 + "</a>" * 1200) is None
    assert parse_with_expat("<a/>" * 50, max_elements=50) is not None
    assert parse_with_expat("<a/>" * 51, max_elements=50) is None
    assert parse_with_expat("<a/>" * 120_000) is not None


def test_fastparse_declines_invalid_declarations_instead_of_skipping_them() -> None:
    assert parse_with_expat('<?xml version="1.0" \x01?><a/>') is None
    assert parse_with_expat('<?xml version="&#xD800;"?><a/>') is None
    assert parse_with_expat("<?xml version='1.0'") is None


def test_doctype_and_entity_expansion_are_rejected_without_expansion() -> None:
    bomb = (
        '<!DOCTYPE a [<!ENTITY x "lol"><!ENTITY y "&x;&x;&x;&x;">]>'
        "<a>&y;</a>"
    )
    with pytest.raises(XmlError):
        parse_strict(bomb)
    assert parse_with_expat(bomb) is None


@pytest.mark.parametrize("prefix", ["<!--x-->", "<?pi?>", "<![CDATA[x]]>"])
def test_pi_comment_and_cdata_fallback_cannot_bypass_depth_limit(prefix: str) -> None:
    source = prefix + "<a>" * 1200 + "</a>" * 1200
    with pytest.raises(XmlError):
        parse_strict(source)
    assert parse_with_expat(source) is None


def test_parse_wml_xml_cannot_bypass_limits_through_expat_fallback() -> None:
    from unified_libs.ooxml.wml.xmlparse import WmlXmlError, parse_wml_xml

    with pytest.raises(WmlXmlError):
        parse_wml_xml("<a>" * 1200 + "</a>" * 1200, "part.xml")
    with pytest.raises(WmlXmlError):
        parse_wml_xml('<?xml version="1.0" \x01?><a/>', "part.xml")
