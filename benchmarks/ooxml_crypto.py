# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from __future__ import annotations

import time

from unified_libs.ooxml_crypto import inspect_ooxml_encryption, is_encrypted_ooxml

sample = b"PK\x03\x04" + b"0" * 512
start = time.perf_counter()
for _ in range(100000):
    is_encrypted_ooxml(sample)
    inspect_ooxml_encryption(sample)
print(f"ooxml_crypto: {time.perf_counter() - start:.4f}s for 100000 checks")
