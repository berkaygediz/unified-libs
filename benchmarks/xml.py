# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from __future__ import annotations

import sys
import time
from pathlib import Path

# This script is named ``xml.py``; running it directly puts ``benchmarks/`` on
# sys.path and shadows the standard-library ``xml`` package used by the parser.
_BENCH_DIR = Path(__file__).resolve().parent
sys.path[:] = [entry for entry in sys.path if Path(entry or ".").resolve() != _BENCH_DIR]

from unified_libs.xml import parse_strict, stringify_verbatim  # noqa: E402
from unified_libs.xml.nodes import attr, children, find_deep, num_attr  # noqa: E402


def main() -> None:
    sample = "<w:document><w:body><w:p><w:r><w:t>Hello XML</w:t></w:r></w:p></w:body></w:document>"
    start = time.perf_counter()
    for _ in range(20000):
        nodes = parse_strict(sample)
        stringify_verbatim(nodes)
    print(f"xml: {time.perf_counter() - start:.4f}s for 20000 parse+stringify passes")

    parsed = parse_strict(sample)
    root = parsed[0]
    start = time.perf_counter()
    for _ in range(20000):
        body = find_deep(root, "w:body")
        assert body is not None
        for child in children(body):
            attr(child, "w:rsidR")
            num_attr(child, "w:val")
    print(f"xml_nodes: {time.perf_counter() - start:.4f}s for 20000 node query passes")


if __name__ == "__main__":
    main()
