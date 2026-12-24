# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from __future__ import annotations

import sys
import time
from pathlib import Path

# A sibling ``benchmarks/xml.py`` would otherwise shadow the standard-library
# ``xml`` package imported by ``unified_libs.math`` when this script is run
# directly without ``-P``.
_BENCH_DIR = Path(__file__).resolve().parent
sys.path[:] = [entry for entry in sys.path if Path(entry or ".").resolve() != _BENCH_DIR]

from unified_libs.math import parse_mathml, serialize_mathml  # noqa: E402


def main() -> None:
    sample = (
        "<math><mfrac><mi>a</mi><mi>b</mi></mfrac><mo>+</mo>"
        "<msup><mi>x</mi><mn>2</mn></msup></math>"
    )
    start = time.perf_counter()
    for _ in range(1000):
        serialize_mathml(parse_mathml(sample))
    print(f"math: {time.perf_counter() - start:.4f}s for 1000 parse+serialize passes")


if __name__ == "__main__":
    main()
