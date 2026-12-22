# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from __future__ import annotations

import time

from unified_libs.xml import parse_strict, stringify_verbatim

sample = "<w:document><w:body><w:p><w:r><w:t>Hello XML</w:t></w:r></w:p></w:body></w:document>"
start = time.perf_counter()
for _ in range(20000):
    nodes = parse_strict(sample)
    stringify_verbatim(nodes)
print(f"xml: {time.perf_counter() - start:.4f}s for 20000 parse+stringify passes")
