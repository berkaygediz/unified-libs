# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from unified_libs.ooxml_crypto import (
    EncryptedDocumentError,
    EncryptionInfoHeader,
    inspect_ooxml_encryption,
    is_encrypted_ooxml,
)


def test_ooxml_crypto_public_behavior() -> None:
    assert is_encrypted_ooxml(b"PK\x03\x04") is False
    assert inspect_ooxml_encryption(b"not cfb") is None
    header = EncryptionInfoHeader(4, 4, "agile")
    assert header.kind == "agile"
    assert issubclass(EncryptedDocumentError, ValueError)
