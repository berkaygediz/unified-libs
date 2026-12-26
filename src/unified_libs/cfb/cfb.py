# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""A .doc file is an OLE2 Compound File (CFB): a sector-based container holding
the legacy binary document streams (``WordDocument``, ``0Table``/``1Table``
property streams...). This module is the CONTAINER half only - header, DIFAT
chains, FAT, the mini-stream world (streams below the mini cutoff live inside
the root entry's own stream via MiniFAT) and the directory - all over an
in-memory buffer. No Qt, no filesystem I/O."""

from __future__ import annotations

import struct
from dataclasses import dataclass

__all__ = ["CfbEntry", "CfbError", "CfbFile"]

_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

# Header field offsets (MS-CFB 2.2).
_H_SECTOR_SHIFT = 0x1E
_H_MINI_SHIFT = 0x20
_H_NUM_FAT = 0x2C
_H_DIR_START = 0x30
_H_MINI_CUTOFF = 0x38
_H_MINIFAT_START = 0x3C
_H_MINIFAT_COUNT = 0x40
_H_DIFAT_START = 0x44
_H_NUM_DIFAT = 0x48
_H_DIFAT = 0x4C
_H_DIFAT_ENTRIES = 109

# Sector ids >= this are special (FREESECT / ENDOFCHAIN / FATSECT / DIFSECT).
_CHAIN_LIMIT = 0xFFFFFFFA

_ENTRY_SIZE = 128
_ENTRY_NAME_LEN = 0x40
_ENTRY_TYPE = 0x42
_ENTRY_START = 0x74
_ENTRY_SIZE_BYTES = 0x78
_MAX_NAME_BYTES = 0x40
_MINI_CUTOFF = 4096

#: Byte budgets bounding untrusted containers and their expanded metadata.
_MAX_CONTAINER_BYTES = 1 << 30
_MAX_FAT_BYTES = 64 << 20
_MAX_MINIFAT_BYTES = 64 << 20
_MAX_DIRECTORY_BYTES = 64 << 20
_MAX_MINI_STREAM_BYTES = 64 << 20


class CfbError(Exception):
    """Container-level failure: bad signature, broken chain, missing stream."""


@dataclass(frozen=True, slots=True)
class CfbEntry:
    """One directory entry. ``kind`` is the MS-CFB object type byte."""

    name: str
    kind: int  # 1 = storage, 2 = stream, 5 = root
    start: int  # first sector of the chain (special sentinel if empty)
    size: int


class CfbFile:
    """
    Parsed container, immutable after ``__init__``: the FAT and MiniFAT are
    materialised up front, the directory is indexed by name (first entry wins
    on duplicate names, matching the linear scan the research probe used).

    ``read`` streams out of the original buffer; small streams are served
    from the materialised mini-stream bytes. Expanding untrusted metadata is
    bounded by budget constants and stream reads stop after the declared size.
    """

    __slots__ = (
        "_data",
        "_entries",
        "_fat",
        "_mini_cutoff",
        "_mini_sector_size",
        "_mini_stream",
        "_minifat",
        "_physical_sectors",
        "_sec_size",
    )

    def __init__(self, data: bytes) -> None:
        if len(data) < 512 or data[:8] != _MAGIC:
            raise CfbError("Not an OLE2 compound file (header signature missing).")
        if len(data) > _MAX_CONTAINER_BYTES:
            raise CfbError("Container exceeds the byte budget.")
        sector_shift = struct.unpack_from("<H", data, _H_SECTOR_SHIFT)[0]
        if sector_shift not in (9, 12):
            raise CfbError(f"Unsupported sector shift {sector_shift}.")
        sec_size = 1 << sector_shift
        mini_shift = struct.unpack_from("<H", data, _H_MINI_SHIFT)[0]
        if mini_shift != 6:
            raise CfbError(f"Unsupported mini sector shift {mini_shift}.")
        mini_sector_size = 1 << mini_shift
        mini_cutoff = struct.unpack_from("<I", data, _H_MINI_CUTOFF)[0]
        if mini_cutoff != _MINI_CUTOFF:
            raise CfbError(f"Unsupported mini stream cutoff {mini_cutoff}.")

        self._data = data
        self._sec_size = sec_size
        self._mini_sector_size = mini_sector_size
        self._mini_cutoff = mini_cutoff
        self._physical_sectors = max(0, (len(data) - sec_size) // sec_size)
        self._fat = self._read_fat()
        entries_list = self._read_directory()
        self._entries: dict[str, CfbEntry] = {}
        for entry in entries_list:
            self._entries.setdefault(entry.name, entry)  # duplicate: first wins
        root = next((e for e in entries_list if e.kind == 5), None)
        self._minifat = self._read_minifat()
        self._mini_stream = self._load_mini_stream(root)

    # -- access -------------------------------------------------------------

    @property
    def entries(self) -> tuple[CfbEntry, ...]:
        """Directory entries in on-disk order (root first in healthy files)."""
        return tuple(self._entries.values())

    def read(self, name: str) -> bytes | None:
        """Stream bytes by exact directory name, or ``None`` when absent."""
        entry = self._entries.get(name)
        if entry is None:
            return None
        return self.read_entry(entry)

    def read_entry(self, entry: CfbEntry) -> bytes:
        """Bytes of a directory entry; raises :class:`CfbError` for
        non-streams, broken chains and truncated payloads."""
        if entry.kind != 2:
            raise CfbError(f"{entry.name!r} is not a stream.")
        if entry.size == 0:
            return b""
        if entry.size >= self._mini_cutoff:
            raw = self._fat_bytes(entry.start, entry.size)
        else:
            raw = self._mini_bytes(entry.start, entry.size)
        if len(raw) < entry.size:
            raise CfbError(
                f"Stream {entry.name!r} truncated: {len(raw)} < {entry.size} bytes."
            )
        return raw[: entry.size]

    # -- internals ----------------------------------------------------------

    def _sector(self, sid: int) -> bytes:
        if sid < 0 or sid >= self._physical_sectors:
            raise CfbError(f"Sector {sid} lies past the end of the buffer.")
        off = (sid + 1) * self._sec_size
        chunk = self._data[off : off + self._sec_size]
        if len(chunk) != self._sec_size:
            raise CfbError(f"Sector {sid} lies past the end of the buffer.")
        return chunk

    def _fat_bytes(self, start: int, limit: int | None = None) -> bytes:
        """Read a sector chain, stopping once ``limit`` bytes are collected."""
        if limit is not None and limit <= 0:
            return b""
        out = bytearray()
        seen: set[int] = set()
        sid = start
        while sid < _CHAIN_LIMIT:
            if limit is not None and len(out) >= limit:
                break
            if sid in seen:
                raise CfbError("Sector chain loops (corrupt FAT).")
            if sid >= len(self._fat):
                raise CfbError(f"Sector {sid} has no FAT entry.")
            seen.add(sid)
            out += self._sector(sid)
            sid = self._fat[sid]
        if limit is not None and len(out) > limit:
            del out[limit:]
        return bytes(out)

    def _chain_bytes(self, start: int, max_bytes: int, label: str) -> bytes:
        """Read a whole metadata chain, rejecting expansion past its budget."""
        out = bytearray()
        seen: set[int] = set()
        sid = start
        while sid < _CHAIN_LIMIT:
            if sid in seen:
                raise CfbError("Sector chain loops (corrupt FAT).")
            if sid >= len(self._fat):
                raise CfbError(f"Sector {sid} has no FAT entry.")
            if len(out) + self._sec_size > max_bytes:
                raise CfbError(f"{label} exceeds the byte budget.")
            seen.add(sid)
            out += self._sector(sid)
            sid = self._fat[sid]
        return bytes(out)

    def _read_fat(self) -> list[int]:
        physical = self._physical_sectors
        num_fat = struct.unpack_from("<I", self._data, _H_NUM_FAT)[0]
        if num_fat == 0:
            raise CfbError("No FAT sectors declared.")
        num_fat = min(num_fat, physical)
        if num_fat == 0:
            raise CfbError("No physical sectors available for the FAT.")
        if num_fat * self._sec_size > _MAX_FAT_BYTES:
            raise CfbError("FAT exceeds the byte budget.")
        num_difat = min(
            struct.unpack_from("<I", self._data, _H_NUM_DIFAT)[0], physical
        )
        fat_sids: list[int] = []
        seen_fat: set[int] = set()

        def add_fat_sid(sid: int) -> None:
            if sid >= _CHAIN_LIMIT:
                return
            if sid >= physical:
                raise CfbError(f"FAT sector {sid} lies past the end of the container.")
            if sid in seen_fat:
                raise CfbError("Duplicate FAT sector id in DIFAT.")
            seen_fat.add(sid)
            fat_sids.append(sid)

        for sid in struct.unpack_from(f"<{_H_DIFAT_ENTRIES}I", self._data, _H_DIFAT):
            if len(fat_sids) >= num_fat:
                break
            add_fat_sid(sid)
        # FAT sectors beyond the header's 109 DIFAT slots hang off DIFAT sectors.
        difat_sid = struct.unpack_from("<I", self._data, _H_DIFAT_START)[0]
        per_difat = self._sec_size // 4 - 1
        seen_difat: set[int] = set()
        difat_count = 0
        while difat_sid < _CHAIN_LIMIT and len(fat_sids) < num_fat:
            if difat_count >= num_difat:
                raise CfbError("DIFAT chain is longer than declared.")
            if difat_sid in seen_difat:
                raise CfbError("DIFAT chain loops (corrupt header).")
            if difat_sid >= physical:
                raise CfbError(
                    f"DIFAT sector {difat_sid} lies past the end of the container."
                )
            seen_difat.add(difat_sid)
            difat_count += 1
            sector = self._sector(difat_sid)
            for sid in struct.unpack_from(f"<{per_difat}I", sector, 0):
                if len(fat_sids) >= num_fat:
                    break
                add_fat_sid(sid)
            difat_sid = struct.unpack_from("<I", sector, self._sec_size - 4)[0]
        if len(fat_sids) < num_fat and difat_count < num_difat:
            raise CfbError("DIFAT chain ends before its declared sector count.")
        fat: list[int] = []
        for sid in fat_sids:
            fat.extend(struct.unpack_from(f"<{self._sec_size // 4}I", self._sector(sid), 0))
        if not fat:
            raise CfbError("No FAT sectors found.")
        return fat

    def _read_directory(self) -> list[CfbEntry]:
        start = struct.unpack_from("<I", self._data, _H_DIR_START)[0]
        blob = self._chain_bytes(start, _MAX_DIRECTORY_BYTES, "Directory")
        entries: list[CfbEntry] = []
        for off in range(0, len(blob), _ENTRY_SIZE):
            raw = blob[off : off + _ENTRY_SIZE]
            if len(raw) < _ENTRY_SIZE:
                break
            name_len = struct.unpack_from("<H", raw, _ENTRY_NAME_LEN)[0]
            kind = raw[_ENTRY_TYPE]
            if kind == 0:
                continue
            if name_len < 2 or name_len > _MAX_NAME_BYTES or name_len % 2:
                raise CfbError(f"Invalid directory entry name length {name_len}.")
            name = raw[: name_len - 2].decode("utf-16-le", errors="replace")
            entries.append(
                CfbEntry(
                    name=name,
                    kind=kind,
                    start=struct.unpack_from("<I", raw, _ENTRY_START)[0],
                    size=struct.unpack_from("<Q", raw, _ENTRY_SIZE_BYTES)[0],
                )
            )
        if not entries:
            raise CfbError("Empty compound-file directory.")
        return entries

    def _read_minifat(self) -> list[int] | None:
        count = struct.unpack_from("<I", self._data, _H_MINIFAT_COUNT)[0]
        if count == 0:
            return None
        if count > self._physical_sectors:
            raise CfbError("MiniFAT sector count exceeds the container.")
        total = count * self._sec_size
        if total > _MAX_MINIFAT_BYTES:
            raise CfbError("MiniFAT exceeds the byte budget.")
        start = struct.unpack_from("<I", self._data, _H_MINIFAT_START)[0]
        if start >= _CHAIN_LIMIT:
            raise CfbError("MiniFAT chain is missing.")
        blob = self._fat_bytes(start, total)
        if len(blob) < total:
            raise CfbError("MiniFAT chain is truncated.")
        return list(struct.unpack_from(f"<{total // 4}I", blob, 0))

    def _load_mini_stream(self, root: CfbEntry | None) -> bytes | None:
        if root is None:
            return None
        if root.size > _MAX_MINI_STREAM_BYTES:
            raise CfbError("Mini stream exceeds the byte budget.")
        if root.size > len(self._data):
            raise CfbError("Mini stream size exceeds the container.")
        if root.size == 0:
            return b""
        raw = self._fat_bytes(root.start, root.size)
        if len(raw) < root.size:
            raise CfbError("Mini stream is truncated.")
        return raw[: root.size]

    def _mini_bytes(self, start: int, size: int) -> bytes:
        if self._minifat is None or self._mini_stream is None:
            raise CfbError("Mini stream requested but the mini world is missing.")
        if size <= 0:
            return b""
        out = bytearray()
        sid = start
        seen: set[int] = set()
        while sid < _CHAIN_LIMIT and len(out) < size:
            if sid in seen:
                raise CfbError("Mini chain loops (corrupt MiniFAT).")
            if sid >= len(self._minifat):
                raise CfbError(f"Mini sector {sid} has no MiniFAT entry.")
            seen.add(sid)
            off = sid * self._mini_sector_size
            if off >= len(self._mini_stream) and len(out) < size:
                raise CfbError(f"Mini sector {sid} lies past the end of the mini stream.")
            out += self._mini_stream[off : off + self._mini_sector_size]
            sid = self._minifat[sid]
        return bytes(out)
