# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-stdlib BIFF8 legacy binary spreadsheet (.xls) reader."""

from __future__ import annotations

from unified_libs.xls.biff8 import read_xls_bytes, read_xls_file

__all__ = ["read_xls_bytes", "read_xls_file"]
