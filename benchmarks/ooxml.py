# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from __future__ import annotations

import sys
import time
from pathlib import Path

# A sibling ``benchmarks/xml.py`` would otherwise shadow the standard-library
# ``xml`` package used by ``unified_libs.xml`` when this script is run directly.
_BENCH_DIR = Path(__file__).resolve().parent
sys.path[:] = [entry for entry in sys.path if Path(entry or ".").resolve() != _BENCH_DIR]

from unified_libs.ooxml import (  # noqa: E402
    PPR_ORDER,
    EmbeddedFace,
    build_embedding,
    order_children,
    parse_theme_xml,
    px_to_twips,
    round2,
    theme_color,
    twips_to_px,
)
from unified_libs.ooxml.wml import (  # noqa: E402
    parse_numbering_xml,
    parse_styles_xml,
)


def main() -> None:
    theme_xml = (
        '<a:theme xmlns:a="urn"><a:themeElements>'
        '<a:clrScheme><a:accent1><a:srgbClr val="4472C4"/></a:accent1></a:clrScheme>'
        "</a:themeElements></a:theme>"
    )
    children = ["<w:jc/>", "<w:spacing/>", "<w:tabs/>", "<w:bidi/>"]
    face = EmbeddedFace(
        family_name="Bench",
        filename="Bench.ttf",
        data=bytes(range(64)),
        panose="00000000000000000000",
        charset=0,
        family_class=2,
        pitch=2,
        usb0="00000000",
        usb1="00000000",
        usb2="00000000",
        usb3="00000000",
        csb0="00000000",
        csb1="00000000",
        font_key="00112233-4455-6677-8899-aabbccddeeff",
    )
    start = time.perf_counter()
    for _ in range(5000):
        twips_to_px(1440)
        px_to_twips(96)
        round2(14.66666)
        order_children(children, PPR_ORDER)
        build_embedding((face,))
    print(
        f"ooxml: {time.perf_counter() - start:.4f}s "
        "for 5000 unit/order/embedding passes"
    )

    start = time.perf_counter()
    for _ in range(5000):
        theme_color(parse_theme_xml(theme_xml), "accent1")
    print(
        f"ooxml.theme: {time.perf_counter() - start:.4f}s "
        "for 5000 theme parse+color passes"
    )

    styles_xml = (
        '<w:styles xmlns:w="urn"><w:docDefaults><w:rPrDefault><w:rPr><w:b/></w:rPr>'
        '</w:rPrDefault></w:docDefaults><w:style w:type="paragraph" w:styleId="Normal">'
        '<w:name w:val="Normal"/></w:style></w:styles>'
    )
    numbering_xml = (
        '<w:numbering xmlns:w="urn"><w:abstractNum w:abstractNumId="0">'
        '<w:lvl w:ilvl="0"><w:numFmt w:val="decimal"/></w:lvl></w:abstractNum>'
        '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>'
    )
    start = time.perf_counter()
    for _ in range(1000):
        parse_styles_xml(styles_xml, None)
        parse_numbering_xml(numbering_xml)
    print(f"ooxml.wml: {time.perf_counter() - start:.4f}s for 1000 style+numbering parses")


if __name__ == "__main__":
    main()
