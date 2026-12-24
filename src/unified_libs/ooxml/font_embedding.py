# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""OOXML font embedding helpers for the DOCX fontTable and odttf parts.

This module depends one way on :mod:`unified_libs.odttf` for font-key
generation and obfuscation.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from xml.sax.saxutils import escape as _escape_xml

from unified_libs.odttf import new_font_key, obfuscate_odttf

__all__ = [
    "EmbeddedFace",
    "EmbeddingParts",
    "ODTTF_CONTENT_TYPE",
    "build_embedding",
    "font_table_xml",
]

_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
_MC = 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
_R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '

_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
ODTTF_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.obfuscatedFont"

_XML_DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


@dataclass(frozen=True, slots=True)
class EmbeddedFace:
    """One font face and its OS/2 metadata for a ``w:font`` entry."""

    family_name: str
    filename: str
    data: bytes
    panose: str  # 20-hex-digit ST_LongHexNumber
    charset: int  # ST_TextCharset as a BYTE (written as hex)
    family_class: int  # ST_FontFamily
    pitch: int  # ST_PitchFamily
    usb0: str
    usb1: str
    usb2: str
    usb3: str
    csb0: str
    csb1: str
    font_key: str = ""  # w:fontKey GUID string incl. dashes; "" = generate


@dataclass(frozen=True, slots=True)
class EmbeddingParts:
    """The extra parts/relationships the writer must add for Axis B."""

    font_table_xml: str
    font_table_rels_xml: str
    odttf_parts: tuple[tuple[str, bytes], ...]
    font_table_rels: tuple[tuple[str, str], ...]  # relationship id -> part
    document_relationship_target: str
    odttf_extension: tuple[str, str]  # ("odttf", content type) for the Default


#: A GUID with 32 hex digits, optionally split by standard hyphens
#: (8-4-4-4-12). Keeping only ASCII hex makes the part name and relationship
#: target safe to derive by stripping the hyphens.
_GUID_RE = re.compile(
    r"(?:[0-9A-Fa-f]{32}|"
    r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-"
    r"[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12})\Z"
)


def _validated_font_key(key: str) -> str:
    """Validate a font-key GUID or raise ``ValueError``."""
    if _GUID_RE.fullmatch(key) is None:
        raise ValueError(f"fontKey must be a GUID, got: {key!r}")
    return key


def _guid_nodashes(key: str) -> str:
    """Return the 32-hex-digit part-name form of a dashed font key GUID."""
    return key.replace("-", "")


def _byte_value(value: int, field: str) -> int:
    """Validate an OS/2 metadata byte value before hex formatting."""
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 255:
        raise ValueError(f"{field} must be a byte (0..255), got: {value!r}")
    return value


def _xml_attr(value: str) -> str:
    """Escape a value for interpolation into a double-quoted XML attribute."""
    return _escape_xml(value, {'"': "&quot;"})


def build_embedding(faces: Iterable[EmbeddedFace]) -> EmbeddingParts:
    """Render the odttf/fontTable parts for the chosen faces."""

    # Backfill a fresh fontKey for any face that shipped without one; the
    # caller is free to pre-assign keys (deterministic tests), but the writer
    # always needs a GUID.
    parts: list[tuple[str, bytes]] = []
    rels: list[str] = []
    rel_map: list[tuple[str, str]] = []
    lines: list[str] = [_table_open()]
    for i, face in enumerate(faces, start=1):
        rid = f"rId{i}"
        key = _validated_font_key(face.font_key) if face.font_key else new_font_key()
        ntd = _guid_nodashes(key)
        part_name = f"word/fonts/{ntd}.odttf"
        charset = _byte_value(face.charset, "charset")
        family_class = _byte_value(face.family_class, "family_class")
        pitch = _byte_value(face.pitch, "pitch")
        usb = (face.usb0, face.usb1, face.usb2, face.usb3)
        csb = (face.csb0, face.csb1)
        lines.append(f'<w:font w:name="{_xml_attr(face.family_name)}">')
        lines.append(f'<w:panose1 w:val="{_xml_attr(face.panose)}"/>')
        lines.append(f'<w:charset w:val="{charset:02X}"/>')
        lines.append(f'<w:family w:val="{family_class:02X}"/>')
        lines.append(f'<w:pitch w:val="{pitch:02X}"/>')
        lines.append(
            f'<w:sig w:usb0="{_xml_attr(usb[0])}" w:usb1="{_xml_attr(usb[1])}" '
            f'w:usb2="{_xml_attr(usb[2])}" w:usb3="{_xml_attr(usb[3])}" '
            f'w:csb0="{_xml_attr(csb[0])}" w:csb1="{_xml_attr(csb[1])}"/>'
        )
        lines.append(
            f'<w:embedRegular r:id="{rid}" w:fontKey="{{{_xml_attr(key)}}}" '
            f'w:subsetted="false"/>'
        )
        lines.append("</w:font>")
        rel_target = f"fonts/{ntd}.odttf"
        rels.append(
            f'<Relationship Id="{rid}" '
            f'Type="{_REL}/font" '
            f'Target="{_xml_attr(rel_target)}"/>'
        )
        rel_map.append((rid, part_name))
        parts.append((part_name, obfuscate_odttf(face.data, key)))
    lines.append("</w:fonts>")
    return EmbeddingParts(
        font_table_xml=_XML_DECL + "".join(lines),
        font_table_rels_xml=(
            _XML_DECL
            + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(rels)
            + "</Relationships>"
        ),
        odttf_parts=tuple(parts),
        font_table_rels=tuple(rel_map),
        document_relationship_target="fontTable.xml",
        odttf_extension=("odttf", ODTTF_CONTENT_TYPE),
    )


def _table_open() -> str:
    """Return the root ``w:fonts`` opening tag with its namespace declarations."""
    return (
        f'<w:fonts {_W}{_MC}{_R}'
        'mc:Ignorable="w14" '
        'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml">'
    )


def font_table_xml(
    faces: Iterable[EmbeddedFace] | None = None,
) -> str:
    """Render just the fontTable part; convenience alias for tests/inspection."""
    if faces is None:
        return _XML_DECL + _table_open() + "</w:fonts>"
    return build_embedding(faces).font_table_xml
