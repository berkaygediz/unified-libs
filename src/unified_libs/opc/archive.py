# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Read and write the ZIP container that holds an OPC package.

Small non-media parts are inflated eagerly when the package opens. Large parts
and media entries stay in the underlying container and are read through the
archive's lazy paths so a big main part is never materialised eagerly. Entry
count, declared size, compression ratio, member name, and encryption checks
reject unsafe or malformed containers before their payloads are expanded.
"""

from __future__ import annotations

import io
import math
import re
import struct
import zipfile
from collections.abc import Iterator
from types import TracebackType
from typing import Final, Protocol

from ._names import is_safe_part_name
from .errors import PackageError

__all__ = ["Archive", "PackageError", "open_archive"]

_ZIP_MAGIC = b"PK"
_OLE_MAGIC = bytes((0xD0, 0xCF, 0x11, 0xE0))
_MEDIA_PREFIX = "word/media/"
_IS_MEDIA = re.compile(r"^word/media/")

#: Parts at or below this size are inflated eagerly at open. The main part of
#: a normal document is far smaller; a 64k-page fixture's 423 MB main part
#: stays on disk and is streamed to the parser instead.
_EAGER_MAX_BYTES = 16 * 1024 * 1024

#: Read size for a streamed part. One MiB keeps the parser's window bounded
#: without turning the zip reader into a per-byte call.
_STREAM_CHUNK = 1 << 20

#: Media entries are batch-extracted on the first media read only when their
#: total declared size fits this budget; larger media collections are read one
#: requested part at a time.
_MEDIA_BATCH_MAX_BYTES = 16 * 1024 * 1024

#: Total bytes inflated eagerly at open. Additional small non-media parts stay
#: lazy in the container so a package with thousands of modest parts cannot
#: consume unbounded memory merely by being opened.
_EAGER_TOTAL_MAX_BYTES = 64 * 1024 * 1024

#: Hard safety limits for untrusted packages. They are deliberately generous
#: for real office documents while stopping classic zip bombs and path attacks.
_MAX_ENTRIES: Final[int] = 10_000
_MAX_PART_BYTES: Final[int] = 1 << 30
_MAX_TOTAL_BYTES: Final[int] = 2 * (1 << 30)
_MAX_COMPRESSION_RATIO: Final[float] = 1000.0
_MAX_CENTRAL_DIRECTORY_BYTES: Final[int] = 64 * 1024 * 1024

_EOCD_SIG = b"PK\x05\x06"
_ZIP64_EOCD_SIG = b"PK\x06\x06"
_ZIP64_LOCATOR_SIG = b"PK\x06\x07"
_EOCD_MIN_SIZE = 22
_ZIP_MAX_COMMENT = 0xFFFF
_ZIP64_EOCD_MIN_SIZE = 56
_ZIP64_RECORD_MAGIC_OFFSET = 12


def _is_media(name: str, media_prefix: str = _MEDIA_PREFIX) -> bool:
    """Return True when ``name`` belongs to the lazily extracted media tree."""
    if media_prefix == _MEDIA_PREFIX:
        return bool(_IS_MEDIA.match(name))
    return name.startswith(media_prefix)


def _corrupt(detail: str) -> PackageError:
    """Build a neutral corrupt-container error with a consistent prefix."""
    return PackageError("NOT_ZIP", f"Corrupt zip container: {detail}")


def _coerce_bytes(value: object, label: str) -> bytes:
    """Convert a bytes-like value, raising a controlled TypeError on failure."""
    if not isinstance(value, (bytes, bytearray, memoryview)):
        raise TypeError(f"{label} must be bytes-like")
    try:
        return bytes(value)
    except (TypeError, ValueError, BufferError):
        raise TypeError(f"{label} must be bytes-like") from None


def _zip64_directory(
    payload: bytes, eocd_pos: int
) -> tuple[int, int, int, int] | None:
    """Read a ZIP64 locator/record pair when present before the EOCD."""
    locator_pos = eocd_pos - 20
    if locator_pos < 0 or payload[locator_pos : locator_pos + 4] != _ZIP64_LOCATOR_SIG:
        return None
    disk_no, reloff, disks = struct.unpack_from("<IQI", payload, locator_pos + 4)
    if disk_no != 0 or disks > 1:
        raise _corrupt("multi-disk ZIP archives are not supported")

    def read_record(pos: int) -> tuple[int, int, int, int] | None:
        if pos < 0 or pos + _ZIP64_EOCD_MIN_SIZE > len(payload):
            return None
        if payload[pos : pos + 4] != _ZIP64_EOCD_SIG:
            return None
        record_size = struct.unpack_from("<Q", payload, pos + 4)[0]
        min_record_size = _ZIP64_EOCD_MIN_SIZE - 12
        if record_size < min_record_size or pos + 12 + record_size > len(payload):
            raise _corrupt("ZIP64 end of central directory record is truncated")
        entries_disk, total_entries, cd_size, cd_offset = struct.unpack_from(
            "<QQQQ", payload, pos + 24
        )
        return entries_disk, total_entries, cd_size, cd_offset

    record = read_record(reloff)
    if record is None and reloff != locator_pos - _ZIP64_EOCD_MIN_SIZE:
        record = read_record(locator_pos - _ZIP64_EOCD_MIN_SIZE)
    if record is None:
        raise _corrupt("ZIP64 end of central directory record not found")
    return record


def _prevalidate_central_directory(payload: bytes, entry_limit: int) -> None:
    """Reject unsafe declared central-directory metadata before ``zipfile`` parses it."""
    if len(payload) < _EOCD_MIN_SIZE:
        raise _corrupt("truncated zip end-of-central-directory record")
    search_from = max(0, len(payload) - (_EOCD_MIN_SIZE + _ZIP_MAX_COMMENT))
    eocd_pos = payload.rfind(_EOCD_SIG, search_from)
    if eocd_pos < 0:
        raise _corrupt("end of central directory record not found")
    entries_disk, total_entries, cd_size, cd_offset, comment_len = (
        struct.unpack_from("<HHIIH", payload, eocd_pos + 8)
    )
    if eocd_pos + _EOCD_MIN_SIZE + comment_len > len(payload):
        raise _corrupt("zip archive comment is truncated")
    needs_zip64 = (
        entries_disk == 0xFFFF
        or total_entries == 0xFFFF
        or cd_size == 0xFFFFFFFF
        or cd_offset == 0xFFFFFFFF
    )
    has_locator = (
        eocd_pos >= 20
        and payload[eocd_pos - 20 : eocd_pos - 16] == _ZIP64_LOCATOR_SIG
    )
    if needs_zip64 or has_locator:
        record = _zip64_directory(payload, eocd_pos)
        if record is None:
            if needs_zip64:
                raise _corrupt("missing ZIP64 end of central directory record")
        else:
            entries_disk, total_entries, cd_size, cd_offset = record
    declared_entries = max(entries_disk, total_entries)
    if declared_entries > entry_limit:
        raise _corrupt(f"too many zip entries ({declared_entries} > {entry_limit})")
    if cd_size > _MAX_CENTRAL_DIRECTORY_BYTES:
        raise _corrupt(
            f"central directory exceeds size limit ({cd_size} > "
            f"{_MAX_CENTRAL_DIRECTORY_BYTES})"
        )
    if cd_offset > len(payload) or cd_size > len(payload) - cd_offset:
        raise _corrupt("central directory lies past the end of the archive")


def _iter_member(
    zf: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    *,
    chunk_size: int,
    max_bytes: int,
) -> Iterator[bytes]:
    """Yield one member in bounded chunks and validate its declared size/CRC."""
    try:
        with zf.open(info) as fp:
            total = 0
            while True:
                chunk = fp.read(chunk_size)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise _corrupt(f"zip member exceeds size limit: {info.filename!r}")
                yield chunk
            if total != info.file_size:
                raise _corrupt(f"size mismatch for {info.filename!r}")
    except PackageError:
        raise
    except RuntimeError as exc:
        if "encrypted" in str(exc).lower() or "password" in str(exc).lower():
            raise PackageError(
                "ENCRYPTED", "Password-protected documents are not supported."
            ) from None
        raise _corrupt(str(exc)) from None
    except Exception as exc:  # corrupt deflate streams, bad CRC, unsupported methods
        raise _corrupt(str(exc)) from None


def _read_member(
    zf: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    *,
    chunk_size: int,
    max_bytes: int,
) -> bytes:
    """Read one validated member completely into memory."""
    return b"".join(
        _iter_member(zf, info, chunk_size=chunk_size, max_bytes=max_bytes)
    )


class Archive(Protocol):
    """Read-only view over the parts of an open OPC package."""

    def part(self, name: str) -> bytes | None:
        """Raw bytes of a part by exact name, e.g. "word/document.xml"."""
        ...

    def text(self, name: str) -> str | None:
        """Part decoded as UTF-8 text."""
        ...

    def take_text(self, name: str) -> str | None:
        """Decode a one-shot part and release its raw bytes."""
        ...

    def stream(self, name: str) -> Iterator[bytes]:
        """Yield a part's raw bytes in bounded chunks, without holding it."""
        ...

    def names(self) -> list[str]:
        """Every part name in the package."""
        ...

    def close(self) -> None:
        """Release the underlying container; idempotent."""
        ...

    def __enter__(self) -> Archive:
        """Return this archive for use in a ``with`` statement."""
        ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the archive when leaving a ``with`` block."""
        ...


class _ZipArchive:
    """The open archive and the reads served from it.

    The :class:`zipfile.ZipFile` must outlive lazy media reads. The archive
    also keeps the eagerly inflated ``entries``, the large parts left in the
    container (``_infos``), the media names recorded at open, the decoded-text
    cache and the one-shot ``media_batch_tried`` flag.
    """

    __slots__ = (
        "_closed",
        "_entries",
        "_infos",
        "_max_part_bytes",
        "_media_batch_enabled",
        "_media_batch_tried",
        "_media_by_name",
        "_media_infos",
        "_media_prefix",
        "_stream_chunk",
        "_texts",
        "_zf",
    )

    def __init__(
        self,
        zf: zipfile.ZipFile,
        entries: dict[str, bytes],
        infos: dict[str, zipfile.ZipInfo],
        media_infos: list[zipfile.ZipInfo],
        *,
        media_prefix: str = _MEDIA_PREFIX,
        stream_chunk: int = _STREAM_CHUNK,
        max_part_bytes: int = _MAX_PART_BYTES,
    ) -> None:
        """Initialize the lazy archive view over validated zip metadata."""
        self._zf = zf
        self._entries = entries
        self._infos = infos
        self._media_infos = media_infos
        self._media_by_name = {info.filename: info for info in media_infos}
        self._media_prefix = media_prefix
        self._stream_chunk = stream_chunk
        self._max_part_bytes = max_part_bytes
        self._texts: dict[str, str] = {}
        self._media_batch_tried = False
        self._media_batch_enabled = (
            sum(info.file_size for info in media_infos) <= _MEDIA_BATCH_MAX_BYTES
        )
        self._closed = False

    def part(self, name: str) -> bytes | None:
        """Return a part's raw bytes, or ``None`` when the part is absent."""
        found = self._entries.get(name)
        if found is not None:
            return found
        info = self._infos.get(name)
        if info is not None:
            return self._read_large(name, info)
        if _is_media(name, self._media_prefix):
            return self._lazy_extract(name)
        return None

    def _read_info(self, info: zipfile.ZipInfo) -> bytes:
        """Read one lazy member with the archive's runtime safety limit."""
        return _read_member(
            self._zf,
            info,
            chunk_size=self._stream_chunk,
            max_bytes=self._max_part_bytes,
        )

    def _read_large(self, name: str, info: zipfile.ZipInfo) -> bytes:
        """Read and cache a large non-media part on first explicit use."""
        raw = self._read_info(info)
        self._entries[name] = raw  # an explicit full read caches it
        return raw

    def _lazy_extract(self, name: str) -> bytes | None:
        """Extract media parts lazily, tolerating corrupt unrelated siblings."""
        if not self._media_batch_tried:
            self._media_batch_tried = True
            if self._media_batch_enabled:
                for info in self._media_infos:
                    if info.filename in self._entries:
                        continue
                    try:
                        self._entries[info.filename] = self._read_info(info)
                    except PackageError:
                        # One corrupt sibling must not take down every other image.
                        # A request for that sibling retries below and reports it.
                        continue
                if name in self._entries:
                    return self._entries[name]
            info = self._media_by_name.get(name)
            if info is None:
                return None
            extracted = self._read_info(info)
            self._entries[name] = extracted
            return extracted
        info = self._media_by_name.get(name)
        if info is None:
            return None
        extracted = self._read_info(info)
        self._entries[name] = extracted  # cache for repeated references
        return extracted

    def text(self, name: str) -> str | None:
        """Return a part decoded as UTF-8 text, or ``None`` when absent."""
        cached = self._texts.get(name)
        if cached is not None:
            return cached
        raw = self._entries.get(name)
        if raw is None:
            info = self._infos.get(name)
            if info is not None:
                raw = self._read_large(name, info)
            elif _is_media(name, self._media_prefix):
                raw = self._lazy_extract(name)
        if raw is None:
            return None
        # Replace undecodable bytes instead of failing, matching a lenient
        # text decode.
        decoded = raw.decode("utf-8", errors="replace")
        self._texts[name] = decoded
        return decoded

    def take_text(self, name: str) -> str | None:
        """Decode a large one-shot part and release its raw bytes.

        ``word/document.xml`` is 423MB uncompressed in the 64k-page document.
        Caching both the raw bytes and the decoded string while the parser and
        model mapping run keeps ~846MB alive for no later reader.
        This path pops the raw entry and does not cache the string; the caller
        drops its local after parsing. Missing parts still return None, and an
        already-decoded text (from an earlier ``text`` call) is returned from
        the cache.
        """
        raw = self._entries.pop(name, None)
        if raw is None:
            info = self._infos.get(name)
            if info is not None:
                raw = self._read_info(info)
            else:
                media_info = self._media_by_name.get(name)
                if media_info is None:
                    return self._texts.get(name)
                raw = self._read_info(media_info)
        return raw.decode("utf-8", errors="replace")

    def stream(self, name: str) -> Iterator[bytes]:
        """Yield a part in bounded chunks, reading it only as it is consumed.

        An eagerly inflated part is yielded as one chunk; a large part is
        inflated chunk by chunk straight from the container, so it is never
        materialised as a second full copy. Streaming does not pop the part:
        an explicit :meth:`part` call still works and caches the full bytes.
        """
        raw = self._entries.get(name)
        if raw is not None:
            yield raw
            return
        info = self._infos.get(name)
        if info is None and _is_media(name, self._media_prefix):
            info = self._media_by_name.get(name)
        if info is None:
            return
        yield from _iter_member(
            self._zf,
            info,
            chunk_size=self._stream_chunk,
            max_bytes=self._max_part_bytes,
        )

    def names(self) -> list[str]:
        """Return every non-directory part name in the package."""
        pending = [i.filename for i in self._media_infos if i.filename not in self._entries]
        lazy = [name for name in self._infos if name not in self._entries]
        return [*self._entries, *lazy, *pending]

    def close(self) -> None:
        """Close the underlying ``ZipFile`` deterministically and idempotently."""
        if self._closed:
            return
        self._closed = True
        self._zf.close()

    def __enter__(self) -> _ZipArchive:
        """Return this archive for use in a ``with`` statement."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the archive when leaving a ``with`` block."""
        self.close()


def _validate_limit(name: str, value: object, *, allow_zero: bool = False) -> int:
    """Validate an integer limit argument."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an int")
    if value < 0 or (value == 0 and not allow_zero):
        qualifier = "non-negative" if allow_zero else "positive"
        raise ValueError(f"{name} must be {qualifier}")
    return value


def _validate_ratio(value: object) -> float:
    """Validate a positive, finite compression-ratio limit."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("max_compression_ratio must be a number")
    try:
        ratio = float(value)
    except OverflowError:
        raise ValueError("max_compression_ratio is too large") from None
    if not math.isfinite(ratio):
        raise ValueError("max_compression_ratio must be finite and positive")
    if ratio <= 0:
        raise ValueError("max_compression_ratio must be positive")
    return ratio


def open_archive(
    data: bytes | bytearray | memoryview,
    *,
    eager_max_bytes: int | None = None,
    stream_chunk: int | None = None,
    media_prefix: str = _MEDIA_PREFIX,
    max_entries: int | None = None,
    max_part_bytes: int | None = None,
    max_total_bytes: int | None = None,
    max_compression_ratio: float | None = None,
) -> Archive:
    """Open a package, or raise the structured error the caller shows the user.

    OLE magic -> ``ENCRYPTED``, missing PK magic -> ``NOT_ZIP``, encrypted zip
    members -> ``ENCRYPTED``, and anything the container throws while inflating
    or validating the package -> ``NOT_ZIP`` ``Corrupt zip container: ...``.

    ``eager_max_bytes`` and ``stream_chunk`` default to the module constants;
    passing them explicitly lets a caller keep its own configurable limits.
    ``media_prefix`` selects the tree that is extracted lazily. The remaining
    keyword arguments bound entry count, declared uncompressed sizes, and the
    per-member compression ratio; unsafe member names and duplicate members
    are rejected before their payloads are inflated. Eager inflation also has
    a fixed cumulative memory budget, after which small parts stay lazy.
    Declared entry count and central-directory bounds are checked before the
    zip directory is parsed. The returned archive supports ``with`` and
    :meth:`Archive.close` to release its underlying ``ZipFile``.
    """
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("data must be bytes-like")
    payload = _coerce_bytes(data, "data")
    if payload[: len(_OLE_MAGIC)] == _OLE_MAGIC:
        raise PackageError("ENCRYPTED", "Password-protected documents are not supported.")
    if payload[: len(_ZIP_MAGIC)] != _ZIP_MAGIC:
        raise PackageError("NOT_ZIP", "Not a .docx file (zip container signature missing).")

    eager_limit = (
        _EAGER_MAX_BYTES
        if eager_max_bytes is None
        else _validate_limit("eager_max_bytes", eager_max_bytes, allow_zero=True)
    )
    chunk_size = (
        _STREAM_CHUNK
        if stream_chunk is None
        else _validate_limit("stream_chunk", stream_chunk)
    )
    entry_limit = (
        _MAX_ENTRIES
        if max_entries is None
        else _validate_limit("max_entries", max_entries)
    )
    part_limit = (
        _MAX_PART_BYTES
        if max_part_bytes is None
        else _validate_limit("max_part_bytes", max_part_bytes, allow_zero=True)
    )
    total_limit = (
        _MAX_TOTAL_BYTES
        if max_total_bytes is None
        else _validate_limit("max_total_bytes", max_total_bytes, allow_zero=True)
    )
    ratio_limit = (
        _MAX_COMPRESSION_RATIO
        if max_compression_ratio is None
        else _validate_ratio(max_compression_ratio)
    )
    if not isinstance(media_prefix, str):
        raise TypeError("media_prefix must be a str")
    _prevalidate_central_directory(payload, entry_limit)

    entries: dict[str, bytes] = {}
    infos: dict[str, zipfile.ZipInfo] = {}
    media_infos: list[zipfile.ZipInfo] = []
    seen_names: set[str] = set()
    total_declared = 0
    total_eager = 0
    try:
        zf = zipfile.ZipFile(io.BytesIO(payload))
    except Exception as exc:
        raise _corrupt(str(exc)) from None

    try:
        members = zf.infolist()
        if len(members) > entry_limit:
            raise _corrupt(f"too many zip entries ({len(members)} > {entry_limit})")
        for info in members:
            filename = info.filename
            if info.flag_bits & 0x1:
                raise PackageError(
                    "ENCRYPTED", "Password-protected documents are not supported."
                )
            if info.is_dir() or filename.endswith("/"):
                directory_name = filename[:-1] if filename.endswith("/") else filename
                if not is_safe_part_name(directory_name):
                    raise _corrupt(f"unsafe zip member name: {filename!r}")
                continue
            if not is_safe_part_name(filename):
                raise _corrupt(f"unsafe zip member name: {filename!r}")
            if filename in seen_names:
                raise _corrupt(f"duplicate zip member: {filename!r}")
            seen_names.add(filename)
            if info.file_size < 0 or info.compress_size < 0:
                raise _corrupt(f"invalid size metadata for {filename!r}")
            if info.file_size > part_limit:
                raise _corrupt(f"zip member exceeds size limit: {filename!r}")
            total_declared += info.file_size
            if total_declared > total_limit:
                raise _corrupt("package exceeds total uncompressed size limit")
            if info.file_size > 0:
                if info.compress_size <= 0:
                    raise _corrupt(f"invalid compressed size for {filename!r}")
                if info.file_size > info.compress_size * ratio_limit:
                    raise _corrupt(f"zip member exceeds compression ratio limit: {filename!r}")

            if _is_media(filename, media_prefix):
                media_infos.append(info)
            elif (
                info.file_size <= eager_limit
                and total_eager + info.file_size <= _EAGER_TOTAL_MAX_BYTES
            ):
                entries[filename] = _read_member(
                    zf,
                    info,
                    chunk_size=chunk_size,
                    max_bytes=part_limit,
                )
                total_eager += len(entries[filename])
            else:
                infos[filename] = info
    except PackageError:
        zf.close()
        raise
    except Exception as exc:
        zf.close()
        raise _corrupt(str(exc)) from None

    return _ZipArchive(
        zf,
        entries,
        infos,
        media_infos,
        media_prefix=media_prefix,
        stream_chunk=chunk_size,
        max_part_bytes=part_limit,
    )
