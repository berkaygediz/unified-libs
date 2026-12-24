# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Validate OPC part names and resolve package relationship targets."""

from __future__ import annotations

import re
from urllib.parse import unquote

__all__ = [
    "is_safe_part_name",
    "normalize_part_name",
    "resolve_relationship_target",
]

_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_CONTROL_LIMIT = 0x20
_DELETE = 0x7F
_RESERVED_DEVICE_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        "CONIN$",
        "CONOUT$",
        "CLOCK$",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)


def _has_control(value: str) -> bool:
    """Return True when ``value`` contains an ASCII control character."""
    return any(ord(ch) < _CONTROL_LIMIT or ord(ch) == _DELETE for ch in value)


def _is_reserved_device(segment: str) -> bool:
    """Return True for a Windows reserved device name (with or without extension)."""
    stem = segment.rstrip(" .").split(".", 1)[0].rstrip(" ")
    return stem.upper() in _RESERVED_DEVICE_NAMES


def _safe_segment(segment: str, *, first: bool) -> bool:
    """Return True when one path segment is non-empty and cannot traverse."""
    if not segment or segment in (".", ".."):
        return False
    if "%" in segment:
        decoded = unquote(segment)
        if decoded != segment and (
            decoded in (".", "..")
            or "/" in decoded
            or "\\" in decoded
            or _has_control(decoded)
        ):
            return False
    else:
        decoded = segment
    if ":" in segment or ":" in decoded:
        return False
    if _is_reserved_device(segment) or _is_reserved_device(decoded):
        return False
    return True


def is_safe_part_name(name: str) -> bool:
    """Return True when ``name`` is a safe, relative OPC zip part name.

    Package part names use forward slashes, contain no empty, dot, or parent
    segments, no colons, and no Windows reserved device names. They never
    start with ``/`` or a URI scheme / Windows drive. Percent-encoded
    traversal, path separators, colons, and reserved names are rejected.
    """
    if not isinstance(name, str) or not name:
        return False
    if name.startswith("/") or name.endswith("/") or "\\" in name:
        return False
    if _has_control(name):
        return False
    segments = name.split("/")
    return all(_safe_segment(segment, first=index == 0) for index, segment in enumerate(segments))


def normalize_part_name(part_name: str) -> str | None:
    """Normalize a content-type PartName to a safe zip part name, or ``None``."""
    if not isinstance(part_name, str):
        return None
    name = part_name[1:] if part_name.startswith("/") else part_name
    return name if is_safe_part_name(name) else None


def resolve_relationship_target(base_dir: str, target: str) -> str | None:
    """Resolve an internal relationship target against ``base_dir``, or ``None``.

    ``base_dir`` is the source part's directory without a trailing slash (``""``
    for the package root). Fragments and queries are ignored for part lookup.
    Root escapes, unsafe names, drives, URI schemes, and encoded traversal are
    rejected.
    """
    if not isinstance(base_dir, str) or not isinstance(target, str):
        return None
    if _has_control(target) or "\\" in target:
        return None
    if base_dir:
        if not is_safe_part_name(base_dir):
            return None
    path = target.split("#", 1)[0].split("?", 1)[0]
    if not path or path.startswith("//") or _SCHEME.match(path):
        return None
    if path.startswith("/"):
        parts: list[str] = []
    elif base_dir:
        parts = base_dir.split("/")
    else:
        parts = []
    for segment in path.split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            if not parts:
                return None
            parts.pop()
            continue
        if not _safe_segment(segment, first=not parts):
            return None
        parts.append(segment)
    if not parts:
        return None
    resolved = "/".join(parts)
    return resolved if is_safe_part_name(resolved) else None
