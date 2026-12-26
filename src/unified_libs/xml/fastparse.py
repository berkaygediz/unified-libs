# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Parse a whole XML document with the expat parser CPython ships.

The owned reader in :mod:`unified_libs.xml.reader` is a per-character Python tokenizer.
It implements the tolerant subset a ``.docx`` package needs (unknown entities stay verbatim, a
valueless attribute reads as empty, comments are dropped and split the surrounding text, CDATA
stays verbatim), and those tolerances are part of the import contract. ``xml.parsers.expat``
is the C parser in the standard library, but it rejects all four of those shapes.
"""

from __future__ import annotations

from typing import Any, Final
from xml.parsers import expat

from .limits import MAX_ELEMENT_COUNT, MAX_ELEMENT_DEPTH
from .model import XmlNode
from .reader import XmlError, _is_declaration_start, _parse_declaration

__all__ = ["parse_with_expat"]

#: Markup the owned reader treats specially. A part that holds any of it uses
#: the owned reader instead, because expat would merge or reinterpret it: a
#: comment splits the surrounding text, CDATA and processing instructions become
#: their own nodes, and a DOCTYPE is rejected outright.
_UNSUPPORTED_MARKUP: Final[tuple[str, ...]] = ("<!", "<?")

_BOM: Final[str] = "\ufeff"

#: A synthetic element wrapped around the input. expat rejects a document with
#: more than one top-level element ("junk after document element"), while the
#: body importer hands over a chunk of several hundred sibling blocks. Wrapping
#: turns that chunk into one well-formed document; the wrapper's children are
#: the caller's top-level nodes and the wrapper itself never leaves this module.
_WRAPPER: Final[str] = "unified-fastparse-root"


class _Builder:
    """Collect expat events into :class:`XmlNode` trees."""

    __slots__ = ("roots", "stack", "count", "max_elements")

    def __init__(self, *, max_elements: int = MAX_ELEMENT_COUNT) -> None:
        self.roots: list[XmlNode | str] = []
        self.stack: list[tuple[str, dict[str, str], list[XmlNode | str]]] = []
        self.count = 0
        self.max_elements = max_elements

    def start(self, name: str, attrs: list[str]) -> None:
        if self.stack:
            if len(self.stack) > MAX_ELEMENT_DEPTH:
                raise _NotSupported
            self.count += 1
            if self.count > self.max_elements:
                raise _NotSupported
        attributes = {attrs[i]: attrs[i + 1] for i in range(0, len(attrs), 2)}
        self.stack.append((name, attributes, []))

    def end(self, name: str) -> None:
        if not self.stack:
            raise _NotSupported
        tag, attributes, children = self.stack.pop()
        node = XmlNode(tag, attributes, tuple(children))
        if self.stack:
            # A child is complete before its parent ends, so appending here
            # keeps document order without reserving a placeholder per element.
            self.stack[-1][2].append(node)
        else:
            # The synthetic wrapper closed; its children are the top-level nodes.
            self.roots = children

    def text(self, data: str) -> None:
        if not self.stack:
            raise _NotSupported
        children = self.stack[-1][2]
        # expat splits character data at arbitrary byte boundaries; the owned
        # reader reports one run, so adjacent strings are joined here.
        if children and isinstance(children[-1], str):
            children[-1] += data
        else:
            children.append(data)


class _NotSupported(Exception):
    """The document uses a shape the owned reader implements differently."""


def _handlers(parser: Any, builder: _Builder) -> None:
    parser.ordered_attributes = True
    parser.buffer_text = True
    parser.StartElementHandler = builder.start
    parser.EndElementHandler = builder.end
    parser.CharacterDataHandler = builder.text


def parse_with_expat(text: str, *, max_elements: int | None = None) -> list[XmlNode | str] | None:
    """Parse ``text`` into its top-level nodes, or return ``None``.

    ``None`` means this parser cannot answer within its envelope and the caller
    should use the owned strict reader instead.
    """
    limit = MAX_ELEMENT_COUNT if max_elements is None else max_elements
    if limit < 1:
        raise ValueError("max_elements must be >= 1")
    start = len(_BOM) if text.startswith(_BOM) else 0
    if _is_declaration_start(text, start):
        try:
            _, start = _parse_declaration(text, start)
        except XmlError:
            return None
    body = text[start:]
    for marker in _UNSUPPORTED_MARKUP:
        if marker in body:
            return None
    builder = _Builder(max_elements=limit)
    parser = expat.ParserCreate()
    _handlers(parser, builder)
    try:
        parser.Parse(f"<{_WRAPPER}>", False)
        parser.Parse(body, False)
        parser.Parse(f"</{_WRAPPER}>", True)
    except (expat.ExpatError, _NotSupported, ValueError, RecursionError, OverflowError):
        return None
    if builder.stack or not builder.roots:
        return None
    return builder.roots
