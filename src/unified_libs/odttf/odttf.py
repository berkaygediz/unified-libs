# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Obfuscated font (.odttf) helpers for DOCX font embedding.

OOXML protects embedded fonts by XOR-ing the first 32 bytes of the font data
with the 16-byte ``w:fontKey`` GUID repeated twice. The algorithm is:

1. Parse the GUID's 32 hexadecimal digits (with or without the standard
   8-4-4-4-12 hyphens) as 16 bytes in big-endian byte order.
2. Reverse those 16 bytes to form the XOR key.
3. XOR byte ``i`` of the data with ``key[i % 16]`` for ``i`` in ``0..31``;
   bytes beyond the first 32 pass through unchanged.

Obfuscation and deobfuscation are the same operation.
"""

from __future__ import annotations

import re
import uuid

__all__ = ["deobfuscate_odttf", "new_font_key", "obfuscate_odttf"]

_HEX_KEY_RE = re.compile(r"[0-9A-Fa-f]{32}")
_GUID_KEY_RE = re.compile(
    r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}"
)


def _key_bytes(font_key: str) -> bytes:
    """Validate ``font_key`` and return its 16 reversed GUID bytes."""
    if not isinstance(font_key, str):
        raise ValueError(
            "fontKey must be a 32-hex-digit GUID string, "
            f"got {type(font_key).__name__}"
        )
    if _HEX_KEY_RE.fullmatch(font_key) is not None:
        hex_str = font_key
    elif _GUID_KEY_RE.fullmatch(font_key) is not None:
        hex_str = font_key.replace("-", "")
    else:
        raise ValueError(
            "fontKey must be 32 ASCII hex digits with optional standard "
            f"8-4-4-4-12 GUID hyphens, got: {font_key!r}"
        )
    raw = bytes.fromhex(hex_str)
    if len(raw) != 16:
        raise ValueError(f"fontKey must decode to 16 bytes, got {len(raw)}")
    return raw[::-1]


def obfuscate_odttf(data: bytes, font_key: str) -> bytes:
    """XOR the first 32 bytes of ``data`` with the reversed GUID key.

    At least 32 bytes are required; bytes after the first 32 are copied
    unchanged. ``font_key`` must be 32 ASCII hex digits, optionally formatted
    as a standard 8-4-4-4-12 GUID.
    """
    if len(data) < 32:
        raise ValueError("odttf obfuscation needs at least 32 bytes of font data")
    key = _key_bytes(font_key)
    out = bytearray(data)
    for i in range(32):
        out[i] ^= key[i % 16]
    return bytes(out)


def deobfuscate_odttf(data: bytes, font_key: str) -> bytes:
    """The obfuscation is symmetric; this is an alias for clarity."""
    return obfuscate_odttf(data, font_key)


def new_font_key() -> str:
    """Return a fresh w:fontKey GUID string with dashes."""
    return str(uuid.uuid4())
