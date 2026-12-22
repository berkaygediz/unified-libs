# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Node model for the owned XML core."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypeGuard

__all__ = ["XmlNode", "is_element_node", "is_text_node"]


@dataclass(frozen=True, slots=True)
class XmlNode:
    """A parsed XML node.

    ``attributes`` values are always ``str`` (a valueless attribute is stored
    as ``""``). ``children`` mixes element nodes and text strings.
    """

    tagName: str
    attributes: dict[str, str]
    children: tuple[XmlNode | str, ...]


def is_element_node(node: XmlNode | str) -> TypeGuard[XmlNode]:
    """Type guard: element node?"""
    return isinstance(node, XmlNode)


def is_text_node(node: XmlNode | str) -> bool:
    """Type guard: text node (a bare string)?"""
    return isinstance(node, str)
