# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""unified-libs legacy binary document binary (.doc) parser primitives."""

from __future__ import annotations

from .comments import (
    CommentRef,
    comment_bodies,
    dttm_to_iso,
    read_atrd_extra,
    read_author_names,
    read_plcfand_ref,
    read_plcfand_txt,
)
from .errors import DocError, EncryptedDocError
from .ffn import read_font_names
from .fib import Fib, parse_fib
from .fkp import ChpxRun, PapxRun, read_chpx_fkp, read_papx_fkp
from .footnotes import (
    footnote_bodies,
    read_plcfend_ref,
    read_plcfend_txt,
    read_plcffnd_txt,
)
from .hdd import (
    BAND_FIELDS,
    LEAD_MARKERS,
    extract_story,
    read_plcf_hdd,
    section_bands,
)
from .lists import (
    DocLfo,
    DocListDef,
    DocListLevel,
    read_plf_lfo,
    read_plf_lst,
)
from .officeart import (
    OfficeArtBlip,
    OfficeArtInlineShape,
    extract_officeart_blip,
    parse_dgg_bstore,
    parse_dgg_picture_map,
    parse_inline_officeart_shape,
)
from .pic import decode_picture
from .piece import (
    FComplexUnsupported,
    Piece,
    cp_for_byte,
    extract_range,
    extract_text,
    piece_for_cp,
    read_pieces,
)
from .sepx import SectionGeometry, read_geometry, read_mirror_margins
from .sprm import Prl, find_prl, parse_grpprl
from .stsh import StdStyle, primary_name, read_stsh, style_id_for
from .tap import Tap, Tc80, effective_table_definition, parse_tdef_table
from .txbx import (
    SpaAnchor,
    TxbxBox,
    pair_boxes,
    read_spa,
    read_txbx_boxes,
)

__all__ = [
    "BAND_FIELDS",
    "ChpxRun",
    "CommentRef",
    "DocError",
    "DocLfo",
    "DocListDef",
    "DocListLevel",
    "EncryptedDocError",
    "FComplexUnsupported",
    "Fib",
    "LEAD_MARKERS",
    "OfficeArtBlip",
    "OfficeArtInlineShape",
    "PapxRun",
    "Piece",
    "Prl",
    "SectionGeometry",
    "SpaAnchor",
    "StdStyle",
    "Tap",
    "Tc80",
    "TxbxBox",
    "comment_bodies",
    "cp_for_byte",
    "decode_picture",
    "dttm_to_iso",
    "effective_table_definition",
    "extract_officeart_blip",
    "extract_range",
    "extract_story",
    "extract_text",
    "find_prl",
    "footnote_bodies",
    "pair_boxes",
    "parse_dgg_bstore",
    "parse_dgg_picture_map",
    "parse_fib",
    "parse_grpprl",
    "parse_inline_officeart_shape",
    "parse_tdef_table",
    "piece_for_cp",
    "primary_name",
    "read_atrd_extra",
    "read_author_names",
    "read_chpx_fkp",
    "read_font_names",
    "read_geometry",
    "read_mirror_margins",
    "read_papx_fkp",
    "read_pieces",
    "read_plcf_hdd",
    "read_plcfand_ref",
    "read_plcfand_txt",
    "read_plcfend_ref",
    "read_plcfend_txt",
    "read_plcffnd_txt",
    "read_plf_lfo",
    "read_plf_lst",
    "read_spa",
    "read_stsh",
    "read_txbx_boxes",
    "section_bands",
    "style_id_for",
]
