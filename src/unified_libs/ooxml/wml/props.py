# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Decoders for WordprocessingML run, paragraph and section property bags.

Shared by document parsing (direct formatting on runs and paragraphs) and
styles (the same bags appear inside ``w:style`` and ``w:docDefaults``). Decode
only; style resolution lives in :mod:`unified_libs.ooxml.wml.styles`.

The implementation lives in internal submodules; this module preserves the
public import surface.
"""

from __future__ import annotations

from ._para_props import JC_MAP, decode_para_props
from ._props_util import _bag_sig as _bag_sig
from ._run_props import decode_run_props
from ._section_props import decode_doc_grid, decode_line_numbering

__all__ = [
    "JC_MAP",
    "decode_doc_grid",
    "decode_line_numbering",
    "decode_para_props",
    "decode_run_props",
]
