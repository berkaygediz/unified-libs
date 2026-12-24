# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Writer helper tests for ``unified_libs.xml.write``."""

from __future__ import annotations

import pytest

from unified_libs.xml.write import (
    XML_DECL,
    _serialize_attrs,
    el,
    escape_text,
    text_el,
    xml_value_text,
)


def test_xml_value_text_boolean_string_and_zero_branches() -> None:
    assert xml_value_text(True) == "true"
    assert xml_value_text(False) == "false"
    assert xml_value_text("raw <&>") == "raw <&>"
    assert xml_value_text(0) == "0"
    assert xml_value_text(0.0) == "0"
    assert xml_value_text(-0.0) == "0"
    assert xml_value_text(2.0) == "2"
    assert xml_value_text(-2.5) == "-2.5"


def test_xml_value_text_non_finite_and_huge_integer_branches() -> None:
    assert xml_value_text(float("nan")) == "NaN"
    assert xml_value_text(float("inf")) == "Infinity"
    assert xml_value_text(float("-inf")) == "-Infinity"
    assert xml_value_text(10**400) == "Infinity"
    assert xml_value_text(-(10**400)) == "-Infinity"


def test_xml_value_text_exponent_bounds() -> None:
    assert xml_value_text(1e-6) == "0.000001"
    assert xml_value_text(9e-7) == "9e-7"
    assert xml_value_text(-1e-6) == "-0.000001"
    assert xml_value_text(-9e-7) == "-9e-7"
    assert xml_value_text(1.5e-6) == "0.0000015"
    assert xml_value_text(1e20) == "1" + "0" * 20
    assert xml_value_text(1e21) == "1e+21"
    assert xml_value_text(-1e20) == "-1" + "0" * 20
    assert xml_value_text(-1e21) == "-1e+21"
    assert xml_value_text(1.23e20) == "123" + "0" * 18


def test_serialize_attrs_skips_only_none_and_false() -> None:
    assert _serialize_attrs(None) == ""
    assert _serialize_attrs({}) == ""
    assert _serialize_attrs(
        {
            "a": None,
            "b": False,
            "c": 0,
            "d": True,
            "e": "",
            "f": 1.5,
        }
    ) == ' c="0" d="true" e="" f="1.5"'


def test_el_serializes_attributes_and_children() -> None:
    assert el("w:p") == "<w:p/>"
    assert el("w:p", None, "") == "<w:p/>"
    assert el("w:p", {"w:id": 1}, "x") == '<w:p w:id="1">x</w:p>'
    assert (
        el("w:p", {"w:val": '<a & "b">'}, "x")
        == '<w:p w:val="&lt;a &amp; &quot;b&quot;&gt;">x</w:p>'
    )
    assert (
        el("w:p", {"xml:space": "preserve", "hide": None}, "")
        == '<w:p xml:space="preserve"/>'
    )
    assert XML_DECL == '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def test_el_rejects_invalid_tag_and_attribute_names() -> None:
    for tag in ("", "1bad", "bad tag", "a>b", "a/b", "?xml"):
        with pytest.raises(ValueError):
            el(tag)
    for attr in ("", "1bad", "bad name", 'a="'):
        with pytest.raises(ValueError):
            el("a", {attr: "x"})


def test_escape_text_and_text_el_preserve_and_escape_behavior() -> None:
    assert escape_text("&<>") == "&amp;&lt;&gt;"
    assert text_el("plain") == "<w:t>plain</w:t>"
    assert text_el("a & b < c > d") == "<w:t>a &amp; b &lt; c &gt; d</w:t>"
    assert text_el("") == "<w:t/>"
    assert text_el(" lead") == '<w:t xml:space="preserve"> lead</w:t>'
    assert text_el("trail ") == '<w:t xml:space="preserve">trail </w:t>'
    assert text_el("two  spaces") == '<w:t xml:space="preserve">two  spaces</w:t>'
    assert text_el("tab\there") == '<w:t xml:space="preserve">tab\there</w:t>'
    assert text_el("\nline") == '<w:t xml:space="preserve">\nline</w:t>'
