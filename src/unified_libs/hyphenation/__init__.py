# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Standalone automatic hyphenation with the Moby Hyphenator II table."""

from __future__ import annotations

from .hyphenation import (
    MIN_LEFT,
    MIN_RIGHT,
    SOFT_HYPHEN,
    break_positions,
    hyphenate_text,
    table_word_count,
)

__all__ = [
    "MIN_LEFT",
    "MIN_RIGHT",
    "SOFT_HYPHEN",
    "break_positions",
    "hyphenate_text",
    "table_word_count",
]
