# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

import io
import zipfile

import unified_libs.opc as opc


def _make_zip(parts: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in parts.items():
            zf.writestr(name, content)
    return buf.getvalue()


def test_opc_public_behavior() -> None:
    for name in opc.__all__:
        assert hasattr(opc, name), name
    data = _make_zip({"word/document.xml": b"<w:document/>"})
    archive = opc.open_archive(data)
    assert archive.text("word/document.xml") == "<w:document/>"
    assert opc.rels_part_for("word/document.xml") == "word/_rels/document.xml.rels"
    assert (
        opc.find_main_document_part(
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Override PartName="/word/document.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.'
            'wordprocessingml.document.main+xml"/></Types>'
        )
        == "word/document.xml"
    )
    media = opc.MediaManager({"x": b"\x89PNG"})
    assert media.resolve("x") == "media/image1.png"
    assert opc.unzip_sync(opc.zip_sync({"a": b"b"})) == {"a": b"b"}
    assert issubclass(opc.PackageError, Exception)
