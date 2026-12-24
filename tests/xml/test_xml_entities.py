# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Entity and numeric character-reference tests for the owned XML core."""

from __future__ import annotations

import pytest

from unified_libs.xml.entities import decode_entities
from unified_libs.xml.reader import XmlError


def test_decode_entities_handles_named_and_valid_numeric_references() -> None:
    assert decode_entities("&amp;&lt;&gt;&quot;&apos;") == "&<>\"'"
    assert decode_entities("&#65;&#x41;&#X41;&#x1F600;") == "AAA\U0001F600"
    assert decode_entities("&#9;&#10;&#13;&#x20;&#xD7FF;&#xE000;&#xFFFD;") == (
        "\t\n\r \ud7ff\ue000\ufffd"
    )
    assert decode_entities("&#x10000;&#x10FFFF;") == "\U00010000\U0010FFFF"


def test_decode_entities_rejects_malformed_numeric_reference_syntax() -> None:
    for raw in (
        "&#+65;",
        "&#-65;",
        "&#1_0;",
        "&#x0x41;",
        "&#X0X41;",
        "&#x_41;",
        "&#x+41;",
        "&# 65;",
        "&#;",
        "&#x;",
        "&#abc;",
        "&#xGG;",
    ):
        with pytest.raises(XmlError):
            decode_entities(raw)


def test_decode_entities_rejects_references_outside_xml_char() -> None:
    for raw in (
        "&#0;",
        "&#x0;",
        "&#xD800;",
        "&#xDFFF;",
        "&#xFFFE;",
        "&#xFFFF;",
        "&#x110000;",
        "&#1114112;",
    ):
        with pytest.raises(XmlError):
            decode_entities(raw)


def test_decode_entities_preserves_unknown_entities_and_stray_ampersands() -> None:
    for raw in (
        "plain text",
        "a & b",
        "&",
        "&unknown;",
        "&;",
        "&foo",
        "&amp",
        "&#",
        "a & b &unknown; c",
    ):
        assert decode_entities(raw) == raw
    assert decode_entities("a & b &unknown; c &amp; d") == "a & b &unknown; c & d"
