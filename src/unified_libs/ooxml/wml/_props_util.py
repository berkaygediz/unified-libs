# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Shared helpers for property-bag memoization."""

from __future__ import annotations

from typing import Any

from unified_libs.xml.model import XmlNode
from unified_libs.xml.nodes import attr

#: Signature tags. A signature is a flat tuple whose elements are one of these
#: sentinel objects or strings. A tag is never equal to a string, and child
#: boundaries are marked by ``_END``, so the shape is unambiguous without a
#: delimiter byte: after ``_ELEM`` come the tag name, strictly alternating
#: attribute key/value pairs, its descendants, and ``_END``.
_TEXT = object()
_ELEM = object()
_END = object()


def _bag_sig(node: XmlNode) -> tuple[Any, ...]:
    """Return an order-sensitive content signature for an rPr/pPr subtree.

    The signature is text-inclusive (only w:rPrChange / w:pPrChange consume
    text, via stringify): equal signatures imply an identical decode; unequal
    ones may only miss memo hits.

    The traversal is iterative and the tuple is flat, so deeply nested bags
    cannot overflow the Python call stack or create deeply nested tuples for
    hashing.
    """
    out: list[Any] = []
    stack: list[XmlNode | str | object] = list(reversed(node.children))
    while stack:
        child = stack.pop()
        if child is _END:
            out.append(_END)
        elif isinstance(child, str):
            out.append(_TEXT)
            out.append(child)
        else:
            out.append(_ELEM)
            out.append(child.tagName)
            items = tuple(child.attributes.items())
            if len(items) > 1:
                items = tuple(sorted(items))
            for key, value in items:
                out.append(key)
                out.append(value)
            out.append(_END)
            stack.extend(reversed(child.children))
    return tuple(out)


def _bag_val(bag: dict[str, XmlNode], tag_name: str) -> str | None:
    """Return the ``w:val`` attribute of a child in a pre-indexed bag."""
    child = bag.get(tag_name)
    return attr(child, "w:val") if child is not None else None
