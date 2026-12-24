# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for relationship reading and writing."""

from __future__ import annotations

import pytest

from unified_libs.opc import (
    REL,
    PackageError,
    Rel,
    RelManager,
    find_by_type,
    parse_relationships,
    rels_part_for,
    rels_xml,
)


def test_relationship_rejects_root_escape() -> None:
    xml = """<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
      <Relationship Id="bad" Type="type" Target="../../outside.xml"/>
      <Relationship Id="rooted" Type="type" Target="/../outside.xml"/>
      <Relationship Id="good" Type="type" Target="../styles.xml"/>
      <Relationship Id="external" Type="type" Target="../../outside.xml" TargetMode="External"/>
    </Relationships>"""
    rels = parse_relationships(xml, "word/document.xml")
    assert set(rels) == {"good", "external"}
    assert rels["good"].target == "styles.xml"
    assert rels["external"].target == "../../outside.xml"
    assert rels["external"].external
    root_rels = parse_relationships(xml, "")
    assert set(root_rels) == {"external"}


def test_parse_resolves_absolute_relative_and_skips_incomplete_entries() -> None:
    xml = """<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
      <Relationship Id="abs" Type="t/styles" Target="/word/styles.xml"/>
      <Relationship Id="rel" Type="t/image" Target="media/image.png"/>
      <Relationship Id="dot" Type="t/theme" Target="./theme/theme1.xml"/>
      <Relationship Id="missing" Type="t/x"/>
      <Other Id="ignored" Type="t/y" Target="z.xml"/>
    </Relationships>"""
    rels = parse_relationships(xml, "word/document.xml")
    assert set(rels) == {"abs", "rel", "dot"}
    assert rels["abs"].target == "word/styles.xml"
    assert rels["rel"].target == "word/media/image.png"
    assert rels["dot"].target == "word/theme/theme1.xml"
    assert find_by_type(rels, "image") is rels["rel"]
    assert find_by_type(rels, "missing") is None


def test_malformed_relationship_xml_reports_malformed_xml() -> None:
    with pytest.raises(PackageError) as excinfo:
        parse_relationships("<Relationships>", "word/document.xml")
    assert excinfo.value.code == "MALFORMED_XML"
    assert str(excinfo.value).startswith("Failed to parse word/document.xml rels:")


def test_relationship_part_name() -> None:
    assert rels_part_for("word/document.xml") == "word/_rels/document.xml.rels"
    assert rels_part_for("document.xml") == "_rels/document.xml.rels"
    assert rels_part_for("") == "_rels/.rels"


def test_relationship_writer_roundtrip() -> None:
    manager = RelManager()
    assert manager.is_empty()
    image_id = manager.add(REL["image"], "media/image1.png")
    link_id = manager.add(REL["hyperlink"], "https://example.test", external=True)
    assert (image_id, link_id) == ("rId1", "rId2")
    assert not manager.is_empty()
    rels = manager.list_rels()
    copied = manager.list_rels()
    assert rels == copied
    copied.pop()
    assert len(manager.list_rels()) == 2

    xml = rels_xml(rels)
    assert xml.startswith('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n')
    assert (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        in xml
    )
    assert 'TargetMode="External"' in xml
    parsed = parse_relationships(xml, "word/document.xml")
    assert parsed["rId1"].type == REL["image"]
    assert parsed["rId1"].target == "word/media/image1.png"
    assert parsed["rId2"].external
    assert parsed["rId2"].target == "https://example.test"


def test_explicit_rel_serialization_omits_non_external_target_mode() -> None:
    xml = rels_xml([Rel("rId1", "t/x", "x.xml", external=False)])
    assert "TargetMode" not in xml
    assert 'Id="rId1"' in xml
    assert 'Target="x.xml"' in xml


def test_relationship_rejects_unsafe_internal_targets() -> None:
    xml = """<Relationships>
      <Relationship Id="backslash" Type="t/x" Target="..\\..\\outside.xml"/>
      <Relationship Id="scheme" Type="t/x" Target="https://example.test/x.xml"/>
      <Relationship Id="proto" Type="t/x" Target="//example.test/x.xml"/>
      <Relationship Id="encoded" Type="t/x" Target="%2e%2e/outside.xml"/>
      <Relationship Id="encoded-slash" Type="t/x" Target="word%2fstyles.xml"/>
      <Relationship Id="slash" Type="t/x" Target="word/%2e%2e/%2e%2e/outside.xml"/>
      <Relationship Id="empty" Type="t/x" Target="../"/>
      <Relationship Id="ok" Type="t/x" Target="../styles.xml"/>
    </Relationships>"""
    rels = parse_relationships(xml, "word/document.xml")
    assert set(rels) == {"ok"}
    assert rels["ok"].target == "styles.xml"


def test_relationship_internal_fragments_and_queries_are_dropped() -> None:
    xml = """<Relationships>
      <Relationship Id="fragment" Type="t/x" Target="../styles.xml#heading"/>
      <Relationship Id="query" Type="t/x" Target="media/image.png?v=1"/>
    </Relationships>"""
    rels = parse_relationships(xml, "word/document.xml")
    assert rels["fragment"].target == "styles.xml"
    assert rels["query"].target == "word/media/image.png"


def test_relationship_duplicate_ids_keep_first_valid_entry() -> None:
    xml = """<Relationships>
      <Relationship Id="dup" Type="t/first" Target="first.xml"/>
      <Relationship Id="dup" Type="t/second" Target="second.xml"/>
      <Relationship Id="invalid" Type="t/bad" Target="../../outside.xml"/>
      <Relationship Id="invalid" Type="t/good" Target="good.xml"/>
    </Relationships>"""
    rels = parse_relationships(xml, "word/document.xml")
    assert rels["dup"].type == "t/first"
    assert rels["dup"].target == "word/first.xml"
    assert rels["invalid"].type == "t/good"
    assert rels["invalid"].target == "word/good.xml"


def test_relationship_part_name_normalizes_leading_slash() -> None:
    assert rels_part_for("/word/document.xml") == "word/_rels/document.xml.rels"
    assert find_by_type({}, "") is None
