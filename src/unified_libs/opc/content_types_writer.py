# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Write OPC content-type declarations (``[Content_Types].xml``)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from unified_libs.xml import XML_DECL, el

from ._names import normalize_part_name

__all__ = ["CT", "content_types_xml"]

CT: Final[dict[str, str]] = {
    "document": "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    "documentMacroEnabled": "application/vnd.ms-word.document.macroEnabled.main+xml",
    "styles": "application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml",
    "numbering": "application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml",
    "footnotes": "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml",
    "endnotes": "application/vnd.openxmlformats-officedocument.wordprocessingml.endnotes+xml",
    "settings": "application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml",
    "fontTable": "application/vnd.openxmlformats-officedocument.wordprocessingml.fontTable+xml",
    "comments": "application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml",
    "commentsExtended": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.commentsExtended+xml"
    ),
    "commentsIds": "application/vnd.openxmlformats-officedocument.wordprocessingml.commentsIds+xml",
    "commentsExtensible": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.commentsExtensible+xml"
    ),
    "people": "application/vnd.openxmlformats-officedocument.wordprocessingml.people+xml",
    "header": "application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml",
    "footer": "application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml",
    "theme": "application/vnd.openxmlformats-officedocument.theme+xml",
    "chart": "application/vnd.openxmlformats-officedocument.drawingml.chart+xml",
    "chartStyle": "application/vnd.ms-office.chartstyle+xml",
    "chartColors": "application/vnd.ms-office.chartcolorstyle+xml",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "diagramData": "application/vnd.openxmlformats-officedocument.drawingml.diagramData+xml",
    "diagramLayout": "application/vnd.openxmlformats-officedocument.drawingml.diagramLayout+xml",
    "diagramQuickStyle": "application/vnd.openxmlformats-officedocument.drawingml.diagramStyle+xml",
    "diagramColors": "application/vnd.openxmlformats-officedocument.drawingml.diagramColors+xml",
    "diagramDrawing": "application/vnd.ms-office.drawingml.diagramDrawing+xml",
    # docProps - the package properties OOXML reads on File > Info.
    "coreProperties": "application/vnd.openxmlformats-package.core-properties+xml",
    "appProperties": ("application/vnd.openxmlformats-officedocument.extended-properties+xml"),
    "customProperties": "application/vnd.openxmlformats-officedocument.custom-properties+xml",
}


def _unique_overrides(overrides: Sequence[tuple[str, str]]) -> list[tuple[str, str]]:
    """Drop duplicate override part names while preserving first-use order."""
    seen: set[str] = set()
    out: list[tuple[str, str]] = []
    for part_name, content_type in overrides:
        if not part_name or not content_type:
            raise ValueError("override part name and content type must be non-empty")
        key = normalize_part_name(part_name)
        if key is None:
            raise ValueError(f"invalid override part name: {part_name!r}")
        if key in seen:
            continue
        seen.add(key)
        out.append((part_name, content_type))
    return out


def _unique_image_defaults(
    image_exts: Sequence[tuple[str, str]],
) -> list[tuple[str, str]]:
    """Normalize image extensions and drop built-in or repeated declarations."""
    seen = {"rels", "xml"}
    out: list[tuple[str, str]] = []
    for extension, content_type in image_exts:
        ext = extension[1:] if extension.startswith(".") else extension
        if not ext or not content_type or "/" in ext or any(ch.isspace() for ch in ext):
            raise ValueError(f"invalid image extension or content type: {extension!r}")
        key = ext.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append((ext, content_type))
    return out


def content_types_xml(
    overrides: Sequence[tuple[str, str]],
    image_exts: Sequence[tuple[str, str]],
) -> str:
    """Serialize content-type defaults and overrides into a ``[Content_Types].xml`` part.

    ``overrides`` contains ``(partName, contentType)`` pairs; duplicate part
    names keep the first entry. ``image_exts`` contains ``(extension,
    contentType)`` pairs for image Default rules; a leading dot is stripped
    and duplicates (including built-in ``rels``/``xml``) are ignored.
    """
    defaults = (
        el(
            "Default",
            {
                "Extension": "rels",
                "ContentType": "application/vnd.openxmlformats-package.relationships+xml",
            },
        )
        + el("Default", {"Extension": "xml", "ContentType": "application/xml"})
        + "".join(
            el("Default", {"Extension": ext, "ContentType": ct})
            for ext, ct in _unique_image_defaults(image_exts)
        )
    )
    over = "".join(
        el("Override", {"PartName": part, "ContentType": ct})
        for part, ct in _unique_overrides(overrides)
    )
    return XML_DECL + el(
        "Types",
        {"xmlns": "http://schemas.openxmlformats.org/package/2006/content-types"},
        defaults + over,
    )
