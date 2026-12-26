# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""MS-OFFCRYPTO Agile Encryption (v4.4) parser, verifier, decryptor, and encryptor."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Final
from xml.sax.saxutils import quoteattr

from ._aes import AesCipher, default_aes_cipher
from ._errors import (
    EncryptionIntegrityError,
    InvalidPasswordError,
    UnsupportedEncryptionError,
)

__all__ = [
    "AgileDataIntegrity",
    "AgileEncryptionInfo",
    "AgileKeyData",
    "AgilePasswordEncryptor",
    "decrypt_agile_package",
    "encrypt_agile_package",
    "parse_agile_encryption_info",
    "verify_agile_password",
]

_NS_ENC: Final = "http://schemas.microsoft.com/office/2006/encryption"
_NS_PASS: Final = "http://schemas.microsoft.com/office/2006/keyEncryptor/password"

_BLOCK_VERIFIER_HASH_INPUT: Final = b"\xfe\xa7\xd2\x76\x3b\x4b\x9e\x79"
_BLOCK_VERIFIER_HASH_VALUE: Final = b"\xd7\xaa\x0f\x6d\x30\x61\x34\x4e"
_BLOCK_ENCRYPTED_KEY_VALUE: Final = b"\x14\x6e\x0b\xe7\xab\xac\xd0\xd6"
_BLOCK_DATA_INTEGRITY_HMAC_KEY: Final = b"\x5f\xb2\xad\x01\x0c\xb9\xe1\xf6"
_BLOCK_DATA_INTEGRITY_HMAC_VALUE: Final = b"\xa0\x67\x7f\x02\xb2\x2c\x84\x33"

_SEGMENT_SIZE: Final = 4096
_MAX_XML_BYTES: Final = 1 << 20
_MAX_SPIN_COUNT: Final = 10_000_000
_MAX_UNENCRYPTED_BYTES: Final = 1 << 30

_HASH_ALGORITHMS: Final[dict[str, str]] = {
    "SHA1": "sha1",
    "SHA-1": "sha1",
    "SHA224": "sha224",
    "SHA-224": "sha224",
    "SHA256": "sha256",
    "SHA-256": "sha256",
    "SHA384": "sha384",
    "SHA-384": "sha384",
    "SHA512": "sha512",
    "SHA-512": "sha512",
    "MD5": "md5",
}


@dataclass(frozen=True, slots=True)
class AgileKeyData:
    salt_size: int
    block_size: int
    key_bits: int
    hash_size: int
    cipher_algorithm: str
    cipher_chaining: str
    hash_algorithm: str
    salt_value: bytes


@dataclass(frozen=True, slots=True)
class AgileDataIntegrity:
    encrypted_hmac_key: bytes
    encrypted_hmac_value: bytes


@dataclass(frozen=True, slots=True)
class AgilePasswordEncryptor:
    salt_size: int
    block_size: int
    key_bits: int
    hash_size: int
    cipher_algorithm: str
    cipher_chaining: str
    hash_algorithm: str
    salt_value: bytes
    spin_count: int
    encrypted_verifier_hash_input: bytes
    encrypted_verifier_hash_value: bytes
    encrypted_key_value: bytes


@dataclass(frozen=True, slots=True)
class AgileEncryptionInfo:
    version_major: int
    version_minor: int
    flags: int
    key_data: AgileKeyData
    data_integrity: AgileDataIntegrity | None
    password_encryptor: AgilePasswordEncryptor


def _resolve_hash_name(algorithm: str) -> str:
    name = _HASH_ALGORITHMS.get(algorithm.upper())
    if name is None:
        raise UnsupportedEncryptionError(f"Unsupported Agile hash algorithm: {algorithm!r}")
    return name


def _req_attr(elem: ET.Element, name: str) -> str:
    val = elem.attrib.get(name)
    if val is None or val == "":
        raise EncryptionIntegrityError(
            f"Missing required Agile EncryptionInfo attribute {name!r}."
        )
    return val


def _req_int(elem: ET.Element, name: str) -> int:
    raw = _req_attr(elem, name)
    try:
        return int(raw)
    except ValueError as exc:
        raise EncryptionIntegrityError(
            f"Invalid integer for Agile EncryptionInfo attribute {name!r}: {raw!r}"
        ) from exc


def _req_b64(elem: ET.Element, name: str) -> bytes:
    raw = _req_attr(elem, name)
    try:
        return base64.b64decode(raw, validate=True)
    except ValueError as exc:
        raise EncryptionIntegrityError(
            f"Invalid base64 for Agile EncryptionInfo attribute {name!r}."
        ) from exc


def parse_agile_encryption_info(stream: bytes) -> AgileEncryptionInfo:
    """Parse the MS-OFFCRYPTO Agile ``EncryptionInfo`` stream."""
    if len(stream) < 8:
        raise EncryptionIntegrityError("Agile EncryptionInfo stream is truncated.")
    major, minor, flags = struct.unpack_from("<HHI", stream, 0)
    if (major, minor) != (4, 4):
        raise UnsupportedEncryptionError(
            f"Expected Agile EncryptionInfo v4.4, got v{major}.{minor}."
        )
    xml_bytes = stream[8:].rstrip(b"\x00")
    if not xml_bytes or len(xml_bytes) > _MAX_XML_BYTES:
        raise EncryptionIntegrityError("Agile EncryptionInfo XML is empty or exceeds size budget.")
    upper_prefix = xml_bytes[:4096].upper()
    if b"<!DOCTYPE" in upper_prefix or b"<!ENTITY" in upper_prefix:
        raise EncryptionIntegrityError("DTD declarations are forbidden in EncryptionInfo XML.")
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise EncryptionIntegrityError(f"Malformed Agile EncryptionInfo XML: {exc}") from exc

    key_data_el = root.find(f"{{{_NS_ENC}}}keyData")
    if key_data_el is None:
        raise EncryptionIntegrityError("Agile EncryptionInfo XML is missing <keyData>.")
    key_data = AgileKeyData(
        salt_size=_req_int(key_data_el, "saltSize"),
        block_size=_req_int(key_data_el, "blockSize"),
        key_bits=_req_int(key_data_el, "keyBits"),
        hash_size=_req_int(key_data_el, "hashSize"),
        cipher_algorithm=_req_attr(key_data_el, "cipherAlgorithm"),
        cipher_chaining=_req_attr(key_data_el, "cipherChaining"),
        hash_algorithm=_req_attr(key_data_el, "hashAlgorithm"),
        salt_value=_req_b64(key_data_el, "saltValue"),
    )

    integrity_el = root.find(f"{{{_NS_ENC}}}dataIntegrity")
    data_integrity: AgileDataIntegrity | None = None
    if integrity_el is not None:
        data_integrity = AgileDataIntegrity(
            encrypted_hmac_key=_req_b64(integrity_el, "encryptedHmacKey"),
            encrypted_hmac_value=_req_b64(integrity_el, "encryptedHmacValue"),
        )

    encryptors_el = root.find(f"{{{_NS_ENC}}}keyEncryptors")
    if encryptors_el is None:
        raise EncryptionIntegrityError("Agile EncryptionInfo XML is missing <keyEncryptors>.")

    pass_el: ET.Element | None = None
    for ke in encryptors_el.findall(f"{{{_NS_ENC}}}keyEncryptor"):
        uri = ke.attrib.get("uri", "")
        if uri == _NS_PASS:
            pass_el = ke.find(f"{{{_NS_PASS}}}encryptedKey")
            if pass_el is not None:
                break
    if pass_el is None:
        raise UnsupportedEncryptionError(
            "Agile EncryptionInfo does not contain a password key encryptor."
        )

    spin_count = _req_int(pass_el, "spinCount")
    if spin_count < 0 or spin_count > _MAX_SPIN_COUNT:
        raise EncryptionIntegrityError(f"Agile spinCount out of range: {spin_count}.")

    password_encryptor = AgilePasswordEncryptor(
        salt_size=_req_int(pass_el, "saltSize"),
        block_size=_req_int(pass_el, "blockSize"),
        key_bits=_req_int(pass_el, "keyBits"),
        hash_size=_req_int(pass_el, "hashSize"),
        cipher_algorithm=_req_attr(pass_el, "cipherAlgorithm"),
        cipher_chaining=_req_attr(pass_el, "cipherChaining"),
        hash_algorithm=_req_attr(pass_el, "hashAlgorithm"),
        salt_value=_req_b64(pass_el, "saltValue"),
        spin_count=spin_count,
        encrypted_verifier_hash_input=_req_b64(pass_el, "encryptedVerifierHashInput"),
        encrypted_verifier_hash_value=_req_b64(pass_el, "encryptedVerifierHashValue"),
        encrypted_key_value=_req_b64(pass_el, "encryptedKeyValue"),
    )
    return AgileEncryptionInfo(
        version_major=major,
        version_minor=minor,
        flags=flags,
        key_data=key_data,
        data_integrity=data_integrity,
        password_encryptor=password_encryptor,
    )


def _pad_or_truncate(data: bytes, target_len: int, pad_byte: int = 0x36) -> bytes:
    if len(data) < target_len:
        return data + bytes([pad_byte]) * (target_len - len(data))
    return data[:target_len]


def _derive_spin_hash(password: str, salt: bytes, spin_count: int, hash_name: str) -> bytes:
    new_hash = hashlib.new
    digest = new_hash(hash_name, salt + password.encode("utf-16-le")).digest()
    pack_u32 = struct.Struct("<I").pack
    for i in range(spin_count):
        digest = new_hash(hash_name, pack_u32(i) + digest).digest()
    return digest


def _generate_key(h_final: bytes, block_key: bytes, key_bits: int, hash_name: str) -> bytes:
    digest = hashlib.new(hash_name, h_final + block_key).digest()
    return _pad_or_truncate(digest, key_bits // 8, 0x36)


def _generate_iv(
    salt: bytes, block_key: bytes | None, block_size: int, hash_name: str
) -> bytes:
    raw = salt if block_key is None else hashlib.new(hash_name, salt + block_key).digest()
    return _pad_or_truncate(raw, block_size, 0x36)


def _validate_cipher_params(algorithm: str, chaining: str, key_bits: int, block_size: int) -> None:
    if algorithm.upper() != "AES":
        raise UnsupportedEncryptionError(f"Unsupported Agile cipher algorithm: {algorithm!r}")
    if chaining not in ("ChainingModeCBC", "ChainingModeCFB"):
        raise UnsupportedEncryptionError(f"Unsupported Agile chaining mode: {chaining!r}")
    if key_bits not in (128, 192, 256):
        raise UnsupportedEncryptionError(f"Unsupported Agile AES key length: {key_bits} bits.")
    if block_size != 16:
        raise UnsupportedEncryptionError(f"Unsupported Agile AES block size: {block_size} bytes.")


def _decrypt_blocks(
    cipher: AesCipher, chaining: str, key: bytes, iv: bytes, data: bytes
) -> bytes:
    if chaining == "ChainingModeCBC":
        return cipher.decrypt_cbc(key, iv, data)
    if chaining == "ChainingModeCFB":
        return cipher.decrypt_cfb(key, iv, data)
    raise UnsupportedEncryptionError(f"Unsupported Agile chaining mode: {chaining!r}")


def _encrypt_blocks(
    cipher: AesCipher, chaining: str, key: bytes, iv: bytes, data: bytes
) -> bytes:
    if chaining == "ChainingModeCBC":
        return cipher.encrypt_cbc(key, iv, data)
    if chaining == "ChainingModeCFB":
        return cipher.encrypt_cfb(key, iv, data)
    raise UnsupportedEncryptionError(f"Unsupported Agile chaining mode: {chaining!r}")


def _unwrap_secret_key(
    info: AgileEncryptionInfo, password: str, cipher: AesCipher
) -> bytes | None:
    """Verify ``password`` against ``info`` and return the decrypted package key, or ``None``."""
    enc = info.password_encryptor
    _validate_cipher_params(enc.cipher_algorithm, enc.cipher_chaining, enc.key_bits, enc.block_size)
    hash_name = _resolve_hash_name(enc.hash_algorithm)
    h_spin = _derive_spin_hash(password, enc.salt_value, enc.spin_count, hash_name)

    iv = _generate_iv(enc.salt_value, None, enc.block_size, hash_name)
    key_input = _generate_key(h_spin, _BLOCK_VERIFIER_HASH_INPUT, enc.key_bits, hash_name)
    key_value = _generate_key(h_spin, _BLOCK_VERIFIER_HASH_VALUE, enc.key_bits, hash_name)

    if len(enc.encrypted_verifier_hash_input) % enc.block_size != 0:
        raise EncryptionIntegrityError("Agile encryptedVerifierHashInput is not block-aligned.")
    if len(enc.encrypted_verifier_hash_value) % enc.block_size != 0:
        raise EncryptionIntegrityError("Agile encryptedVerifierHashValue is not block-aligned.")

    verifier_input = _decrypt_blocks(
        cipher, enc.cipher_chaining, key_input, iv, enc.encrypted_verifier_hash_input
    )
    verifier_hash_actual = _decrypt_blocks(
        cipher, enc.cipher_chaining, key_value, iv, enc.encrypted_verifier_hash_value
    )[: enc.hash_size]
    verifier_hash_expected = hashlib.new(hash_name, verifier_input).digest()

    if not hmac.compare_digest(verifier_hash_expected, verifier_hash_actual):
        return None

    key_enc_key = _generate_key(h_spin, _BLOCK_ENCRYPTED_KEY_VALUE, enc.key_bits, hash_name)
    if len(enc.encrypted_key_value) % enc.block_size != 0:
        raise EncryptionIntegrityError("Agile encryptedKeyValue is not block-aligned.")
    secret_raw = _decrypt_blocks(
        cipher, enc.cipher_chaining, key_enc_key, iv, enc.encrypted_key_value
    )
    needed_len = info.key_data.key_bits // 8
    if len(secret_raw) < needed_len:
        raise EncryptionIntegrityError("Decrypted Agile package key is shorter than keyBits.")
    return secret_raw[:needed_len]


def verify_agile_password(
    info: AgileEncryptionInfo,
    password: str,
    cipher: AesCipher | None = None,
) -> bool:
    """Return ``True`` when ``password`` unlocks ``info``."""
    return _unwrap_secret_key(info, password, cipher or default_aes_cipher()) is not None


def decrypt_agile_package(
    info: AgileEncryptionInfo,
    encrypted_package: bytes,
    password: str,
    cipher: AesCipher | None = None,
    *,
    verify_integrity: bool = True,
) -> bytes:
    """Decrypt an MS-OFFCRYPTO Agile ``EncryptedPackage`` stream."""
    active_cipher = cipher or default_aes_cipher()
    kd = info.key_data
    _validate_cipher_params(kd.cipher_algorithm, kd.cipher_chaining, kd.key_bits, kd.block_size)
    kd_hash = _resolve_hash_name(kd.hash_algorithm)

    secret_key = _unwrap_secret_key(info, password, active_cipher)
    if secret_key is None:
        raise InvalidPasswordError("Incorrect password for encrypted OOXML document.")

    if len(encrypted_package) < 8:
        raise EncryptionIntegrityError("EncryptedPackage stream is truncated.")
    unencrypted_size = struct.unpack_from("<Q", encrypted_package, 0)[0]
    ciphertext = encrypted_package[8:]
    if unencrypted_size > _MAX_UNENCRYPTED_BYTES or unencrypted_size > len(ciphertext):
        raise EncryptionIntegrityError("EncryptedPackage declares an invalid unencrypted size.")
    if len(ciphertext) % kd.block_size != 0:
        raise EncryptionIntegrityError("EncryptedPackage payload is not block-aligned.")

    if verify_integrity and info.data_integrity is not None:
        di = info.data_integrity
        hmac_key_iv = _generate_iv(
            kd.salt_value, _BLOCK_DATA_INTEGRITY_HMAC_KEY, kd.block_size, kd_hash
        )
        hmac_val_iv = _generate_iv(
            kd.salt_value, _BLOCK_DATA_INTEGRITY_HMAC_VALUE, kd.block_size, kd_hash
        )
        hmac_key = _decrypt_blocks(
            active_cipher, kd.cipher_chaining, secret_key, hmac_key_iv, di.encrypted_hmac_key
        )[: kd.hash_size]
        expected_hmac = _decrypt_blocks(
            active_cipher, kd.cipher_chaining, secret_key, hmac_val_iv, di.encrypted_hmac_value
        )[: kd.hash_size]
        actual_hmac = hmac.new(hmac_key, encrypted_package, kd_hash).digest()
        if not hmac.compare_digest(actual_hmac, expected_hmac):
            raise EncryptionIntegrityError("Agile EncryptedPackage failed HMAC verification.")

    out = bytearray()
    pack_u32 = struct.Struct("<I").pack
    seg_index = 0
    for offset in range(0, len(ciphertext), _SEGMENT_SIZE):
        segment = ciphertext[offset : offset + _SEGMENT_SIZE]
        iv = _generate_iv(kd.salt_value, pack_u32(seg_index), kd.block_size, kd_hash)
        out += _decrypt_blocks(active_cipher, kd.cipher_chaining, secret_key, iv, segment)
        seg_index += 1
    return bytes(out[:unencrypted_size])


def _pad_zero_to_block(data: bytes, block_size: int) -> bytes:
    rem = len(data) % block_size
    return data if rem == 0 else data + b"\x00" * (block_size - rem)


def encrypt_agile_package(
    package_bytes: bytes,
    password: str,
    *,
    spin_count: int = 100_000,
    key_bits: int = 256,
    hash_algorithm: str = "SHA512",
    cipher: AesCipher | None = None,
) -> tuple[bytes, bytes]:
    """Encrypt raw OOXML ZIP bytes into ``(EncryptionInfo, EncryptedPackage)`` streams."""
    active_cipher = cipher or default_aes_cipher()
    block_size = 16
    chaining = "ChainingModeCBC"
    _validate_cipher_params("AES", chaining, key_bits, block_size)
    hash_name = _resolve_hash_name(hash_algorithm)
    hash_size = hashlib.new(hash_name).digest_size
    if spin_count < 0 or spin_count > _MAX_SPIN_COUNT:
        raise ValueError(f"spin_count must be between 0 and {_MAX_SPIN_COUNT}.")

    key_data_salt = secrets.token_bytes(16)
    pass_salt = secrets.token_bytes(16)
    secret_key = secrets.token_bytes(key_bits // 8)

    # Encrypt package in 4096-byte segments.
    pack_u32 = struct.Struct("<I").pack
    enc_parts: list[bytes] = [struct.pack("<Q", len(package_bytes))]
    seg_index = 0
    for offset in range(0, len(package_bytes), _SEGMENT_SIZE):
        segment = _pad_zero_to_block(package_bytes[offset : offset + _SEGMENT_SIZE], block_size)
        iv = _generate_iv(key_data_salt, pack_u32(seg_index), block_size, hash_name)
        enc_parts.append(_encrypt_blocks(active_cipher, chaining, secret_key, iv, segment))
        seg_index += 1
    encrypted_package = b"".join(enc_parts)

    # Compute DataIntegrity HMAC over entire EncryptedPackage stream.
    hmac_key = secrets.token_bytes(hash_size)
    hmac_value = hmac.new(hmac_key, encrypted_package, hash_name).digest()
    hmac_key_iv = _generate_iv(key_data_salt, _BLOCK_DATA_INTEGRITY_HMAC_KEY, block_size, hash_name)
    hmac_val_iv = _generate_iv(
        key_data_salt, _BLOCK_DATA_INTEGRITY_HMAC_VALUE, block_size, hash_name
    )
    enc_hmac_key = _encrypt_blocks(
        active_cipher, chaining, secret_key, hmac_key_iv, _pad_zero_to_block(hmac_key, block_size)
    )
    enc_hmac_value = _encrypt_blocks(
        active_cipher, chaining, secret_key, hmac_val_iv, _pad_zero_to_block(hmac_value, block_size)
    )

    # Password key encryptor.
    h_spin = _derive_spin_hash(password, pass_salt, spin_count, hash_name)
    pass_iv = _generate_iv(pass_salt, None, block_size, hash_name)
    verifier_input = secrets.token_bytes(16)
    verifier_hash = hashlib.new(hash_name, verifier_input).digest()

    key_in = _generate_key(h_spin, _BLOCK_VERIFIER_HASH_INPUT, key_bits, hash_name)
    key_val = _generate_key(h_spin, _BLOCK_VERIFIER_HASH_VALUE, key_bits, hash_name)
    key_secret = _generate_key(h_spin, _BLOCK_ENCRYPTED_KEY_VALUE, key_bits, hash_name)

    enc_verifier_in = _encrypt_blocks(
        active_cipher, chaining, key_in, pass_iv, _pad_zero_to_block(verifier_input, block_size)
    )
    enc_verifier_val = _encrypt_blocks(
        active_cipher, chaining, key_val, pass_iv, _pad_zero_to_block(verifier_hash, block_size)
    )
    enc_secret_key = _encrypt_blocks(
        active_cipher, chaining, key_secret, pass_iv, _pad_zero_to_block(secret_key, block_size)
    )

    def _b64(raw: bytes) -> str:
        return quoteattr(base64.b64encode(raw).decode("ascii"))

    xml_text = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<encryption xmlns="{_NS_ENC}" xmlns:p="{_NS_PASS}">'
        f'<keyData saltSize="{len(key_data_salt)}" blockSize="{block_size}" '
        f'keyBits="{key_bits}" hashSize="{hash_size}" '
        f'cipherAlgorithm="AES" cipherChaining="{chaining}" '
        f'hashAlgorithm="{hash_algorithm.upper()}" saltValue={_b64(key_data_salt)}/>'
        f"<dataIntegrity encryptedHmacKey={_b64(enc_hmac_key)} "
        f"encryptedHmacValue={_b64(enc_hmac_value)}/>"
        "<keyEncryptors>"
        f'<keyEncryptor uri="{_NS_PASS}">'
        f'<p:encryptedKey spinCount="{spin_count}" saltSize="{len(pass_salt)}" '
        f'blockSize="{block_size}" keyBits="{key_bits}" hashSize="{hash_size}" '
        f'cipherAlgorithm="AES" cipherChaining="{chaining}" '
        f'hashAlgorithm="{hash_algorithm.upper()}" saltValue={_b64(pass_salt)} '
        f"encryptedVerifierHashInput={_b64(enc_verifier_in)} "
        f"encryptedVerifierHashValue={_b64(enc_verifier_val)} "
        f"encryptedKeyValue={_b64(enc_secret_key)}/>"
        "</keyEncryptor>"
        "</keyEncryptors>"
        "</encryption>"
    )
    encryption_info = struct.pack("<HHI", 4, 4, 0x00000040) + xml_text.encode("utf-8")
    return encryption_info, encrypted_package
