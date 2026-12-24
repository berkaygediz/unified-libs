# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Query helpers for parsed :class:`~unified_libs.xml.model.XmlNode` trees."""

from __future__ import annotations

import math
import re

from .entities import xml_trim
from .model import XmlNode, is_element_node

__all__ = [
    "attr",
    "children",
    "el",
    "els",
    "find_deep",
    "index_children",
    "num_attr",
    "on_off",
    "parse_number",
    "root_el",
    "text_of",
    "val",
]


def root_el(nodes: list[XmlNode], tag_name: str) -> XmlNode | None:
    """Return the first node whose tag equals ``tag_name``, or ``None``."""
    for n in nodes:
        if n.tagName == tag_name:
            return n
    return None


def children(node: XmlNode) -> tuple[XmlNode, ...]:
    """The element children, text nodes dropped.

    The ``isinstance`` check is written inline instead of calling
    :func:`is_element_node`: these helpers are probed hundreds of thousands of
    times per import, and one Python call per child was measurable.
    """
    return tuple(c for c in node.children if isinstance(c, XmlNode))


def el(node: XmlNode, tag_name: str) -> XmlNode | None:
    """The first child element named ``tag_name``, or ``None``."""
    for c in node.children:
        if isinstance(c, XmlNode) and c.tagName == tag_name:
            return c
    return None


def els(node: XmlNode, tag_name: str) -> tuple[XmlNode, ...]:
    """All child elements named ``tag_name`` in document order."""
    return tuple(
        c for c in node.children if isinstance(c, XmlNode) and c.tagName == tag_name
    )


def index_children(node: XmlNode) -> dict[str, XmlNode]:
    """
    One-pass child index for a property bag probed for many tags
    (w:rPr / w:pPr). The element lookup is a linear children scan per probe, and
    decode_run_props makes ~26 probes per run - the hottest import path. Build
    the map once, then each probe is O(1). Keeps the FIRST occurrence per tag,
    matching the lookup's semantics.
    """
    out: dict[str, XmlNode] = {}
    for c in node.children:
        if isinstance(c, XmlNode) and c.tagName not in out:
            out[c.tagName] = c
    return out


def attr(node: XmlNode, name: str) -> str | None:
    """
    ``None`` means the attribute is absent.
    """
    if name not in node.attributes:
        return None
    value = node.attributes[name]
    return "" if value is None else value


def find_deep(node: XmlNode, tag_name: str) -> XmlNode | None:
    """
    Used where the exact nesting is deep and producer-dependent (e.g. a:blip
    inside w:drawing). The traversal is iterative so deep trees cannot overflow
    the Python call stack.
    """
    stack: list[XmlNode] = [
        child for child in reversed(node.children) if is_element_node(child)
    ]
    while stack:
        current = stack.pop()
        if current.tagName == tag_name:
            return current
        stack.extend(
            child for child in reversed(current.children) if is_element_node(child)
        )
    return None


def text_of(node: XmlNode) -> str:
    """Concatenate the direct text children of ``node``."""
    text = ""
    for child in node.children:
        if isinstance(child, str):
            # ``+=`` preserves the addition hook observable on str subclasses
            # used by streaming callers while keeping the loop iterative.
            text += child
    return text


def val(node: XmlNode, tag_name: str) -> str | None:
    """Read the ``w:val`` attribute of the named child element."""
    child = el(node, tag_name)
    return attr(child, "w:val") if child is not None else None


def on_off(node: XmlNode | None) -> bool | None:
    """
    ``<w:b/>`` is on; w:val of 0/false/none/off is off; no node -> None.
    """
    if node is None:
        return None
    v = attr(node, "w:val")
    if v is None:
        return True
    return v not in ("0", "false", "none", "off")


_PREFIXED_NUMBER_RE = re.compile(r"0([xX][0-9a-fA-F]+|[bB][01]+|[oO][0-7]+)\Z")


def parse_number(v: str) -> float | None:
    """Parse a numeric attribute, returning None for non-finite input.

    The value is trimmed with the XML whitespace class. An empty string reads
    as zero; non-ASCII digits and ``_`` separators are rejected. Prefixed
    integers (``0x``, ``0b``, ``0o``) parse, but a sign before the prefix does
    not. NaN and infinities return None.
    """
    t = xml_trim(v)
    if t == "":
        return 0.0  # an empty attribute reads as zero
    if not t.isascii() or "_" in t:
        return None  # non-ASCII digits and separators are not numeric
    if len(t) > 2 and t[0] == "0" and t[1] in "xXbBoO" and _PREFIXED_NUMBER_RE.fullmatch(t):
        base = 16 if t[1] in "xX" else 2 if t[1] in "bB" else 8
        try:
            return float(int(t, base))
        except (OverflowError, ValueError):
            return None
    try:
        n = float(t)
    except ValueError:
        return None  # unparsable text
    if not math.isfinite(n):
        return None
    return n


#: Backward-compatible alias for the former private helper name.
_parse_number = parse_number


def num_attr(node: XmlNode | None, name: str) -> float | None:
    """Parse the named numeric attribute of ``node``, or return ``None``."""
    if node is None:
        return None
    v = attr(node, name)
    if v is None:
        return None
    return parse_number(v)
