# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Write OPC relationship parts (``.rels``)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from unified_libs.xml import XML_DECL, el

__all__ = ["BASE", "REL", "Rel", "RelManager", "rels_xml"]

BASE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

REL: dict[str, str] = {
    "hyperlink": f"{BASE}/hyperlink",
    "image": f"{BASE}/image",
    "header": f"{BASE}/header",
    "footer": f"{BASE}/footer",
    "styles": f"{BASE}/styles",
    "fontTable": f"{BASE}/fontTable",
    "font": f"{BASE}/font",
    "numbering": f"{BASE}/numbering",
    "footnotes": f"{BASE}/footnotes",
    "endnotes": f"{BASE}/endnotes",
    "settings": f"{BASE}/settings",
    "comments": f"{BASE}/comments",
    "commentsExtended": f"{BASE}/commentsExtended",
    "commentsIds": f"{BASE}/commentsIds",
    "commentsExtensible": f"{BASE}/commentsExtensible",
    "people": f"{BASE}/people",
    "theme": f"{BASE}/theme",
    "chart": f"{BASE}/chart",
    "chartStyle": "http://schemas.microsoft.com/office/2011/relationships/chartStyle",
    "chartColors": "http://schemas.microsoft.com/office/2011/relationships/chartColorStyle",
    "package": f"{BASE}/package",
    "diagramData": f"{BASE}/diagramData",
    "diagramLayout": f"{BASE}/diagramLayout",
    "diagramQuickStyle": f"{BASE}/diagramQuickStyle",
    "diagramColors": f"{BASE}/diagramColors",
    "diagramDrawing": "http://schemas.microsoft.com/office/2007/relationships/diagramDrawing",
    "officeDocument": f"{BASE}/officeDocument",
    # Package (root) relationships - docProps live on _rels/.rels, not on the
    # document part. coreProperties sits in the PACKAGE namespace, not officeDocument's.
    "appProperties": f"{BASE}/extended-properties",
    "customProperties": f"{BASE}/custom-properties",
    "coreProperties": (
        "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties"
    ),
}


@dataclass(frozen=True, slots=True)
class Rel:
    """One relationship to write into a ``.rels`` part."""

    id: str
    type: str
    target: str
    external: bool | None = None


class RelManager:
    """Allocate sequential relationship ids and collect their entries."""

    def __init__(self) -> None:
        """Create an empty relationship collection."""
        self._rels: list[Rel] = []
        self._n = 0

    def add(self, type: str, target: str, external: bool | None = None) -> str:
        """Append a relationship and return its generated ``rIdN`` identifier."""
        self._n += 1
        rid = f"rId{self._n}"
        self._rels.append(
            Rel(id=rid, type=type, target=target, external=external if external else None)
        )
        return rid

    def list_rels(self) -> list[Rel]:
        """Return a copy of the relationship list for callers that need to read it."""
        return [*self._rels]

    def is_empty(self) -> bool:
        """Return True when no relationships have been added."""
        return len(self._rels) == 0


def rels_xml(rels: Sequence[Rel]) -> str:
    """Serialize ``rels`` as a ``.rels`` package part."""
    entries = "".join(
        el(
            "Relationship",
            {
                "Id": r.id,
                "Type": r.type,
                "Target": r.target,
                "TargetMode": "External" if r.external else None,
            },
        )
        for r in rels
    )
    return XML_DECL + el(
        "Relationships",
        {"xmlns": "http://schemas.openxmlformats.org/package/2006/relationships"},
        entries,
    )
