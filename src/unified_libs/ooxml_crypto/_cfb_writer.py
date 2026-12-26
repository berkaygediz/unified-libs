# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Minimal MS-CFB v3 container builder for encrypted OOXML packages."""

from __future__ import annotations

import struct
from typing import Final

__all__ = ["build_ooxml_cfb"]

_MAGIC: Final = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_SECTOR: Final = 512
_MINI_SECTOR: Final = 64
_MINI_CUTOFF: Final = 4096
_INTS_PER_SECTOR: Final = _SECTOR // 4  # 128
_DIFAT_HEADER_SLOTS: Final = 109
_DIFAT_SECTOR_SLOTS: Final = _INTS_PER_SECTOR - 1  # 127

_ENDOFCHAIN: Final = 0xFFFFFFFE
_FREESECT: Final = 0xFFFFFFFF
_FATSECT: Final = 0xFFFFFFFD
_DIFSECT: Final = 0xFFFFFFFC


def _ceil_div(value: int, divisor: int) -> int:
    return (value + divisor - 1) // divisor


def _dir_entry(
    name: str,
    kind: int,
    start: int,
    size: int,
    *,
    left: int = _FREESECT,
    right: int = _FREESECT,
    child: int = _FREESECT,
    color: int = 1,
) -> bytes:
    buf = bytearray(128)
    encoded = name.encode("utf-16-le")
    if len(encoded) > 62:
        raise ValueError(f"CFB entry name too long: {name!r}")
    buf[: len(encoded)] = encoded
    struct.pack_into("<H", buf, 0x40, len(encoded) + 2)
    buf[0x42] = kind
    buf[0x43] = color
    struct.pack_into("<I", buf, 0x44, left)
    struct.pack_into("<I", buf, 0x48, right)
    struct.pack_into("<I", buf, 0x4C, child)
    struct.pack_into("<I", buf, 0x74, start)
    struct.pack_into("<Q", buf, 0x78, size)
    return bytes(buf)


def _cfb_name_key(name: str) -> tuple[int, str]:
    # MS-CFB 2.6.4: shorter names sort first; ties break by case-insensitive UTF-16 code unit.
    return (len(name), name.upper())


def build_ooxml_cfb(streams: dict[str, bytes]) -> bytes:
    """Build a valid MS-CFB v3 container holding the given root-level streams.

    Supports arbitrarily large streams (including containers needing multiple FAT
    sectors and DIFAT chaining) and places streams below the 4096-byte mini cutoff
    inside the Root Entry mini-stream as required by MS-CFB.
    """
    ordered_names = sorted(streams, key=_cfb_name_key)
    small = {name: streams[name] for name in ordered_names if len(streams[name]) < _MINI_CUTOFF}
    large = {name: streams[name] for name in ordered_names if len(streams[name]) >= _MINI_CUTOFF}

    # 1. Build mini-stream and MiniFAT for streams smaller than 4096 bytes.
    mini_data = bytearray()
    mini_fat: list[int] = []
    small_start: dict[str, int] = {}
    for name in ordered_names:
        if name not in small:
            continue
        payload = small[name]
        if not payload:
            small_start[name] = _ENDOFCHAIN
            continue
        start = len(mini_fat)
        small_start[name] = start
        count = _ceil_div(len(payload), _MINI_SECTOR)
        mini_data += payload.ljust(count * _MINI_SECTOR, b"\0")
        for idx in range(count):
            mini_fat.append(start + idx + 1 if idx + 1 < count else _ENDOFCHAIN)

    # 2. Compute sector counts for data/directory/MiniFAT/root-mini-stream.
    dir_entries_count = 1 + len(ordered_names)
    dir_sectors = max(1, _ceil_div(dir_entries_count, 4))
    minifat_sectors = _ceil_div(len(mini_fat), _INTS_PER_SECTOR) if mini_fat else 0
    root_mini_sectors = _ceil_div(len(mini_data), _SECTOR) if mini_data else 0
    large_sector_counts = {
        name: _ceil_div(len(payload), _SECTOR) for name, payload in large.items()
    }
    data_sectors = (
        dir_sectors + minifat_sectors + root_mini_sectors + sum(large_sector_counts.values())
    )

    # 3. Solve fixed point for FAT and DIFAT sector counts.
    num_fat = 1
    num_difat = 0
    while True:
        total_sectors = data_sectors + num_fat + num_difat
        needed_fat = max(1, _ceil_div(total_sectors, _INTS_PER_SECTOR))
        extra_fat = max(0, needed_fat - _DIFAT_HEADER_SLOTS)
        needed_difat = _ceil_div(extra_fat, _DIFAT_SECTOR_SLOTS) if extra_fat else 0
        if needed_fat == num_fat and needed_difat == num_difat:
            break
        num_fat = needed_fat
        num_difat = needed_difat

    total_sectors = data_sectors + num_fat + num_difat

    # Sector layout:
    # [0 .. num_difat-1]: DIFAT sectors
    # [num_difat .. num_difat+num_fat-1]: FAT sectors
    # [dir ..]: Directory sectors
    # [minifat ..]: MiniFAT sectors
    # [root ..]: Root Entry mini-stream sectors
    # [large ..]: Large stream sectors
    cursor = 0
    difat_sids = list(range(cursor, cursor + num_difat))
    cursor += num_difat
    fat_sids = list(range(cursor, cursor + num_fat))
    cursor += num_fat
    dir_sids = list(range(cursor, cursor + dir_sectors))
    cursor += dir_sectors
    minifat_sids = list(range(cursor, cursor + minifat_sectors))
    cursor += minifat_sectors
    root_sids = list(range(cursor, cursor + root_mini_sectors))
    cursor += root_mini_sectors

    large_start: dict[str, int] = {}
    large_chains: dict[str, list[int]] = {}
    for name in ordered_names:
        if name not in large:
            continue
        count = large_sector_counts[name]
        chain = list(range(cursor, cursor + count))
        large_start[name] = chain[0]
        large_chains[name] = chain
        cursor += count
    assert cursor == total_sectors

    # 4. Populate FAT table.
    fat = [_FREESECT] * (num_fat * _INTS_PER_SECTOR)
    for sid in difat_sids:
        fat[sid] = _DIFSECT
    for sid in fat_sids:
        fat[sid] = _FATSECT
    for chain in (dir_sids, minifat_sids, root_sids, *large_chains.values()):
        for idx, sid in enumerate(chain):
            fat[sid] = chain[idx + 1] if idx + 1 < len(chain) else _ENDOFCHAIN

    # 5. Build balanced BST for directory entries (1..N) under Root Entry (0).
    def _build_bst(indices: list[int]) -> tuple[int, dict[int, tuple[int, int]]]:
        if not indices:
            return _FREESECT, {}
        mid = len(indices) // 2
        node = indices[mid]
        left_root, left_map = _build_bst(indices[:mid])
        right_root, right_map = _build_bst(indices[mid + 1 :])
        mapping = {**left_map, **right_map, node: (left_root, right_root)}
        return node, mapping

    stream_indices = list(range(1, 1 + len(ordered_names)))
    root_child, bst_links = _build_bst(stream_indices)

    directory = bytearray()
    directory += _dir_entry(
        "Root Entry",
        5,
        root_sids[0] if root_sids else _ENDOFCHAIN,
        len(mini_data),
        child=root_child,
        color=1,
    )
    for idx, name in enumerate(ordered_names, start=1):
        left_id, right_id = bst_links[idx]
        start = small_start[name] if name in small else large_start[name]
        directory += _dir_entry(
            name,
            2,
            start,
            len(streams[name]),
            left=left_id,
            right=right_id,
            color=1,
        )
    directory += bytes(dir_sectors * _SECTOR - len(directory))

    # 6. Build 512-byte CFB header.
    header = bytearray(_SECTOR)
    header[:8] = _MAGIC
    struct.pack_into("<H", header, 0x18, 0x003E)  # minor version
    struct.pack_into("<H", header, 0x1A, 0x0003)  # major version 3
    struct.pack_into("<H", header, 0x1C, 0xFFFE)  # byte order little-endian
    struct.pack_into("<H", header, 0x1E, 9)  # sector shift (512 bytes)
    struct.pack_into("<H", header, 0x20, 6)  # mini sector shift (64 bytes)
    struct.pack_into("<I", header, 0x2C, num_fat)
    struct.pack_into("<I", header, 0x30, dir_sids[0])
    struct.pack_into("<I", header, 0x38, _MINI_CUTOFF)
    struct.pack_into("<I", header, 0x3C, minifat_sids[0] if minifat_sids else _ENDOFCHAIN)
    struct.pack_into("<I", header, 0x40, minifat_sectors)
    struct.pack_into("<I", header, 0x44, difat_sids[0] if difat_sids else _ENDOFCHAIN)
    struct.pack_into("<I", header, 0x48, num_difat)

    for slot in range(_DIFAT_HEADER_SLOTS):
        val = fat_sids[slot] if slot < num_fat else _FREESECT
        struct.pack_into("<I", header, 0x4C + slot * 4, val)

    # 7. Assemble all sectors in exact SID order.
    parts: list[bytes] = [bytes(header)]

    # DIFAT sectors
    for d_idx in range(num_difat):
        base = _DIFAT_HEADER_SLOTS + d_idx * _DIFAT_SECTOR_SLOTS
        entries = [
            fat_sids[base + k] if base + k < num_fat else _FREESECT
            for k in range(_DIFAT_SECTOR_SLOTS)
        ]
        next_difat = difat_sids[d_idx + 1] if d_idx + 1 < num_difat else _ENDOFCHAIN
        entries.append(next_difat)
        parts.append(struct.pack(f"<{_INTS_PER_SECTOR}I", *entries))

    # FAT sectors
    for f_idx in range(num_fat):
        chunk = fat[f_idx * _INTS_PER_SECTOR : (f_idx + 1) * _INTS_PER_SECTOR]
        parts.append(struct.pack(f"<{_INTS_PER_SECTOR}I", *chunk))

    # Directory sectors
    parts.append(bytes(directory))

    # MiniFAT sectors
    if minifat_sectors:
        padded_mf = mini_fat + [_FREESECT] * (minifat_sectors * _INTS_PER_SECTOR - len(mini_fat))
        parts.append(struct.pack(f"<{len(padded_mf)}I", *padded_mf))

    # Root Entry mini-stream sectors
    if root_mini_sectors:
        parts.append(bytes(mini_data).ljust(root_mini_sectors * _SECTOR, b"\0"))

    # Large stream sectors
    for name in ordered_names:
        if name not in large:
            continue
        payload = large[name]
        parts.append(payload.ljust(large_sector_counts[name] * _SECTOR, b"\0"))

    return b"".join(parts)
