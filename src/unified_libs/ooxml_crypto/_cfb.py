# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""A.doc file is an OLE2 Compound File (CFB): a sector-based container that holds the Word
97-2003 streams (``WordDocument``, ``0Table``/``1Table`` property streams...). This module is
the CONTAINER half only - header, DIFAT chains, FAT, the mini-stream world (streams below the
mini cutoff live inside the root entry's own stream via MiniFAT) and the directory - all over
an in-memory buffer. No Qt, no filesystem I/O."""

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
_H_DIFAT = 0x4C
_H_DIFAT_ENTRIES = 109

# Sector ids >= this are special (FREESECT / ENDOFCHAIN / FATSECT / DIFSECT).
_CHAIN_LIMIT = 0xFFFFFFFA

_ENTRY_SIZE = 128
_ENTRY_NAME_LEN = 0x40
_ENTRY_TYPE = 0x42
_ENTRY_START = 0x74
_ENTRY_SIZE_BYTES = 0x78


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
    from the materialised mini-stream bytes.
    """

    __slots__ = (
        "_data",
        "_entries",
        "_fat",
        "_mini_cutoff",
        "_mini_sector_size",
        "_mini_stream",
        "_minifat",
        "_sec_size",
    )

    def __init__(self, data: bytes) -> None:
        if len(data) < 512 or data[:8] != _MAGIC:
            raise CfbError("Not an OLE2 compound file (header signature missing).")
        sec_size = 1 << struct.unpack_from("<H", data, _H_SECTOR_SHIFT)[0]
        if sec_size not in (512, 4096):
            raise CfbError(f"Unsupported sector size {sec_size}.")
        mini_sector_size = 1 << struct.unpack_from("<H", data, _H_MINI_SHIFT)[0]
        if mini_sector_size != 64:
            raise CfbError(f"Unsupported mini sector size {mini_sector_size}.")

        self._data = data
        self._sec_size = sec_size
        self._mini_sector_size = mini_sector_size
        self._mini_cutoff = struct.unpack_from("<I", data, _H_MINI_CUTOFF)[0]
        self._fat = self._read_fat()
        entries_list = self._read_directory()
        self._entries: dict[str, CfbEntry] = {}
        for entry in entries_list:
            self._entries.setdefault(entry.name, entry)  # duplicate: first wins
        root = next((e for e in entries_list if e.kind == 5), None)
        self._minifat = self._read_minifat()
        self._mini_stream = (
            self._fat_bytes(root.start)[: root.size] if root is not None else None
        )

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
            raw = self._fat_bytes(entry.start)
        else:
            raw = self._mini_bytes(entry.start, entry.size)
        if len(raw) < entry.size:
            raise CfbError(
                f"Stream {entry.name!r} truncated: {len(raw)} < {entry.size} bytes."
            )
        return raw[: entry.size]

    # -- internals ----------------------------------------------------------

    def _sector(self, sid: int) -> bytes:
        off = (sid + 1) * self._sec_size
        chunk = self._data[off : off + self._sec_size]
        if len(chunk) != self._sec_size:
            raise CfbError(f"Sector {sid} lies past the end of the buffer.")
        return chunk

    def _fat_chain(self, start: int) -> list[int]:
        chain: list[int] = []
        seen: set[int] = set()
        sid = start
        while sid < _CHAIN_LIMIT:
            if sid in seen:
                raise CfbError("Sector chain loops (corrupt FAT).")
            if sid >= len(self._fat):
                raise CfbError(f"Sector {sid} has no FAT entry.")
            seen.add(sid)
            chain.append(sid)
            sid = self._fat[sid]
        return chain

    def _fat_bytes(self, start: int) -> bytes:
        return b"".join(self._sector(sid) for sid in self._fat_chain(start))

    def _read_fat(self) -> list[int]:
        num_fat = struct.unpack_from("<I", self._data, _H_NUM_FAT)[0]
        fat_sids: list[int] = [
            sid
            for sid in struct.unpack_from("<109I", self._data, _H_DIFAT)
            if sid < _CHAIN_LIMIT
        ]
        # FAT sectors beyond the header's 109 DIFAT slots hang off DIFAT sectors.
        difat_sid = struct.unpack_from("<I", self._data, _H_DIFAT_START)[0]
        per_difat = self._sec_size // 4 - 1
        seen: set[int] = set()
        while difat_sid < _CHAIN_LIMIT and len(fat_sids) < num_fat:
            if difat_sid in seen:
                raise CfbError("DIFAT chain loops (corrupt header).")
            seen.add(difat_sid)
            sector = self._sector(difat_sid)
            fat_sids.extend(
                sid
                for sid in struct.unpack_from(f"<{per_difat}I", sector, 0)
                if sid < _CHAIN_LIMIT
            )
            difat_sid = struct.unpack_from("<I", sector, self._sec_size - 4)[0]
        fat: list[int] = []
        for sid in fat_sids[:num_fat] if num_fat else fat_sids:
            fat.extend(struct.unpack_from(f"<{self._sec_size // 4}I", self._sector(sid), 0))
        if not fat:
            raise CfbError("No FAT sectors found.")
        return fat

    def _read_directory(self) -> list[CfbEntry]:
        start = struct.unpack_from("<I", self._data, _H_DIR_START)[0]
        blob = self._fat_bytes(start)
        entries: list[CfbEntry] = []
        for off in range(0, len(blob), _ENTRY_SIZE):
            raw = blob[off : off + _ENTRY_SIZE]
            if len(raw) < _ENTRY_SIZE:
                break
            name_len = struct.unpack_from("<H", raw, _ENTRY_NAME_LEN)[0]
            kind = raw[_ENTRY_TYPE]
            if kind == 0 or name_len < 2:
                continue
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
        start = struct.unpack_from("<I", self._data, _H_MINIFAT_START)[0]
        blob = self._fat_bytes(start)
        return list(struct.unpack_from(f"<{len(blob) // 4}I", blob, 0))

    def _mini_bytes(self, start: int, size: int) -> bytes:
        if self._minifat is None or self._mini_stream is None:
            raise CfbError("Mini stream requested but the mini world is missing.")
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
            out += self._mini_stream[off : off + self._mini_sector_size]
            sid = self._minifat[sid]
        return bytes(out)
