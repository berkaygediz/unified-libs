# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""MS-OFFCRYPTO Standard Encryption (v2.2 / v3.2 / v4.2) parser, verifier, and decryptor."""

from __future__ import annotations

import hashlib
import hmac
import struct
from dataclasses import dataclass
from typing import Final

from ._aes import AesCipher, default_aes_cipher
from ._errors import (
    EncryptionIntegrityError,
    InvalidPasswordError,
    UnsupportedEncryptionError,
)

__all__ = [
    "StandardEncryptionInfo",
    "decrypt_standard_package",
    "parse_standard_encryption_info",
    "verify_standard_password",
]

_ALG_AES_128: Final = 0x0000660E
_ALG_AES_192: Final = 0x0000660F
_ALG_AES_256: Final = 0x00006610
_ALG_HASH_SHA1: Final = 0x00008004
_FLAG_AES: Final = 0x00000020
_STANDARD_SPIN_COUNT: Final = 50_000
_MAX_UNENCRYPTED_BYTES: Final = 1 << 30


@dataclass(frozen=True, slots=True)
class StandardEncryptionInfo:
    version_major: int
    version_minor: int
    flags: int
    header_flags: int
    alg_id: int
    alg_id_hash: int
    key_size: int
    provider_type: int
    csp_name: str
    salt: bytes
    encrypted_verifier: bytes
    verifier_hash_size: int
    encrypted_verifier_hash: bytes


def parse_standard_encryption_info(stream: bytes) -> StandardEncryptionInfo:
    """Parse an MS-OFFCRYPTO Standard ``EncryptionInfo`` binary stream."""
    if len(stream) < 12:
        raise EncryptionIntegrityError("Standard EncryptionInfo stream is truncated.")
    major, minor, flags, header_size = struct.unpack_from("<HHII", stream, 0)
    if minor != 2 or major not in (2, 3, 4):
        raise UnsupportedEncryptionError(
            f"Expected Standard EncryptionInfo v2.2/3.2/4.2, got v{major}.{minor}."
        )
    header_start = 12
    header_end = header_start + header_size
    if header_size < 32 or header_end > len(stream):
        raise EncryptionIntegrityError("Standard EncryptionHeader is truncated.")

    (
        header_flags,
        _size_extra,
        alg_id,
        alg_id_hash,
        key_size,
        provider_type,
        _reserved1,
        _reserved2,
    ) = struct.unpack_from("<8I", stream, header_start)
    raw_csp = stream[header_start + 32 : header_end]
    csp_name = raw_csp.decode("utf-16-le", errors="replace").rstrip("\x00")

    verifier_offset = header_end
    if verifier_offset + 4 > len(stream):
        raise EncryptionIntegrityError("Standard EncryptionVerifier is truncated.")
    (salt_size,) = struct.unpack_from("<I", stream, verifier_offset)
    verifier_offset += 4
    if salt_size != 16 or verifier_offset + salt_size + 16 + 4 > len(stream):
        raise EncryptionIntegrityError("Standard EncryptionVerifier has invalid saltSize.")

    salt = stream[verifier_offset : verifier_offset + salt_size]
    verifier_offset += salt_size
    encrypted_verifier = stream[verifier_offset : verifier_offset + 16]
    verifier_offset += 16
    (verifier_hash_size,) = struct.unpack_from("<I", stream, verifier_offset)
    verifier_offset += 4

    # AES Standard encryption stores 32 bytes for the SHA-1 verifier hash.
    remaining = stream[verifier_offset:]
    if len(remaining) < 32:
        raise EncryptionIntegrityError("Standard encryptedVerifierHash is truncated.")
    encrypted_verifier_hash = remaining[:32]

    if key_size == 0:
        if alg_id == _ALG_AES_192:
            key_size = 192
        elif alg_id == _ALG_AES_256:
            key_size = 256
        else:
            key_size = 128

    return StandardEncryptionInfo(
        version_major=major,
        version_minor=minor,
        flags=flags,
        header_flags=header_flags,
        alg_id=alg_id,
        alg_id_hash=alg_id_hash,
        key_size=key_size,
        provider_type=provider_type,
        csp_name=csp_name,
        salt=salt,
        encrypted_verifier=encrypted_verifier,
        verifier_hash_size=verifier_hash_size,
        encrypted_verifier_hash=encrypted_verifier_hash,
    )


def _derive_standard_key(info: StandardEncryptionInfo, password: str) -> bytes:
    if info.alg_id not in (0, _ALG_AES_128, _ALG_AES_192, _ALG_AES_256):
        raise UnsupportedEncryptionError(
            f"Unsupported Standard encryption algorithm id 0x{info.alg_id:08X}."
        )
    if info.alg_id == 0 and not (info.header_flags & _FLAG_AES):
        raise UnsupportedEncryptionError("Standard RC4 encryption is not supported.")
    if info.alg_id_hash not in (0, _ALG_HASH_SHA1):
        raise UnsupportedEncryptionError(
            f"Unsupported Standard hash algorithm id 0x{info.alg_id_hash:08X}."
        )
    if info.key_size not in (128, 192, 256):
        raise UnsupportedEncryptionError(
            f"Unsupported Standard AES key size: {info.key_size} bits."
        )

    sha1 = hashlib.sha1
    digest = sha1(info.salt + password.encode("utf-16-le")).digest()
    pack_u32 = struct.Struct("<I").pack
    for i in range(_STANDARD_SPIN_COUNT):
        digest = sha1(pack_u32(i) + digest).digest()
    h_final = sha1(digest + pack_u32(0)).digest()

    buf1 = bytes(b ^ 0x36 for b in h_final) + b"\x36" * (64 - len(h_final))
    buf2 = bytes(b ^ 0x5C for b in h_final) + b"\x5c" * (64 - len(h_final))
    x1 = sha1(buf1).digest()
    x2 = sha1(buf2).digest()
    return (x1 + x2)[: info.key_size // 8]


def verify_standard_password(
    info: StandardEncryptionInfo,
    password: str,
    cipher: AesCipher | None = None,
) -> bool:
    """Return ``True`` when ``password`` matches the Standard verifier."""
    active_cipher = cipher or default_aes_cipher()
    key = _derive_standard_key(info, password)
    verifier = active_cipher.decrypt_ecb(key, info.encrypted_verifier)
    verifier_hash = active_cipher.decrypt_ecb(key, info.encrypted_verifier_hash)[
        : info.verifier_hash_size
    ]
    expected = hashlib.sha1(verifier).digest()[: info.verifier_hash_size]
    return hmac.compare_digest(expected, verifier_hash)


def decrypt_standard_package(
    info: StandardEncryptionInfo,
    encrypted_package: bytes,
    password: str,
    cipher: AesCipher | None = None,
) -> bytes:
    """Decrypt an MS-OFFCRYPTO Standard AES-ECB ``EncryptedPackage`` stream."""
    active_cipher = cipher or default_aes_cipher()
    key = _derive_standard_key(info, password)
    verifier = active_cipher.decrypt_ecb(key, info.encrypted_verifier)
    verifier_hash = active_cipher.decrypt_ecb(key, info.encrypted_verifier_hash)[
        : info.verifier_hash_size
    ]
    expected = hashlib.sha1(verifier).digest()[: info.verifier_hash_size]
    if not hmac.compare_digest(expected, verifier_hash):
        raise InvalidPasswordError("Incorrect password for encrypted OOXML document.")

    if len(encrypted_package) < 8:
        raise EncryptionIntegrityError("EncryptedPackage stream is truncated.")
    unencrypted_size = struct.unpack_from("<Q", encrypted_package, 0)[0]
    ciphertext = encrypted_package[8:]
    if unencrypted_size > _MAX_UNENCRYPTED_BYTES or unencrypted_size > len(ciphertext):
        raise EncryptionIntegrityError("EncryptedPackage declares an invalid unencrypted size.")
    if len(ciphertext) % 16 != 0:
        raise EncryptionIntegrityError("Standard EncryptedPackage payload is not block-aligned.")
    return active_cipher.decrypt_ecb(key, ciphertext)[:unencrypted_size]
