# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Parse OPC XML metadata parts into lightweight element trees.

The owned :mod:`unified_libs.xml` reader is the one-way dependency for
decode/parse behavior; this helper maps parse failures to :class:`PackageError`.
No DTD or external entity handling is enabled by either parser path.
"""

from __future__ import annotations

from unified_libs.xml import XmlNode, is_element_node, parse_strict, parse_with_expat
from unified_libs.xml.nodes import attr, children, root_el

from .errors import PackageError

__all__ = ["attr", "children", "parse_part_xml", "root_el"]


def parse_part_xml(text: str, part_name: str) -> list[XmlNode]:
    """Parse ``text`` as element nodes, or raise ``MALFORMED_XML`` naming the part."""
    try:
        fast = parse_with_expat(text)
        nodes = fast if fast is not None else parse_strict(text)
        return [node for node in nodes if is_element_node(node)]
    except Exception as exc:
        raise PackageError("MALFORMED_XML", f"Failed to parse {part_name}: {exc}") from None
