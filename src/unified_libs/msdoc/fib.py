# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""File Information Block retrieval for OOXML 97+ (``.doc``) documents.

The FIB is the fixed header at the start of the ``WordDocument`` stream
(MS-DOC 2.4 FibBase and 2.5 variable sections). :func:`parse_fib` extracts the
story character counts, header flags, and the ``fibRgFcLcb`` pair table that
locates every other structure in the Table stream.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

from .errors import DocError

__all__ = [
    "Fib",
    "PAIR_ATRD_EXTRA",
    "PAIR_CLX",
    "PAIR_DGG_INFO",
    "PAIR_DOP",
    "PAIR_GRP_XST_ATN_OWNERS",
    "PAIR_PLCFAND_REF",
    "PAIR_PLCFAND_TXT",
    "PAIR_PLCFEND_REF",
    "PAIR_PLCFEND_TXT",
    "PAIR_PLCFHDRTXBX_TXT",
    "PAIR_PLCFTXBX_TXT",
    "PAIR_PLCF_BTE_CHPX",
    "PAIR_PLCF_BTE_PAPX",
    "PAIR_PLCF_FND_REF",
    "PAIR_PLCF_FND_TXT",
    "PAIR_PLCF_HDD",
    "PAIR_PLCF_SED",
    "PAIR_PLC_SPA_HDR",
    "PAIR_PLC_SPA_MOM",
    "PAIR_PLF_LFO",
    "PAIR_PLF_LST",
    "PAIR_STSHF",
    "PAIR_STTB_FFN",
    "parse_fib",
]

_WIDENT_WORD97 = 0xA5EC
_F_COMPLEX = 0x0004
_F_ENCRYPTED = 0x0100
_F_WHICH_TABLE_STM = 0x0200

# FibRgLw97 long indexes (MS-DOC 2.5.2). Story order: text, ftn, hdd, mcr,
# atn, edn, txbx, hdrTxbx - each story's CPs run contiguously after the
# previous story (MS-DOC Textboxes).
_LW_CCP_TEXT = 3
_LW_CCP_FTN = 4
_LW_CCP_HDD = 5
_LW_CCP_RESERVED3 = 6  # reserved3: MUST be 0 - not a story (legacy ccpMcr myth)
_LW_CCP_ATN = 7
_LW_CCP_EDN = 8
_LW_CCP_TXBX = 9
_LW_CCP_HDR_TXBX = 10

# fibRgFcLcb pair indexes (MS-DOC 2.5.6; pair = 8 bytes from the blob start).
PAIR_STSHF = 1  # stylesheet
PAIR_PLCF_FND_REF = 2  # footnote reference marks in the main story
PAIR_PLCF_FND_TXT = 3  # footnote body intervals in the footnote story
PAIR_PLCFAND_REF = 4  # comment reference marks in the main story
PAIR_PLCFAND_TXT = 5  # comment body intervals in the comment story
PAIR_PLCF_SED = 6  # section table
PAIR_PLCF_HDD = 11  # header/footer story intervals (MS-DOC 2.4.6)
PAIR_PLCF_BTE_CHPX = 12  # character-format FKP bin table
PAIR_PLCF_BTE_PAPX = 13  # paragraph-format FKP bin table
PAIR_STTB_FFN = 15  # font table
PAIR_DOP = 31  # document properties
PAIR_CLX = 33  # piece table
PAIR_GRP_XST_ATN_OWNERS = 36  # comment author name (XST) array
PAIR_PLC_SPA_MOM = 40  # main-story shape anchors (PlcfSpa)
PAIR_PLC_SPA_HDR = 41  # header/footer-story shape anchors (PlcfSpa)
PAIR_PLCFEND_REF = 46  # endnote reference marks in the main story
PAIR_PLCFEND_TXT = 47  # endnote body intervals in the endnote story
PAIR_DGG_INFO = 50  # OfficeArt drawing group container & BStore
PAIR_PLCFTXBX_TXT = 56  # main-story text box content intervals
PAIR_PLCFHDRTXBX_TXT = 58  # header/footer-story text box content intervals
PAIR_PLF_LST = 73  # list formatting definitions (PlfLst)
PAIR_PLF_LFO = 74  # list format override table (PlfLfo)
PAIR_ATRD_EXTRA = 112  # ATRDPost10 array: comment last-modified DTTMs (LO round-trip pinned)


@dataclass(frozen=True, slots=True)
class Fib:
    """Parsed FIB facts the .doc pipeline consumes."""

    nFib: int
    lid: int  # installation language id (e.g. 0x041F tr-TR)
    f_encrypted: bool
    f_complex: bool  # piece table reached through CLX Prc grpprl (rare)
    table_stream: str  # "1Table" or "0Table"
    ccp_text: int
    ccp_ftn: int
    ccp_hdd: int
    reserved3: int  # FibRgLw97 reserved3 (longs[6]): MUST be 0, ignored
    ccp_atn: int  # annotation (comment) story
    ccp_edn: int  # endnote story
    ccp_txbx: int  # text box stories (main)
    ccp_hdr_txbx: int  # text box stories (header/footer)
    _data: bytes = field(repr=False)  # the WordDocument stream (bounds-checked pair reader)
    _blob_off: int  # start of fibRgFcLcb in the WordDocument stream
    _pairs: int  # cbRgFcLcb: number of (fc, lcb) pairs

    def pair(self, index: int) -> tuple[int, int] | None:
        """``(fc, lcb)`` of fibRgFcLcb pair ``index``; ``None`` when the index
        is negative or beyond ``cbRgFcLcb``, or the pair is empty (``lcb == 0``).

        ``fc`` offsets index the table stream unless a consumer says
        otherwise; bounds were validated in :func:`parse_fib`.
        """
        if index < 0 or index >= self._pairs:
            return None
        fc, lcb = struct.unpack_from("<II", self._data, self._blob_off + index * 8)
        return (fc, lcb) if lcb else None


def parse_fib(word_document: bytes) -> Fib:
    """Parse the FIB at offset 0 of ``word_document`` (raises
    :class:`DocError` on anything that is not a OOXML 97+ FIB)."""
    if len(word_document) < 0x22:
        raise DocError("WordDocument stream too short for an FIB.")
    w_ident, n_fib = struct.unpack_from("<HH", word_document, 0)
    if w_ident != _WIDENT_WORD97:
        raise DocError(f"Not a supported legacy binary document (wIdent=0x{w_ident:04X}).")
    if n_fib < 193:
        raise DocError(f"Unsupported legacy FIB (nFib={n_fib}).")
    lid = struct.unpack_from("<H", word_document, 0x06)[0]  # FibBase.lid (0x08 = pnNext!)
    flags = struct.unpack_from("<H", word_document, 0x0A)[0]

    # Variable tail: csw * SHORT, cslw * LONG, cbRgFcLcb * pair, blob.
    csw = struct.unpack_from("<H", word_document, 0x20)[0]
    rgslw_off = 0x22 + csw * 2
    if rgslw_off + 2 > len(word_document):
        raise DocError("Truncated FIB (csw walk leaves the buffer).")
    cslw = struct.unpack_from("<H", word_document, rgslw_off)[0]
    rgslw_off += 2
    if cslw <= _LW_CCP_HDR_TXBX or rgslw_off + cslw * 4 > len(word_document):
        raise DocError("Truncated FIB (FibRgLw97 table incomplete).")
    longs = struct.unpack_from(f"<{cslw}i", word_document, rgslw_off)

    pairs_off = rgslw_off + cslw * 4
    if pairs_off + 2 > len(word_document):
        raise DocError("Truncated FIB (cbRgFcLcb missing).")
    pairs = struct.unpack_from("<H", word_document, pairs_off)[0]
    blob_off = pairs_off + 2
    if pairs * 8 > len(word_document) - blob_off:
        raise DocError("Truncated FIB (fibRgFcLcb blob runs past the stream).")

    ccp_text = longs[_LW_CCP_TEXT]
    ccp_ftn = longs[_LW_CCP_FTN]
    ccp_hdd = longs[_LW_CCP_HDD]
    reserved3 = longs[_LW_CCP_RESERVED3]
    ccp_atn = longs[_LW_CCP_ATN]
    ccp_edn = longs[_LW_CCP_EDN]
    ccp_txbx = longs[_LW_CCP_TXBX]
    ccp_hdr_txbx = longs[_LW_CCP_HDR_TXBX]
    story_counts = (
        ccp_text,
        ccp_ftn,
        ccp_hdd,
        ccp_atn,
        ccp_edn,
        ccp_txbx,
        ccp_hdr_txbx,
    )
    if any(count < 0 for count in story_counts):
        raise DocError("Negative story character count in FibRgLw97.")

    return Fib(
        nFib=n_fib,
        lid=lid,
        f_encrypted=bool(flags & _F_ENCRYPTED),
        f_complex=bool(flags & _F_COMPLEX),
        table_stream="1Table" if flags & _F_WHICH_TABLE_STM else "0Table",
        ccp_text=ccp_text,
        ccp_ftn=ccp_ftn,
        ccp_hdd=ccp_hdd,
        reserved3=reserved3,
        ccp_atn=ccp_atn,
        ccp_edn=ccp_edn,
        ccp_txbx=ccp_txbx,
        ccp_hdr_txbx=ccp_hdr_txbx,
        _data=word_document,
        _blob_off=blob_off,
        _pairs=pairs,
    )
