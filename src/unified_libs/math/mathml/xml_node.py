# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""XML node helpers shared by the MathML parser and the OMML reader."""

from __future__ import annotations

from unified_libs.math._xml.entities import xml_trim
from unified_libs.math._xml.model import XmlNode

__all__ = ["attr", "child_by_local", "child_els", "local", "math_on", "math_val", "text"]


def local(tag: str) -> str:
    """Local (unprefixed) name of a qualified tag.

    """
    i = tag.find(":")
    return tag if i == -1 else tag[i + 1 :]


def child_els(n: XmlNode) -> tuple[XmlNode, ...]:
    """Element children only (text nodes filtered out).

    """
    return tuple(c for c in n.children if not isinstance(c, str))


def child_by_local(n: XmlNode, name: str) -> XmlNode | None:
    """First child element with the given local name.

    """
    for c in child_els(n):
        if local(c.tagName) == name:
            return c
    return None


def text(n: XmlNode) -> str:
    """Concatenated direct text content, trimmed.

    """
    out = ""
    for c in n.children:
        if isinstance(c, str):
            out += c
    return xml_trim(out)


def attr(n: XmlNode, name: str) -> str | None:
    """Attribute by qualified name; valueless attributes read as ``""``.

    absent, ``""`` = present without a value).
    """
    if name not in n.attributes:
        return None
    value = n.attributes[name]
    return "" if value is None else value


def math_val(n: XmlNode, child_local: str) -> str | None:
    """OMML ``<m:x m:val="…"/>`` child-property reader.

    child name; the val attribute may be ``m:val`` or ``w:val``.
    """
    c = child_by_local(n, child_local)
    if c is None:
        return None
    value = attr(c, "m:val")
    if value is None:
        value = attr(c, "w:val")
    return "" if value is None else value


def math_on(n: XmlNode, child_local: str) -> bool:
    """Is an OMML on/off property present and not explicitly off?

    """
    c = child_by_local(n, child_local)
    if c is None:
        return False
    value = attr(c, "m:val")
    if value is None:
        value = attr(c, "w:val")
    return value is None or value not in ("0", "false", "off")
