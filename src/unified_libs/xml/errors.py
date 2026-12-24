# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Shared error types for the owned XML core."""

from __future__ import annotations

__all__ = ["XmlError"]


class XmlError(ValueError):
    """Raised when the input is not well-formed XML 1.0."""
