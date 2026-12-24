# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for the OPC zip archive reader, lazy reads, and error codes."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Callable, Mapping

import pytest

import unified_libs.opc.archive as opc_archive
from unified_libs.opc import PackageError, open_archive


def _make_zip(parts: Mapping[str, str | bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in parts.items():
            zf.writestr(name, content if isinstance(content, bytes) else content.encode("utf-8"))
    return buf.getvalue()


def _err_code(fn: Callable[[], object]) -> str:
    try:
        fn()
    except PackageError as exc:
        return exc.code
    raise AssertionError("expected PackageError")


def test_reads_parts_from_a_real_zip() -> None:
    archive = open_archive(_make_zip({"word/document.xml": "<w:document/>"}))
    assert "word/document.xml" in archive.names()
    assert archive.text("word/document.xml") == "<w:document/>"
    assert archive.text("nope.xml") is None


def test_decodes_utf8_part_text() -> None:
    archive = open_archive(_make_zip({"a.xml": "<t>héllo — 你好</t>"}))
    assert archive.text("a.xml") == "<t>héllo — 你好</t>"
    raw = archive.part("a.xml")
    assert raw is not None
    assert raw.decode("utf-8", errors="replace") == "<t>héllo — 你好</t>"


def test_take_text_releases_the_raw_part() -> None:
    archive = open_archive(_make_zip({"word/document.xml": "<w:document/>", "small.xml": "x"}))
    assert archive.take_text("word/document.xml") == "<w:document/>"
    assert archive.part("word/document.xml") is None
    assert archive.take_text("nope.xml") is None
    assert archive.text("small.xml") == "x"


def test_rejects_non_zip_bytes_with_not_zip() -> None:
    try:
        open_archive(bytes([1, 2, 3, 4, 5]))
    except PackageError as exc:
        assert exc.code == "NOT_ZIP"
        assert exc.name == "PackageError"
        assert "signature missing" in str(exc)
    else:
        raise AssertionError("expected PackageError")


def test_detects_password_protected_ole_files_as_encrypted() -> None:
    ole = bytearray(64)
    ole[0:4] = b"\xd0\xcf\x11\xe0"
    try:
        open_archive(bytes(ole))
    except PackageError as exc:
        assert exc.code == "ENCRYPTED"
        assert str(exc) == "Password-protected documents are not supported."
    else:
        raise AssertionError("expected PackageError")


def test_a_large_part_is_left_in_the_container(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(opc_archive, "_EAGER_MAX_BYTES", 4)
    archive = open_archive(_make_zip({"word/document.xml": "<w:document/>"}))
    assert "word/document.xml" not in archive._entries  # type: ignore[attr-defined]
    assert "word/document.xml" in archive._infos  # type: ignore[attr-defined]
    assert "word/document.xml" in archive.names()


def test_eager_and_stream_limits_can_be_passed_explicitly() -> None:
    archive = open_archive(_make_zip({"a.xml": b"abcdefghij"}), eager_max_bytes=4, stream_chunk=3)
    assert "a.xml" not in archive._entries  # type: ignore[attr-defined]
    chunks = list(archive.stream("a.xml"))
    assert b"".join(chunks) == b"abcdefghij"
    assert len(chunks) > 1
    assert all(len(chunk) <= 3 for chunk in chunks)


def test_stream_yields_an_eager_part_as_one_chunk() -> None:
    archive = open_archive(_make_zip({"a.xml": "hello"}))
    assert list(archive.stream("a.xml")) == [b"hello"]


def test_stream_yields_a_large_part_in_bounded_chunks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(opc_archive, "_EAGER_MAX_BYTES", 4)
    monkeypatch.setattr(opc_archive, "_STREAM_CHUNK", 3)
    payload = b"abcdefghij"
    archive = open_archive(_make_zip({"a.xml": payload}))
    chunks = list(archive.stream("a.xml"))
    assert b"".join(chunks) == payload
    assert len(chunks) > 1
    assert all(len(chunk) <= 3 for chunk in chunks)


def test_a_streamed_part_stays_readable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(opc_archive, "_EAGER_MAX_BYTES", 4)
    payload = b"abcdefghij"
    archive = open_archive(_make_zip({"a.xml": payload}))
    assert b"".join(archive.stream("a.xml")) == payload
    assert archive.part("a.xml") == payload


def test_take_text_reads_a_lazy_part(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(opc_archive, "_EAGER_MAX_BYTES", 1)
    archive = open_archive(_make_zip({"a.xml": "hello"}))
    assert archive.take_text("a.xml") == "hello"
    assert archive.part("a.xml") == b"hello"


def test_stream_of_a_missing_part_is_empty() -> None:
    archive = open_archive(_make_zip({"a.xml": "x"}))
    assert list(archive.stream("nope.xml")) == []


def test_a_corrupt_large_part_reports_not_zip(monkeypatch: pytest.MonkeyPatch) -> None:
    buf = io.BytesIO()
    payload = b"<w:document/>"
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        zf.writestr("word/document.xml", payload)
    data = bytearray(buf.getvalue())
    data[data.index(payload)] ^= 0xFF
    monkeypatch.setattr(opc_archive, "_EAGER_MAX_BYTES", 4)
    archive = open_archive(bytes(data))
    with pytest.raises(PackageError) as excinfo:
        list(archive.stream("word/document.xml"))
    assert excinfo.value.code == "NOT_ZIP"
    assert "Corrupt zip container:" in str(excinfo.value)


def test_media_entries_are_extracted_lazily() -> None:
    png = b"\x89PNG\r\n\x1a\n" + b"x" * 64
    archive = open_archive(
        _make_zip(
            {
                "word/document.xml": "<w:document/>",
                "word/media/image1.png": png,
                "word/media/image2.png": b"\x89PNG second",
            }
        )
    )
    entries = archive._entries  # type: ignore[attr-defined]
    assert "word/media/image1.png" not in entries
    assert "word/media/image2.png" not in entries
    assert "word/media/image1.png" in archive.names()
    assert "word/media/image2.png" in archive.names()
    assert archive.part("word/media/image1.png") == png
    assert entries["word/media/image1.png"] == png
    assert entries["word/media/image2.png"] == b"\x89PNG second"


def test_stream_reads_a_lazy_media_part() -> None:
    png = b"\x89PNG streamed"
    archive = open_archive(_make_zip({"word/media/image1.png": png}))
    assert list(archive.stream("word/media/image1.png")) == [png]
    assert archive.text("word/media/missing.png") is None


def test_media_prefix_is_configurable() -> None:
    archive = open_archive(
        _make_zip({"custom/media/pic.png": b"\x89PNG"}),
        media_prefix="custom/media/",
    )
    assert "custom/media/pic.png" not in archive._entries  # type: ignore[attr-defined]
    assert archive.part("custom/media/pic.png") == b"\x89PNG"


def test_invalid_container_reports_not_zip() -> None:
    assert _err_code(lambda: open_archive(b"PK\x03\x04 not a zip")) == "NOT_ZIP"
