# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Table, row, cell and table-layout IR records."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from ..missing import MISSING, MissingType
from ._common import IRPreferredWidth, IRRawBorder

if TYPE_CHECKING:
    from ._document import IRBlock

__all__ = [
    "IRBorders",
    "IRCellMargin",
    "IRTable",
    "IRTableCell",
    "IRTableFloat",
    "IRTableLook",
    "IRTableRow",
    "IRTableRowProps",
]


@dataclass(frozen=True, slots=True)
class IRBorders:
    """Raw border edges for a table, cell or style.

    Only defined edges are populated; ``None`` means the edge is not defined.
    """

    top: IRRawBorder | None = None
    left: IRRawBorder | None = None
    bottom: IRRawBorder | None = None
    right: IRRawBorder | None = None
    # Interior horizontal/vertical edges (w:tblBorders only).
    inside_h: IRRawBorder | None = None
    inside_v: IRRawBorder | None = None


@dataclass(frozen=True, slots=True)
class IRCellMargin:
    """Cell margins in twips, per side.

    Any side may be absent (inherits the next level of the cascade: cell →
    table → Word default). Decoded from w:tcMar / w:tblCellMar.
    """

    top: float | None = None
    right: float | None = None
    bottom: float | None = None
    left: float | None = None


@dataclass(frozen=True, slots=True)
class IRTableCell:
    """One table cell with its block content and ``w:tcPr`` formatting."""

    # Full block content: paragraphs, images (inside paragraphs), nested tables.
    blocks: tuple[IRBlock, ...]
    # w:gridSpan - columns this cell covers (1 = normal).
    grid_span: int
    # w:vMerge continuation - this cell is swallowed by the cell above.
    v_merge_continue: bool
    # w:tcPr/w:tcBorders.
    borders: IRBorders | None = None
    # A w:tcBorders element is present - even if empty (all edges
    # nil/absent), the author explicitly chose this cell's borders, so it must
    # NOT fall back to the default grid.
    borders_specified: bool | None = None
    # w:tcPr/w:shd -> cell shading, tri-state like the paragraph path: None
    # is an explicit "No Color" clear of a fill inherited from the table or
    # table style, and MISSING when there's no w:shd (inherit through the
    # cell → table → table-style cascade).
    shd: str | None | MissingType = MISSING
    # w:tcPr/w:tcMar - per-side inner padding override (twips).
    margin_twips: IRCellMargin | None = None
    # w:tcPr/w:tcW - preferred cell width, consulted only in autofit modes.
    preferred_width: IRPreferredWidth | None = None
    # w:tcPr/w:vAlign - vertical alignment. Absent (or "top") = top-aligned.
    v_align: Literal["top", "center", "bottom"] | None = None
    # w:tcPr/w:textDirection - text flow direction. Absent (or "lrTb") = normal.
    text_direction: Literal["lrTb", "tbRl", "btLr", "lrTbV", "tbRlV", "tbLrV"] | None = None
    # w:tcPr/w:noWrap - suppress content wrapping.
    no_wrap: bool | None = None
    # w:tcPr/w:tcFitText - fit text to width.
    fit_text: bool | None = None
    # w:tcPr/w:hideMark - ignore the end-of-cell mark for row height.
    hide_mark: bool | None = None
    # w:tcPr/w:tcPrChange - the cell properties BEFORE a tracked change,
    # kept as a serialized subtree.
    cell_change_xml: str | None = None
    # w:cellIns / w:cellDel / w:cellMerge - tracked cell insertion/deletion/merge
    # marks, kept as ONE verbatim subtree in TCPR order (ranked by its first tag,
    # cellIns). Absence is not preserved — no marks is no blob.
    cell_mark_xml: str | None = None
    # w:hMerge - legacy horizontal merge. Absent / "continue" swallows the
    # cell into the one before it; "restart" begins a new merge group.
    h_merge: str | None = None
    # w:cnfStyle -- conditional-formatting style id, verbatim (e.g. "firstRow").
    cnf_style: str | None = None


@dataclass(frozen=True, slots=True)
class IRTableRowProps:
    """Row properties decoded from ``w:trPr`` and ``w:tblPrEx``."""

    height_twips: float | None = None
    height_rule: Literal["atLeast", "exact"] | None = None
    # w:cantSplit - the row may not break across pages.
    cant_split: bool | None = None
    # w:tblHeader - repeat the row as a header on each page.
    tbl_header: bool | None = None
    # w:trPr/w:trPrChange - the row properties BEFORE a tracked change,
    # kept as a serialized subtree.
    row_change_xml: str | None = None
    # w:tr/w:tblPrEx (CT_TblPrEx, ECMA-376 §17.4.61) - the TABLE properties this
    # row overrides. Kept as a serialized subtree so width/align/indent/layout/
    # margins we do not model still round-trip.
    tbl_prex_xml: str | None = None
    # The same bag's w:tblBorders, decoded so the row's borders win over the
    # table's for this row's cells (the one exception rendered here).
    row_borders: IRBorders | None = None


@dataclass(frozen=True, slots=True)
class IRTableRow:
    """One table row with its cells and optional row properties."""

    cells: tuple[IRTableCell, ...]
    # w:trPr row properties. height_twips/height_rule from w:trHeight;
    # cant_split from w:cantSplit; tbl_header from w:tblHeader.
    props: IRTableRowProps | None = None
    # w:gridBefore / w:gridAfter - a leading/trailing span of EMPTY grid
    # columns this row does not occupy (ECMA-376, CT_Tr). Kept verbatim on
    # the row so the export can re-emit the row as short as the source.
    grid_before: int | None = None
    grid_after: int | None = None
    # w:wBefore / w:wAfter - the width of the leading/trailing empty columns.
    grid_before_width: IRPreferredWidth | None = None
    grid_after_width: IRPreferredWidth | None = None


@dataclass(frozen=True, slots=True)
class IRTableFloat:
    """``w:tblpPr`` table floating position relative to the anchor frame.

    Presence makes the table float. Sizes in twips (dxa); absent fields
    inherit Word's float defaults (column anchor, text vertical anchor).
    horz_anchor may carry the non-conforming token "column" (ODF producers and
    Word both emit it); it round-trips verbatim.
    """

    horz_anchor: Literal["margin", "page", "column"] | None = None
    vert_anchor: Literal["text", "margin", "page"] | None = None
    # w:tblpX / w:tblpY - explicit signed offsets (twips).
    left_offset_twips: float | None = None
    top_offset_twips: float | None = None
    # w:tblpXSpec / w:tblpYSpec - alignment hint; supersedes the offset on the same axis.
    left_align: Literal["left", "center", "right", "inside", "outside"] | None = None
    top_align: Literal["top", "center", "bottom", "inside", "outside"] | None = None
    # w:leftFromText / w:rightFromText / w:topFromText / w:bottomFromText -
    # distances (twips, unsigned) kept free of flowing text.
    left_from_text_twips: float | None = None
    right_from_text_twips: float | None = None
    top_from_text_twips: float | None = None
    bottom_from_text_twips: float | None = None


@dataclass(frozen=True, slots=True)
class IRTableLook:
    """``w:tblLook`` flags selecting which conditional table-style bands apply."""

    first_row: bool | None = None
    last_row: bool | None = None
    first_col: bool | None = None
    last_col: bool | None = None
    band_rows: bool | None = None
    band_cols: bool | None = None


@dataclass(frozen=True, slots=True)
class IRTable:
    """A table block with rows, grid widths and ``w:tblPr`` formatting."""

    rows: tuple[IRTableRow, ...]
    kind: Literal["table"] = "table"
    # w:tblGrid/w:gridCol widths - column width fractions in twips.
    col_widths_twips: tuple[float, ...] | None = None
    # w:tblPr/w:tblLayout + w:tblW → column-sizing strategy. Absent = fixed.
    width_mode: Literal["fixed", "autofitContents", "autofitWindow"] | None = None
    # w:tblPr/w:tblW preferred TOTAL width on a fixed-layout table.
    # preferred_width_twips = absolute dxa; preferred_width_pct = 0..100 percent.
    preferred_width_twips: float | None = None
    preferred_width_pct: float | None = None
    # w:tblPr/w:jc → table alignment within the content width.
    align: Literal["left", "center", "right"] | None = None
    # w:tblPr/w:tblInd preferred indent in twips (dxa).
    indent_twips: float | None = None
    # w:tblPr/w:bidiVisual → render columns right-to-left.
    bidi_visual: bool | None = None
    # w:tblPr/w:tblpPr - the table floats. Capture-only for layout until a
    # floating-tables layout phase lands; kept for round-trip fidelity.
    float_props: IRTableFloat | None = None
    # w:tblPr/w:tblOverlap - floating-table overlap behavior.
    overlap: Literal["never", "overlap"] | None = None
    # w:tblPr/w:tblCaption → table title/caption.
    caption: str | None = None
    # w:tblPr/w:tblDescription → table alt text.
    description: str | None = None
    # w:tblPr/w:tblStyle - table style id (its borders/shd are the cascade base).
    style_id: str | None = None
    # w:tblPr/w:tblLook - which conditional bands of the table style are active.
    look: IRTableLook | None = None
    # w:tblPr/w:tblBorders.
    borders: IRBorders | None = None
    # A w:tblBorders element is present - even if empty, the table explicitly
    # declares its borders (e.g. "no borders"), suppressing the default grid.
    borders_specified: bool | None = None
    # w:tblPr/w:shd → cell shading applied to every cell unless overridden,
    # (a table-level clear of a fill inherited from the table style), or
    # MISSING (inherit).
    shd: str | None | MissingType = MISSING
    # w:tblPr/w:tblCellMar - table-wide cell-margin default (twips), the base
    # each cell's own w:tcMar overrides per side.
    cell_margin_twips: IRCellMargin | None = None
    # Custom-field result membership.
    field_id: str | None = None
    # Block-level content-control ancestry (outer→inner).
    sdt_path: tuple[str, ...] | None = None
    # w:tblPr/w:tblPrChange - the table properties BEFORE a tracked change,
    # kept as a serialized subtree.
    tbl_change_xml: str | None = None
