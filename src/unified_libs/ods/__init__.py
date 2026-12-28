# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-stdlib ODF 1.3 spreadsheet (.ods/.ots/.fods) reader and writer."""

from __future__ import annotations

from unified_libs.ods.codec import (
    read_ods_bytes,
    read_ods_file,
    write_ods_bytes,
    write_ods_file,
)

__all__ = [
    "read_ods_bytes",
    "read_ods_file",
    "write_ods_bytes",
    "write_ods_file",
]
