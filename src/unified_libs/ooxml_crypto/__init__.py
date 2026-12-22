# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-Python OOXML encryption detection and MS-OFFCRYPTO metadata parser."""

from __future__ import annotations

import struct
from dataclasses import dataclass

from ._cfb import CfbError, CfbFile

__all__ = [
    "EncryptedDocumentError",
    "EncryptionInfoHeader",
    "inspect_ooxml_encryption",
    "is_encrypted_ooxml",
]


class EncryptedDocumentError(ValueError):
    """Raised when an OOXML package is password-protected and requires decryption."""


@dataclass(frozen=True, slots=True)
class EncryptionInfoHeader:
    version_major: int
    version_minor: int
    kind: str  # "agile" | "standard" | "extensible"


def is_encrypted_ooxml(data: bytes) -> bool:
    """Return True when ``data`` is a CFB container holding OOXML EncryptionInfo."""
    if not data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return False
    try:
        cfb = CfbFile(data)
        names = {e.name for e in cfb.entries}
        return "EncryptionInfo" in names and "EncryptedPackage" in names
    except CfbError:
        return False


def inspect_ooxml_encryption(data: bytes) -> EncryptionInfoHeader | None:
    """Read the MS-OFFCRYPTO EncryptionInfo version header if present."""
    if not is_encrypted_ooxml(data):
        return None
    cfb = CfbFile(data)
    info = cfb.read("EncryptionInfo")
    if info is None or len(info) < 4:
        return None
    major, minor = struct.unpack_from("<HH", info, 0)
    if major == 4 and minor == 4:
        kind = "agile"
    elif major in (2, 3, 4) and minor == 2:
        kind = "standard"
    else:
        kind = "extensible"
    return EncryptionInfoHeader(version_major=major, version_minor=minor, kind=kind)
