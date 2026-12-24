# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from __future__ import annotations

import io
import sys
import time
import zipfile
from pathlib import Path

# A sibling ``benchmarks/xml.py`` would otherwise shadow the standard-library
# ``xml`` package used by ``unified_libs.xml`` when this script is run directly.
_BENCH_DIR = Path(__file__).resolve().parent
sys.path[:] = [entry for entry in sys.path if Path(entry or ".").resolve() != _BENCH_DIR]

from unified_libs.opc import (  # noqa: E402
    REL,
    RelManager,
    open_archive,
    parse_relationships,
    rels_xml,
)


def _sample_zip() -> bytes:
    rels = RelManager()
    rels.add(REL["styles"], "styles.xml")
    rels.add(REL["image"], "media/image1.png")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", "<w:document><w:body/></w:document>")
        zf.writestr("word/_rels/document.xml.rels", rels_xml(rels.list_rels()))
        zf.writestr("word/media/image1.png", b"\x89PNG\r\n\x1a\n" + b"\0" * 256)
    return buf.getvalue()


def main() -> None:
    data = _sample_zip()
    start = time.perf_counter()
    for _ in range(2000):
        archive = open_archive(data)
        rels_xml_text = archive.text("word/_rels/document.xml.rels") or ""
        parse_relationships(rels_xml_text, "word/document.xml")
    print(
        f"opc: {time.perf_counter() - start:.4f}s for 2000 archive open/relationship parse passes"
    )


if __name__ == "__main__":
    main()
