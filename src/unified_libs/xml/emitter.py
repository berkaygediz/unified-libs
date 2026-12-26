# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Byte-faithful serializer for the owned XML core."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from .model import XmlNode
from .names import is_valid_name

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


def _validate_tag(tag: str) -> None:
    if tag.startswith("!"):
        return
    if tag.startswith("?"):
        if len(tag) == 1 or not is_valid_name(tag[1:]):
            raise ValueError(f"invalid processing instruction target {tag[1:]!r}")
        return
    if not is_valid_name(tag):
        raise ValueError(f"invalid XML tag name {tag!r}")


def stringify_verbatim(node: XmlNode | str | Sequence[XmlNode | str]) -> str:
    """Serialize a tree to markup, preserving whitespace exactly.

    Never trims text children or attribute values, always uses double-quoted
    attributes, and leaves processing instruction content untouched. Tag and
    attribute names must be valid XML names (processing instruction targets are
    validated after the leading ``?``); invalid names raise ``ValueError``.
    Comment nodes (tag starts with ``!``) are dropped. The traversal is
    iterative so deeply nested trees do not overflow the Python call stack. It
    exists for tracked-change and settings subtrees that OOXML expects to
    survive a load/save cycle byte-identically.
    """
    if not node:
        return ""
    buf: list[str] = []
    if isinstance(node, (XmlNode, str)):
        items: list[XmlNode | str] = [node]
    else:
        items = list(node)
    stack: list[tuple[str, Any]] = []
    for item in reversed(items):
        if isinstance(item, str):
            stack.append(("text", item))
        elif item:
            stack.append(("node", item))
    while stack:
        kind, payload = stack.pop()
        if kind == "text":
            buf.append(_encode_basic(payload))
            continue
        if kind == "close":
            buf.append(payload)
            continue
        t: XmlNode = payload
        tag = t.tagName
        if tag[:1] == "!":
            continue
        _validate_tag(tag)
        buf.append("<" + tag)
        for name, value in t.attributes.items():
            if not is_valid_name(name):
                raise ValueError(f"invalid XML attribute name {name!r}")
            buf.append(" " + name + '="' + _escape_attr_value(value) + '"')
        if tag[:1] != "?":
            buf.append(">")
            stack.append(("close", "</" + tag + ">"))
            for child in reversed(t.children):
                if isinstance(child, str):
                    stack.append(("text", child))
                elif child:
                    stack.append(("node", child))
        else:
            if t.children:
                content = " ".join(c for c in t.children if isinstance(c, str))
                if content:
                    buf.append(" " + content)
            buf.append("?>")
    return "".join(buf)
