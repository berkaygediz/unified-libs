# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Neutral package errors raised by the OPC plumbing."""

from __future__ import annotations

from typing import Literal

__all__ = ["PackageError", "PackageErrorCode"]

type PackageErrorCode = Literal["NOT_ZIP", "ENCRYPTED", "MALFORMED_XML", "MISSING_PART"]


class PackageError(Exception):
    """An OPC package could not be opened or one of its parts is malformed.

    ``code`` is a stable machine-readable string; ``str(error)`` is the
    caller-facing message.
    """

    def __init__(self, code: PackageErrorCode, message: str) -> None:
        """Create an error with a stable ``code`` and user-facing message."""
        super().__init__(message)
        self.name = "PackageError"
        self.code: PackageErrorCode = code
