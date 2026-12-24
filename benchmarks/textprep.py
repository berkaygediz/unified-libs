# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from __future__ import annotations

import time

from unified_libs.textprep import layout, prepare, set_measure_context


def main() -> None:
    set_measure_context(None)
    text = "The quick brown fox jumps over the lazy dog. " * 8
    start = time.perf_counter()
    for _ in range(100):
        prepared = prepare(text, "16px sans-serif")
        layout(prepared, 400.0, 12.5)
    print(f"textprep: {time.perf_counter() - start:.4f}s for 100 prepare+layout passes")


if __name__ == "__main__":
    main()
