# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Strict XML part parser with a neutral error type for WordprocessingML parts."""

from __future__ import annotations

from unified_libs.xml.fastparse import parse_with_expat
from unified_libs.xml.model import XmlNode, is_element_node
from unified_libs.xml.reader import XmlError, parse_strict

__all__ = ["WmlXmlError", "parse_wml_xml"]


class WmlXmlError(XmlError):
    """Raised when a WordprocessingML XML part cannot be parsed."""


def parse_wml_xml(text: str, part_name: str) -> list[XmlNode]:
    """Parse a WordprocessingML part, wrapping parser failures with its part name."""
    try:
        nodes = parse_with_expat(text)
        if nodes is None:
            nodes = parse_strict(text)
        return [n for n in nodes if is_element_node(n)]
    except Exception as e:
        raise WmlXmlError(f"Failed to parse {part_name}: {e}") from None
