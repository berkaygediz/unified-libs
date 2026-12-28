# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-stdlib OOXML spreadsheet (.xlsx/.xlsm/.xltx) reader and writer."""

from __future__ import annotations

from unified_libs.xlsx.reader import read_xlsx_bytes, read_xlsx_file
from unified_libs.xlsx.writer import write_xlsx_bytes, write_xlsx_file

__all__ = [
    "read_xlsx_bytes",
    "read_xlsx_file",
    "write_xlsx_bytes",
    "write_xlsx_file",
]
