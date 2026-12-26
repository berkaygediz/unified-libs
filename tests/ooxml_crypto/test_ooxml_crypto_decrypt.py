# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for pure-Python AES/Blowfish ciphers, Agile/Standard OOXML, and ODT decryption."""

from __future__ import annotations

import base64
import hashlib
import io
import secrets
import struct
import zipfile
import zlib

import pytest

from unified_libs.ooxml_crypto import (
    AesCipher,
    AgileEncryptionInfo,
    EncryptedDocumentError,
    EncryptionIntegrityError,
    InvalidPasswordError,
    PurePythonAesCipher,
    StandardEncryptionInfo,
    UnsupportedEncryptionError,
    blowfish_cfb_decrypt,
    blowfish_cfb_encrypt,
    decrypt_odt,
    decrypt_ooxml,
    encrypt_odt,
    encrypt_ooxml_agile,
    inspect_odt_encryption,
    is_encrypted_odt,
    is_encrypted_ooxml,
    parse_encryption_info,
    verify_ooxml_password,
)
from unified_libs.ooxml_crypto._cfb_writer import build_ooxml_cfb

# ---------------------------------------------------------------------------
# FIPS-197 Appendix C official AES-128 / AES-192 / AES-256 test vectors


@pytest.mark.parametrize(
    ("key_hex", "plain_hex", "cipher_hex"),
    [
        # AES-128 (FIPS-197 C.1)
        (
            "000102030405060708090a0b0c0d0e0f",
            "00112233445566778899aabbccddeeff",
            "69c4e0d86a7b0430d8cdb78070b4c55a",
        ),
        # AES-192 (FIPS-197 C.2)
        (
            "000102030405060708090a0b0c0d0e0f1011121314151617",
            "00112233445566778899aabbccddeeff",
            "dda97ca4864cdfe06eaf70a0ec0d7191",
        ),
        # AES-256 (FIPS-197 C.3)
        (
            "000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f",
            "00112233445566778899aabbccddeeff",
            "8ea2b7ca516745bfeafc49904b496089",
        ),
    ],
)
def test_aes_fips197_ecb_vectors(key_hex: str, plain_hex: str, cipher_hex: str) -> None:
    cipher = PurePythonAesCipher()
    assert isinstance(cipher, AesCipher)
    key = bytes.fromhex(key_hex)
    plain = bytes.fromhex(plain_hex)
    expected = bytes.fromhex(cipher_hex)
    assert cipher.encrypt_ecb(key, plain) == expected
    assert cipher.decrypt_ecb(key, expected) == plain


def test_aes_nist_sp800_38a_cbc_and_cfb_vectors() -> None:
    # NIST SP 800-38A F.2.5 (AES-256 CBC)
    cipher = PurePythonAesCipher()
    key = bytes.fromhex(
        "603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4"
    )
    iv = bytes.fromhex("000102030405060708090a0b0c0d0e0f")
    plain = bytes.fromhex(
        "6bc1bee22e409f96e93d7e117393172a"
        "ae2d8a571e03ac9c9eb76fac45af8e51"
    )
    expected_cbc = bytes.fromhex(
        "f58c4c04d6e5f1ba779eabfb5f7bfbd6"
        "9cfc4e967edb808d679f777bc6702c7d"
    )
    assert cipher.encrypt_cbc(key, iv, plain) == expected_cbc
    assert cipher.decrypt_cbc(key, iv, expected_cbc) == plain

    # NIST SP 800-38A F.3.17 (AES-256 CFB128)
    expected_cfb = bytes.fromhex(
        "dc7e84bfda79164b7ecd8486985d3860"
        "39ffed143b28b1c832113c6331e5407b"
    )
    assert cipher.encrypt_cfb(key, iv, plain) == expected_cfb
    assert cipher.decrypt_cfb(key, iv, expected_cfb) == plain
    # Non-block-multiple CFB round-trip
    short = b"SolidWriting CFB-128 test payload!"
    assert cipher.decrypt_cfb(key, iv, cipher.encrypt_cfb(key, iv, short)) == short


def test_blowfish_cfb64_vector_and_roundtrip() -> None:
    # Schneier test vector: key=0x0000000000000000, pt=0x0000000000000000 -> ct=0x4EF997456198DD78
    # In CFB-64 with IV=0 and plaintext=0, ciphertext equals E_K(0) = 0x4EF997456198DD78.
    ct = blowfish_cfb_encrypt(bytes(8), bytes(8), bytes(8))
    assert ct == bytes.fromhex("4ef997456198dd78")
    msg = b"OpenDocument Blowfish CFB-64 payload with odd length!"
    key = b"blowfish-test-key"
    iv = b"12345678"
    enc = blowfish_cfb_encrypt(key, iv, msg)
    assert blowfish_cfb_decrypt(key, iv, enc) == msg


# ---------------------------------------------------------------------------
# MS-OFFCRYPTO Agile Encryption


def _make_sample_zip(body_text: str = "Merhaba Dünya!", extra_blob_bytes: int = 0) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", f"<w:document>{body_text}</w:document>")
        if extra_blob_bytes > 0:
            zf.writestr(
                "word/media/blob.bin",
                secrets.token_bytes(extra_blob_bytes),
                compress_type=zipfile.ZIP_STORED,
            )
    return buf.getvalue()


@pytest.mark.parametrize(
    ("key_bits", "hash_alg"),
    [
        (256, "SHA512"),
        (128, "SHA256"),
        (192, "SHA1"),
    ],
)
def test_agile_ooxml_encrypt_verify_decrypt_roundtrip(key_bits: int, hash_alg: str) -> None:
    raw_zip = _make_sample_zip("Multi-segment test", extra_blob_bytes=9000)
    assert len(raw_zip) > 8192
    container = encrypt_ooxml_agile(
        raw_zip,
        "GizliParola-2026!",
        spin_count=100,
        key_bits=key_bits,
        hash_algorithm=hash_alg,
    )
    assert is_encrypted_ooxml(container) is True
    info = parse_encryption_info(container)
    assert isinstance(info, AgileEncryptionInfo)
    assert info.key_data.key_bits == key_bits
    assert info.key_data.hash_algorithm == hash_alg
    assert info.password_encryptor.spin_count == 100

    assert verify_ooxml_password(container, "GizliParola-2026!") is True
    assert verify_ooxml_password(container, "yanlis-parola") is False

    decrypted = decrypt_ooxml(container, "GizliParola-2026!")
    assert decrypted == raw_zip

    with pytest.raises(InvalidPasswordError) as exc_info:
        decrypt_ooxml(container, "yanlis-parola")
    assert isinstance(exc_info.value, EncryptedDocumentError)


def test_agile_ooxml_detects_tampered_payload_via_hmac() -> None:
    raw_zip = _make_sample_zip("HMAC integrity test")
    container = encrypt_ooxml_agile(raw_zip, "secret", spin_count=50)
    # Flip a byte inside the EncryptedPackage data area (last 32 bytes of container).
    tampered = bytearray(container)
    tampered[-16] ^= 0xFF
    with pytest.raises(EncryptionIntegrityError):
        decrypt_ooxml(bytes(tampered), "secret")


def test_agile_ooxml_rejects_xxe_doctype() -> None:
    evil_xml = (
        b'<?xml version="1.0"?>'
        b'<!DOCTYPE encryption [<!ENTITY xxe "boom">]>'
        b'<encryption xmlns="http://schemas.microsoft.com/office/2006/encryption"/>'
    )
    cfb = build_ooxml_cfb(
        {
            "EncryptionInfo": struct.pack("<HHI", 4, 4, 0x40) + evil_xml,
            "EncryptedPackage": struct.pack("<Q", 0),
        }
    )
    with pytest.raises(EncryptionIntegrityError):
        parse_encryption_info(cfb)


def test_agile_ooxml_pluggable_cipher_protocol() -> None:
    calls: list[str] = []
    inner = PurePythonAesCipher()

    class RecordingCipher:
        def encrypt_cbc(self, key: bytes, iv: bytes, plaintext: bytes) -> bytes:
            calls.append("enc_cbc")
            return inner.encrypt_cbc(key, iv, plaintext)

        def decrypt_cbc(self, key: bytes, iv: bytes, ciphertext: bytes) -> bytes:
            calls.append("dec_cbc")
            return inner.decrypt_cbc(key, iv, ciphertext)

        def encrypt_ecb(self, key: bytes, plaintext: bytes) -> bytes:
            calls.append("enc_ecb")
            return inner.encrypt_ecb(key, plaintext)

        def decrypt_ecb(self, key: bytes, ciphertext: bytes) -> bytes:
            calls.append("dec_ecb")
            return inner.decrypt_ecb(key, ciphertext)

        def encrypt_cfb(self, key: bytes, iv: bytes, plaintext: bytes) -> bytes:
            calls.append("enc_cfb")
            return inner.encrypt_cfb(key, iv, plaintext)

        def decrypt_cfb(self, key: bytes, iv: bytes, ciphertext: bytes) -> bytes:
            calls.append("dec_cfb")
            return inner.decrypt_cfb(key, iv, ciphertext)

    cipher = RecordingCipher()
    raw = _make_sample_zip("pluggable")
    container = encrypt_ooxml_agile(raw, "pw", spin_count=10, cipher=cipher)
    assert "enc_cbc" in calls
    assert decrypt_ooxml(container, "pw", cipher=cipher) == raw
    assert "dec_cbc" in calls


# ---------------------------------------------------------------------------
# MS-OFFCRYPTO Standard Encryption (v3.2 AES-128-ECB)


def _build_standard_ooxml(package_bytes: bytes, password: str) -> bytes:
    cipher = PurePythonAesCipher()
    salt = secrets.token_bytes(16)
    sha1 = hashlib.sha1
    digest = sha1(salt + password.encode("utf-16-le")).digest()
    for i in range(50_000):
        digest = sha1(struct.pack("<I", i) + digest).digest()
    h_final = sha1(digest + struct.pack("<I", 0)).digest()
    x1 = sha1(bytes(b ^ 0x36 for b in h_final) + b"\x36" * (64 - len(h_final))).digest()
    x2 = sha1(bytes(b ^ 0x5C for b in h_final) + b"\x5c" * (64 - len(h_final))).digest()
    key = (x1 + x2)[:16]

    verifier = secrets.token_bytes(16)
    verifier_hash = sha1(verifier).digest()
    enc_verifier = cipher.encrypt_ecb(key, verifier)
    enc_verifier_hash = cipher.encrypt_ecb(key, verifier_hash + b"\x00" * 12)

    csp_name = "Microsoft Enhanced RSA and AES Cryptographic Provider\x00".encode("utf-16-le")
    enc_header = struct.pack(
        "<8I",
        0x24,  # fCryptoAPI | fAES
        0,
        0x0000660E,  # AES-128
        0x00008004,  # SHA-1
        128,
        24,  # PROV_RSA_AES
        0,
        0,
    ) + csp_name
    enc_verifier_block = (
        struct.pack("<I", 16)
        + salt
        + enc_verifier
        + struct.pack("<I", 20)
        + enc_verifier_hash
    )
    info_stream = (
        struct.pack("<HHII", 3, 2, 0x24, len(enc_header))
        + enc_header
        + enc_verifier_block
    )

    rem = len(package_bytes) % 16
    padded = package_bytes if rem == 0 else package_bytes + b"\x00" * (16 - rem)
    pkg_stream = struct.pack("<Q", len(package_bytes)) + cipher.encrypt_ecb(key, padded)
    return build_ooxml_cfb({"EncryptionInfo": info_stream, "EncryptedPackage": pkg_stream})


def test_standard_ooxml_verify_and_decrypt() -> None:
    raw_zip = _make_sample_zip("Standard AES-128 ECB")
    container = _build_standard_ooxml(raw_zip, "std-pass-123")
    info = parse_encryption_info(container)
    assert isinstance(info, StandardEncryptionInfo)
    assert info.key_size == 128
    assert verify_ooxml_password(container, "std-pass-123") is True
    assert verify_ooxml_password(container, "wrong") is False
    assert decrypt_ooxml(container, "std-pass-123") == raw_zip
    with pytest.raises(InvalidPasswordError):
        decrypt_ooxml(container, "wrong")


# ---------------------------------------------------------------------------
# OpenDocument (ODT) encryption


def _build_encrypted_odt(
    content_xml: bytes,
    password: str,
    *,
    algorithm: str = "http://www.w3.org/2001/04/xmlenc#aes256-cbc",
    kdf: str = "PBKDF2",
) -> bytes:
    cipher = PurePythonAesCipher()
    salt = secrets.token_bytes(16)
    iterations = 1024
    compressor = zlib.compressobj(level=6, method=zlib.DEFLATED, wbits=-15)
    compressed = compressor.compress(content_xml) + compressor.flush()

    if algorithm.endswith("aes256-cbc"):
        start_key_alg = "http://www.w3.org/2000/09/xmldsig#sha256"
        checksum_type = "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0#sha256-1k"
        start_key = hashlib.sha256(password.encode("utf-8")).digest()
        key_size = 32
        derived_key = hashlib.pbkdf2_hmac("sha1", start_key, salt, iterations, dklen=key_size)
        iv = secrets.token_bytes(16)
        pad_len = 16 - (len(compressed) % 16)
        padded = compressed + secrets.token_bytes(pad_len - 1) + bytes([pad_len])
        encrypted = cipher.encrypt_cbc(derived_key, iv, padded)
        checksum = hashlib.sha256(compressed[:1024]).digest()
    else:
        start_key_alg = "SHA1"
        checksum_type = "SHA1/1K"
        start_key = hashlib.sha1(password.encode("utf-8")).digest()
        key_size = 16
        derived_key = hashlib.pbkdf2_hmac("sha1", start_key, salt, iterations, dklen=key_size)
        iv = secrets.token_bytes(8)
        encrypted = blowfish_cfb_encrypt(derived_key, iv, compressed)
        checksum = hashlib.sha1(compressed[:1024]).digest()

    manifest_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0">'
        '<manifest:file-entry manifest:full-path="/" '
        'manifest:media-type="application/vnd.oasis.opendocument.text"/>'
        f'<manifest:file-entry manifest:full-path="content.xml" '
        f'manifest:media-type="text/xml" manifest:size="{len(content_xml)}">'
        f'<manifest:encryption-data manifest:checksum-type="{checksum_type}" '
        f'manifest:checksum="{base64.b64encode(checksum).decode("ascii")}">'
        f'<manifest:algorithm manifest:algorithm-name="{algorithm}" '
        f'manifest:initialisation-vector="{base64.b64encode(iv).decode("ascii")}"/>'
        f'<manifest:key-derivation manifest:key-derivation-name="{kdf}" '
        f'manifest:key-size="{key_size}" manifest:iteration-count="{iterations}" '
        f'manifest:salt="{base64.b64encode(salt).decode("ascii")}"/>'
        f'<manifest:start-key-generation manifest:start-key-generation-name="{start_key_alg}" '
        f'manifest:key-size="{len(start_key)}"/>'
        "</manifest:encryption-data>"
        "</manifest:file-entry>"
        "</manifest:manifest>"
    ).encode()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "mimetype",
            b"application/vnd.oasis.opendocument.text",
            compress_type=zipfile.ZIP_STORED,
        )
        zf.writestr("content.xml", encrypted, compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/manifest.xml", manifest_xml, compress_type=zipfile.ZIP_DEFLATED)
    return buf.getvalue()


@pytest.mark.parametrize(
    "algorithm",
    [
        "http://www.w3.org/2001/04/xmlenc#aes256-cbc",
        "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0#blowfish",
    ],
)
def test_odt_decrypt_aes256_and_blowfish(algorithm: str) -> None:
    content = (
        b'<office:document-content '
        b'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"/>'
    )
    encrypted_odt = _build_encrypted_odt(content, "odt-sifre-99", algorithm=algorithm)
    assert is_encrypted_odt(encrypted_odt) is True
    info = inspect_odt_encryption(encrypted_odt)
    assert info is not None
    assert len(info.entries) == 1
    assert info.entries[0].algorithm == algorithm

    plain_odt = decrypt_odt(encrypted_odt, "odt-sifre-99")
    assert is_encrypted_odt(plain_odt) is False
    with zipfile.ZipFile(io.BytesIO(plain_odt)) as zf:
        assert zf.read("content.xml") == content

    with pytest.raises(InvalidPasswordError):
        decrypt_odt(encrypted_odt, "yanlis")


def test_odt_unsupported_kdf_raises() -> None:
    content = b"<office:document-content/>"
    argon_odt = _build_encrypted_odt(
        content,
        "pw",
        kdf="urn:org:documentfoundation:names:experimental:office:manifest:argon2id",
    )
    assert is_encrypted_odt(argon_odt) is True
    with pytest.raises(UnsupportedEncryptionError):
        decrypt_odt(argon_odt, "pw")


def test_odt_encrypt_and_decrypt_roundtrip() -> None:
    buf = io.BytesIO()
    content = (
        b'<office:document-content '
        b'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"/>'
    )
    manifest = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" '
        b'manifest:version="1.3">'
        b'<manifest:file-entry manifest:full-path="/" '
        b'manifest:media-type="application/vnd.oasis.opendocument.text"/>'
        b'<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
        b"</manifest:manifest>"
    )
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "mimetype",
            b"application/vnd.oasis.opendocument.text",
            compress_type=zipfile.ZIP_STORED,
        )
        zf.writestr("content.xml", content, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("META-INF/manifest.xml", manifest, compress_type=zipfile.ZIP_DEFLATED)
    plain_odt = buf.getvalue()

    encrypted = encrypt_odt(plain_odt, "OdtEnc-2026!", iterations=512)
    assert is_encrypted_odt(encrypted) is True
    decrypted = decrypt_odt(encrypted, "OdtEnc-2026!")
    assert is_encrypted_odt(decrypted) is False
    with zipfile.ZipFile(io.BytesIO(decrypted)) as zf:
        assert zf.read("content.xml") == content
    with pytest.raises(InvalidPasswordError):
        decrypt_odt(encrypted, "wrong")
