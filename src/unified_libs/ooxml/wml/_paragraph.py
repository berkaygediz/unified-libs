# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Paragraph property, marker and paragraph IR records."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..missing import MISSING, MissingType
from ..units import TwipsBox
from ._common import (
    BandRefs,
    IRColumns,
    IRDocGrid,
    IRLineNumbering,
    IRPageBorders,
    IRParaBorders,
    IRParaListRef,
    IRSectionPgSize,
    IRTabStop,
)
from ._inline import IRInline
from ._run import IRRunProps

__all__ = [
    "BookmarkMarker",
    "CommentMarker",
    "IRParaProps",
    "IRParagraph",
    "RevisionMarker",
]


@dataclass(frozen=True, slots=True)
class BookmarkMarker:
    """A bookmark start or end anchored at a paragraph text offset.

    ``id`` pairs start and end markers (possibly across paragraphs); ``name``
    is present on start markers; ``offset`` is the UTF-16 code-unit position
    within the paragraph text.
    """

    id: str
    kind: Literal["start", "end"]
    offset: int
    name: str | None = None
    # Count of paragraph inlines emitted BEFORE this marker (its position in
    # XML order). Lets a mapper shift the offset past only the zero-width
    # inlines (footnote/endnote references, inline equations) that genuinely
    # precede the marker - a distinction the offset alone can't make, since a
    # marker sitting just before such a 0-width inline shares its offset with
    # one sitting just after it. Block-level markers (start of the next
    # paragraph) are 0.
    inline_index: int | None = None


@dataclass(frozen=True, slots=True)
class CommentMarker:
    """A ``w:commentRangeStart`` / ``w:commentRangeEnd`` marker.

    Uses the same offset and inline-index convention as :class:`BookmarkMarker`
    so ranges resolve through the same zero-width-inline shift. There is no
    name: the id is the OOXML ``w:id`` keying the entry in comments.xml.
    """

    id: str
    kind: Literal["start", "end"]
    # UTF-16 code-unit offset within the paragraph text (see BookmarkMarker).
    offset: int
    # Count of paragraph inlines emitted BEFORE this marker - see BookmarkMarker
    # for why the offset alone is ambiguous. Block-level markers are 0.
    inline_index: int | None = None


@dataclass(frozen=True, slots=True)
class RevisionMarker:
    """One tracked change (``w:ins`` / ``w:del`` / ``w:moveTo`` / ``w:moveFrom``).

    An insertion (or a moved-in span) brackets its text with a ``start``/``end``
    pair exactly like a comment range (the text IS in the paragraph). A deletion
    (or a moved-out span) carries ``kind="point"``: its text is NOT in the
    paragraph (import treats the document as if the change were rejected), so
    one marker at the removal point holds the verbatim text for the writer to
    restore in place.
    """

    id: str
    kind: Literal["start", "end", "point"]
    # UTF-16 code-unit offset within the paragraph text (see BookmarkMarker).
    offset: int
    # ``"ins"``/``"del"``/``"moveTo"``/``"moveFrom"`` - the OOXML element that
    # carried the marker. ``w:moveFrom`` reuses the ``del`` payload shape but
    # emits ``w:t`` (its runs stay CT_R), not ``w:delText``.
    tag: Literal["ins", "del", "moveTo", "moveFrom"] = "ins"
    # Count of paragraph inlines emitted BEFORE this marker - see BookmarkMarker.
    inline_index: int | None = None
    # Point payload: the removed text, verbatim (point markers only).
    text: str = ""
    # ECMA-376 CT_TrackChange attribution, verbatim from the source element.
    author: str = ""
    date: str | None = None
    # ``w:moveFromRangeStart``/``w:moveToRangeStart`` id of the range this move
    # sits inside. OOXML writes the range
    # markers as SIBLINGS of the move element and pairs them on their own id;
    # several moves may share one range, so the id is carried, not the pair.
    range_id: str | None = None


@dataclass(frozen=True, slots=True)
class IRParaProps:
    """Paragraph formatting decoded from a ``w:pPr`` bag."""

    # w:pStyle reference - recorded raw, resolved by a style resolver.
    style_id: str | None = None
    align: Literal["left", "center", "right", "justify"] | None = None
    space_before_twips: float | None = None
    space_after_twips: float | None = None
    # w:spacing/@w:beforeAutospacing / @w:afterAutospacing - OOXML's
    # "automatic" paragraph spacing; when set, OOXML ignores the explicit
    # w:before/@w:after and computes the spacing itself.
    space_before_auto: bool | None = None
    space_after_auto: bool | None = None
    # Multiplier - only set when line_rule is "auto" (or absent).
    line_height: float | None = None
    # w:lineRule. "auto" pairs with `line_height` (a 240ths multiplier);
    # "exact"/"atLeast" pair with `line_exact_twips` (w:line as a twips
    # height). An explicit "auto" is kept (not just left absent) so it
    # OVERRIDES an inherited fixed rule through the style cascade.
    line_rule: Literal["auto", "exact", "atLeast"] | None = None
    # Fixed line spacing in twips (w:line under line_rule exact/atLeast).
    line_exact_twips: float | None = None
    indent_left_twips: float | None = None
    # w:ind/@w:right|@w:end - right-edge indent.
    indent_right_twips: float | None = None
    # Negative = hanging indent (w:hanging).
    indent_first_line_twips: float | None = None
    # w:keepNext - keep with the following paragraph.
    keep_with_next: bool | None = None
    # w:keepLines - keep all lines of the paragraph together.
    keep_lines_together: bool | None = None
    # w:contextualSpacing - suppress spacing between same-style paragraphs.
    contextual_spacing: bool | None = None
    # w:pPr/w:tabs - raw tab stops (pos in twips; val/leader raw OOXML names).
    tab_stops: tuple[IRTabStop, ...] | None = None
    # w:pPr/w:pPrChange - the format revision this paragraph carries, kept
    # VERBATIM (serialized with entity encoding) rather than decoded: it holds
    # the PREVIOUS pPr, which OOXML writes with only the properties it changed,
    # so decoding it into IRParaProps would mean inventing the rest. This is a
    # round-trip-only field like suppress_auto_hyphens - it changes nothing
    # about layout, but dropping it silently erased a reviewer's formatting
    # history.
    para_change_xml: str | None = None
    # w:page_break_before - this paragraph starts a new page.
    page_break_before: bool | None = None
    # w:outlineLvl - 0-8. Heading styles set it; drives TOC heading detection.
    outline_level: int | None = None
    # w:numPr - list membership. numId "0" / None = explicitly NOT a list
    # (overrides an inherited list from the paragraph style); MISSING = absent.
    list: IRParaListRef | None | MissingType = MISSING
    # w:pPr/w:sectPr - this paragraph ENDS a section. "page" (nextPage/odd/even)
    # implies the following content starts a new page; "continuous" doesn't.
    section_break: Literal["page", "continuous"] | None = None
    # The exact w:sectPr/w:type of the ending section's FOLLOWING section start -
    # "evenPage"/"oddPage" force its first page onto an even/odd page number;
    # "nextColumn" never starts a page - it advances to the next newspaper
    # column (or to the top of the next page when the section is single-column
    # / the break sits in the last column).
    # Absent (or "nextPage") = a plain next-page break.
    section_break_type: (
        Literal["nextPage", "evenPage", "oddPage", "continuous", "nextColumn"] | None
    ) = None
    # The ending section's w:sectPr/w:lnNumType (line numbering), raw OOXML units.
    section_line_numbering: IRLineNumbering | None = None
    # The ending section's page size (twips), when its w:sectPr declares pgSz.
    # A "page" break only forces a new page when this differs from the document's
    # page size - geometry-preserving breaks flow instead of leaving half-empty
    # pages, matching OOXML.
    section_pg_size: IRSectionPgSize | None = None
    # The ending section's margins (twips) - for a SectionPatch when geometry differs.
    section_margin_twips: TwipsBox | None = None
    # The ending section's newspaper columns (count > 1).
    section_columns: IRColumns | None = None
    # The ending section's w:pgNumType w:start (page-number restart).
    section_page_number_start: int | None = None
    # The ending section's w:pgNumType w:fmt (numbering style), verbatim.
    section_page_number_format: str | None = None
    # The ending section carried a bare <w:pgNumType/> that stated nothing.
    section_page_number_set: bool = False
    # The ending section's w:pgMar header/footer band distances (twips).
    section_header_dist_twips: float | None = None
    section_footer_dist_twips: float | None = None
    # The ending section's w:pgMar/@w:gutter (twips) - the binding margin.
    section_gutter_twips: float | None = None
    # The ending section's w:formProt (forms mode, tri-state like IRSection).
    section_form_prot: bool | None = None
    # The ending section's w:textDirection (verbatim OOXML value).
    section_text_direction: str | None = None
    # The ending section's w:vAlign (verbatim OOXML value: "center", "both",
    # "bottom"; absent = "top").
    section_valign: str | None = None
    # The ending section's w:pgBorders (raw, mapped downstream).
    section_pg_borders: IRPageBorders | None = None
    # The ending section's w:docGrid (the document grid), raw OOXML units.
    section_doc_grid: IRDocGrid | None = None
    # w:sectPr/w:footnotePr - footnote config, verbatim (note-number format,
    # start, restart, position). None when the source sectPr had none.
    section_footnote_pr_xml: str | None = None
    # The ending section's w:endnotePr - same treatment for endnotes.
    section_endnote_pr_xml: str | None = None
    # w:sectPr children we do not model but refuse to drop: verbatim subtrees
    # in source order (bidi, rtlGutter, noEndnote, chapStyle, chapSep,
    # paperSrc, printerSettings, and a w:docGrid whose w:type is not one of
    # the ST_DocGrid spellings). The writer re-emits them.
    section_extra_xml: tuple[str, ...] = ()
    # The ending section's sectPr declares its own header/footer references.
    section_has_bands: bool | None = None
    section_header_refs: BandRefs | None = None
    section_footer_refs: BandRefs | None = None
    section_title_pg: bool | None = None
    # w:pPr/w:rPr - the paragraph MARK's run formatting. OOXML styles empty
    # paragraphs (and the ¶ itself) with this; used for empty-run styling.
    mark_run_props: IRRunProps | None = None
    # w:bidi - paragraph base direction is RTL.
    direction: Literal["ltr", "rtl"] | None = None
    # w:pPr/w:pBdr - paragraph border edges (raw, mapped downstream).
    borders: IRParaBorders | None = None
    # A w:pBdr element is present - even if it declares no drawable edge (empty
    # or all-nil), the paragraph EXPLICITLY declares its borders ("no box"),
    # which clears a border box an inherited paragraph style provides.
    # Mirrors IRTableCell/IRTable.borders_specified.
    borders_specified: bool | None = None
    # string when the element carries a real fill, None when the element is
    # PRESENT but empty (OOXML's "Shading → No Color": an explicit override that
    # CLEARS shading inherited from a named style), and MISSING when there's no
    # w:shd at all (inherit from the cascade). The None flows through
    # merge_props and so overrides an inherited fill, unlike an absent prop.
    shd: str | None | MissingType = MISSING
    # w:widowControl - widow/orphan control (OOXML default ON; explicit "0" = off).
    widow_control: bool | None = None
    # w:suppressLineNumbers - exclude this paragraph from line numbering.
    suppress_line_numbers: bool | None = None
    # w:textAlignment - vertical line alignment (top/center/bottom/baseline).
    text_alignment: Literal["top", "center", "bottom", "baseline"] | None = None
    # w:mirrorIndents - symmetric indents under mirrored section margins.
    mirror_indents: bool | None = None
    # w:adjustRightInd - auto-adjust the right indent to the document grid.
    adjust_right_ind: bool | None = None
    # w:snapToGrid - snap glyphs to the document grid (OOXML default ON; explicit "0" = off).
    snap_to_grid: bool | None = None
    # w:suppressAutoHyphens - disable automatic hyphenation.
    suppress_auto_hyphens: bool | None = None
    # w:kinsoku - East-Asian line-break (kinsoku shori) on/off toggle (OOXML default ON).
    kinsoku: bool | None = None
    # w:overflowPunct - allow punctuation to hang past the margin (OOXML default ON).
    overflow_punct: bool | None = None
    # w:wordWrap - allow mid-word Latin breaks (OOXML default ON; explicit "0" = break anywhere).
    word_wrap: bool | None = None
    # w:topLinePunct - compress punctuation at line start (East-Asian).
    top_line_punct: bool | None = None
    # w:autoSpaceDE - auto-space between East-Asian and Latin text (OOXML default ON).
    auto_space_de: bool | None = None
    # w:autoSpaceDN - auto-space between East-Asian text and numbers (OOXML default ON).
    auto_space_dn: bool | None = None


@dataclass(frozen=True, slots=True)
class IRParagraph:
    """A paragraph block with its properties and inline content."""

    props: IRParaProps
    inlines: tuple[IRInline, ...]
    kind: Literal["paragraph"] = "paragraph"
    # w:bookmarkStart names anchored in this paragraph (TOC/cross-ref heuristics).
    bookmarks: tuple[str, ...] | None = None
    # Start/end markers with offsets - resolved downstream.
    bookmark_markers: tuple[BookmarkMarker, ...] | None = None
    # w:commentRangeStart/End markers with offsets - resolved downstream.
    comment_markers: tuple[CommentMarker, ...] | None = None
    # w:ins / w:del markers with offsets - resolved downstream.
    revision_markers: tuple[RevisionMarker, ...] | None = None
    # Custom-field result membership.
    field_id: str | None = None
    # Block-level content-control ancestry (outer→inner).
    sdt_path: tuple[str, ...] | None = None
    # Set when this paragraph holds a `TOC` field - its verbatim instrText. Lets
    # a headless renderer anchor a freshly-built TOC at this exact block instead
    # of fragile ordinal counting.
    toc_field: str | None = None
    # w14:paraId / w14:textId - OOXML's persistent paragraph ids, preserved
    # verbatim.
    para_id: str | None = None
    text_id: str | None = None
    # A paragraph that ended up empty because its whole content was field
    # instruction code (begin..separate with no result text). Layout skips
    # these so the field's own code paragraphs take no line.
    mark_hidden: bool | None = None
