# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""List definitions (``PlfLst``) and list format overrides (``PlfLfo``) for ``.doc``."""

from __future__ import annotations

import struct
from dataclasses import dataclass

from .fib import PAIR_PLF_LFO, PAIR_PLF_LST, Fib
from .sprm import (
    SPRM_PDXALEFT,
    SPRM_PDXALEFT1,
    SPRM_PDXALEFT80,
    SPRM_PDXALEFT180,
    Prl,
    parse_grpprl,
)

__all__ = [
    "DocLfo",
    "DocListDef",
    "DocListLevel",
    "read_plf_lfo",
    "read_plf_lst",
]

# MS-DOC 2.9.152 MSONFC numbering formats
_NFC_MAP: dict[int, str] = {
    0: "decimal",
    1: "upperRoman",
    2: "lowerRoman",
    3: "upperLetter",
    4: "lowerLetter",
    23: "bullet",
    255: "none",
}

_IXCH_FOLLOW_MAP: dict[int, str] = {
    0: "tab",
    1: "space",
    2: "nothing",
}

_JC_MAP: dict[int, str] = {
    0: "left",
    1: "center",
    2: "right",
}


@dataclass(frozen=True, slots=True)
class DocListLevel:
    """One decoded ``LVL`` record inside ``PlfLst``."""

    start: int
    nfc: int
    format: str
    text: str
    jc: str
    suffix: str
    indent_left_twips: int
    hanging_twips: int
    chpx_prls: tuple[Prl, ...] = ()
    papx_prls: tuple[Prl, ...] = ()


@dataclass(frozen=True, slots=True)
class DocListDef:
    """One ``LSTF`` plus its 1 or 9 ``LVL`` entries."""

    lsid: int
    simple: bool
    levels: tuple[DocListLevel, ...]


@dataclass(frozen=True, slots=True)
class DocLfo:
    """One ``LFO`` entry mapping a 1-based ``ilfo`` to a list ``lsid``."""

    lsid: int
    start_overrides: tuple[tuple[int, int], ...] = ()


def _format_xst(raw_chars: str) -> str:
    """Convert binary LVL xst placeholders (\\x00.. \\x08) into ``%1``..``%9``."""
    out: list[str] = []
    for ch in raw_chars:
        code = ord(ch)
        if 0 <= code <= 8:
            out.append(f"%{code + 1}")
        else:
            out.append(ch)
    return "".join(out)


def _decode_lvl(data: bytes, pos: int) -> tuple[DocListLevel | None, int]:
    """Decode one LVL structure (MS-DOC 2.9.135) starting at ``pos``."""
    # LVLF is 28 bytes: iStartAt(4), nfc(1), jc/flags(1), rgbxchNums(9),
    # ixchFollow(1), dxaIndentSav(4), unused(4), cbGrpprlChpx(1), cbGrpprlPapx(1),
    # ilvlRestartLim(1), grfhic(1).
    if pos + 28 > len(data):
        return None, len(data)
    i_start_at = struct.unpack_from("<i", data, pos)[0]
    nfc = data[pos + 4]
    flags = data[pos + 5]
    jc_raw = flags & 0x03
    ixch_follow = data[pos + 15]
    cb_chpx = data[pos + 24]
    cb_papx = data[pos + 25]
    cur = pos + 28
    if cur + cb_papx + cb_chpx + 2 > len(data):
        return None, len(data)
    papx_bytes = data[cur : cur + cb_papx]
    cur += cb_papx
    chpx_bytes = data[cur : cur + cb_chpx]
    cur += cb_chpx
    cch = struct.unpack_from("<H", data, cur)[0]
    cur += 2
    if cur + cch * 2 > len(data):
        return None, len(data)
    xst_raw = data[cur : cur + cch * 2].decode("utf-16-le", errors="replace")
    cur += cch * 2

    try:
        papx_prls = parse_grpprl(papx_bytes) if papx_bytes else ()
    except Exception:
        papx_prls = ()
    try:
        chpx_prls = parse_grpprl(chpx_bytes) if chpx_bytes else ()
    except Exception:
        chpx_prls = ()

    indent_left = 0
    indent_first = 0
    for prl in papx_prls:
        if prl.sprm in (SPRM_PDXALEFT, SPRM_PDXALEFT80) and len(prl.operand) >= 2:
            indent_left = struct.unpack_from("<h", prl.operand)[0]
        elif prl.sprm in (SPRM_PDXALEFT1, SPRM_PDXALEFT180) and len(prl.operand) >= 2:
            indent_first = struct.unpack_from("<h", prl.operand)[0]
    hanging = max(0, -indent_first)

    fmt = _NFC_MAP.get(nfc, "decimal")
    text = xst_raw if fmt == "bullet" else _format_xst(xst_raw)
    return (
        DocListLevel(
            start=max(0, i_start_at),
            nfc=nfc,
            format=fmt,
            text=text,
            jc=_JC_MAP.get(jc_raw, "left"),
            suffix=_IXCH_FOLLOW_MAP.get(ixch_follow, "tab"),
            indent_left_twips=max(0, indent_left),
            hanging_twips=hanging,
            chpx_prls=chpx_prls,
            papx_prls=papx_prls,
        ),
        cur,
    )


def read_plf_lst(table_stream: bytes, fib: Fib) -> dict[int, DocListDef]:
    """Read ``PlfLst`` (FIB pair 73) -> ``{lsid: DocListDef}``."""
    pair = fib.pair(PAIR_PLF_LST)
    if pair is None:
        return {}
    fc, lcb = pair
    if fc + lcb > len(table_stream) or lcb < 2:
        return {}
    c_lst = struct.unpack_from("<H", table_stream, fc)[0]
    lstf_end = fc + 2 + c_lst * 28
    if lstf_end > len(table_stream):
        return {}

    meta: list[tuple[int, bool]] = []
    for i in range(c_lst):
        off = fc + 2 + i * 28
        lsid = struct.unpack_from("<i", table_stream, off)[0]
        grf = table_stream[off + 26]
        simple = bool(grf & 0x01)
        meta.append((lsid, simple))

    # LVL records follow immediately after the LSTF array (note: MS-DOC says
    # lcbPlfLst only covers cLst + rgLstf; LVLs extend beyond fc + lcb!).
    pos = lstf_end
    out: dict[int, DocListDef] = {}
    for lsid, simple in meta:
        n_lvls = 1 if simple else 9
        lvls: list[DocListLevel] = []
        for _ in range(n_lvls):
            lvl, pos = _decode_lvl(table_stream, pos)
            if lvl is None:
                break
            lvls.append(lvl)
        if lvls:
            out[lsid] = DocListDef(lsid=lsid, simple=simple, levels=tuple(lvls))
    return out


def read_plf_lfo(table_stream: bytes, fib: Fib) -> tuple[DocLfo, ...]:
    """Read ``PlfLfo`` (FIB pair 74) -> tuple indexed by ``ilfo - 1``."""
    pair = fib.pair(PAIR_PLF_LFO)
    if pair is None:
        return ()
    fc, lcb = pair
    if fc + lcb > len(table_stream) or lcb < 4:
        return ()
    lfo_mac = struct.unpack_from("<I", table_stream, fc)[0]
    lfo_end = fc + 4 + lfo_mac * 16
    if lfo_end > fc + lcb or lfo_end > len(table_stream):
        return ()

    entries: list[tuple[int, int]] = []
    for i in range(lfo_mac):
        off = fc + 4 + i * 16
        lsid = struct.unpack_from("<i", table_stream, off)[0]
        clfolvl = table_stream[off + 12]
        entries.append((lsid, clfolvl))

    # LFOData blocks follow rgLfo: each has cp(4) + clfolvl * LFOLVL(8 [+ LVL]).
    pos = lfo_end
    end_limit = fc + lcb
    out: list[DocLfo] = []
    for lsid, clfolvl in entries:
        overrides: list[tuple[int, int]] = []
        if pos + 4 <= end_limit:
            pos += 4  # LFOData.cp
            for _ in range(clfolvl):
                if pos + 8 > end_limit:
                    break
                i_start_at = struct.unpack_from("<i", table_stream, pos)[0]
                grf = struct.unpack_from("<I", table_stream, pos + 4)[0]
                pos += 8
                ilvl = grf & 0x0F
                f_start_at = bool(grf & 0x10)
                f_formatting = bool(grf & 0x20)
                if f_start_at:
                    overrides.append((ilvl, i_start_at))
                if f_formatting:
                    _lvl, pos = _decode_lvl(table_stream, pos)
        out.append(DocLfo(lsid=lsid, start_overrides=tuple(overrides)))
    return tuple(out)
