# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Tests for stable-timestamp zip rewriting."""

from __future__ import annotations

import io
import zipfile

import pytest

from unified_libs.opc import PackageError, unzip_sync, zip_sync


def test_unzip_and_zip_roundtrip_members() -> None:
    parts = {"[Content_Types].xml": b"<Types/>", "word/document.xml": b"<w:document/>"}
    data = zip_sync(parts)
    assert unzip_sync(data) == parts


def test_zip_sync_uses_stable_timestamps_and_is_deterministic() -> None:
    parts = {"b.xml": b"second", "a.xml": b"first"}
    first = zip_sync(parts)
    second = zip_sync(parts)
    assert first == second
    with zipfile.ZipFile(io.BytesIO(first)) as zf:
        infos = zf.infolist()
        assert [info.filename for info in infos] == ["b.xml", "a.xml"]
        for info in infos:
            assert info.date_time == (1980, 1, 1, 0, 0, 0)
            assert info.compress_type == zipfile.ZIP_DEFLATED
            assert info.external_attr >> 16 == 0o600
        assert zf.testzip() is None


def test_zip_sync_ignores_source_member_metadata() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        info = zipfile.ZipInfo("a.xml", date_time=(2024, 5, 6, 7, 8, 10))
        info.external_attr = 0o644 << 16
        zf.writestr(info, b"payload")
    rewritten = zip_sync(unzip_sync(buf.getvalue()))
    with zipfile.ZipFile(io.BytesIO(rewritten)) as zf:
        info = zf.getinfo("a.xml")
        assert info.date_time == (1980, 1, 1, 0, 0, 0)
        assert info.compress_type == zipfile.ZIP_DEFLATED
        assert info.create_system == 3
        assert info.external_attr >> 16 == 0o600
        assert zf.read(info) == b"payload"


def test_zip_sync_rejects_unsafe_names_and_non_bytes() -> None:
    for name in ("../escape.xml", "/absolute.xml", "word//x.xml", "word/./x.xml", "C:/x.xml"):
        with pytest.raises(ValueError):
            zip_sync({name: b"x"})
    with pytest.raises(TypeError):
        zip_sync({"a.xml": "text"})  # type: ignore[dict-item]
    released = memoryview(b"x")
    released.release()
    with pytest.raises(TypeError):
        zip_sync({"a.xml": released})


def test_unzip_sync_rejects_malformed_and_unsafe_packages_with_package_error() -> None:
    with pytest.raises(PackageError) as excinfo:
        unzip_sync(b"not a zip")
    assert excinfo.value.code == "NOT_ZIP"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../escape.xml", b"x")
    with pytest.raises(PackageError) as excinfo:
        unzip_sync(buf.getvalue())
    assert excinfo.value.code == "NOT_ZIP"
    assert "unsafe zip member name" in str(excinfo.value)


def test_unzip_sync_ignores_directory_entries_and_roundtrips_unicode_names() -> None:
    parts = {"word/тест.xml": b"<w:document/>"}
    data = zip_sync(parts)
    buf = io.BytesIO(data)
    with zipfile.ZipFile(buf, "a") as zf:
        zf.writestr(zipfile.ZipInfo("word/"), b"")
    assert unzip_sync(buf.getvalue()) == parts
