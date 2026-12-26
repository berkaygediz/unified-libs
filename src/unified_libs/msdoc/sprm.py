# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Sprm / grpprl (Prl list) decoding for OOXML 97+ (MS-DOC) documents."""

from __future__ import annotations

import struct
from collections.abc import Iterable
from dataclasses import dataclass

from .errors import DocError

__all__ = [
    "Prl",
    "SGC_CHAR",
    "SGC_PARA",
    "SGC_PIC",
    "SGC_SECTION",
    "SGC_TABLE",
    "SPRM_CCV",
    "SPRM_CFBOLD",
    "SPRM_CFCAPS",
    "SPRM_CFITALIC",
    "SPRM_CFSMALLCAPS",
    "SPRM_CFSPEC",
    "SPRM_CFSTRIKE",
    "SPRM_CFVANISH",
    "SPRM_CHIGHLIGHT",
    "SPRM_CHPS",
    "SPRM_CICO",
    "SPRM_CISS",
    "SPRM_CKUL",
    "SPRM_CPICLOCATION",
    "SPRM_CRGFTC0",
    "SPRM_CRGFTC1",
    "SPRM_CRGFTC2",
    "SPRM_CRGFTC3",
    "SPRM_CRGLID0",
    "SPRM_CRGLID0_80",
    "SPRM_PCHGTABS",
    "SPRM_PCHGTABS_PAPX",
    "SPRM_PDXALEFT",
    "SPRM_PDXALEFT1",
    "SPRM_PDXALEFT180",
    "SPRM_PDXALEFT80",
    "SPRM_PDXARIGHT",
    "SPRM_PDXARIGHT80",
    "SPRM_PDYAAFTER",
    "SPRM_PDYABEFORE",
    "SPRM_PDYALINE",
    "SPRM_PFINTABLE",
    "SPRM_PFKEEP",
    "SPRM_PFKEEPFOLLOW",
    "SPRM_PFPAGEBREAKBEFORE",
    "SPRM_PFTTP",
    "SPRM_PFWIDOWCONTROL",
    "SPRM_PILFO",
    "SPRM_PILVL",
    "SPRM_PJC",
    "SPRM_PJC80",
    "SPRM_TCELLPADDINGDEFAULT",
    "SPRM_TDEFTABLE",
    "SPRM_TDEFTABLESHD",
    "SPRM_TDELETE",
    "SPRM_TDYAROWHEIGHT",
    "SPRM_TINSERT",
    "SPRM_TMERGE",
    "SPRM_TSHD",
    "SPRM_TSPLIT",
    "SPRM_TTABLEBORDERS",
    "SPRM_TTABLEBORDERS80",
    "SPRM_TVERTMERGE",
    "find_prl",
    "parse_grpprl",
]

#: ``Sprm.sgc`` values (MS-DOC 2.2.5.1): content kind the sprm modifies.
SGC_PARA = 1
SGC_CHAR = 2
SGC_PIC = 3
SGC_SECTION = 4
SGC_TABLE = 5

# --- Character properties (MS-DOC 2.6.1; codes as quoted by POI) ---------
#: Toggle: bold on/off (operand 0x00/0x01/0x80/0x81).
SPRM_CFBOLD = 0x0835
#: Toggle: italic on/off.
SPRM_CFITALIC = 0x0836
#: Toggle: strikethrough on/off.
SPRM_CFSTRIKE = 0x0837
#: Toggle: all-caps (sprmCFCaps).
SPRM_CFCAPS = 0x083A
#: Toggle: small-caps (sprmCFSmallCaps).
SPRM_CFSMALLCAPS = 0x083B
#: Toggle: hidden text (sprmCFVanish).
SPRM_CFVANISH = 0x083C
#: 1 byte: underline style (kul: 0 = none, 1 = single, ...).
SPRM_CKUL = 0x2A3E
#: 1 byte: automatic color index (ico 1-16 palette).
SPRM_CICO = 0x2A42
#: 2 bytes: font size in half-points.
SPRM_CHPS = 0x4A43
#: 1 byte: subscript/superscript (iss: 0 normal, 1 super, 2 sub).
SPRM_CISS = 0x2A48
#: 2 bytes: index into the font table (SttbfFfn) for the ASCII font.
#: The four font slots share this encoding: sprmCRgFtc0 (0x4A4F) =
#: ftcAscii, sprmCRgFtc1 (0x4A50) = ftcFE, sprmCRgFtc2 (0x4A51) = ftcOther,
#: sprmCRgFtc3 (0x4A52) = ftcSym.
SPRM_CRGFTC0 = 0x4A4F
#: 2 bytes: East Asian font table index (ftcFE).
SPRM_CRGFTC1 = 0x4A50
#: 2 bytes: non-ASCII Latin / extended font table index (ftcOther).
SPRM_CRGFTC2 = 0x4A51
#: 2 bytes: index into the font table for the SYM font slot (ftcSym).
SPRM_CRGFTC3 = 0x4A52
#: 2 bytes: Legacy MS-DOC Latin language identifier (LCID).
SPRM_CRGLID0_80 = 0x486D
#: 2 bytes: Latin language identifier (LCID, e.g. 0x041F tr-TR).
SPRM_CRGLID0 = 0x4873
#: Toggle: the character is a special (picture/field) char - skip it.
SPRM_CFSPEC = 0x0855
#: 1 byte: highlight color index (1-16, same palette as ico; 0 = none).
SPRM_CHIGHLIGHT = 0x2A0C
#: 4 bytes: explicit COLORREF (bytes R, G, B, 0) - overrides ico.
SPRM_CCV = 0x6870
#: 4 bytes (i32): position of the picture's record inside the Data stream;
#: the character carrying it must also have sprmCFSpec set (MS-DOC 2.6.1).
SPRM_CPICLOCATION = 0x6A03

# --- Paragraph properties (MS-DOC 2.6.2) --------------------------------
#: 1 byte: logical justification (jc 0 left, 1 center, 2 right, 3 justify);
#: the OOXML 97+ code (ispmd 0x61). ``sprmPJc80`` (ispmd 0x03) is the older
#: sibling - both are accepted via :data:`SPRM_PJC80`.
SPRM_PJC = 0x2461
#: 1 byte: sprmPJc80 (ispmd 0x03) - same operand as :data:`SPRM_PJC`; the
#: fSpec=0 encoding is shown in the MS-DOC PlcBtePapx worked example.
SPRM_PJC80 = 0x2403
#: 2 bytes: space before the paragraph, in twips.
SPRM_PDYABEFORE = 0xA413
#: 2 bytes: space after the paragraph, in twips.
SPRM_PDYAAFTER = 0xA414
#: Line spacing (ispmd 0x12): four-byte LSPD (signed twips or 240ths,
#: followed by the multiple-spacing flag).
SPRM_PDYALINE = 0x6412
#: 2 bytes: legacy right indent, twips (sprmPDxaRight80).
SPRM_PDXARIGHT80 = 0x840F
#: 2 bytes: legacy left indent, twips (sprmPDxaLeft80).
SPRM_PDXALEFT80 = 0x840E
#: 2 bytes: legacy first-line indent relative to left, twips (sprmPDxaLeft180).
SPRM_PDXALEFT180 = 0x8411
#: 2 bytes: right indent, twips.
SPRM_PDXARIGHT = 0x845D
#: 2 bytes: left indent, twips.
SPRM_PDXALEFT = 0x845E
#: 2 bytes: first-line indent (relative to left), twips.
SPRM_PDXALEFT1 = 0x8460
#: 1 byte: list level index 0..8 (sprmPIlvl).
SPRM_PILVL = 0x260A
#: 2 bytes: 1-based index into PlfLfo (sprmPIlfo; 0 = no list).
SPRM_PILFO = 0x460B
#: variable: paragraph tab-stop add/delete list (sprmPChgTabsPapx).
SPRM_PCHGTABS_PAPX = 0xC60D
#: 1 byte: paragraph is inside a table (table depth walk).
SPRM_PFINTABLE = 0x2416
#: 1 byte: paragraph is a table row end-mark (carries sprmTDefTable).
SPRM_PFTTP = 0x2417
#: 1 byte: keep all lines of paragraph together (sprmPFKeep).
SPRM_PFKEEP = 0x2405
#: 1 byte: keep paragraph with next paragraph (sprmPFKeepFollow).
SPRM_PFKEEPFOLLOW = 0x2406
#: 1 byte: start paragraph on a new page (sprmPFPageBreakBefore).
SPRM_PFPAGEBREAKBEFORE = 0x2407
#: 1 byte: widow/orphan control (sprmPFWidowControl).
SPRM_PFWIDOWCONTROL = 0x2431

# --- Table / variable-length specials -----------------------------------
#: sprmTDefTable (sgc=5, ispmd=0x08, spra=6): row structure - a **2-byte**
#: size prefix precedes the rest of the operand (MS-DOC 2.2.5.1 exception).
SPRM_TDEFTABLE = 0xD608
#: 2 bytes (signed twips): >0 atLeast, <0 exact, 0 auto (sprmTDyaRowHeight).
SPRM_TDYAROWHEIGHT = 0x9602
#: variable: legacy table borders (6x 4-byte Brc80, sprmTTableBorders80).
SPRM_TTABLEBORDERS80 = 0xD605
#: variable: legacy cell shading array (2-byte Shd80 per cell, sprmTDefTableShd80).
SPRM_TSHD = 0xD609
#: variable: cell shading array (10-byte Shd per cell, sprmTDefTableShd).
SPRM_TDEFTABLESHD = 0xD612
#: variable: modern table borders (6x 8-byte Brc, sprmTTableBorders).
SPRM_TTABLEBORDERS = 0xD613
#: variable: default cell padding margins (sprmTCellPaddingDefault).
SPRM_TCELLPADDINGDEFAULT = 0xD634
SPRM_TMERGE = 0x5624
SPRM_TSPLIT = 0x5625
SPRM_TVERTMERGE = 0xD62B
#: sprmTInsert / sprmTDelete (MS-DOC 2.6.3): structural cell changes.
SPRM_TINSERT = 0x7621
SPRM_TDELETE = 0x5622
#: sprmPChgTabs (sgc=1, ispmd=0x15, spra=6): fast-save tab change - also a
#: 2-byte size prefix (same MS-DOC exception; rarely present).
SPRM_PCHGTABS = 0xC615

#: Operand width per spra; -1 = variable (spra 6).
_SPRA_SIZE: tuple[int, ...] = (1, 1, 2, 4, 2, 2, -1, 3)
#: ``(sgc, ispmd)`` pairs whose variable operand starts with a 2-byte size.
_VAR_TWO_BYTE = frozenset({(SGC_TABLE, 0x08), (SGC_PARA, 0x15)})


@dataclass(frozen=True, slots=True)
class Prl:
    """One property modifier: the 16-bit ``sprm`` word and its raw operand."""

    sprm: int
    operand: bytes

    @property
    def ispmd(self) -> int:
        """Property id within its sgc group (9 bits)."""
        return self.sprm & 0x1FF

    @property
    def f_spec(self) -> bool:
        """``fSpec`` - combined with ``ispmd`` it names the property."""
        return bool(self.sprm & 0x200)

    @property
    def sgc(self) -> int:
        """Content kind the sprm modifies (1 para, 2 char, 4 section, 5 table)."""
        return (self.sprm >> 10) & 0x7

    @property
    def spra(self) -> int:
        """Operand size code (MS-DOC 2.2.5.1 table)."""
        return (self.sprm >> 13) & 0x7


def parse_grpprl(data: bytes, offset: int = 0, size: int | None = None) -> tuple[Prl, ...]:
    """Walk ``size`` bytes of grpprl starting at ``offset`` into Prls.

    ``size=None`` walks to the end of ``data``. Raises :class:`DocError`
    when a sprm word or operand runs past the given range - a silent
    partial walk would mis-attribute every property after the break.
    """
    end = len(data) if size is None else offset + size
    if offset < 0 or end < offset or end > len(data):
        raise DocError("grpprl range is out of bounds.")
    prls: list[Prl] = []
    pos = offset
    while pos < end:
        if pos + 2 > end:
            raise DocError("Truncated sprm word in grpprl.")
        (sprm,) = struct.unpack_from("<H", data, pos)
        op_start = pos
        pos += 2
        spra = (sprm >> 13) & 0x7
        if spra == 6:
            sgc = (sprm >> 10) & 0x7
            ispmd = sprm & 0x1FF
            if (sgc, ispmd) in _VAR_TWO_BYTE:
                width = 2
            elif sgc not in (1, 2, 3, 4, 5) or ispmd == 0x1FF:
                width = -1  # extended/unknown: try both size widths (see below)
            else:
                width = 1
            if width == -1:
                # Extended sprms (for example 0xD9FF in table-row PAPXes) can
                # carry a 2-byte size prefix like sprmTDefTable even when their
                # sgc is outside 1..5. Prefer the 2-byte reading when it fits
                # inside the grpprl; fall back to the classic 1-byte size.
                cb = -1
                if pos + 2 <= end:
                    cb2 = int.from_bytes(data[pos : pos + 2], "little")
                    if pos + 2 + cb2 <= end:
                        width, cb = 2, cb2
                if cb < 0:
                    if pos + 1 > end:
                        raise DocError("Truncated variable-length sprm size in grpprl.")
                    width, cb = 1, data[pos]
                pos += width
                op_end = pos + cb
            else:
                if pos + width > end:
                    raise DocError("Truncated variable-length sprm size in grpprl.")
                cb = int.from_bytes(data[pos : pos + width], "little")
                pos += width
                op_end = pos + cb
                if sgc == SGC_TABLE and ispmd == 0x08:
                    # MS-DOC TDefTableOperand: cb counts the operand size
                    # MINUS ONE (Word97 fixed 0x005C = 92 encodes the 91-byte
                    # itcMac + rgdxaCenter + rgTc80 body), so the next sprm
                    # starts one byte earlier than op_end.
                    op_end -= 1
        else:
            op_end = pos + _SPRA_SIZE[spra]
        if op_end > end:
            raise DocError("sprm operand runs past the end of the grpprl.")
        prls.append(Prl(sprm=sprm, operand=data[op_start + 2 : op_end]))
        pos = op_end
    return tuple(prls)


def find_prl(prls: Iterable[Prl], sgc: int, ispmd: int) -> Prl | None:
    """First Prl matching ``sgc`` + ``ispmd`` (ignores the fSpec bit), or None.

    Paragraph/table sprms are identified this way; character sprms use the
    exact codes via direct comparison.
    """
    for prl in prls:
        if prl.sgc == sgc and prl.ispmd == ispmd:
            return prl
    return None
