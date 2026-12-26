# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-Python OOXML and OpenDocument encryption inspection, verification, and decryption.

Detection helpers (:func:`is_encrypted_ooxml`, :func:`inspect_ooxml_encryption`,
:func:`is_encrypted_odt`, :func:`inspect_odt_encryption`) are non-throwing: malformed
containers, missing streams, and truncated headers return ``False`` / ``None``.

Decryption supports MS-OFFCRYPTO Agile (v4.4, AES-128/192/256 CBC/CFB with SHA-1..SHA-512
and DataIntegrity HMAC), MS-OFFCRYPTO Standard (v2.2/3.2/4.2, AES-128/192/256 ECB with
SHA-1), and ODF 1.2/1.3 (PBKDF2 + AES-256-CBC / Blowfish-CFB-64), using only the Python
standard library with a pluggable :class:`AesCipher` backend protocol.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

# One-way dependency: ooxml_crypto reuses the canonical CFB reader;
# cfb never imports ooxml_crypto or any other unified_libs package.
from unified_libs.cfb import CfbError, CfbFile

from ._aes import (
    AesCipher,
    PurePythonAesCipher,
    blowfish_cfb_decrypt,
    blowfish_cfb_encrypt,
    default_aes_cipher,
)
from ._agile import (
    AgileDataIntegrity,
    AgileEncryptionInfo,
    AgileKeyData,
    AgilePasswordEncryptor,
    decrypt_agile_package,
    encrypt_agile_package,
    parse_agile_encryption_info,
    verify_agile_password,
)
from ._cfb_writer import build_ooxml_cfb
from ._errors import (
    EncryptedDocumentError,
    EncryptionIntegrityError,
    InvalidPasswordError,
    UnsupportedEncryptionError,
)
from ._odt import (
    OdtEncryptedEntry,
    OdtEncryptionInfo,
    decrypt_odt,
    encrypt_odt,
    inspect_odt_encryption,
    is_encrypted_odt,
)
from ._standard import (
    StandardEncryptionInfo,
    decrypt_standard_package,
    parse_standard_encryption_info,
    verify_standard_password,
)

__all__ = [
    "AesCipher",
    "AgileDataIntegrity",
    "AgileEncryptionInfo",
    "AgileKeyData",
    "AgilePasswordEncryptor",
    "EncryptedDocumentError",
    "EncryptionInfoHeader",
    "EncryptionIntegrityError",
    "InvalidPasswordError",
    "OdtEncryptedEntry",
    "OdtEncryptionInfo",
    "PurePythonAesCipher",
    "StandardEncryptionInfo",
    "UnsupportedEncryptionError",
    "blowfish_cfb_decrypt",
    "blowfish_cfb_encrypt",
    "decrypt_odt",
    "decrypt_ooxml",
    "default_aes_cipher",
    "encrypt_odt",
    "encrypt_ooxml_agile",
    "inspect_odt_encryption",
    "inspect_ooxml_encryption",
    "is_encrypted_odt",
    "is_encrypted_ooxml",
    "parse_encryption_info",
    "verify_ooxml_password",
]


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


def _read_ooxml_streams(data: bytes) -> tuple[bytes, bytes]:
    if not data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        raise EncryptionIntegrityError("Input is not an OLE2/CFB encrypted OOXML container.")
    try:
        cfb = CfbFile(data)
    except CfbError as exc:
        raise EncryptionIntegrityError(f"Malformed CFB container: {exc}") from exc
    entries = {entry.name: entry for entry in cfb.entries if entry.kind == 2}
    if "EncryptionInfo" not in entries or "EncryptedPackage" not in entries:
        raise EncryptionIntegrityError(
            "CFB container does not contain EncryptionInfo and EncryptedPackage streams."
        )
    try:
        info_bytes = cfb.read("EncryptionInfo")
        pkg_bytes = cfb.read("EncryptedPackage")
    except CfbError as exc:
        raise EncryptionIntegrityError(f"Failed to read encrypted OOXML streams: {exc}") from exc
    if info_bytes is None or pkg_bytes is None:
        raise EncryptionIntegrityError("Encrypted OOXML streams could not be read.")
    return info_bytes, pkg_bytes


def parse_encryption_info(
    data: bytes,
) -> AgileEncryptionInfo | StandardEncryptionInfo | None:
    """Parse detailed MS-OFFCRYPTO Agile or Standard metadata from a CFB container.

    Returns ``None`` when ``data`` is not an encrypted OOXML container or has an
    unrecognized version header. Raises :class:`EncryptionIntegrityError` or
    :class:`UnsupportedEncryptionError` for malformed Agile/Standard payloads.
    """
    header = inspect_ooxml_encryption(data)
    if header is None:
        return None
    info_bytes, _ = _read_ooxml_streams(data)
    if header.kind == "agile":
        return parse_agile_encryption_info(info_bytes)
    if header.kind == "standard":
        return parse_standard_encryption_info(info_bytes)
    raise UnsupportedEncryptionError(
        f"Unsupported OOXML encryption version {header.version_major}.{header.version_minor}."
    )


def verify_ooxml_password(
    data: bytes,
    password: str,
    *,
    cipher: AesCipher | None = None,
) -> bool:
    """Return ``True`` when ``password`` verifies against an encrypted OOXML package."""
    info = parse_encryption_info(data)
    if info is None:
        raise EncryptionIntegrityError("Input is not a valid encrypted OOXML package.")
    if isinstance(info, AgileEncryptionInfo):
        return verify_agile_password(info, password, cipher=cipher)
    return verify_standard_password(info, password, cipher=cipher)


def decrypt_ooxml(
    data: bytes,
    password: str,
    *,
    cipher: AesCipher | None = None,
    verify_integrity: bool = True,
) -> bytes:
    """Decrypt an MS-OFFCRYPTO Agile or Standard OOXML container to raw ZIP bytes."""
    info_bytes, pkg_bytes = _read_ooxml_streams(data)
    if len(info_bytes) < 4:
        raise EncryptionIntegrityError("EncryptionInfo stream is truncated.")
    major, minor = struct.unpack_from("<HH", info_bytes, 0)
    if (major, minor) == (4, 4):
        agile = parse_agile_encryption_info(info_bytes)
        return decrypt_agile_package(
            agile, pkg_bytes, password, cipher=cipher, verify_integrity=verify_integrity
        )
    if major in (2, 3, 4) and minor == 2:
        standard = parse_standard_encryption_info(info_bytes)
        return decrypt_standard_package(standard, pkg_bytes, password, cipher=cipher)
    raise UnsupportedEncryptionError(
        f"Unsupported OOXML encryption version {major}.{minor}."
    )


def encrypt_ooxml_agile(
    package_bytes: bytes,
    password: str,
    *,
    spin_count: int = 100_000,
    key_bits: int = 256,
    hash_algorithm: str = "SHA512",
    cipher: AesCipher | None = None,
) -> bytes:
    """Encrypt raw OOXML ZIP bytes into an MS-OFFCRYPTO Agile v4.4 CFB container."""
    info_stream, pkg_stream = encrypt_agile_package(
        package_bytes,
        password,
        spin_count=spin_count,
        key_bits=key_bits,
        hash_algorithm=hash_algorithm,
        cipher=cipher,
    )
    return build_ooxml_cfb(
        {
            "EncryptionInfo": info_stream,
            "EncryptedPackage": pkg_stream,
        }
    )
