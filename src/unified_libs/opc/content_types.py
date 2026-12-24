# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Read OPC content-type declarations (``[Content_Types].xml``)."""

from __future__ import annotations

from collections.abc import Container
from typing import Final

from ._names import normalize_part_name
from ._xml import attr, children, parse_part_xml, root_el

__all__ = [
    "MAIN_DOCUMENT_CONTENT_TYPES",
    "find_main_document_part",
    "find_part_by_content_type",
]

MAIN_DOCUMENT_CONTENT_TYPES: Final[frozenset[str]] = frozenset(
    {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
        "application/vnd.ms-word.document.macroEnabled.main+xml",
    }
)
_MAIN_CONTENT_TYPES: Final[frozenset[str]] = MAIN_DOCUMENT_CONTENT_TYPES


def find_part_by_content_type(content_types_xml: str, content_types: Container[str]) -> str | None:
    """Return the first Override part whose content type is in ``content_types``.

    OPC part names are ``/``-rooted; the returned zip entry name is not.
    Unsafe or escaping PartName values are skipped. A single string is treated
    as one content type rather than a substring container.
    """
    types = root_el(parse_part_xml(content_types_xml, "[Content_Types].xml"), "Types")
    if types is None:
        return None
    wanted = content_types if not isinstance(content_types, str) else (content_types,)
    for child in children(types):
        if child.tagName != "Override":
            continue
        content_type = attr(child, "ContentType")
        part_name = attr(child, "PartName")
        if content_type and part_name and content_type in wanted:
            normalized = normalize_part_name(part_name)
            if normalized is not None:
                return normalized
    return None


def find_main_document_part(content_types_xml: str) -> str | None:
    """Return the WordprocessingML main document part named by content types."""
    return find_part_by_content_type(content_types_xml, MAIN_DOCUMENT_CONTENT_TYPES)
