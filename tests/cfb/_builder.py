# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Synthetic CFB container builder and mutation helpers for tests."""

from __future__ import annotations

import struct
from collections.abc import Mapping, Sequence

SECTOR_SIZE = 512
MINI_SECTOR_SIZE = 64
MINI_CUTOFF = 4096
ENDOFCHAIN = 0xFFFFFFFE
FREESECT = 0xFFFFFFFF
FATSECT = 0xFFFFFFFD
MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _pad(data: bytes, size: int) -> bytes:
    return data + bytes((-len(data)) % size)


def _pack_entry(name: str, kind: int, start: int, size: int) -> bytes:
    raw = bytearray(128)
    encoded = name.encode("utf-16-le")
    if len(encoded) + 2 > 64:
        raise ValueError("directory name too long")
    raw[: len(encoded)] = encoded
    raw[len(encoded) : len(encoded) + 2] = b"\x00\x00"
    struct.pack_into("<H", raw, 0x40, len(encoded) + 2)
    raw[0x42] = kind
    raw[0x43] = 1
    struct.pack_into("<I", raw, 0x74, start)
    struct.pack_into("<Q", raw, 0x78, size)
    return bytes(raw)


def build_cfb(
    streams: Mapping[str, bytes] | None = None,
    *,
    entries: Sequence[tuple[str, int, bytes]] | None = None,
) -> bytes:
    """Build a minimal valid 512-byte-sector CFB with ``streams`` or raw entries.

    Raw entries are ``(name, kind, data)`` where kind 2 is a stream and kind 1
    a storage (its data is ignored). Duplicate names are preserved in on-disk
    order so first-wins directory handling can be tested.
    """
    if entries is None:
        entries = [(name, 2, data) for name, data in (streams or {}).items()]

    sectors: list[bytes] = []
    fat_next: dict[int, int] = {}

    def alloc_bytes(data: bytes, sector_size: int) -> int:
        if not data:
            return ENDOFCHAIN
        chunks = [
            data[i : i + sector_size] for i in range(0, len(data), sector_size)
        ]
        ids = list(range(len(sectors), len(sectors) + len(chunks)))
        for chunk in chunks:
            sectors.append(_pad(chunk, sector_size))
        for index, sid in enumerate(ids):
            fat_next[sid] = ids[index + 1] if index + 1 < len(ids) else ENDOFCHAIN
        return ids[0]

    mini_blob = bytearray()
    minifat: list[int] = []
    packed_entries: list[tuple[str, int, int, int]] = []

    for name, kind, data in entries:
        if kind != 2:
            packed_entries.append((name, kind, 0, 0))
            continue
        size = len(data)
        if size == 0:
            packed_entries.append((name, kind, ENDOFCHAIN, 0))
        elif size < MINI_CUTOFF:
            ids = list(
                range(
                    len(minifat),
                    len(minifat) + (size + MINI_SECTOR_SIZE - 1) // MINI_SECTOR_SIZE,
                )
            )
            padded = _pad(data, MINI_SECTOR_SIZE)
            mini_blob += padded
            for index in range(len(ids)):
                minifat.append(ids[index + 1] if index + 1 < len(ids) else ENDOFCHAIN)
            packed_entries.append((name, kind, ids[0], size))
        else:
            start = alloc_bytes(data, SECTOR_SIZE)
            packed_entries.append((name, kind, start, size))

    mini_start = alloc_bytes(bytes(mini_blob), SECTOR_SIZE)
    minifat_bytes = b""
    if minifat:
        entries_per_sector = SECTOR_SIZE // 4
        padded_len = (
            (len(minifat) + entries_per_sector - 1) // entries_per_sector
        ) * entries_per_sector
        entries = minifat + [FREESECT] * (padded_len - len(minifat))
        minifat_bytes = struct.pack(f"<{len(entries)}I", *entries)
    minifat_start = alloc_bytes(minifat_bytes, SECTOR_SIZE)
    minifat_count = len(minifat_bytes) // SECTOR_SIZE

    directory = bytearray(_pack_entry("Root Entry", 5, mini_start, len(mini_blob)))
    for name, kind, start, size in packed_entries:
        directory += _pack_entry(name, kind, start, size)
    directory_start = alloc_bytes(bytes(directory), SECTOR_SIZE)

    entries_per_fat = SECTOR_SIZE // 4
    num_fat = 1
    while True:
        total = len(sectors) + num_fat
        needed = (total + entries_per_fat - 1) // entries_per_fat
        if needed <= num_fat:
            break
        num_fat = needed
    if num_fat > 109:
        raise ValueError("builder only supports header DIFAT entries")
    fat_start = len(sectors)
    sectors.extend(bytes(SECTOR_SIZE) for _ in range(num_fat))
    fat = [FREESECT] * (num_fat * entries_per_fat)
    for sid, next_sid in fat_next.items():
        fat[sid] = next_sid
    for sid in range(fat_start, fat_start + num_fat):
        fat[sid] = FATSECT
    for index in range(num_fat):
        base = index * entries_per_fat
        chunk = struct.pack(f"<{entries_per_fat}I", *fat[base : base + entries_per_fat])
        sectors[fat_start + index] = chunk

    header = bytearray(SECTOR_SIZE)
    header[:8] = MAGIC
    struct.pack_into("<HHH", header, 0x18, 0x3E, 3, 0xFFFE)
    struct.pack_into("<H", header, 0x1E, 9)
    struct.pack_into("<H", header, 0x20, 6)
    struct.pack_into("<I", header, 0x2C, num_fat)
    struct.pack_into("<I", header, 0x30, directory_start)
    struct.pack_into("<I", header, 0x38, MINI_CUTOFF)
    struct.pack_into("<I", header, 0x3C, minifat_start)
    struct.pack_into("<I", header, 0x40, minifat_count)
    struct.pack_into("<I", header, 0x44, ENDOFCHAIN)
    struct.pack_into("<I", header, 0x48, 0)
    difat = [FREESECT] * 109
    for index in range(num_fat):
        difat[index] = fat_start + index
    struct.pack_into("<109I", header, 0x4C, *difat)
    return bytes(header) + b"".join(sectors)


def sector_offset(sid: int) -> int:
    return (sid + 1) * SECTOR_SIZE


def directory_entry_offset(data: bytes, name: str, *, occurrence: int = 0) -> int:
    """Byte offset of the directory entry named ``name`` in built CFB data."""
    start = struct.unpack_from("<I", data, 0x30)[0]
    sid = start
    seen = 0
    seen_sectors: set[int] = set()
    while sid < 0xFFFFFFFA and sid not in seen_sectors:
        seen_sectors.add(sid)
        base = sector_offset(sid)
        for off in range(0, SECTOR_SIZE, 128):
            pos = base + off
            raw = data[pos : pos + 128]
            name_len = struct.unpack_from("<H", raw, 0x40)[0]
            kind = raw[0x42]
            if kind == 0 or name_len < 2 or name_len > 64:
                continue
            entry_name = raw[: name_len - 2].decode("utf-16-le", errors="replace")
            if entry_name == name:
                if seen == occurrence:
                    return pos
                seen += 1
        fat_sid = struct.unpack_from("<I", data, 0x4C)[0]
        if fat_sid >= 0xFFFFFFFA:
            break
        sid = struct.unpack_from("<I", data, sector_offset(fat_sid) + sid * 4)[0]
    raise KeyError(name)


def fat_entry_offset(data: bytes, sid: int) -> int:
    """Byte offset of FAT entry ``sid`` in built CFB data."""
    fat_index = sid // (SECTOR_SIZE // 4)
    fat_sid = struct.unpack_from("<I", data, 0x4C + 4 * fat_index)[0]
    return sector_offset(fat_sid) + (sid % (SECTOR_SIZE // 4)) * 4
