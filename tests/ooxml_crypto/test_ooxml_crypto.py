# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""OOXML encryption detection and header classification tests."""

from __future__ import annotations

import struct

import pytest

from unified_libs.ooxml_crypto import (
    EncryptedDocumentError,
    EncryptionInfoHeader,
    inspect_ooxml_encryption,
    is_encrypted_ooxml,
)

from ..cfb._builder import build_cfb, directory_entry_offset


def _encrypted(header: bytes = b"\x04\x00\x04\x00", package: bytes = b"payload") -> bytes:
    return build_cfb(
        {
            "EncryptionInfo": header,
            "EncryptedPackage": package,
        }
    )


def test_is_encrypted_requires_both_streams() -> None:
    assert is_encrypted_ooxml(_encrypted()) is True
    assert is_encrypted_ooxml(build_cfb({"EncryptionInfo": b"\x04\x00\x04\x00"})) is False
    assert is_encrypted_ooxml(build_cfb({"EncryptedPackage": b"payload"})) is False
    assert is_encrypted_ooxml(build_cfb({"Other": b"x"})) is False


def test_is_encrypted_ignores_storages_with_matching_names() -> None:
    storages = build_cfb(
        entries=[
            ("EncryptionInfo", 1, b""),
            ("EncryptedPackage", 1, b""),
        ]
    )
    assert is_encrypted_ooxml(storages) is False
    mixed = build_cfb(
        entries=[
            ("EncryptionInfo", 1, b""),
            ("EncryptedPackage", 2, b"payload"),
            ("EncryptionInfo", 2, b"\x04\x00\x04\x00"),
        ]
    )
    assert is_encrypted_ooxml(mixed) is False
    mixed_storage = build_cfb(
        entries=[
            ("EncryptionInfo", 2, b"\x04\x00\x04\x00"),
            ("EncryptedPackage", 1, b""),
            ("EncryptedPackage", 2, b"payload"),
        ]
    )
    assert is_encrypted_ooxml(mixed_storage) is False


@pytest.mark.parametrize(
    ("major", "minor", "kind"),
    [
        (4, 4, "agile"),
        (2, 2, "standard"),
        (3, 2, "standard"),
        (4, 2, "standard"),
        (4, 3, "extensible"),
        (1, 1, "extensible"),
    ],
)
def test_inspect_classifies_encryption_versions(
    major: int, minor: int, kind: str
) -> None:
    header = struct.pack("<HH", major, minor) + b"extra"
    data = _encrypted(header)
    assert inspect_ooxml_encryption(data) == EncryptionInfoHeader(
        version_major=major, version_minor=minor, kind=kind
    )


@pytest.mark.parametrize("length", [0, 1, 2, 3])
def test_inspect_rejects_truncated_encryption_info_headers(length: int) -> None:
    data = _encrypted(b"\x04\x00\x04\x00"[:length])
    assert is_encrypted_ooxml(data) is True
    assert inspect_ooxml_encryption(data) is None


def test_inspect_returns_none_when_cfb_or_stream_is_corrupt() -> None:
    assert is_encrypted_ooxml(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(64)) is False
    assert inspect_ooxml_encryption(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(64)) is None
    data = bytearray(_encrypted())
    entry_off = directory_entry_offset(bytes(data), "EncryptionInfo")
    struct.pack_into("<Q", data, entry_off + 0x78, 200)
    assert is_encrypted_ooxml(bytes(data)) is True
    assert inspect_ooxml_encryption(bytes(data)) is None


def test_encrypted_document_error_contract() -> None:
    from unified_libs.ooxml_crypto import __all__ as exported

    assert "EncryptedDocumentError" in exported
    assert issubclass(EncryptedDocumentError, ValueError)
    error = EncryptedDocumentError("password required")
    assert str(error) == "password required"
    # Detection helpers report through return values and do not raise it.
    assert is_encrypted_ooxml(_encrypted()) is True
    assert inspect_ooxml_encryption(_encrypted()) is not None
