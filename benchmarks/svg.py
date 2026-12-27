# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Benchmark for unified_libs.svg."""

from __future__ import annotations

import time

from unified_libs.svg import parse_svg

_SAMPLE = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">'
    '<style>.a{fill:#1a73e8;stroke:#000;stroke-width:2}</style>'
    '<g transform="translate(10,5) scale(1.2)">'
    '<rect class="a" x="2" y="3" width="40" height="20" rx="4"/>'
    '<path d="M10 10 Q25 0 40 10 T70 10 A15 15 0 0195 25 Z" fill="crimson"/>'
    '<circle cx="120" cy="40" r="18" fill="rgb(10,200,50)"/>'
    '<text x="10" y="90" font-size="12">Sample</text>'
    "</g></svg>"
)


def main() -> None:
    started = time.perf_counter()
    for _ in range(1000):
        drawing = parse_svg(_SAMPLE)
        assert drawing is not None and len(drawing.primitives) == 4
    elapsed = time.perf_counter() - started
    print(f"svg: {elapsed:.4f}s for 1000 SVG parse passes")


if __name__ == "__main__":
    main()
