# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Exceptions for the legacy OOXML binary (``.doc``) format layer.

Container failures (for example from :mod:`unified_libs.cfb`) keep their own
exception type, separate from OOXML-format failures from the FIB onward, so
callers can distinguish a broken compound file from malformed OOXML structures.
"""

from __future__ import annotations

__all__ = ["DocError", "EncryptedDocError"]


class DocError(Exception):
    """OOXML binary-format failure (bad FIB, broken piece table, corrupt FKP)."""


class EncryptedDocError(DocError):
    """FIB ``fEncrypted`` is set: the document is password-protected.

    Distinct from :class:`DocError` so callers can report encryption separately
    from structural format errors.
    """
