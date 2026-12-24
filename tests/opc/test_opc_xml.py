# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""XML metadata parsing and error-mapping tests for OPC parts."""

from __future__ import annotations

import pytest

from unified_libs.opc import (
    CT,
    PackageError,
    find_main_document_part,
    parse_relationships,
)

_DOCX_MAIN = CT["document"]


def test_doctype_and_entity_declarations_are_rejected_without_expansion() -> None:
    xml = (
        '<!DOCTYPE Types [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
        f'<Types><Override PartName="/word/document.xml" ContentType="{_DOCX_MAIN}"/>'
        "</Types>"
    )
    with pytest.raises(PackageError) as excinfo:
        find_main_document_part(xml)
    assert excinfo.value.code == "MALFORMED_XML"
    assert str(excinfo.value).startswith("Failed to parse [Content_Types].xml:")


def test_comments_and_bom_fall_back_to_the_strict_reader() -> None:
    xml = (
        "\ufeff<!-- leading comment -->"
        f'<Types><Override PartName="/word/document.xml" ContentType="{_DOCX_MAIN}"/>'
        "</Types>"
    )
    assert find_main_document_part(xml) == "word/document.xml"


def test_relationship_xml_errors_are_mapped_to_package_error() -> None:
    with pytest.raises(PackageError) as excinfo:
        parse_relationships("<Relationships><Relationship></Relationships>", "")
    assert excinfo.value.code == "MALFORMED_XML"
    assert str(excinfo.value).startswith("Failed to parse  rels:")


def test_comment_prefix_metadata_falls_back_to_the_strict_reader() -> None:
    rels = parse_relationships(
        '<!-- note --><Relationships><Relationship Id="rId1" Type="t/x" '
        'Target="styles.xml" TargetMode="External" /></Relationships>',
        "word/document.xml",
    )
    assert rels["rId1"].external is True
    assert rels["rId1"].target == "styles.xml"
