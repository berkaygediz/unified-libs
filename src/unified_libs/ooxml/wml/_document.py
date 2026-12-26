# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Section, math-block and document IR records."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from ..units import TwipsBox
from ._common import (
    BandRefs,
    IRColumns,
    IRDocGrid,
    IRLineNumbering,
    IRPageBorders,
)
from ._paragraph import IRParagraph
from ._run import IRSdtProps
from ._table import IRTable

if TYPE_CHECKING:
    from unified_libs.math.math_ast import MathRow

__all__ = [
    "IRBlock",
    "IRDocument",
    "IRMath",
    "IRSection",
]


@dataclass(frozen=True, slots=True)
class IRMath:
    """A display or inline equation block."""

    root: MathRow
    display: bool
    kind: Literal["math"] = "math"
    # m:oMathParaPr/m:jc - equation alignment.
    align: Literal["left", "center", "right"] | None = None
    # Uniform size multiplier from the equation paragraph's run font size
    # (w:pPr/w:rPr/w:sz relative to the base display size). Absent when the
    # equation is at its default size.
    scale: float | None = None
    # Paragraph style used for unsized display math when the equation does
    # not carry explicit size formatting.
    paragraph_style_id: str | None = None
    inherit_default_size: bool = False
    # Custom-field result membership.
    field_id: str | None = None
    # Block-level content-control ancestry (outer→inner).
    sdt_path: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class IRSection:
    """Section geometry, band references and page-layout settings."""

    page_width_twips: float | None = None
    page_height_twips: float | None = None
    margin_twips: TwipsBox | None = None
    # w:pgMar/@w:header and @w:footer - band distances from the page edges (twips).
    header_dist_twips: float | None = None
    footer_dist_twips: float | None = None
    # w:pgMar/@w:gutter - the binding margin (twips) OOXML adds to the inside edge.
    gutter_twips: float | None = None
    # w:headerReference / w:footerReference by type - r:id into the document
    # part's rels; the referenced parts are parsed separately. Variants are
    # gated downstream (first by w:titlePg, even by settings evenAndOdd).
    header_refs: BandRefs | None = None
    footer_refs: BandRefs | None = None
    # w:titlePg - this section has a distinct first-page header/footer.
    title_pg: bool | None = None
    # w:formProt - forms-mode for this section (TRI-STATE: None = absent, True =
    # bare <w:formProt/>, False = w:val="0"). Round-tripped only; consumers
    # decide whether to enforce document protection.
    form_prot: bool | None = None
    # w:textDirection - which way the section's text runs. Kept verbatim (the
    # six OOXML spellings) so an explicit "lrTb" survives; the vertical ones
    # turn the text area, headers and footers stay horizontal.
    text_direction: str | None = None
    # w:vAlign - the section's vertical alignment (verbatim OOXML: "center",
    # "both" = OOXML's "Justified", "bottom"). Absent (None) = "top".
    valign: str | None = None
    # w:cols - newspaper columns (only count > 1 is meaningful). sep = a
    # separator line; cols = explicit per-column widths (w:equalWidth="0").
    columns: IRColumns | None = None
    # w:pgNumType w:start - restart page numbering at this value.
    page_number_start: int | None = None
    # w:pgNumType w:fmt - the numbering style, verbatim (decimal, lowerRoman...).
    page_number_format: str | None = None
    # A <w:pgNumType/> element was present but stated nothing at all.
    page_number_set: bool = False
    # w:pgBorders - page border box (raw twips/eighth-points, mapped downstream).
    page_borders: IRPageBorders | None = None
    # w:lnNumType - line numbering (raw OOXML units, mapped downstream).
    line_numbering: IRLineNumbering | None = None
    # w:sectPr/w:docGrid (the document grid), raw OOXML units.
    doc_grid: IRDocGrid | None = None
    # w:sectPr/w:type on the BODY section - an even/odd page-parity start for
    # the final section. Absent (or "nextPage") = a plain next-page start.
    break_type: Literal["nextPage", "evenPage", "oddPage", "continuous", "nextColumn"] | None = None
    # ``w:sectPrChange``: the section properties BEFORE a tracked change, kept
    # as a verbatim XML subtree - same rule as ``IRParaProps.para_change_xml``.
    sect_change_xml: str | None = None
    # w:sectPr/w:footnotePr - footnote config, verbatim (note-number format,
    # start, restart, position). None when the source sectPr had none.
    footnote_pr_xml: str | None = None
    # The body section's w:endnotePr - same treatment for endnotes.
    endnote_pr_xml: str | None = None
    # w:sectPr children with no model home (w:paperSrc, ...) kept
    # as verbatim XML subtrees - the writer re-emits them. Never semantically
    # modeled; byte preservation only. A w:docGrid whose w:type is not one of
    # the ST_DocGrid spellings lands here too.
    extra_xml: tuple[str, ...] = ()


IRBlock = IRParagraph | IRTable | IRMath


@dataclass(frozen=True, slots=True)
class IRDocument:
    """A parsed WordprocessingML body document."""

    blocks: tuple[IRBlock, ...]
    section: IRSection | None
    # Content controls found in the body, keyed by control path or id.
    sdts: dict[str, IRSdtProps]
    # Custom (non-built-in) complex fields captured in the body, keyed by id.
    fields: dict[str, Any] | None = None
    # w:document/w:background @w:color - document-global page fill ("RRGGBB").
    page_color_hex: str | None = None
