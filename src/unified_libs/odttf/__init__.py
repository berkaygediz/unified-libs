# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""unified-libs OOXML obfuscated font (ODTTF) codec."""

from __future__ import annotations

from .odttf import (
    deobfuscate_odttf,
    new_font_key,
    obfuscate_odttf,
)

__all__ = ["deobfuscate_odttf", "new_font_key", "obfuscate_odttf"]
