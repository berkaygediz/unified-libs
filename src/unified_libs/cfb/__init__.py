# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""unified-libs pure-Python OLE2 / Compound File Binary Format reader."""

from __future__ import annotations

from .cfb import CfbEntry, CfbError, CfbFile

__all__ = ["CfbEntry", "CfbError", "CfbFile"]
