# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for content-type reading and writing."""

from __future__ import annotations

import pytest

from unified_libs.opc import (
    CT,
    MAIN_DOCUMENT_CONTENT_TYPES,
    PackageError,
    content_types_xml,
    find_main_document_part,
    find_part_by_content_type,
)

_DOCX_MAIN = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
_DOCM_MAIN = "application/vnd.ms-word.document.macroEnabled.main+xml"


def test_content_types_writer_emits_defaults_and_overrides() -> None:
    xml = content_types_xml(
        [("/word/document.xml", CT["document"]), ("/docProps/core.xml", CT["coreProperties"])],
        [("png", "image/png"), ("svg", "image/svg+xml")],
    )
    assert xml.startswith('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n')
    assert '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">' in xml
    rels_default = (
        '<Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    )
    assert rels_default in xml
    assert '<Default Extension="xml" ContentType="application/xml"/>' in xml
    assert '<Default Extension="png" ContentType="image/png"/>' in xml
    assert '<Default Extension="svg" ContentType="image/svg+xml"/>' in xml
    assert f'<Override PartName="/word/document.xml" ContentType="{CT["document"]}"/>' in xml
    assert find_main_document_part(xml) == "word/document.xml"


@pytest.mark.parametrize("content_type", [_DOCX_MAIN, _DOCM_MAIN])
def test_find_main_document_part_supports_docx_and_docm(content_type: str) -> None:
    xml = (
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        f'<Override PartName="/word/custom.xml" ContentType="{content_type}"/>'
        "</Types>"
    )
    assert find_main_document_part(xml) == "word/custom.xml"
    assert content_type in MAIN_DOCUMENT_CONTENT_TYPES


def test_find_main_document_part_returns_none_for_missing_or_bad_root() -> None:
    assert find_main_document_part("<Types/>") is None
    assert (
        find_main_document_part("<Other><Override PartName='/word/document.xml'/></Other>") is None
    )
    assert (
        find_main_document_part(
            '<Types><Override PartName="/word/document.xml" ContentType="application/xml"/></Types>'
        )
        is None
    )


def test_find_main_document_part_accepts_an_unrooted_part_name() -> None:
    xml = f'<Types><Override PartName="word/document.xml" ContentType="{_DOCX_MAIN}"/></Types>'
    assert find_main_document_part(xml) == "word/document.xml"


def test_find_main_document_part_malformed_xml_raises_package_error() -> None:
    with pytest.raises(PackageError) as excinfo:
        find_main_document_part("<Types>")
    assert excinfo.value.code == "MALFORMED_XML"
    assert str(excinfo.value).startswith("Failed to parse [Content_Types].xml:")


def test_find_part_by_content_type_is_generic() -> None:
    xml = content_types_xml(
        [
            (
                "/xl/workbook.xml",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
            )
        ],
        [],
    )
    assert (
        find_part_by_content_type(
            xml, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
        )
        == "xl/workbook.xml"
    )
    assert find_part_by_content_type(xml, "text/plain") is None


def test_find_part_skips_unsafe_part_names_and_uses_the_next_override() -> None:
    xml = (
        "<Types>"
        f'<Override PartName="/../outside.xml" ContentType="{_DOCX_MAIN}"/>'
        f'<Override PartName="/word/document.xml" ContentType="{_DOCX_MAIN}"/>'
        "</Types>"
    )
    assert find_main_document_part(xml) == "word/document.xml"
    assert (
        find_main_document_part(
            f'<Types><Override PartName="../bad.xml" ContentType="{_DOCX_MAIN}"/></Types>'
        )
        is None
    )


def test_string_content_types_is_not_treated_as_a_substring_container() -> None:
    xml = '<Types><Override PartName="/word/a.xml" ContentType="text/plain"/></Types>'
    assert find_part_by_content_type(xml, "prefix text/plain suffix") is None
    assert find_part_by_content_type(xml, "text/plain") == "word/a.xml"


def test_content_types_writer_deduplicates_and_normalizes_inputs() -> None:
    xml = content_types_xml(
        [("/word/document.xml", CT["document"]), ("word/document.xml", "text/plain")],
        [
            ("png", "image/png"),
            (".png", "image/other"),
            (".svg", "image/svg+xml"),
            ("xml", "text/xml"),
        ],
    )
    assert xml.count("<Override ") == 1
    assert xml.count('Extension="png"') == 1
    assert 'Extension=".png"' not in xml
    assert 'Extension="svg"' in xml
    assert '<Default Extension="xml" ContentType="application/xml"/>' in xml

    with pytest.raises(ValueError):
        content_types_xml([], [("", "image/png")])
    with pytest.raises(ValueError):
        content_types_xml([("../outside.xml", "text/plain")], [])
