# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""OpenDocument (ODT/OTT) manifest encryption inspection and decryption.

Supports standard ODF 1.2/1.3 PBKDF2 + AES-256-CBC and legacy Blowfish-CFB-64
packages using only the Python standard library and :class:`AesCipher`.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import secrets
import xml.etree.ElementTree as ET
import zipfile
import zlib
from dataclasses import dataclass
from typing import Final

from ._aes import AesCipher, blowfish_cfb_decrypt, default_aes_cipher
from ._errors import (
    EncryptionIntegrityError,
    InvalidPasswordError,
    UnsupportedEncryptionError,
)

__all__ = [
    "OdtEncryptedEntry",
    "OdtEncryptionInfo",
    "decrypt_odt",
    "encrypt_odt",
    "inspect_odt_encryption",
    "is_encrypted_odt",
]

_MANIFEST_NS: Final = "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"
_MANIFEST_PATH: Final = "META-INF/manifest.xml"
_MAX_MANIFEST_BYTES: Final = 2 << 20
_MAX_ITERATIONS: Final = 10_000_000

_ALG_AES256_CBC: Final = "http://www.w3.org/2001/04/xmlenc#aes256-cbc"
_ALG_AES192_CBC: Final = "http://www.w3.org/2001/04/xmlenc#aes192-cbc"
_ALG_AES128_CBC: Final = "http://www.w3.org/2001/04/xmlenc#aes128-cbc"
_ALG_BLOWFISH: Final = "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0#blowfish"
_ALG_BLOWFISH_SHORT: Final = "Blowfish CFB"

_KDF_PBKDF2: Final = "PBKDF2"
_KDF_PBKDF2_URI: Final = "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0#pbkdf2"


@dataclass(frozen=True, slots=True)
class OdtEncryptedEntry:
    full_path: str
    size: int | None
    checksum_type: str
    checksum: bytes
    algorithm: str
    iv: bytes
    key_derivation: str
    iteration_count: int
    salt: bytes
    key_size: int
    start_key_generation: str


@dataclass(frozen=True, slots=True)
class OdtEncryptionInfo:
    entries: tuple[OdtEncryptedEntry, ...]


def _m_attr(elem: ET.Element, local_name: str) -> str | None:
    return elem.attrib.get(f"{{{_MANIFEST_NS}}}{local_name}") or elem.attrib.get(local_name)


def _m_find(elem: ET.Element, local_name: str) -> ET.Element | None:
    found = elem.find(f"{{{_MANIFEST_NS}}}{local_name}")
    return found if found is not None else elem.find(local_name)


def _m_findall(elem: ET.Element, local_name: str) -> list[ET.Element]:
    found = elem.findall(f"{{{_MANIFEST_NS}}}{local_name}")
    return found if found else elem.findall(local_name)


def _parse_manifest_xml(raw: bytes) -> ET.Element:
    if len(raw) > _MAX_MANIFEST_BYTES:
        raise EncryptionIntegrityError("ODT manifest.xml exceeds size budget.")
    upper = raw[:4096].upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
        raise EncryptionIntegrityError("DTD declarations are forbidden in ODT manifest.xml.")
    try:
        return ET.fromstring(raw)
    except ET.ParseError as exc:
        raise EncryptionIntegrityError(f"Malformed ODT manifest.xml: {exc}") from exc


def _parse_odt_encryption_from_manifest(root: ET.Element) -> OdtEncryptionInfo | None:
    entries: list[OdtEncryptedEntry] = []
    for file_entry in _m_findall(root, "file-entry"):
        enc_el = _m_find(file_entry, "encryption-data")
        if enc_el is None:
            continue
        full_path = _m_attr(file_entry, "full-path") or ""
        size_raw = _m_attr(file_entry, "size")
        size = int(size_raw) if size_raw and size_raw.isdigit() else None
        checksum_type = _m_attr(enc_el, "checksum-type") or "SHA1/1K"
        checksum_b64 = _m_attr(enc_el, "checksum") or ""
        alg_el = _m_find(enc_el, "algorithm")
        kdf_el = _m_find(enc_el, "key-derivation")
        if alg_el is None or kdf_el is None:
            raise EncryptionIntegrityError(
                f"ODT manifest encryption-data for {full_path!r} is incomplete."
            )
        algorithm = _m_attr(alg_el, "algorithm-name") or ""
        iv_b64 = _m_attr(alg_el, "initialisation-vector") or ""
        key_derivation = _m_attr(kdf_el, "key-derivation-name") or ""
        iter_raw = _m_attr(kdf_el, "iteration-count") or "1024"
        salt_b64 = _m_attr(kdf_el, "salt") or ""
        key_size_raw = _m_attr(kdf_el, "key-size")
        if key_size_raw and key_size_raw.isdigit():
            key_size = int(key_size_raw)
        elif algorithm == _ALG_AES256_CBC:
            key_size = 32
        elif algorithm == _ALG_AES192_CBC:
            key_size = 24
        else:
            key_size = 16

        skg_el = _m_find(enc_el, "start-key-generation")
        start_key_gen = (
            _m_attr(skg_el, "start-key-generation-name") if skg_el is not None else None
        ) or "SHA1"

        try:
            iteration_count = int(iter_raw)
            checksum = base64.b64decode(checksum_b64, validate=True)
            iv = base64.b64decode(iv_b64, validate=True)
            salt = base64.b64decode(salt_b64, validate=True)
        except ValueError as exc:
            raise EncryptionIntegrityError(
                f"Malformed encryption parameter for ODT entry {full_path!r}."
            ) from exc

        entries.append(
            OdtEncryptedEntry(
                full_path=full_path,
                size=size,
                checksum_type=checksum_type,
                checksum=checksum,
                algorithm=algorithm,
                iv=iv,
                key_derivation=key_derivation,
                iteration_count=iteration_count,
                salt=salt,
                key_size=key_size,
                start_key_generation=start_key_gen,
            )
        )
    return OdtEncryptionInfo(entries=tuple(entries)) if entries else None


def inspect_odt_encryption(data: bytes) -> OdtEncryptionInfo | None:
    """Inspect an OpenDocument ZIP package for manifest encryption entries.

    Non-throwing: returns ``None`` for non-ZIP, non-encrypted, or malformed packages.
    """
    if not data.startswith(b"PK\x03\x04"):
        return None
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if _MANIFEST_PATH not in archive.namelist():
                return None
            manifest_bytes = archive.read(_MANIFEST_PATH)
        root = _parse_manifest_xml(manifest_bytes)
        return _parse_odt_encryption_from_manifest(root)
    except (OSError, KeyError, zipfile.BadZipFile, EncryptionIntegrityError, ValueError):
        return None


def is_encrypted_odt(data: bytes) -> bool:
    """Return ``True`` when ``data`` is a ZIP ODF package containing encrypted entries."""
    return inspect_odt_encryption(data) is not None


def _start_key_digest(password: str, start_key_generation: str) -> bytes:
    pw_bytes = password.encode("utf-8")
    norm = start_key_generation.lower()
    if "sha256" in norm:
        return hashlib.sha256(pw_bytes).digest()
    if "sha1" in norm or norm == "":
        return hashlib.sha1(pw_bytes).digest()
    if "sha512" in norm:
        return hashlib.sha512(pw_bytes).digest()
    raise UnsupportedEncryptionError(
        f"Unsupported ODT start-key-generation algorithm: {start_key_generation!r}"
    )


def _verify_odt_checksum(data: bytes, checksum_type: str, expected: bytes) -> bool:
    norm = checksum_type.lower()
    if "sha256" in norm:
        sample = data[:1024] if "1k" in norm else data
        actual = hashlib.sha256(sample).digest()
    elif "sha1" in norm:
        sample = data[:1024] if "1k" in norm else data
        actual = hashlib.sha1(sample).digest()
    else:
        raise UnsupportedEncryptionError(f"Unsupported ODT checksum type: {checksum_type!r}")
    return hmac.compare_digest(actual, expected)


def _strip_w3c_padding(data: bytes, block_size: int) -> bytes:
    if not data or len(data) % block_size != 0:
        raise InvalidPasswordError("Incorrect password for encrypted ODT document.")
    pad_len = data[-1]
    if pad_len < 1 or pad_len > block_size or pad_len > len(data):
        raise InvalidPasswordError("Incorrect password for encrypted ODT document.")
    return data[:-pad_len]


def _decrypt_odt_entry(
    entry: OdtEncryptedEntry,
    raw_encrypted: bytes,
    password: str,
    cipher: AesCipher,
) -> bytes:
    if entry.key_derivation not in (_KDF_PBKDF2, _KDF_PBKDF2_URI):
        raise UnsupportedEncryptionError(
            f"Unsupported ODT key derivation algorithm: {entry.key_derivation!r}"
        )
    if entry.iteration_count < 1 or entry.iteration_count > _MAX_ITERATIONS:
        raise EncryptionIntegrityError(
            f"ODT PBKDF2 iteration count out of range: {entry.iteration_count}."
        )
    start_key = _start_key_digest(password, entry.start_key_generation)
    derived_key = hashlib.pbkdf2_hmac(
        "sha1", start_key, entry.salt, entry.iteration_count, dklen=entry.key_size
    )

    if entry.algorithm in (_ALG_AES256_CBC, _ALG_AES192_CBC, _ALG_AES128_CBC):
        if len(raw_encrypted) % 16 != 0:
            raise EncryptionIntegrityError(
                f"Encrypted ODT entry {entry.full_path!r} is not 16-byte aligned."
            )
        decrypted_padded = cipher.decrypt_cbc(derived_key, entry.iv, raw_encrypted)
        # Checksum is computed over the unpadded compressed stream (ODF 1.2/1.3).
        compressed = _strip_w3c_padding(decrypted_padded, 16)
        if not _verify_odt_checksum(compressed, entry.checksum_type, entry.checksum):
            # Some producers compute checksum over the padded stream before unpadding.
            if not _verify_odt_checksum(decrypted_padded, entry.checksum_type, entry.checksum):
                raise InvalidPasswordError("Incorrect password for encrypted ODT document.")
    elif entry.algorithm in (_ALG_BLOWFISH, _ALG_BLOWFISH_SHORT):
        compressed = blowfish_cfb_decrypt(derived_key, entry.iv, raw_encrypted)
        if not _verify_odt_checksum(compressed, entry.checksum_type, entry.checksum):
            raise InvalidPasswordError("Incorrect password for encrypted ODT document.")
    else:
        raise UnsupportedEncryptionError(f"Unsupported ODT cipher algorithm: {entry.algorithm!r}")

    try:
        plain = zlib.decompress(compressed, -15)
    except zlib.error as exc:
        raise InvalidPasswordError(
            f"Failed to decompress decrypted ODT entry {entry.full_path!r}."
        ) from exc

    if entry.size is not None and len(plain) != entry.size:
        raise EncryptionIntegrityError(
            f"Decrypted ODT entry {entry.full_path!r} size mismatch "
            f"(expected {entry.size}, got {len(plain)})."
        )
    return plain


def _strip_manifest_encryption(root: ET.Element) -> bytes:
    ET.register_namespace("manifest", _MANIFEST_NS)
    for file_entry in _m_findall(root, "file-entry"):
        enc_el = _m_find(file_entry, "encryption-data")
        if enc_el is not None:
            file_entry.remove(enc_el)
        size_key = f"{{{_MANIFEST_NS}}}size"
        if size_key in file_entry.attrib:
            del file_entry.attrib[size_key]
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def decrypt_odt(
    data: bytes,
    password: str,
    *,
    cipher: AesCipher | None = None,
) -> bytes:
    """Decrypt a password-protected ODT/OTT package and return a plain ODT ZIP."""
    active_cipher = cipher or default_aes_cipher()
    try:
        src_zip = zipfile.ZipFile(io.BytesIO(data))
    except (OSError, zipfile.BadZipFile) as exc:
        raise EncryptionIntegrityError("Encrypted ODT input is not a valid ZIP archive.") from exc

    with src_zip:
        if _MANIFEST_PATH not in src_zip.namelist():
            raise EncryptionIntegrityError("ODT package is missing META-INF/manifest.xml.")
        manifest_root = _parse_manifest_xml(src_zip.read(_MANIFEST_PATH))
        info = _parse_odt_encryption_from_manifest(manifest_root)
        if info is None:
            return data

        entry_map = {entry.full_path: entry for entry in info.entries}
        out_buf = io.BytesIO()
        with zipfile.ZipFile(out_buf, "w") as dst_zip:
            # Keep uncompressed mimetype first per ODF packaging rules.
            names = src_zip.namelist()
            ordered = (
                ["mimetype", *(n for n in names if n != "mimetype")]
                if "mimetype" in names
                else names
            )
            for name in ordered:
                if name == _MANIFEST_PATH:
                    clean_manifest = _strip_manifest_encryption(manifest_root)
                    dst_zip.writestr(name, clean_manifest, compress_type=zipfile.ZIP_DEFLATED)
                    continue
                raw = src_zip.read(name)
                if name in entry_map:
                    plain = _decrypt_odt_entry(entry_map[name], raw, password, active_cipher)
                    dst_zip.writestr(name, plain, compress_type=zipfile.ZIP_DEFLATED)
                else:
                    compress = zipfile.ZIP_STORED if name == "mimetype" else zipfile.ZIP_DEFLATED
                    dst_zip.writestr(name, raw, compress_type=compress)
        return out_buf.getvalue()


_ODT_SKIP_ENCRYPT_PREFIXES: Final = ("META-INF/", "Thumbnails/")
_ODT_SKIP_ENCRYPT_EXACT: Final = frozenset({"mimetype", "META-INF/manifest.xml"})


def _should_encrypt_odt_member(name: str) -> bool:
    if name in _ODT_SKIP_ENCRYPT_EXACT or name.endswith("/"):
        return False
    return not any(name.startswith(prefix) for prefix in _ODT_SKIP_ENCRYPT_PREFIXES)


def encrypt_odt(
    data: bytes,
    password: str,
    *,
    iterations: int = 100_000,
    cipher: AesCipher | None = None,
) -> bytes:
    """Encrypt an OpenDocument ZIP package with ODF 1.2/1.3 PBKDF2 + AES-256-CBC."""
    if iterations < 1 or iterations > _MAX_ITERATIONS:
        raise ValueError(f"iterations must be between 1 and {_MAX_ITERATIONS}.")
    active_cipher = cipher or default_aes_cipher()
    try:
        src_zip = zipfile.ZipFile(io.BytesIO(data))
    except (OSError, zipfile.BadZipFile) as exc:
        raise EncryptionIntegrityError("ODT input is not a valid ZIP archive.") from exc

    with src_zip:
        names = src_zip.namelist()
        if _MANIFEST_PATH not in names:
            raise EncryptionIntegrityError("ODT package is missing META-INF/manifest.xml.")
        manifest_root = _parse_manifest_xml(src_zip.read(_MANIFEST_PATH))
        if _parse_odt_encryption_from_manifest(manifest_root) is not None:
            raise EncryptionIntegrityError("ODT package is already encrypted.")

        ET.register_namespace("manifest", _MANIFEST_NS)
        entry_nodes: dict[str, ET.Element] = {}
        for fe in _m_findall(manifest_root, "file-entry"):
            fp = _m_attr(fe, "full-path")
            if fp:
                entry_nodes[fp] = fe

        start_key = hashlib.sha256(password.encode("utf-8")).digest()
        encrypted_members: dict[str, bytes] = {}
        for name in names:
            if not _should_encrypt_odt_member(name):
                continue
            plain = src_zip.read(name)
            salt = secrets.token_bytes(16)
            iv = secrets.token_bytes(16)
            derived_key = hashlib.pbkdf2_hmac("sha1", start_key, salt, iterations, dklen=32)

            compressor = zlib.compressobj(level=6, method=zlib.DEFLATED, wbits=-15)
            compressed = compressor.compress(plain) + compressor.flush()
            pad_len = 16 - (len(compressed) % 16)
            padded = compressed + secrets.token_bytes(pad_len - 1) + bytes([pad_len])
            encrypted_members[name] = active_cipher.encrypt_cbc(derived_key, iv, padded)
            checksum = hashlib.sha256(compressed[:1024]).digest()

            fe = entry_nodes.get(name)
            if fe is None:
                fe = ET.SubElement(
                    manifest_root,
                    f"{{{_MANIFEST_NS}}}file-entry",
                    {
                        f"{{{_MANIFEST_NS}}}full-path": name,
                        f"{{{_MANIFEST_NS}}}media-type": (
                            "text/xml" if name.endswith(".xml") else "application/octet-stream"
                        ),
                    },
                )
                entry_nodes[name] = fe
            fe.set(f"{{{_MANIFEST_NS}}}size", str(len(plain)))
            enc_el = ET.SubElement(
                fe,
                f"{{{_MANIFEST_NS}}}encryption-data",
                {
                    f"{{{_MANIFEST_NS}}}checksum-type": (
                        "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0#sha256-1k"
                    ),
                    f"{{{_MANIFEST_NS}}}checksum": base64.b64encode(checksum).decode("ascii"),
                },
            )
            ET.SubElement(
                enc_el,
                f"{{{_MANIFEST_NS}}}algorithm",
                {
                    f"{{{_MANIFEST_NS}}}algorithm-name": _ALG_AES256_CBC,
                    f"{{{_MANIFEST_NS}}}initialisation-vector": base64.b64encode(iv).decode(
                        "ascii"
                    ),
                },
            )
            ET.SubElement(
                enc_el,
                f"{{{_MANIFEST_NS}}}key-derivation",
                {
                    f"{{{_MANIFEST_NS}}}key-derivation-name": _KDF_PBKDF2,
                    f"{{{_MANIFEST_NS}}}key-size": "32",
                    f"{{{_MANIFEST_NS}}}iteration-count": str(iterations),
                    f"{{{_MANIFEST_NS}}}salt": base64.b64encode(salt).decode("ascii"),
                },
            )
            ET.SubElement(
                enc_el,
                f"{{{_MANIFEST_NS}}}start-key-generation",
                {
                    f"{{{_MANIFEST_NS}}}start-key-generation-name": (
                        "http://www.w3.org/2000/09/xmldsig#sha256"
                    ),
                    f"{{{_MANIFEST_NS}}}key-size": "32",
                },
            )

        manifest_out = ET.tostring(manifest_root, encoding="utf-8", xml_declaration=True)
        out_buf = io.BytesIO()
        ordered = (
            ["mimetype", *(n for n in names if n != "mimetype")] if "mimetype" in names else names
        )
        with zipfile.ZipFile(out_buf, "w") as dst_zip:
            for name in ordered:
                if name == _MANIFEST_PATH:
                    dst_zip.writestr(name, manifest_out, compress_type=zipfile.ZIP_DEFLATED)
                elif name in encrypted_members:
                    dst_zip.writestr(
                        name, encrypted_members[name], compress_type=zipfile.ZIP_STORED
                    )
                else:
                    compress = zipfile.ZIP_STORED if name == "mimetype" else zipfile.ZIP_DEFLATED
                    dst_zip.writestr(name, src_zip.read(name), compress_type=compress)
        return out_buf.getvalue()
