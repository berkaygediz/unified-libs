# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Benchmark synthetic FIB, piece-table, and grpprl parsing."""

from __future__ import annotations

import struct
import time

from unified_libs.msdoc.fib import PAIR_CLX, parse_fib
from unified_libs.msdoc.piece import extract_text
from unified_libs.msdoc.sprm import (
    SPRM_CFBOLD,
    SPRM_CHPS,
    SPRM_PDYAAFTER,
    SPRM_PDYABEFORE,
    SPRM_PJC,
    parse_grpprl,
)

_TEXT = b"unified-libs legacy Word binary parser benchmark text. " * 12


def _synthetic_doc() -> tuple[bytes, bytes, bytes]:
    text = _TEXT[:512]
    clx_plc = struct.pack("<IIHIH", 0, len(text), 0, 0x40000000 | 2048, 0)
    clx = b"\x02" + struct.pack("<I", len(clx_plc)) + clx_plc

    word = bytearray(4096)
    struct.pack_into("<HH", word, 0, 0xA5EC, 0xC1)
    struct.pack_into("<H", word, 0x06, 0x0409)
    struct.pack_into("<H", word, 0x20, 0)
    struct.pack_into("<H", word, 0x22, 11)
    struct.pack_into("<i", word, 0x24 + 3 * 4, len(text))
    struct.pack_into("<H", word, 0x50, PAIR_CLX + 1)
    struct.pack_into("<II", word, 0x52 + PAIR_CLX * 8, 0, len(clx))
    word[1024 : 1024 + len(text)] = text

    grpprl = (
        struct.pack("<HB", SPRM_PJC, 1)
        + struct.pack("<Hh", SPRM_PDYABEFORE, 120)
        + struct.pack("<Hh", SPRM_PDYAAFTER, 120)
        + struct.pack("<HH", SPRM_CHPS, 24)
        + struct.pack("<H", SPRM_CFBOLD)
        + b"\x01"
    )
    return bytes(word), clx, grpprl


def main() -> None:
    word, table, grpprl = _synthetic_doc()
    fib = parse_fib(word)
    assert extract_text(word, table, fib) == _TEXT[:512].decode("latin-1")
    assert len(parse_grpprl(grpprl)) == 5

    start = time.perf_counter()
    for _ in range(2000):
        fib = parse_fib(word)
        extract_text(word, table, fib)
        parse_grpprl(grpprl)
    print(
        f"msdoc: {time.perf_counter() - start:.4f}s for 2000 FIB+piece+sprm parse passes"
    )


if __name__ == "__main__":
    main()
