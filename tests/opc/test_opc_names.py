# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""OPC part-name validation tests."""

from __future__ import annotations

import pytest

from unified_libs.opc._names import (
    is_safe_part_name,
    normalize_part_name,
    resolve_relationship_target,
)


def test_colons_are_rejected_in_every_path_segment() -> None:
    for name in (
        "word/foo:bar.xml",
        "word/a/b:c",
        "word/%3Aevil.xml",
        "word/a%3Ab.xml",
        "word/foo:",
    ):
        assert not is_safe_part_name(name), name
        assert normalize_part_name("/" + name) is None
    assert not is_safe_part_name("C:/evil.xml")
    assert resolve_relationship_target("word", "foo:bar.xml") is None
    assert resolve_relationship_target("word", "media/a%3Ab.png") is None
    assert is_safe_part_name("word/document.xml")


@pytest.mark.parametrize(
    "segment",
    [
        "CON",
        "con",
        "NUL",
        "PRN",
        "AUX",
        "COM1",
        "com9",
        "LPT1",
        "lpt9",
        "CON.xml",
        "NUL.txt",
        "AUX .xml",
        "CLOCK$",
        "CONOUT$",
    ],
)
def test_windows_reserved_device_names_are_rejected(segment: str) -> None:
    assert not is_safe_part_name(f"word/{segment}")
    assert normalize_part_name(f"/word/{segment}") is None
    assert resolve_relationship_target("word", segment) is None


def test_non_reserved_names_are_still_allowed() -> None:
    for name in (
        "word/console.xml",
        "word/COM10.png",
        "word/com0.xml",
        "word/LPT0.xml",
        "word/nullable.xml",
    ):
        assert is_safe_part_name(name), name
    assert not is_safe_part_name("word/%43ON.xml")
