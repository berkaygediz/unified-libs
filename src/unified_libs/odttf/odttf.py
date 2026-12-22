# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Obfuscated font (.odttf) helpers for DOCX font embedding (Axis B).

Word protects embedded fonts by XOR-ing the first 32 bytes of the font with the 16-byte
``w:fontKey`` GUID. The algorithm (same as the OCF layout used by EPUB) is:
"""

from __future__ import annotations

import uuid

__all__ = ["deobfuscate_odttf", "new_font_key", "obfuscate_odttf"]


def _key_bytes(font_key: str) -> bytes:
    hex_str = "".join(ch for ch in font_key if ch.isalnum())
    if len(hex_str) != 32:
        raise ValueError(f"fontKey must be a 16-byte GUID, got: {font_key!r}")
    raw = bytes.fromhex(hex_str)
    if len(raw) != 16:
        raise ValueError(f"fontKey must decode to 16 bytes, got {len(raw)}")
    return raw[::-1]


def obfuscate_odttf(data: bytes, font_key: str) -> bytes:
    """XOR the first 32 bytes of ``data`` with the reversed GUID key."""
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
