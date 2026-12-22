# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from __future__ import annotations

import time

from unified_libs.math import parse_mathml, serialize_mathml

sample = (
    "<math><mfrac><mi>a</mi><mi>b</mi></mfrac><mo>+</mo>"
    "<msup><mi>x</mi><mn>2</mn></msup></math>"
)
start = time.perf_counter()
for _ in range(1000):
    serialize_mathml(parse_mathml(sample))
print(f"math: {time.perf_counter() - start:.4f}s for 1000 parse+serialize passes")
