# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Shared parser resource limits for the owned XML core."""

from __future__ import annotations

__all__ = ["MAX_ELEMENT_COUNT", "MAX_ELEMENT_DEPTH"]

#: Maximum element nesting depth accepted by parser entry points.
MAX_ELEMENT_DEPTH = 256

#: Maximum number of elements accepted in one parsed document or fragment.
MAX_ELEMENT_COUNT = 5_000_000
