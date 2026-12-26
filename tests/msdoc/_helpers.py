# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Small synthetic FIB helpers shared by msdoc tests."""

from __future__ import annotations

import struct

from unified_libs.msdoc.fib import Fib


def make_fib(
    pairs: dict[int, tuple[int, int]] | None = None,
    *,
    n_fib: int = 0xC1,
    lid: int = 0x0409,
    f_encrypted: bool = False,
    f_complex: bool = False,
    table_stream: str = "0Table",
    ccp_text: int = 0,
    ccp_ftn: int = 0,
    ccp_hdd: int = 0,
    ccp_atn: int = 0,
    ccp_edn: int = 0,
    ccp_txbx: int = 0,
    ccp_hdr_txbx: int = 0,
) -> Fib:
    """Build a Fib whose pair blob holds ``pairs`` at their indexes."""
    pairs = pairs or {}
    count = max(pairs, default=-1) + 1
    data = bytearray(count * 8)
    for index, (fc, lcb) in pairs.items():
        struct.pack_into("<II", data, index * 8, fc, lcb)
    return Fib(
        nFib=n_fib,
        lid=lid,
        f_encrypted=f_encrypted,
        f_complex=f_complex,
        table_stream=table_stream,
        ccp_text=ccp_text,
        ccp_ftn=ccp_ftn,
        ccp_hdd=ccp_hdd,
        reserved3=0,
        ccp_atn=ccp_atn,
        ccp_edn=ccp_edn,
        ccp_txbx=ccp_txbx,
        ccp_hdr_txbx=ccp_hdr_txbx,
        _data=bytes(data),
        _blob_off=0,
        _pairs=count,
    )


def build_fib_bytes(
    *,
    w_ident: int = 0xA5EC,
    n_fib: int = 0xC1,
    lid: int = 0x0409,
    flags: int = 0,
    csw: int = 0,
    longs: list[int] | None = None,
    pairs: dict[int, tuple[int, int]] | None = None,
) -> bytes:
    """Serialize a minimal OOXML 97 FIB into WordDocument stream bytes."""
    values = list(longs) if longs is not None else [0] * 11
    out = bytearray(0x22 + csw * 2)
    struct.pack_into("<HH", out, 0, w_ident, n_fib)
    struct.pack_into("<H", out, 0x06, lid)
    struct.pack_into("<H", out, 0x0A, flags)
    struct.pack_into("<H", out, 0x20, csw)
    out += struct.pack("<H", len(values))
    out += struct.pack(f"<{len(values)}i", *values)
    pairs = pairs or {}
    count = max(pairs, default=-1) + 1
    out += struct.pack("<H", count)
    for index in range(count):
        fc, lcb = pairs.get(index, (0, 0))
        out += struct.pack("<II", fc, lcb)
    return bytes(out)
