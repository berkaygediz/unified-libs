# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""CFB container hardening and parsing tests."""

from __future__ import annotations

import struct

import pytest

import unified_libs.cfb.cfb as cfb_module
from unified_libs.cfb import CfbError, CfbFile

from ._builder import (
    ENDOFCHAIN,
    build_cfb,
    directory_entry_offset,
    fat_entry_offset,
    sector_offset,
)


def test_cfb_reads_mini_and_regular_streams() -> None:
    data = build_cfb({"Small": b"hello", "Large": b"A" * 5000, "Empty": b""})
    cfb = CfbFile(data)
    assert cfb.read("Small") == b"hello"
    assert cfb.read("Large") == b"A" * 5000
    assert cfb.read("Empty") == b""
    assert cfb.read("Missing") is None
    names = {entry.name: entry for entry in cfb.entries}
    assert names["Small"].kind == 2
    assert names["Small"].size == 5
    assert names["Large"].size == 5000
    assert names["Empty"].size == 0


def test_cfb_storage_entries_are_not_streams() -> None:
    data = build_cfb(entries=[("Storage", 1, b"ignored"), ("Empty", 2, b"")])
    cfb = CfbFile(data)
    assert cfb.read("Empty") == b""
    with pytest.raises(CfbError):
        cfb.read("Storage")
    entry = next(e for e in cfb.entries if e.name == "Storage")
    with pytest.raises(CfbError):
        cfb.read_entry(entry)


def test_cfb_duplicate_names_first_wins() -> None:
    data = build_cfb(
        entries=[
            ("Dup", 2, b"first"),
            ("Dup", 2, b"second"),
            ("Other", 2, b"other"),
        ]
    )
    cfb = CfbFile(data)
    assert cfb.read("Dup") == b"first"
    assert cfb.read("Other") == b"other"
    assert sum(entry.name == "Dup" for entry in cfb.entries) == 1


@pytest.mark.parametrize(
    ("offset", "value"),
    [
        (0x1E, 8),
        (0x1E, 0xFFFF),
        (0x20, 5),
        (0x20, 0xFFFF),
        (0x38, 0),
        (0x38, 8192),
    ],
)
def test_cfb_rejects_invalid_header_shifts_and_cutoff(offset: int, value: int) -> None:
    data = bytearray(build_cfb({"S": b"x"}))
    struct.pack_into("<H", data, offset, value)
    with pytest.raises(CfbError):
        CfbFile(bytes(data))


@pytest.mark.parametrize("name_len", [3, 65, 66, 0])
def test_cfb_rejects_invalid_directory_name_length(name_len: int) -> None:
    data = bytearray(build_cfb({"S": b"x"}))
    offset = directory_entry_offset(bytes(data), "S")
    struct.pack_into("<H", data, offset + 0x40, name_len)
    with pytest.raises(CfbError):
        CfbFile(bytes(data))


def test_cfb_caps_num_fat_to_physical_sector_count() -> None:
    data = bytearray(build_cfb({"S": b"payload"}))
    struct.pack_into("<I", data, 0x2C, 0xFFFFFFFF)
    cfb = CfbFile(bytes(data))
    assert cfb.read("S") == b"payload"


def test_cfb_rejects_duplicate_fat_sector_ids() -> None:
    data = bytearray(build_cfb({"S": b"payload"}))
    fat_sid = struct.unpack_from("<I", data, 0x4C)[0]
    struct.pack_into("<I", data, 0x2C, 2)
    struct.pack_into("<I", data, 0x50, fat_sid)
    with pytest.raises(CfbError):
        CfbFile(bytes(data))


def test_cfb_rejects_difat_chain_loop_and_undeclared_length() -> None:
    original = build_cfb({"S": b"payload"})
    looped = bytearray(original)
    struct.pack_into("<I", looped, 0x2C, 4)
    struct.pack_into("<I", looped, 0x44, 0)
    struct.pack_into("<I", looped, 0x48, 2)
    sector = bytearray(b"\xff" * 512)
    struct.pack_into("<I", sector, 508, 0)
    looped[sector_offset(0) : sector_offset(0) + 512] = sector
    with pytest.raises(CfbError):
        CfbFile(bytes(looped))

    too_long = bytearray(original)
    struct.pack_into("<I", too_long, 0x2C, 4)
    struct.pack_into("<I", too_long, 0x44, 0)
    struct.pack_into("<I", too_long, 0x48, 0)
    with pytest.raises(CfbError):
        CfbFile(bytes(too_long))

    truncated = bytearray(original)
    struct.pack_into("<I", truncated, 0x2C, 4)
    struct.pack_into("<I", truncated, 0x44, 0)
    struct.pack_into("<I", truncated, 0x48, 2)
    empty_chain_sector = bytearray(b"\xff" * 512)
    struct.pack_into("<I", empty_chain_sector, 508, ENDOFCHAIN)
    truncated[sector_offset(0) : sector_offset(0) + 512] = empty_chain_sector
    with pytest.raises(CfbError):
        CfbFile(bytes(truncated))


def test_cfb_small_declared_stream_does_not_read_the_rest_of_its_chain() -> None:
    payload = b"A" * 4608
    data = bytearray(build_cfb({"Big": payload}))
    entry_off = directory_entry_offset(bytes(data), "Big")
    start = struct.unpack_from("<I", data, entry_off + 0x74)[0]
    struct.pack_into("<Q", data, entry_off + 0x78, 4096)
    # Loop the 9th sector back to the first: a full-chain read would detect it,
    # but the declared 4096 bytes only need the first eight sectors.
    last_sid = start + 8
    struct.pack_into("<I", data, fat_entry_offset(bytes(data), last_sid), start)
    cfb = CfbFile(bytes(data))
    assert cfb.read("Big") == payload[:4096]


def test_cfb_detects_stream_chain_loops_truncation_and_bad_links() -> None:
    data = bytearray(build_cfb({"Big": b"A" * 5000}))
    entry_off = directory_entry_offset(bytes(data), "Big")
    start = struct.unpack_from("<I", data, entry_off + 0x74)[0]
    struct.pack_into("<I", data, fat_entry_offset(bytes(data), start + 4), start)
    with pytest.raises(CfbError):
        CfbFile(bytes(data)).read("Big")

    short = bytearray(build_cfb({"Big": b"A" * 4096}))
    entry_off = directory_entry_offset(bytes(short), "Big")
    struct.pack_into("<Q", short, entry_off + 0x78, 4608)
    with pytest.raises(CfbError):
        CfbFile(bytes(short)).read("Big")

    bad_link = bytearray(build_cfb({"Big": b"A" * 4096}))
    entry_off = directory_entry_offset(bytes(bad_link), "Big")
    start = struct.unpack_from("<I", bad_link, entry_off + 0x74)[0]
    struct.pack_into("<I", bad_link, fat_entry_offset(bytes(bad_link), start), 500)
    with pytest.raises(CfbError):
        CfbFile(bytes(bad_link)).read("Big")

    with pytest.raises(CfbError):
        CfbFile(build_cfb({"S": b"x"})[:-512])


def test_cfb_rejects_truncated_minifat_and_sector_reads() -> None:
    data = bytearray(build_cfb({"S": b"x"}))
    struct.pack_into("<I", data, 0x40, 0xFFFFFFFF)
    with pytest.raises(CfbError):
        CfbFile(bytes(data))

    missing_start = bytearray(build_cfb({"S": b"x"}))
    struct.pack_into("<I", missing_start, 0x3C, ENDOFCHAIN)
    with pytest.raises(CfbError):
        CfbFile(bytes(missing_start))


def test_cfb_enforces_container_fat_and_mini_stream_budgets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = build_cfb({"S": b"x" * 16})
    monkeypatch.setattr(cfb_module, "_MAX_CONTAINER_BYTES", len(data) - 1)
    with pytest.raises(CfbError):
        CfbFile(data)
    monkeypatch.undo()

    monkeypatch.setattr(cfb_module, "_MAX_FAT_BYTES", 256)
    with pytest.raises(CfbError):
        CfbFile(data)
    monkeypatch.undo()

    monkeypatch.setattr(cfb_module, "_MAX_MINI_STREAM_BYTES", 8)
    with pytest.raises(CfbError):
        CfbFile(data)


def test_cfb_mini_stream_chain_loop_and_missing_world() -> None:
    data = bytearray(build_cfb({"Mini": b"x" * 100}))
    minifat_sid = struct.unpack_from("<I", data, 0x3C)[0]
    # First MiniFAT entry points back to mini sector 0, looping the chain
    # before the 100 declared bytes are collected.
    struct.pack_into("<I", data, sector_offset(minifat_sid), 0)
    cfb = CfbFile(bytes(data))
    with pytest.raises(CfbError):
        cfb.read("Mini")

    missing = bytearray(build_cfb({"Mini": b"x" * 100}))
    struct.pack_into("<I", missing, 0x3C, ENDOFCHAIN)
    with pytest.raises(CfbError):
        CfbFile(bytes(missing))
