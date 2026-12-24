# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from __future__ import annotations

import struct
import time
from typing import Final

from unified_libs.ooxml_crypto import inspect_ooxml_encryption, is_encrypted_ooxml

_END: Final = 0xFFFFFFFE
_FREE: Final = 0xFFFFFFFF
_FAT: Final = 0xFFFFFFFD
_SECTOR: Final = 512
_MINI_SECTOR: Final = 64


def _build_cfb(streams: dict[str, bytes]) -> bytes:
    """Build a small valid compound file with FAT, MiniFAT, and directory.

    Streams shorter than the 4096-byte mini cutoff live in the root mini stream;
    larger streams use regular FAT sectors. The minimal fixture holds up to
    three streams so the directory fits in one sector.
    """
    if len(streams) + 1 > _SECTOR // 128:
        raise ValueError("fixture supports up to three streams")
    small = {name: data for name, data in streams.items() if len(data) < 4096}
    large = {name: data for name, data in streams.items() if len(data) >= 4096}

    mini_data = bytearray()
    mini_fat: list[int] = []
    small_start: dict[str, int] = {}
    for name, data in small.items():
        start = len(mini_fat)
        small_start[name] = start
        count = max(1, (len(data) + _MINI_SECTOR - 1) // _MINI_SECTOR)
        mini_data += data.ljust(count * _MINI_SECTOR, b"\0")
        for index in range(count):
            mini_fat.append(start + index + 1 if index + 1 < count else _END)

    dir_sectors = max(1, (1 + len(streams) + 3) // 4)
    next_sid = 1 + dir_sectors
    minifat_sid = next_sid if small else None
    if minifat_sid is not None:
        next_sid += 1
    root_sid = next_sid if mini_data else None
    root_sectors = (len(mini_data) + _SECTOR - 1) // _SECTOR
    if root_sid is not None:
        next_sid += root_sectors
    large_start: dict[str, int] = {}
    large_sectors: list[bytes] = []
    for name, data in large.items():
        large_start[name] = next_sid
        count = max(1, (len(data) + _SECTOR - 1) // _SECTOR)
        padded = data.ljust(count * _SECTOR, b"\0")
        for index in range(count):
            large_sectors.append(padded[index * _SECTOR : (index + 1) * _SECTOR])
        next_sid += count
    total_sectors = next_sid

    fat = [_FREE] * (_SECTOR // 4)
    fat[0] = _FAT
    cursor = 1
    dir_sids = list(range(cursor, cursor + dir_sectors))
    for index, sid in enumerate(dir_sids):
        fat[sid] = dir_sids[index + 1] if index + 1 < len(dir_sids) else _END
    cursor += dir_sectors
    if minifat_sid is not None:
        fat[minifat_sid] = _END
        cursor += 1
    if root_sid is not None:
        for index in range(root_sectors):
            sid = root_sid + index
            fat[sid] = sid + 1 if index + 1 < root_sectors else _END
        cursor += root_sectors
    for name, data in large.items():
        start = large_start[name]
        count = max(1, (len(data) + _SECTOR - 1) // _SECTOR)
        for index in range(count):
            fat[start + index] = start + index + 1 if index + 1 < count else _END
        cursor += count
    assert cursor == total_sectors

    def entry(name: str, kind: int, start: int, size: int) -> bytes:
        buf = bytearray(128)
        encoded = name.encode("utf-16-le")
        buf[: len(encoded)] = encoded
        struct.pack_into("<H", buf, 0x40, len(encoded) + 2)
        buf[0x42] = kind
        buf[0x43] = 1
        struct.pack_into("<I", buf, 0x44, _FREE)
        struct.pack_into("<I", buf, 0x48, _FREE)
        struct.pack_into("<I", buf, 0x4C, _FREE)
        struct.pack_into("<I", buf, 0x74, start)
        struct.pack_into("<Q", buf, 0x78, size)
        return bytes(buf)

    directory = bytearray()
    root_start = root_sid if root_sid is not None else _END
    directory += entry("Root Entry", 5, root_start, len(mini_data))
    for name, data in streams.items():
        start = small_start[name] if name in small else large_start[name]
        directory += entry(name, 2, start, len(data))
    directory += bytes(dir_sectors * _SECTOR - len(directory))

    header = bytearray(_SECTOR)
    header[:8] = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
    struct.pack_into("<H", header, 0x18, 0x003E)
    struct.pack_into("<H", header, 0x1A, 0x0003)
    struct.pack_into("<H", header, 0x1C, 0xFFFE)
    struct.pack_into("<H", header, 0x1E, 9)
    struct.pack_into("<H", header, 0x20, 6)
    struct.pack_into("<I", header, 0x2C, 1)
    struct.pack_into("<I", header, 0x30, dir_sids[0])
    struct.pack_into("<I", header, 0x38, 4096)
    struct.pack_into("<I", header, 0x3C, minifat_sid if minifat_sid is not None else _END)
    struct.pack_into("<I", header, 0x40, 1 if minifat_sid is not None else 0)
    struct.pack_into("<I", header, 0x44, _END)
    struct.pack_into("<I", header, 0x48, 0)
    for index in range(109):
        struct.pack_into("<I", header, 0x4C + index * 4, 0 if index == 0 else _FREE)

    sectors: list[bytes] = [
        struct.pack(f"<{len(fat)}I", *fat),
        *[
            directory[index * _SECTOR : (index + 1) * _SECTOR]
            for index in range(dir_sectors)
        ],
    ]
    if minifat_sid is not None:
        mini_fat += [_FREE] * ((_SECTOR // 4) - len(mini_fat))
        sectors.append(struct.pack(f"<{len(mini_fat)}I", *mini_fat))
    if root_sid is not None:
        for index in range(root_sectors):
            chunk = mini_data[index * _SECTOR : (index + 1) * _SECTOR]
            sectors.append(bytes(chunk).ljust(_SECTOR, b"\0"))
    sectors.extend(large_sectors)
    return bytes(header) + b"".join(sectors)


def main() -> None:
    sample = _build_cfb(
        {
            "EncryptionInfo": struct.pack("<HH", 4, 4) + b"\0" * 60,
            "EncryptedPackage": b"\0" * 4096,
        }
    )
    assert is_encrypted_ooxml(sample)
    header = inspect_ooxml_encryption(sample)
    assert header is not None and header.kind == "agile"
    assert is_encrypted_ooxml(b"PK\x03\x04" + b"0" * 512) is False

    start = time.perf_counter()
    for _ in range(10000):
        is_encrypted_ooxml(sample)
        inspect_ooxml_encryption(sample)
    print(f"ooxml_crypto: {time.perf_counter() - start:.4f}s for 10000 encrypted checks")


if __name__ == "__main__":
    main()
