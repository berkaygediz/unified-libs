# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Standalone automatic hyphenation (English Moby II + multilingual stdlib rules)."""

from __future__ import annotations

from .hyphenation import (
    MIN_LEFT,
    MIN_RIGHT,
    SOFT_HYPHEN,
    SUPPORTED_LANGUAGES,
    break_positions,
    hyphenate_text,
    is_language_supported,
    normalize_language,
    supported_languages,
    table_word_count,
)

__all__ = [
    "MIN_LEFT",
    "MIN_RIGHT",
    "SOFT_HYPHEN",
    "SUPPORTED_LANGUAGES",
    "break_positions",
    "hyphenate_text",
    "is_language_supported",
    "normalize_language",
    "supported_languages",
    "table_word_count",
]
