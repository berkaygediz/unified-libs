# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""SttbfFfn (font name table) reader for OOXML 97+ documents."""

from __future__ import annotations

import struct

from .errors import DocError
from .fib import PAIR_STTB_FFN, Fib

__all__ = ["read_font_names"]

#: Byte offset of the null-terminated UTF-16LE font name inside an FFN entry.
_FFN_NAME_OFFSET = 40


def read_font_names(table_stream: bytes, fib: Fib) -> tuple[str, ...]:
    """Font typeface names in table-index order (``sprmCRgFtc0`` index).

    Returns an empty tuple when the pair is absent or too short to hold the
    entry count. Raises :class:`DocError` when the pair runs past the Table
    stream.
    """
    pair = fib.pair(PAIR_STTB_FFN)
    if pair is None:
        return ()
    fc, lcb = pair
    if fc + lcb > len(table_stream):
        raise DocError("The font table (SttbfFfn) runs past the Table stream.")
    blob = table_stream[fc : fc + lcb]
    if len(blob) < 4:
        return ()
    (count,) = struct.unpack_from("<I", blob, 0)
    names: list[str] = []
    pos = 4
    for _ in range(count):
        if pos >= len(blob):
            break
        cb_frpi = blob[pos]
        entry_end = min(pos + cb_frpi + 1, len(blob))
        name_off = pos + _FFN_NAME_OFFSET
        name = ""
        if name_off < entry_end:
            end = name_off
            while end + 1 < entry_end:
                (ch,) = struct.unpack_from("<H", blob, end)
                if ch == 0:
                    break
                end += 2
            name = blob[name_off:end].decode("utf-16-le", errors="replace")
        names.append(name)
        pos += cb_frpi + 1
    return tuple(names)
