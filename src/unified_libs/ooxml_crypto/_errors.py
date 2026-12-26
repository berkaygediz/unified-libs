# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Shared exception hierarchy for encrypted OOXML and OpenDocument containers."""

from __future__ import annotations

__all__ = [
    "EncryptedDocumentError",
    "EncryptionIntegrityError",
    "InvalidPasswordError",
    "UnsupportedEncryptionError",
]


class EncryptedDocumentError(ValueError):
    """Raised when a document is password-protected or cannot be decrypted.

    Detection helpers (:func:`is_encrypted_ooxml`, :func:`inspect_ooxml_encryption`,
    :func:`is_encrypted_odt`, :func:`inspect_odt_encryption`) are non-throwing and
    report encryption via return values. Decryption helpers and callers that refuse
    protected packages raise this exception or one of its subclasses.
    """


class InvalidPasswordError(EncryptedDocumentError):
    """Raised when the supplied password fails verification."""


class UnsupportedEncryptionError(EncryptedDocumentError):
    """Raised when an encryption scheme, cipher, or KDF is not supported."""


class EncryptionIntegrityError(EncryptedDocumentError):
    """Raised when encrypted metadata or package payload fails integrity checks."""
