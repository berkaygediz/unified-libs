# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from __future__ import annotations

import time
import uuid

from unified_libs.odttf import deobfuscate_odttf, obfuscate_odttf


def main() -> None:
    data = bytes(range(64))
    key = str(uuid.uuid4())
    start = time.perf_counter()
    for _ in range(100000):
        protected = obfuscate_odttf(data, key)
        deobfuscate_odttf(protected, key)
    print(f"odttf: {time.perf_counter() - start:.4f}s for 100000 obfuscate/deobfuscate pairs")


if __name__ == "__main__":
    main()
