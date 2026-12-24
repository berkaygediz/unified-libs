# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for the OOXML fontTable and odttf embedding builders."""

from __future__ import annotations

import re
from dataclasses import replace

import pytest

from unified_libs.odttf import deobfuscate_odttf
from unified_libs.ooxml.font_embedding import (
    ODTTF_CONTENT_TYPE,
    EmbeddedFace,
    build_embedding,
    font_table_xml,
)

DATA = bytes(range(64))
KEY = "00112233-4455-6677-8899-aabbccddeeff"
ODTTF_NAME = "word/fonts/00112233445566778899aabbccddeeff.odttf"


def face(
    family: str = "Noto Sans Arabic",
    *,
    font_key: str = KEY,
    data: bytes = DATA,
) -> EmbeddedFace:
    return EmbeddedFace(
        family_name=family,
        filename="NotoSansArabic-Regular.ttf",
        data=data,
        panose="020B0600000000000000",
        charset=178,
        family_class=2,
        pitch=2,
        usb0="00000001",
        usb1="00000002",
        usb2="00000003",
        usb3="00000004",
        csb0="00000005",
        csb1="00000006",
        font_key=font_key,
    )


def test_empty_font_table_xml_is_an_empty_fonts_part() -> None:
    xml = font_table_xml()
    assert xml.startswith('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n')
    assert "<w:fonts " in xml
    assert 'mc:Ignorable="w14"' in xml
    assert xml.endswith("</w:fonts>")
    assert "<w:font " not in xml


def test_font_table_xml_alias_uses_the_builder() -> None:
    faces = (face(),)
    assert font_table_xml(faces) == build_embedding(faces).font_table_xml


def test_build_embedding_renders_font_table_and_relationships() -> None:
    result = build_embedding((face(),))
    assert result.document_relationship_target == "fontTable.xml"
    assert result.odttf_extension == ("odttf", ODTTF_CONTENT_TYPE)
    assert ODTTF_CONTENT_TYPE == "application/vnd.openxmlformats-officedocument.obfuscatedFont"
    assert result.font_table_rels == (("rId1", ODTTF_NAME),)
    assert len(result.odttf_parts) == 1
    part_name, obfuscated = result.odttf_parts[0]
    assert part_name == ODTTF_NAME
    assert obfuscated != DATA
    assert deobfuscate_odttf(obfuscated, KEY) == DATA

    table = result.font_table_xml
    assert '<w:font w:name="Noto Sans Arabic">' in table
    assert '<w:panose1 w:val="020B0600000000000000"/>' in table
    assert '<w:charset w:val="B2"/>' in table
    assert '<w:family w:val="02"/>' in table
    assert '<w:pitch w:val="02"/>' in table
    assert (
        '<w:sig w:usb0="00000001" w:usb1="00000002" w:usb2="00000003" '
        'w:usb3="00000004" w:csb0="00000005" w:csb1="00000006"/>'
    ) in table
    assert (
        f'<w:embedRegular r:id="rId1" w:fontKey="{{{KEY}}}" w:subsetted="false"/>'
    ) in table

    rels = result.font_table_rels_xml
    assert "http://schemas.openxmlformats.org/package/2006/relationships" in rels
    assert '<Relationship Id="rId1"' in rels
    assert 'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/font"' in rels
    assert 'Target="fonts/00112233445566778899aabbccddeeff.odttf"' in rels


def test_build_embedding_numbers_multiple_faces_in_order() -> None:
    result = build_embedding((face("First"), face("Second")))
    assert [rid for rid, _ in result.font_table_rels] == ["rId1", "rId2"]
    assert len(result.odttf_parts) == 2
    assert '<w:font w:name="First">' in result.font_table_xml
    assert '<w:font w:name="Second">' in result.font_table_xml
    assert 'r:id="rId2"' in result.font_table_xml


def test_build_embedding_backfills_a_missing_font_key() -> None:
    result = build_embedding((face(font_key=""),))
    match = re.search(r'w:fontKey="\{([^}]+)\}"', result.font_table_xml)
    assert match is not None
    key = match.group(1)
    assert len(key) == 36
    expected_part = "word/fonts/" + key.replace("-", "") + ".odttf"
    assert result.font_table_rels == (("rId1", expected_part),)
    assert result.odttf_parts[0][0] == expected_part
    assert deobfuscate_odttf(result.odttf_parts[0][1], key) == DATA


def test_build_embedding_with_no_faces_produces_empty_parts() -> None:
    result = build_embedding(())
    assert result.odttf_parts == ()
    assert result.font_table_rels == ()
    assert result.font_table_xml == font_table_xml()
    assert "<Relationship " not in result.font_table_rels_xml
    assert result.font_table_rels_xml.endswith("</Relationships>")


def test_odttf_content_type_is_public_and_exported() -> None:
    import unified_libs.ooxml as ooxml
    from unified_libs.ooxml import font_embedding

    assert "ODTTF_CONTENT_TYPE" in font_embedding.__all__
    assert "ODTTF_CONTENT_TYPE" in ooxml.__all__
    assert ooxml.ODTTF_CONTENT_TYPE == ODTTF_CONTENT_TYPE


def test_build_embedding_escapes_xml_attributes_and_accepts_any_iterable() -> None:
    import xml.etree.ElementTree as ET

    special = EmbeddedFace(
        family_name='A&B "Font" <x>',
        filename="special.ttf",
        data=DATA,
        panose="00000000000000000000",
        charset=0,
        family_class=2,
        pitch=2,
        usb0='"&<>',
        usb1="1",
        usb2="2",
        usb3="3",
        csb0="4",
        csb1="5",
        font_key=KEY,
    )
    result = build_embedding([special])
    root = ET.fromstring(result.font_table_xml)
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    font = root.find(f"{ns}font")
    assert font is not None
    assert font.attrib[f"{ns}name"] == 'A&B "Font" <x>'
    sig = font.find(f"{ns}sig")
    assert sig is not None
    assert sig.attrib[f"{ns}usb0"] == '"&<>'


def test_build_embedding_rejects_non_guid_font_keys() -> None:
    bad_keys = (
        "../../evil",
        '00112233-4455-6677-8899-aabbccddeeff" onload="x',
        "00112233445566778899aabbccddeeff-",
        "00112233-4455-6677-8899-aabbccddeeg",
        "00112233445566778899aabbccddeeff/../../x",
        "00112233445566778899aabbccddeef",
        "00112233445566778899aabbccddeeff0",
        "00112233_4455_6677_8899_aabbccddeeff",
        "00112233--4455-6677-8899-aabbccddeeff",
        "00１12233445566778899aabbccddeeff",
    )
    for bad in bad_keys:
        with pytest.raises(ValueError):
            build_embedding((face(font_key=bad),))


def test_build_embedding_accepts_unhyphenated_guid_and_derives_safe_parts() -> None:
    plain = "00112233445566778899aabbccddeeff"
    result = build_embedding((face(font_key=plain),))
    assert result.font_table_rels == (("rId1", ODTTF_NAME),)
    assert result.odttf_parts[0][0] == ODTTF_NAME
    assert deobfuscate_odttf(result.odttf_parts[0][1], plain) == DATA
    assert f'w:fontKey="{{{plain}}}"' in result.font_table_xml


def test_build_embedding_validates_byte_metadata_ranges() -> None:
    for field in ("charset", "family_class", "pitch"):
        for bad in (-1, 256, 1.5, True):
            with pytest.raises(ValueError):
                build_embedding((replace(face(), **{field: bad}),))


def test_build_embedding_escapes_xml_and_derives_relationship_target_from_hex() -> None:
    import xml.etree.ElementTree as ET

    result = build_embedding((face('A&B "Font" <x>'),))
    table = ET.fromstring(result.font_table_xml)
    rels = ET.fromstring(result.font_table_rels_xml)
    w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    font = table.find(f"{w_ns}font")
    assert font is not None
    assert font.attrib[f"{w_ns}name"] == 'A&B "Font" <x>'
    embed = font.find(f"{w_ns}embedRegular")
    assert embed is not None
    assert embed.attrib[f"{w_ns}fontKey"] == "{" + KEY + "}"
    relationship = rels.find("{http://schemas.openxmlformats.org/package/2006/relationships}Relationship")
    assert relationship is not None
    assert relationship.attrib["Target"] == "fonts/00112233445566778899aabbccddeeff.odttf"
    assert ".." not in relationship.attrib["Target"]
