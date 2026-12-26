# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""OfficeArt (MS-ODRAW) record parsing for inline shapes and BStore pictures."""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

from .fib import PAIR_DGG_INFO, Fib

__all__ = [
    "OfficeArtBlip",
    "OfficeArtInlineShape",
    "extract_officeart_blip",
    "parse_dgg_bstore",
    "parse_dgg_picture_map",
    "parse_inline_officeart_shape",
]

_RT_DGG_CONTAINER = 0xF000
_RT_BSTORE_CONTAINER = 0xF001
_RT_DG_CONTAINER = 0xF002
_RT_SPGR_CONTAINER = 0xF003
_RT_SP_CONTAINER = 0xF004
_RT_FBSE = 0xF007
_RT_SP = 0xF00A
_RT_OPT = 0xF00B
_RT_TERTIARY_OPT = 0xF122

_RT_BLIP_EMF = 0xF01A
_RT_BLIP_WMF = 0xF01B
_RT_BLIP_JPEG = 0xF01D
_RT_BLIP_PNG = 0xF01E
_RT_BLIP_DIB = 0xF01F
_RT_BLIP_JPEG2 = 0xF02A

# Selected MS-ODRAW shape types -> OOXML preset names.
_MSOSPT_PRESET: dict[int, str] = {
    1: "rect",
    2: "roundRect",
    3: "ellipse",
    4: "diamond",
    5: "triangle",
    6: "rtTriangle",
    7: "parallelogram",
    8: "trapezoid",
    13: "rightArrow",
    20: "line",
    32: "line",
    75: "rect",  # PictureFrame
    202: "rect",  # TextBox
}

# Selected OfficeArtFOPT property IDs
_PID_PIB = 0x0104
_PID_FILL_COLOR = 0x0181
_PID_FILL_BOOL = 0x01BF
_PID_LINE_COLOR = 0x01C0
_PID_LINE_WIDTH = 0x01CB
_PID_LINE_BOOL = 0x01FF


@dataclass(frozen=True, slots=True)
class OfficeArtInlineShape:
    """Minimal visual geometry of an inline OfficeArt shape (``PICF`` ``mm=100``)."""

    preset: str
    fill_color: str | None = None
    stroke_color: str | None = None
    stroke_width_pt: float = 0.75


@dataclass(frozen=True, slots=True)
class OfficeArtBlip:
    """Decoded image/metafile payload extracted from an OfficeArt BLIP record."""

    payload: bytes
    mime: str
    width: int = 0
    height: int = 0


def _colorref(raw: int) -> str | None:
    if raw & 0x08000000:
        # Palette/scheme index without resolved RGB; fall back safely.
        return None
    return f"#{raw & 0xFF:02x}{(raw >> 8) & 0xFF:02x}{(raw >> 16) & 0xFF:02x}"


def extract_officeart_blip(buf: bytes, offset: int = 0) -> OfficeArtBlip | None:
    """Decode an OfficeArt BLIP record (``0xF01A..0xF02A``) starting at ``offset``."""
    if offset + 8 > len(buf):
        return None
    ver_inst, rec_type, rec_len = struct.unpack_from("<HHI", buf, offset)
    end = min(len(buf), offset + 8 + rec_len)
    body = buf[offset + 8 : end]
    inst = ver_inst >> 4

    if rec_type in (_RT_BLIP_PNG, _RT_BLIP_JPEG, _RT_BLIP_JPEG2):
        # Two UIDs when inst matches the 2-UID variant, else 1 UID (16 bytes) + 1 tag byte.
        uid_bytes = 32 if inst in (0x6E1, 0x46B, 0x6E3) else 16
        skip = uid_bytes + 1
        if skip >= len(body):
            return None
        payload = body[skip:]
        mime = "image/png" if rec_type == _RT_BLIP_PNG else "image/jpeg"
        return OfficeArtBlip(payload=payload, mime=mime)

    if rec_type == _RT_BLIP_DIB:
        uid_bytes = 32 if inst == 0x7A9 else 16
        skip = uid_bytes + 1
        if skip + 40 > len(body):
            return None
        dib = body[skip:]
        hdr_size, width, height, _planes, bpp = struct.unpack_from("<IiiHH", dib, 0)
        if hdr_size < 40 or width <= 0 or abs(height) <= 0:
            return None
        clr_used = struct.unpack_from("<I", dib, 32)[0]
        pal = (clr_used if clr_used > 0 else (1 << bpp)) * 4 if bpp <= 8 else 0
        bmp_hdr = struct.pack("<2sIHHI", b"BM", 14 + len(dib), 0, 0, 14 + hdr_size + pal)
        return OfficeArtBlip(
            payload=bmp_hdr + dib, mime="image/bmp", width=width, height=abs(height)
        )

    if rec_type in (_RT_BLIP_EMF, _RT_BLIP_WMF):
        # OfficeArtMetafileHeader: rgbUid1(16) [+ rgbUid2(16)] + cb(4) + rcBounds(16)
        # + ptSize(8) + cbSave(4) + compression(1) + filter(1) = 34 bytes after UIDs.
        uid_bytes = 32 if inst in (0x3D5, 0x217) else 16
        hdr_off = uid_bytes
        if hdr_off + 34 > len(body):
            return None
        _cb, left, top, right, bottom, _ptx, _pty, cb_save, comp, _flt = struct.unpack_from(
            "<IiiiiiiIBB", body, hdr_off
        )
        raw_stream = body[hdr_off + 34 : hdr_off + 34 + cb_save]
        if comp == 0:  # msocompDeflate
            try:
                payload = zlib.decompress(raw_stream)
            except zlib.error:
                return None
        else:
            payload = raw_stream
        mime = "image/x-emf" if rec_type == _RT_BLIP_EMF else "image/x-wmf"
        return OfficeArtBlip(
            payload=payload,
            mime=mime,
            width=max(0, right - left),
            height=max(0, bottom - top),
        )

    return None


def parse_inline_officeart_shape(record: bytes) -> OfficeArtInlineShape | None:
    """Decode an inline OfficeArt ``SpContainer`` (inside a ``PICF`` ``mm=100`` record)."""
    # PICF header is 68 bytes; SpContainer begins at offset 68 (or shortly after).
    pos = 68
    if pos + 8 > len(record):
        return None
    ver_inst, rec_type, rec_len = struct.unpack_from("<HHI", record, pos)
    if rec_type != _RT_SP_CONTAINER or (ver_inst & 0x0F) != 0x0F:
        return None
    container_end = min(len(record), pos + 8 + rec_len)
    cur = pos + 8
    preset = "rect"
    fill_color: str | None = None
    fill_disabled = False
    stroke_color: str | None = None
    stroke_disabled = False
    stroke_width_pt = 0.75

    while cur + 8 <= container_end:
        c_vi, c_rt, c_len = struct.unpack_from("<HHI", record, cur)
        c_body = record[cur + 8 : min(container_end, cur + 8 + c_len)]
        cur += 8 + c_len
        if c_rt == _RT_SP:
            msospt = c_vi >> 4
            preset = _MSOSPT_PRESET.get(msospt, "rect")
        elif c_rt in (_RT_OPT, _RT_TERTIARY_OPT):
            n_props = c_vi >> 4
            for i in range(n_props):
                p_off = i * 6
                if p_off + 6 > len(c_body):
                    break
                pid_raw, op_val = struct.unpack_from("<HI", c_body, p_off)
                pid = pid_raw & 0x3FFF
                if pid == _PID_FILL_COLOR:
                    fill_color = _colorref(op_val)
                elif pid == _PID_FILL_BOOL:
                    # fUsefFilled (0x00100000) + fFilled (0x00000010)
                    if (op_val & 0x00100000) and not (op_val & 0x00000010):
                        fill_disabled = True
                elif pid == _PID_LINE_COLOR:
                    stroke_color = _colorref(op_val)
                elif pid == _PID_LINE_WIDTH:
                    stroke_width_pt = max(0.25, op_val / 12700.0)
                elif pid == _PID_LINE_BOOL:
                    # fUsefLine (0x00080000) + fLine (0x00000008)
                    if (op_val & 0x00080000) and not (op_val & 0x00000008):
                        stroke_disabled = True

    if fill_disabled:
        fill_color = None
    if stroke_disabled:
        stroke_color = None
    if fill_color is None and stroke_color is None:
        return None
    return OfficeArtInlineShape(
        preset=preset,
        fill_color=fill_color,
        stroke_color=stroke_color,
        stroke_width_pt=stroke_width_pt,
    )


def parse_dgg_bstore(
    word_document: bytes, table_stream: bytes, fib: Fib
) -> tuple[OfficeArtBlip | None, ...]:
    """Extract 1-based BLIP entries from ``DggInfo``'s ``BStoreContainer`` (``0xF001``)."""
    pair = fib.pair(PAIR_DGG_INFO)
    if pair is None:
        return ()
    fc, lcb = pair
    if fc + lcb > len(table_stream) or lcb < 8:
        return ()
    dgg = table_stream[fc : fc + lcb]
    vi, rt, rlen = struct.unpack_from("<HHI", dgg, 0)
    if rt != _RT_DGG_CONTAINER:
        return ()
    dgg_end = min(len(dgg), 8 + rlen)
    pos = 8
    while pos + 8 <= dgg_end:
        c_vi, c_rt, c_len = struct.unpack_from("<HHI", dgg, pos)
        if c_rt == _RT_BSTORE_CONTAINER:
            bs_end = min(dgg_end, pos + 8 + c_len)
            bpos = pos + 8
            blips: list[OfficeArtBlip | None] = []
            while bpos + 8 <= bs_end:
                _f_vi, f_rt, f_len = struct.unpack_from("<HHI", dgg, bpos)
                f_body = dgg[bpos + 8 : min(bs_end, bpos + 8 + f_len)]
                bpos += 8 + f_len
                if f_rt != _RT_FBSE or len(f_body) < 36:
                    continue
                # OfficeArtFBSE: btWin32(1), btMacOS(1), rgbUid(16), tag(2), size(4),
                # cRef(4), foDelay(4), unused(1), cbName(1), unused2(1), unused3(1) = 36B
                size, _cref, fo_delay = struct.unpack_from("<III", f_body, 20)
                cb_name = f_body[33]
                blip: OfficeArtBlip | None = None
                # Inline BLIP inside FBSE or delayed in WordDocument stream at foDelay.
                inline_off = 36 + cb_name * 2
                if inline_off + 8 <= len(f_body):
                    blip = extract_officeart_blip(f_body, inline_off)
                if blip is None and size > 0 and fo_delay + 8 <= len(word_document):
                    blip = extract_officeart_blip(word_document, fo_delay)
                blips.append(blip)
            return tuple(blips)
        pos += 8 + c_len
    return ()


def _walk_sp_containers(buf: bytes, start: int, end: int, spid_to_pib: dict[int, int]) -> None:
    pos = start
    while pos + 8 <= end:
        vi, rt, rlen = struct.unpack_from("<HHI", buf, pos)
        rec_end = min(end, pos + 8 + rlen)
        if rt in (_RT_DG_CONTAINER, _RT_SPGR_CONTAINER):
            _walk_sp_containers(buf, pos + 8, rec_end, spid_to_pib)
        elif rt == _RT_SP_CONTAINER:
            spid: int | None = None
            pib: int | None = None
            cur = pos + 8
            while cur + 8 <= rec_end:
                c_vi, c_rt, c_len = struct.unpack_from("<HHI", buf, cur)
                c_body = buf[cur + 8 : min(rec_end, cur + 8 + c_len)]
                cur += 8 + c_len
                if c_rt == _RT_SP and len(c_body) >= 4:
                    spid = struct.unpack_from("<I", c_body, 0)[0]
                elif c_rt in (_RT_OPT, _RT_TERTIARY_OPT):
                    n_props = c_vi >> 4
                    for i in range(n_props):
                        p_off = i * 6
                        if p_off + 6 > len(c_body):
                            break
                        pid_raw, op_val = struct.unpack_from("<HI", c_body, p_off)
                        if (pid_raw & 0x3FFF) == _PID_PIB and op_val > 0:
                            pib = op_val
            if spid is not None and pib is not None:
                spid_to_pib[spid] = pib
        pos = rec_end


def parse_dgg_picture_map(
    word_document: bytes, table_stream: bytes, fib: Fib
) -> dict[int, OfficeArtBlip]:
    """Map floating shape ``spid`` -> :class:`OfficeArtBlip` from ``DggInfo``."""
    bstore = parse_dgg_bstore(word_document, table_stream, fib)
    if not bstore:
        return {}
    pair = fib.pair(PAIR_DGG_INFO)
    if pair is None:
        return {}
    fc, lcb = pair
    dgg = table_stream[fc : fc + lcb]
    if len(dgg) < 8:
        return {}
    _vi, rt, rlen = struct.unpack_from("<HHI", dgg, 0)
    if rt != _RT_DGG_CONTAINER:
        return {}
    pos = min(len(dgg), 8 + rlen)
    spid_to_pib: dict[int, int] = {}
    # After OfficeArtDggContainer, DggInfo contains one or two (1-byte story
    # marker + OfficeArtDgContainer) drawings: 0x00 = main, 0x01 = header.
    while pos + 9 <= len(dgg):
        story_tag = dgg[pos]
        if story_tag in (0, 1):
            dg_vi, dg_rt, dg_len = struct.unpack_from("<HHI", dgg, pos + 1)
            if dg_rt == _RT_DG_CONTAINER:
                dg_end = min(len(dgg), pos + 9 + dg_len)
                _walk_sp_containers(dgg, pos + 9, dg_end, spid_to_pib)
                pos = dg_end
                continue
        break
    out: dict[int, OfficeArtBlip] = {}
    for spid, pib in spid_to_pib.items():
        if 1 <= pib <= len(bstore):
            blip = bstore[pib - 1]
            if blip is not None:
                out[spid] = blip
    return out
