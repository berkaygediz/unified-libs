# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from __future__ import annotations

import time

from unified_libs.cfb import CfbError, CfbFile

bad = b"not a compound file" * 32
start = time.perf_counter()
for _ in range(50000):
    try:
        CfbFile(bad)
    except CfbError:
        pass
print(f"cfb: {time.perf_counter() - start:.4f}s for 50000 rejected headers")
