# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Safety-limit and malicious-package tests for the OPC archive reader."""

from __future__ import annotations

import io
import struct
import warnings
import zipfile
from collections.abc import Mapping

import pytest

import unified_libs.opc.archive as opc_archive
from unified_libs.opc import PackageError, open_archive


def _make_zip(
    parts: Mapping[str, str | bytes],
    *,
    compression: int = zipfile.ZIP_DEFLATED,
    directories: tuple[str, ...] = (),
) -> bytes:
    buf = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(buf, "w", compression) as zf:
            for directory in directories:
                zf.writestr(zipfile.ZipInfo(directory), b"")
            for name, content in parts.items():
                raw = content.encode("utf-8") if isinstance(content, str) else content
                zf.writestr(name, raw)
    return buf.getvalue()


def _mark_central_entry_encrypted(data: bytes) -> bytes:
    raw = bytearray(data)
    central = raw.index(b"PK\x01\x02")
    raw[central + 8] |= 0x1
    return bytes(raw)


def test_directory_entries_are_ignored() -> None:
    data = _make_zip(
        {"word/document.xml": "<w:document/>"},
        directories=("word/", "word/media/"),
    )
    archive = open_archive(data)
    assert archive.names() == ["word/document.xml"]
    assert archive.text("word/document.xml") == "<w:document/>"
    assert archive.part("word/") is None


@pytest.mark.parametrize(
    "member_name",
    [
        "../escape.xml",
        "/absolute.xml",
        "word//empty.xml",
        "word/./dot.xml",
        "C:/evil.xml",
        "word/foo:bar.xml",
        "word/con.xml",
        "word/NUL.txt",
        "word/percent%2fescape.xml",
    ],
)
def test_unsafe_zip_member_names_are_rejected(member_name: str) -> None:
    data = _make_zip({member_name: "payload"})
    with pytest.raises(PackageError) as excinfo:
        open_archive(data)
    assert excinfo.value.code == "NOT_ZIP"
    assert "unsafe zip member name" in str(excinfo.value)


def test_duplicate_zip_members_are_rejected() -> None:
    buf = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("word/document.xml", b"first")
            zf.writestr("word/document.xml", b"second")
    with pytest.raises(PackageError) as excinfo:
        open_archive(buf.getvalue())
    assert excinfo.value.code == "NOT_ZIP"
    assert "duplicate zip member" in str(excinfo.value)


def test_encrypted_zip_member_is_reported_as_encrypted() -> None:
    data = _mark_central_entry_encrypted(_make_zip({"word/document.xml": "secret"}))
    with pytest.raises(PackageError) as excinfo:
        open_archive(data)
    assert excinfo.value.code == "ENCRYPTED"
    assert str(excinfo.value) == "Password-protected documents are not supported."


def test_entry_count_limit_is_enforced() -> None:
    data = _make_zip({"a.xml": "a", "b.xml": "b"})
    with pytest.raises(PackageError) as excinfo:
        open_archive(data, max_entries=1)
    assert excinfo.value.code == "NOT_ZIP"
    assert "too many zip entries" in str(excinfo.value)


def test_per_part_size_limit_is_enforced_even_for_lazy_media() -> None:
    data = _make_zip({"word/media/image1.png": b"0123456789"})
    with pytest.raises(PackageError) as excinfo:
        open_archive(data, max_part_bytes=5)
    assert excinfo.value.code == "NOT_ZIP"
    assert "exceeds size limit" in str(excinfo.value)


def test_total_declared_size_limit_is_enforced() -> None:
    data = _make_zip({"a.xml": b"123456", "b.xml": b"123456"})
    with pytest.raises(PackageError) as excinfo:
        open_archive(data, max_total_bytes=10)
    assert excinfo.value.code == "NOT_ZIP"
    assert "total uncompressed size limit" in str(excinfo.value)


def test_compression_ratio_limit_is_enforced() -> None:
    data = _make_zip({"a.xml": b"a" * 5000})
    with pytest.raises(PackageError) as excinfo:
        open_archive(data, max_compression_ratio=2)
    assert excinfo.value.code == "NOT_ZIP"
    assert "compression ratio limit" in str(excinfo.value)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"eager_max_bytes": -1},
        {"eager_max_bytes": True},
        {"stream_chunk": 0},
        {"stream_chunk": -2},
        {"max_entries": 0},
        {"max_part_bytes": -1},
        {"max_total_bytes": -1},
        {"max_compression_ratio": 0},
        {"max_compression_ratio": float("nan")},
        {"max_compression_ratio": float("inf")},
        {"max_compression_ratio": float("-inf")},
        {"max_compression_ratio": 10**400},
        {"max_entries": "3"},
        {"media_prefix": 1},
    ],
)
def test_invalid_archive_options_are_rejected(kwargs: dict[str, object]) -> None:
    data = _make_zip({"a.xml": "x"})
    with pytest.raises((TypeError, ValueError)):
        open_archive(data, **kwargs)  # type: ignore[arg-type]


def test_corrupt_media_sibling_does_not_break_good_media() -> None:
    good = b"\x89PNG good image bytes"
    bad = b"\x89PNG bad image bytes"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        zf.writestr("word/media/image1.png", good)
        zf.writestr("word/media/image2.png", bad)
    data = bytearray(buf.getvalue())
    data[data.index(bad)] ^= 0xFF
    archive = open_archive(bytes(data))

    assert archive.part("word/media/image1.png") == good
    with pytest.raises(PackageError) as excinfo:
        archive.part("word/media/image2.png")
    assert excinfo.value.code == "NOT_ZIP"
    assert "Corrupt zip container:" in str(excinfo.value)
    with pytest.raises(PackageError):
        list(archive.stream("word/media/image2.png"))


def test_media_stream_is_bounded_and_does_not_extract_the_batch() -> None:
    payload = b"abcdefghij"
    archive = open_archive(
        _make_zip({"word/media/image1.png": payload}),
        stream_chunk=3,
    )
    chunks = list(archive.stream("word/media/image1.png"))
    assert b"".join(chunks) == payload
    assert len(chunks) > 1
    assert all(len(chunk) <= 3 for chunk in chunks)
    assert "word/media/image1.png" not in archive._entries  # type: ignore[attr-defined]
    assert archive.part("word/media/image1.png") == payload


def test_media_text_and_take_text_work_consistently() -> None:
    payload = b"\x89PNG hello \xff"
    archive = open_archive(_make_zip({"word/media/image1.png": payload}))
    assert archive.text("word/media/image1.png") == payload.decode("utf-8", errors="replace")
    assert archive.take_text("word/media/image1.png") == payload.decode(
        "utf-8", errors="replace"
    )
    assert archive.part("word/media/image1.png") == payload

    second = open_archive(_make_zip({"word/media/image1.png": payload}))
    assert second.take_text("word/media/image1.png") == payload.decode(
        "utf-8", errors="replace"
    )
    assert second.part("word/media/image1.png") == payload


def test_large_media_collections_are_not_extracted_as_a_batch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(opc_archive, "_MEDIA_BATCH_MAX_BYTES", 8)
    archive = open_archive(
        _make_zip(
            {
                "word/media/image1.png": b"\x89PNG first",
                "word/media/image2.png": b"\x89PNG second",
            }
        )
    )
    entries = archive._entries  # type: ignore[attr-defined]
    assert archive.part("word/media/image1.png") == b"\x89PNG first"
    assert "word/media/image1.png" in entries
    assert "word/media/image2.png" not in entries
    assert archive.part("word/media/image2.png") == b"\x89PNG second"


def test_eager_inflation_has_a_cumulative_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(opc_archive, "_EAGER_TOTAL_MAX_BYTES", 6)
    archive = open_archive(_make_zip({"a.xml": b"123456", "b.xml": b"123456"}))
    assert "a.xml" in archive._entries  # type: ignore[attr-defined]
    assert "b.xml" in archive._infos  # type: ignore[attr-defined]
    assert archive.part("a.xml") == b"123456"
    assert archive.part("b.xml") == b"123456"


def test_open_archive_accepts_a_memoryview_and_rejects_non_bytes_input() -> None:
    data = _make_zip({"word/document.xml": "<w:document/>"})
    archive = open_archive(memoryview(data))
    assert archive.text("word/document.xml") == "<w:document/>"
    with pytest.raises(TypeError):
        open_archive(123)  # type: ignore[arg-type]


def test_percent_encoded_space_in_a_member_name_is_allowed() -> None:
    archive = open_archive(_make_zip({"word/my%20doc.xml": "<w:document/>"}))
    assert archive.text("word/my%20doc.xml") == "<w:document/>"


def test_archive_close_and_context_manager_release_zipfile() -> None:
    archive = open_archive(_make_zip({"a.xml": "x"}))
    zf = archive._zf  # type: ignore[attr-defined]
    assert zf.fp is not None
    with archive as entered:
        assert entered is archive
        assert archive.text("a.xml") == "x"
    assert zf.fp is None
    archive.close()
    assert zf.fp is None

    failing = open_archive(_make_zip({"a.xml": "x"}))
    failing_zf = failing._zf  # type: ignore[attr-defined]
    with pytest.raises(RuntimeError):
        with failing:
            raise RuntimeError("boom")
    assert failing_zf.fp is None


def _eocd_pos(data: bytes) -> int:
    pos = data.rfind(b"PK\x05\x06")
    assert pos >= 0
    return pos


def _patch_eocd(
    data: bytes,
    *,
    entries: int | None = None,
    cd_size: int | None = None,
    cd_offset: int | None = None,
) -> bytes:
    raw = bytearray(data)
    pos = _eocd_pos(data)
    if entries is not None:
        struct.pack_into("<H", raw, pos + 8, entries)
        struct.pack_into("<H", raw, pos + 10, entries)
    if cd_size is not None:
        struct.pack_into("<I", raw, pos + 12, cd_size)
    if cd_offset is not None:
        struct.pack_into("<I", raw, pos + 16, cd_offset)
    return bytes(raw)


def test_declared_entry_count_is_rejected_before_zipfile_parses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = _patch_eocd(_make_zip({"a.xml": "x"}), entries=60_000)
    monkeypatch.setattr(
        opc_archive.zipfile,
        "ZipFile",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("zipfile called")),
    )
    with pytest.raises(PackageError) as excinfo:
        open_archive(data)
    assert excinfo.value.code == "NOT_ZIP"
    assert "too many zip entries" in str(excinfo.value)


def test_oversized_or_out_of_range_central_directory_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base = _make_zip({"a.xml": "x"})
    monkeypatch.setattr(
        opc_archive.zipfile,
        "ZipFile",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("zipfile called")),
    )
    huge = _patch_eocd(base, cd_size=0x7FFFFFFF)
    with pytest.raises(PackageError) as excinfo:
        open_archive(huge)
    assert excinfo.value.code == "NOT_ZIP"
    assert "central directory" in str(excinfo.value)

    past_end = _patch_eocd(base, cd_offset=len(base) + 100)
    with pytest.raises(PackageError) as excinfo:
        open_archive(past_end)
    assert excinfo.value.code == "NOT_ZIP"
    assert "central directory" in str(excinfo.value)


def test_invalid_zip64_locator_is_rejected_before_parsing() -> None:
    data = _patch_eocd(_make_zip({"a.xml": "x"}), entries=0xFFFF)
    with pytest.raises(PackageError) as excinfo:
        open_archive(data)
    assert excinfo.value.code == "NOT_ZIP"
    assert "ZIP64" in str(excinfo.value)


def test_valid_zip64_archive_still_opens() -> None:
    base = _make_zip({"a.xml": "x"})
    pos = _eocd_pos(base)
    body = base[:pos]
    cd_size = struct.unpack_from("<I", base, pos + 12)[0]
    cd_offset = struct.unpack_from("<I", base, pos + 16)[0]
    zip64_offset = len(body)
    record = struct.pack(
        "<4sQ2H2I4Q",
        b"PK\x06\x06",
        44,
        45,
        45,
        0,
        0,
        1,
        1,
        cd_size,
        cd_offset,
    )
    locator = struct.pack("<4sIQI", b"PK\x06\x07", 0, zip64_offset, 1)
    eocd = struct.pack(
        "<4s4H2IH",
        b"PK\x05\x06",
        0,
        0,
        0xFFFF,
        0xFFFF,
        0xFFFFFFFF,
        0xFFFFFFFF,
        0,
    )
    data = body + record + locator + eocd
    with open_archive(data) as archive:
        assert archive.text("a.xml") == "x"


def test_generic_stream_exception_becomes_package_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    archive = open_archive(_make_zip({"a.xml": b"payload"}), eager_max_bytes=0)

    def boom(*args: object, **kwargs: object) -> object:
        raise RuntimeError("unexpected decoder failure")

    monkeypatch.setattr(zipfile.ZipFile, "open", boom)
    with pytest.raises(PackageError) as excinfo:
        archive.part("a.xml")
    assert excinfo.value.code == "NOT_ZIP"
    assert "Corrupt zip container:" in str(excinfo.value)
    with pytest.raises(PackageError):
        list(archive.stream("a.xml"))


def test_released_memoryview_is_rejected_as_bytes_like() -> None:
    view = memoryview(b"PK\x03\x04")
    view.release()
    with pytest.raises(TypeError):
        open_archive(view)
