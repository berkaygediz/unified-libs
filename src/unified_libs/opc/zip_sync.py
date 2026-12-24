# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Rewrite ZIP members with stable timestamps and validated member names."""

from __future__ import annotations

import io
import zipfile

from ._names import is_safe_part_name
from .archive import (
    _MAX_ENTRIES,
    _MAX_PART_BYTES,
    _MAX_TOTAL_BYTES,
    open_archive,
)
from .errors import PackageError

__all__ = ["unzip_sync", "zip_sync"]

_ZIP_EPOCH = (1980, 1, 1, 0, 0, 0)
_COMPRESS_LEVEL = 6


def unzip_sync(data: bytes) -> dict[str, bytes]:
    """Return every zip part as a ``name -> bytes`` mapping.

    The same container validation and safety limits as :func:`open_archive`
    apply; malformed, encrypted, duplicate, or unsafe packages raise
    :class:`PackageError` rather than leaking raw ``zipfile`` failures.
    Directory entries are ignored.
    """
    with open_archive(data) as archive:
        parts: dict[str, bytes] = {}
        for name in archive.names():
            raw = archive.part(name)
            if raw is None:
                raise PackageError("NOT_ZIP", f"Corrupt zip container: missing member {name!r}")
            parts[name] = raw
        return parts


def zip_sync(parts: dict[str, bytes]) -> bytes:
    """Pack ``parts`` into a deterministic zip with fixed member metadata.

    Member names must be safe relative OPC part names. Input order is kept,
    timestamps/external attributes are fixed, and the archive limits match
    :func:`open_archive`.
    """
    if len(parts) > _MAX_ENTRIES:
        raise ValueError(f"too many zip parts ({len(parts)} > {_MAX_ENTRIES})")
    normalized: list[tuple[str, bytes]] = []
    total = 0
    for name, content in parts.items():
        if not is_safe_part_name(name):
            raise ValueError(f"invalid zip part name: {name!r}")
        if not isinstance(content, (bytes, bytearray, memoryview)):
            raise TypeError(f"zip part content must be bytes-like: {name!r}")
        try:
            raw = bytes(content)
        except (TypeError, ValueError, BufferError):
            raise TypeError(f"zip part content must be bytes-like: {name!r}") from None
        if len(raw) > _MAX_PART_BYTES:
            raise ValueError(f"zip part exceeds size limit: {name!r}")
        total += len(raw)
        if total > _MAX_TOTAL_BYTES:
            raise ValueError("zip parts exceed total size limit")
        normalized.append((name, raw))

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in normalized:
            info = zipfile.ZipInfo(filename=name, date_time=_ZIP_EPOCH)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o600 << 16
            zf.writestr(
                info,
                content,
                compress_type=zipfile.ZIP_DEFLATED,
                compresslevel=_COMPRESS_LEVEL,
            )
    return buf.getvalue()
