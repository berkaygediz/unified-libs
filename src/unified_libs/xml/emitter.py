# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Byte-faithful serializer for the owned XML core."""

from __future__ import annotations

from collections.abc import Sequence

from .model import XmlNode

__all__ = ["stringify_verbatim"]


def _encode_basic(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _escape_attr_value(s: str) -> str:
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def stringify_verbatim(node: XmlNode | str | Sequence[XmlNode | str]) -> str:
    """Serialize a tree to markup, preserving whitespace exactly.

    Never trims text children or attribute values, always uses double-quoted
    attributes, and leaves processing instruction content untouched. It exists
    for tracked-change and settings subtrees that Word expects to survive a
    load/save cycle byte-identically. Comments (element nodes whose tag
    starts with ``!``) are dropped.
    """
    if not node:
        return ""
    buf: list[str] = []

    def write_children(items: Sequence[XmlNode | str]) -> None:
        for item in items:
            if isinstance(item, str):
                buf.append(_encode_basic(item))
            elif item:
                write_node(item)

    def write_node(t: XmlNode) -> None:
        if t.tagName[:1] == "!":
            return
        buf.append("<" + t.tagName)
        for name, value in t.attributes.items():
            buf.append(" " + name + '="' + _escape_attr_value(value) + '"')
        if t.tagName[:1] != "?":
            buf.append(">")
            write_children(t.children)
            buf.append("</" + t.tagName + ">")
        else:
            if t.children:
                content = " ".join(c for c in t.children if isinstance(c, str))
                if content:
                    buf.append(" " + content)
            buf.append("?>")

    if isinstance(node, (XmlNode, str)):
        items: list[XmlNode | str] = [node]
    else:
        items = list(node)
    write_children(items)
    return "".join(buf)
