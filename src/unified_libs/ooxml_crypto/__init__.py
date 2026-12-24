# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-Python OOXML encryption detection and MS-OFFCRYPTO metadata parser.

Detection is non-throwing: malformed containers, missing streams and truncated
headers return ``False`` / ``None``. Callers that require an unprotected
package use :class:`EncryptedDocumentError` as their own fail-closed error;
these helpers return values instead of raising it.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

# One-way dependency: ooxml_crypto reuses the canonical CFB reader;
# cfb never imports ooxml_crypto or any other unified_libs package.
from unified_libs.cfb import CfbError, CfbFile

__all__ = [
    "EncryptedDocumentError",
    "EncryptionInfoHeader",
    "inspect_ooxml_encryption",
    "is_encrypted_ooxml",
]


class EncryptedDocumentError(ValueError):
    """Raised by callers when password-protected OOXML input is unacceptable.

    The detection helpers in this package are deliberately non-throwing and
    report encryption through their return values; they never raise this
    error themselves. It is exported so applications share one exception type
    when they choose to fail closed.
    """


@dataclass(frozen=True, slots=True)
class EncryptionInfoHeader:
    version_major: int
    version_minor: int
    kind: str  # "agile" | "standard" | "extensible"


def is_encrypted_ooxml(data: bytes) -> bool:
    """Return True when ``data`` is a CFB container holding both OOXML streams.

    Only directory entries of kind 2 (streams) count; storages that merely
    share the ``EncryptionInfo`` or ``EncryptedPackage`` names are ignored.
    Malformed containers return ``False`` instead of raising.
    """
    if not data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return False
    try:
        cfb = CfbFile(data)
    except CfbError:
        return False
    streams = {entry.name for entry in cfb.entries if entry.kind == 2}
    return "EncryptionInfo" in streams and "EncryptedPackage" in streams


def inspect_ooxml_encryption(data: bytes) -> EncryptionInfoHeader | None:
    """Read the MS-OFFCRYPTO EncryptionInfo version header if present.

    Returns ``None`` for non-encrypted, malformed, or truncated EncryptionInfo
    streams (fewer than four bytes) rather than raising.
    """
    if not is_encrypted_ooxml(data):
        return None
    try:
        cfb = CfbFile(data)
        info = cfb.read("EncryptionInfo")
    except CfbError:
        return None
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
