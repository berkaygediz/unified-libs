# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Sentinel used by OOXML intermediate records for an absent property."""

from __future__ import annotations

from typing import Final

__all__ = ["MISSING", "MissingType", "is_missing"]


class MissingType:
    """Singleton sentinel for a property whose source element was absent."""

    _instance: MissingType | None = None

    def __new__(cls) -> MissingType:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "MISSING"

    def __bool__(self) -> bool:
        return False

    def __eq__(self, other: object) -> bool:
        return self is other

    def __hash__(self) -> int:
        return id(self)


MISSING: Final[MissingType] = MissingType()


def is_missing(value: object) -> bool:
    """Return whether *value* is the shared :data:`MISSING` sentinel."""
    return value is MISSING
