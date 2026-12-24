# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from __future__ import annotations

import time

from unified_libs.hyphenation import break_positions, table_word_count


def main() -> None:
    table_word_count()
    # The table is decoded lazily on the first lookup; warm it before timing.
    break_positions("standardization")
    start = time.perf_counter()
    for _ in range(50000):
        break_positions("standardization")
    print(f"hyphenation: {time.perf_counter() - start:.4f}s for 50000 warmed lookups")


if __name__ == "__main__":
    main()
