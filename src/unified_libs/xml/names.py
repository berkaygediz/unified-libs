# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""XML 1.0 name helpers shared by the reader and writers."""

from __future__ import annotations

from .entities import is_valid_codepoint

__all__ = ["is_name_char", "is_name_start", "is_valid_name"]


def is_name_start(ch: str) -> bool:
    """Whether ``ch`` may start an XML name."""
    if ch in "_:":
        return True
    o = ord(ch)
    if 0x41 <= o <= 0x5A or 0x61 <= o <= 0x7A:
        return True
    return o > 0x7F and is_valid_codepoint(o)


def is_name_char(ch: str) -> bool:
    """Whether ``ch`` may continue an XML name."""
    return is_name_start(ch) or ch in "-.0123456789"


def is_valid_name(name: str) -> bool:
    """Whether ``name`` is a non-empty XML name accepted by the reader."""
    return bool(name) and is_name_start(name[0]) and all(is_name_char(c) for c in name[1:])
