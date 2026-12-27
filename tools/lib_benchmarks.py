#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Run the benchmark script for every unified-libs library."""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
LIBS = (
    "unicode_text",
    "xml",
    "cfb",
    "odttf",
    "ooxml_crypto",
    "table_formula",
    "hyphenation",
    "textprep",
    "math",
    "msdoc",
    "ooxml",
    "opc",
    "svg",
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lib", action="append", choices=LIBS, help="limit to selected library")
    parser.add_argument(
        "--timeout",
        type=float,
        default=180.0,
        help="per-benchmark timeout in seconds (default: 180)",
    )
    args = parser.parse_args(argv)
    selected = tuple(args.lib) if args.lib else LIBS
    errors: list[str] = []
    for name in selected:
        started = time.perf_counter()
        script = REPO_ROOT / "benchmarks" / f"{name}.py"
        try:
            result = subprocess.run(
                [sys.executable, "-P", str(script)],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                timeout=args.timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            errors.append(f"{name}: timed out after {args.timeout:g}s")
            print(f"FAIL {name}: timed out after {args.timeout:g}s")
            continue
        elapsed = time.perf_counter() - started
        output = result.stdout.strip()
        if result.returncode != 0:
            errors.append(f"{name}: {result.stderr.strip()}")
            print(f"FAIL {name} ({elapsed:.2f}s): {result.stderr.strip()}")
        else:
            print(f"{output} [total {elapsed:.2f}s]")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
