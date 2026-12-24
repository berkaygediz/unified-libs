# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""unified-libs standalone XML parser, model, emitter, and writer."""

from __future__ import annotations

from . import nodes
from .emitter import stringify_verbatim
from .entities import XML_WS_CLASS, decode_entities, xml_trim
from .fastparse import parse_with_expat
from .model import XmlNode, is_element_node
from .reader import XmlError, parse_strict
from .write import (
    WML_NS,
    XML_DECL,
    Attrs,
    el,
    escape_text,
    text_el,
    xml_value_text,
)

__all__ = [
    "Attrs",
    "WML_NS",
    "XML_DECL",
    "XML_WS_CLASS",
    "XmlError",
    "XmlNode",
    "decode_entities",
    "el",
    "escape_text",
    "is_element_node",
    "nodes",
    "parse_strict",
    "parse_with_expat",
    "stringify_verbatim",
    "text_el",
    "xml_trim",
    "xml_value_text",
]
