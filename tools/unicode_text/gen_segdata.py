# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Regenerate the Unicode segmentation tables from Unicode UCD data files.

Usage::

    python tools/unicode_text/gen_segdata.py [UCD_DIR] [OUTPUT_FILE]

``UCD_DIR`` defaults to the ``UCD_DIR`` environment variable, then to
``UCD/`` at the repository root. ``OUTPUT_FILE`` defaults to
``src/unified_libs/unicode_text/_segdata.py``.
"""

from __future__ import annotations

import os
import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_UCD = pathlib.Path(os.environ.get("UCD_DIR", REPO_ROOT / "UCD"))
DEFAULT_OUT = REPO_ROOT / "src" / "unified_libs" / "unicode_text" / "_segdata.py"

VERSION_RE = re.compile(r"-(\d+\.\d+\.\d+)\.txt")

GCB_NAMES = {
    "Control": "GCB_CONTROL",
    "CR": "GCB_CR",
    "Extend": "GCB_EXTEND",
    "L": "GCB_L",
    "LF": "GCB_LF",
    "LV": "GCB_LV",
    "LVT": "GCB_LVT",
    "Prepend": "GCB_PREPEND",
    "Regional_Indicator": "GCB_RI",
    "SpacingMark": "GCB_SPACINGMARK",
    "T": "GCB_T",
    "V": "GCB_V",
    "ZWJ": "GCB_ZWJ",
}
WB_NAMES = {
    "ALetter": "WB_ALETTER",
    "CR": "WB_CR",
    "Double_Quote": "WB_DOUBLE_QUOTE",
    "Extend": "WB_EXTEND",
    "ExtendNumLet": "WB_EXTENDNUMLET",
    "Format": "WB_FORMAT",
    "Hebrew_Letter": "WB_HEBREW_LETTER",
    "Katakana": "WB_KATAKANA",
    "LF": "WB_LF",
    "MidLetter": "WB_MIDLETTER",
    "MidNum": "WB_MIDNUM",
    "MidNumLet": "WB_MIDNUMLET",
    "Newline": "WB_NEWLINE",
    "Numeric": "WB_NUMERIC",
    "Regional_Indicator": "WB_RI",
    "Single_Quote": "WB_SINGLE_QUOTE",
    "WSegSpace": "WB_WSEGSPACE",
    "ZWJ": "WB_ZWJ",
}
INCB_NAMES = {
    "Consonant": "INCB_CONSONANT",
    "Extend": "INCB_EXTEND",
    "Linker": "INCB_LINKER",
}


def parse_version(path: pathlib.Path) -> str:
    head = path.read_text(encoding="utf-8")[:2000]
    m = VERSION_RE.search(head)
    if m is None:
        raise SystemExit(f"no version in {path}")
    return m.group(1)


def parse_file(path: pathlib.Path, value_field: int) -> dict[str, list[tuple[int, int]]]:
    """Parse ``RANGE ; ... ; VALUE # comment`` lines into per-value range lists."""
    out: dict[str, list[tuple[int, int]]] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        hash_at = raw.find("#")
        body = raw[:hash_at].strip() if hash_at >= 0 else raw.strip()
        if not body:
            continue
        fields = [f.strip() for f in body.split(";")]
        if len(fields) <= value_field:
            continue
        range_str, value = fields[0], fields[value_field]
        if ".." in range_str:
            a, b = range_str.split("..")
        else:
            a = b = range_str
        out.setdefault(value, []).append((int(a, 16), int(b, 16)))
    return out


def check_disjoint(per_value: dict[str, list[tuple[int, int]]], what: str) -> None:
    seen: list[tuple[int, int, str]] = []
    for value, ranges in per_value.items():
        for lo, hi in ranges:
            if lo > hi:
                raise SystemExit(f"{what}: inverted range {lo:X}..{hi:X} ({value})")
            for lo2, hi2, value2 in seen:
                if lo <= hi2 and lo2 <= hi:
                    raise SystemExit(
                        f"{what}: overlap {lo:X}..{hi:X} ({value}) vs {lo2:X}..{hi2:X} ({value2})"
                    )
            seen.append((lo, hi, value))
        ranges.sort()


def flatten(
    per_value: dict[str, list[tuple[int, int]]], names: dict[str, str]
) -> list[tuple[int, int, str]]:
    table: list[tuple[int, int, str]] = []
    for value, ranges in per_value.items():
        if value not in names:
            raise SystemExit(f"unknown value {value!r} (add to names map)")
        for lo, hi in ranges:
            table.append((lo, hi, names[value]))
    table.sort()
    return table


def emit_tuple(name: str, header: str, items: list[str], indent: str = "    ") -> str:
    """Emit ``name: Final[tuple[int, ...]] = (...)`` wrapping items at 100 cols."""
    lines = [f"{name}: Final[tuple[int, ...]] = {header}("]
    cur = indent
    for item in items:
        piece = item + " "
        if len(cur) + len(piece) > 100:
            lines.append(cur.rstrip())
            cur = indent
        cur += piece
    if cur.strip():
        lines.append(cur.rstrip())
    lines.append(")")
    return "\n".join(lines)


def emit_flat(name: str, table: list[tuple[int, int, str]], default_comment: str) -> str:
    items = [f"0x{lo:04X}, 0x{hi:04X}, {code}," for lo, hi, code in table]
    return f"# {default_comment}\n" + emit_tuple(name, "", items)


def emit_pairs(name: str, ranges: list[tuple[int, int]], comment: str) -> str:
    items = [f"0x{lo:04X}, 0x{hi:04X}," for lo, hi in ranges]
    return f"# {comment}\n" + emit_tuple(name, "", items)


def main() -> None:
    ucd = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_UCD
    out = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUT
    if not ucd.is_dir():
        raise SystemExit(
            f"Unicode Character Database directory not found: {ucd}\n"
            "Pass the UCD directory as the first argument or set UCD_DIR."
        )

    sources = {
        "gcb": ucd / "GraphemeBreakProperty.txt",
        "wb": ucd / "WordBreakProperty.txt",
        "emoji": ucd / "emoji-data.txt",
        "incb": ucd / "DerivedCoreProperties.txt",
        "props": ucd / "PropList.txt",
    }
    versions = {key: parse_version(path) for key, path in sources.items() if key != "emoji"}
    emoji_head = sources["emoji"].read_text(encoding="utf-8")[:2000]
    m = VERSION_RE.search(emoji_head) or re.search(r"-(\d+\.\d+\.\d+)\.txt", emoji_head)
    if m:
        versions["emoji"] = m.group(1)
    if len(set(versions.values())) != 1:
        raise SystemExit(f"mixed Unicode versions: {versions}")
    version = next(iter(versions.values()))

    gcb = parse_file(sources["gcb"], 1)
    check_disjoint(gcb, "GCB")
    wb = parse_file(sources["wb"], 1)
    check_disjoint(wb, "WB")
    incb = {k: v for k, v in parse_file(sources["incb"], 2).items() if k in INCB_NAMES}
    check_disjoint(incb, "InCB")
    extpict = {k: v for k, v in parse_file(sources["emoji"], 1).items()
               if k == "Extended_Pictographic"}
    ideo = {k: v for k, v in parse_file(sources["props"], 1).items() if k == "Ideographic"}

    gcb_table = flatten(gcb, GCB_NAMES)
    wb_table = flatten(wb, WB_NAMES)
    incb_table = flatten(incb, INCB_NAMES)

    parts: list[str] = []
    parts.append(
        "# SPDX-License-Identifier: Apache-2.0\n"
        "# Copyright 2026 Berkay Gediz and unified-libs contributors\n"
        "\n"
        '"""Unicode segmentation tables (generated) - DO NOT EDIT BY HAND.\n'
        "\n"
        "Generated by ``tools/unicode_text/gen_segdata.py`` from the Unicode\n"
        f"Character Database (Unicode {version}). Consumed by\n"
        "``unified_libs.unicode_text.segmenter`` (UAX #29 grapheme / word\n"
        "boundaries - the Unicode word-segmentation layer).\n"
        '"""\n'
        "\n"
        "from __future__ import annotations\n"
        "\n"
        "from typing import Final\n"
        "\n"
        f'UNICODE_VERSION: Final = "{version}"\n'
    )

    # GCB / WB / InCB constants (OTHER/NONE = 0 must come FIRST so tables only
    # list explicitly-assigned values; sort with the default pinned to 0).
    def consts(values: list[str]) -> str:
        return "\n".join(f"{name}: Final = {code}" for code, name in enumerate(values))

    gcb_consts = ["GCB_OTHER"] + sorted(n for n in GCB_NAMES.values())
    wb_consts = ["WB_OTHER"] + sorted(n for n in WB_NAMES.values())
    incb_consts = ["INCB_NONE"] + sorted(n for n in INCB_NAMES.values())

    parts.append(
        "# Grapheme_Cluster_Break values (GCB_OTHER = default)\n" + consts(gcb_consts) + "\n"
    )
    parts.append(
        emit_flat("GCB_TABLE", gcb_table, "(start, end, value) triples, sorted; default GCB_OTHER")
        + "\n"
    )
    parts.append("# Word_Break values (WB_OTHER = default)\n" + consts(wb_consts) + "\n")
    parts.append(
        emit_flat("WB_TABLE", wb_table, "(start, end, value) triples, sorted; default WB_OTHER")
        + "\n"
    )
    parts.append(
        "# Indic_Conjunct_Break values (INCB_NONE = default)\n" + consts(incb_consts) + "\n"
    )
    incb_note = "(start, end, value) triples, sorted; default INCB_NONE"
    parts.append(emit_flat("INCB_TABLE", incb_table, incb_note) + "\n")
    parts.append(
        emit_pairs(
            "EXTPICT_TABLE",
            sorted(extpict["Extended_Pictographic"]),
            "Extended_Pictographic (start, end) pairs, sorted - GB11 / WB3c.",
        )
        + "\n"
    )
    parts.append(
        emit_pairs(
            "IDEO_TABLE",
            sorted(ideo["Ideographic"]),
            "Ideographic (start, end) pairs, sorted - word-like fallback without ICU dictionaries.",
        )
        + "\n"
    )

    payload = "\n".join(parts)
    out.write_text(payload, encoding="utf-8")
    print(
        f"written {out} (Unicode {version}): "
        f"GCB={len(gcb_table)} WB={len(wb_table)} InCB={len(incb_table)} "
        f"ExtPict={len(extpict['Extended_Pictographic'])} Ideo={len(ideo['Ideographic'])} ranges"
    )


if __name__ == "__main__":
    main()
