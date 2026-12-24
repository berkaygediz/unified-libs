# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Footnote and endnote story extraction tests."""

from __future__ import annotations

import struct

import pytest

from unified_libs.msdoc.errors import DocError
from unified_libs.msdoc.fib import (
    PAIR_PLCF_FND_TXT,
    PAIR_PLCFEND_REF,
    PAIR_PLCFEND_TXT,
)
from unified_libs.msdoc.footnotes import (
    footnote_bodies,
    read_plcfend_ref,
    read_plcfend_txt,
    read_plcffnd_txt,
)

from ._helpers import make_fib


def test_footnote_bodies_drops_separator() -> None:
    assert footnote_bodies(()) == ()
    assert footnote_bodies((0,)) == ()
    assert footnote_bodies((0, 5, 5, 10, 15)) == ((0, 5), (5, 5), (5, 10))


def test_read_plcffnd_txt_and_bodies() -> None:
    table = struct.pack("<4I", 0, 5, 5, 10)
    fib = make_fib({PAIR_PLCF_FND_TXT: (0, len(table))}, ccp_ftn=10)
    cps = read_plcffnd_txt(table, fib)
    assert cps == (0, 5, 5, 10)
    assert footnote_bodies(cps) == ((0, 5), (5, 5))
    assert read_plcffnd_txt(table, make_fib({PAIR_PLCF_FND_TXT: (0, len(table))})) == ()
    assert read_plcffnd_txt(table, make_fib()) == ()


@pytest.mark.parametrize("lcb", [4, 6])
def test_read_plcffnd_txt_rejects_bad_length(lcb: int) -> None:
    fib = make_fib({PAIR_PLCF_FND_TXT: (0, lcb)}, ccp_ftn=5)
    with pytest.raises(DocError):
        read_plcffnd_txt(b"\x00" * 16, fib)


def test_read_plcffnd_txt_rejects_out_of_bounds() -> None:
    fib = make_fib({PAIR_PLCF_FND_TXT: (8, 16)}, ccp_ftn=5)
    with pytest.raises(DocError):
        read_plcffnd_txt(b"\x00" * 16, fib)


def test_read_plcfend_txt() -> None:
    table = struct.pack("<4I", 0, 3, 3, 8)
    fib = make_fib({PAIR_PLCFEND_TXT: (0, len(table))}, ccp_edn=8)
    assert read_plcfend_txt(table, fib) == (0, 3, 3, 8)
    assert read_plcfend_txt(table, make_fib({PAIR_PLCFEND_TXT: (0, 16)})) == ()
    assert read_plcfend_txt(table, make_fib()) == ()
    with pytest.raises(DocError):
        read_plcfend_txt(b"\x00" * 16, make_fib({PAIR_PLCFEND_TXT: (0, 7)}, ccp_edn=8))
    with pytest.raises(DocError):
        read_plcfend_txt(b"\x00" * 16, make_fib({PAIR_PLCFEND_TXT: (12, 16)}, ccp_edn=8))


def test_read_plcfend_ref() -> None:
    table = struct.pack("<3I", 3, 7, 20) + struct.pack("<2H", 0, 0)
    fib = make_fib({PAIR_PLCFEND_REF: (0, len(table))}, ccp_edn=20)
    assert read_plcfend_ref(table, fib) == (3, 7)
    assert read_plcfend_ref(table, make_fib({PAIR_PLCFEND_REF: (0, 16)})) == ()
    assert read_plcfend_ref(table, make_fib()) == ()
    with pytest.raises(DocError):
        read_plcfend_ref(b"\x00" * 16, make_fib({PAIR_PLCFEND_REF: (0, 6)}, ccp_edn=5))
    with pytest.raises(DocError):
        read_plcfend_ref(b"\x00" * 16, make_fib({PAIR_PLCFEND_REF: (10, 16)}, ccp_edn=5))
