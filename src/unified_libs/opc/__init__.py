# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Open Packaging Conventions (OPC) archive, relationships, content types, and media helpers.

The package uses only the standard library plus the one-way
:mod:`unified_libs.xml` dependency for parsing and writing metadata parts.
"""

from __future__ import annotations

from .archive import Archive, open_archive
from .content_types import (
    MAIN_DOCUMENT_CONTENT_TYPES,
    find_main_document_part,
    find_part_by_content_type,
)
from .content_types_writer import CT, content_types_xml
from .errors import PackageError, PackageErrorCode
from .media_pack import MediaManager, sniff_image_type
from .rel_writer import BASE, REL, Rel, RelManager, rels_xml
from .relationships import (
    Relationship,
    Relationships,
    find_by_type,
    parse_relationships,
    rels_part_for,
)
from .zip_sync import unzip_sync, zip_sync

__all__ = [
    "BASE",
    "CT",
    "MAIN_DOCUMENT_CONTENT_TYPES",
    "REL",
    "Archive",
    "MediaManager",
    "PackageError",
    "PackageErrorCode",
    "Rel",
    "RelManager",
    "Relationship",
    "Relationships",
    "content_types_xml",
    "find_by_type",
    "find_main_document_part",
    "find_part_by_content_type",
    "open_archive",
    "parse_relationships",
    "rels_part_for",
    "rels_xml",
    "sniff_image_type",
    "unzip_sync",
    "zip_sync",
]
