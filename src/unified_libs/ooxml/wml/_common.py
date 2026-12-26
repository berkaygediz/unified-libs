# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Shared leaf records used across WordprocessingML IR types."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

__all__ = [
    "BandRefs",
    "IRAnchorFloat",
    "IRColumnEntry",
    "IRColumns",
    "IRCrop",
    "IRDocGrid",
    "IREastAsianLayout",
    "IRLang",
    "IRLineNumbering",
    "IRPageBorderEdge",
    "IRPageBorders",
    "IRParaBorders",
    "IRParaListRef",
    "IRPreferredWidth",
    "IRPreferredWidthAbs",
    "IRPreferredWidthPct",
    "IRRawBorder",
    "IRSectionPgSize",
    "IRSymbol",
    "IRTabStop",
    "IRWatermark",
]


@dataclass(frozen=True, slots=True)
class IRLang:
    """Proofing-language selection from ``w:lang``."""

    val: str | None = None
    east_asia: str | None = None
    bidi: str | None = None


@dataclass(frozen=True, slots=True)
class IREastAsianLayout:
    """East-Asian run typography from ``w:eastAsianLayout``.

    Every field is ``None`` when the source does not state it.
    """

    id: int | None = None
    combine: bool | None = None
    combine_brackets: str | None = None
    vert: bool | None = None
    vert_compress: bool | None = None


@dataclass(frozen=True, slots=True)
class IRSymbol:
    """A symbol-font glyph from ``w:sym`` (font name and code point)."""

    font: str
    char: str


@dataclass(frozen=True, slots=True)
class IRRawBorder:
    """One raw border edge from a WordprocessingML border element."""

    # w:val - "single", "double", "dashed", "nil"/"none", …
    val: str
    # w:sz - eighths of a point.
    size_eighth_pt: float | None = None
    # w:color - hex without '#', or "auto".
    color: str | None = None
    # w:space - points of clearance between a paragraph border and the text
    # (w:pBdr only; no other border source carries the attribute).
    space_pt: float | None = None


@dataclass(frozen=True, slots=True)
class IRCrop:
    """``a:srcRect`` crop insets as 0..1 fractions of the source image.

    OOXML stores 1/1000 of a percent; decoders normalize to a fraction.
    """

    left: float
    top: float
    right: float
    bottom: float


@dataclass(frozen=True, slots=True)
class IRAnchorFloat:
    """Absolute anchor placement for ``wrapNone`` floating drawings.

    The drawing sits behind or in front of text with no flow height or text
    reflow. EMU offsets stay in OOXML units.
    """

    behind: bool
    offset_x_emu: float
    offset_y_emu: float
    rel_from_h: Literal["page", "margin", "column", "leftMargin", "rightMargin", "character"]
    rel_from_v: Literal["page", "margin", "paragraph", "line", "topMargin", "bottomMargin"]
    decorative: bool | None = None
    # wp:anchor @relativeHeight - stacking order within the layer.
    z: int | None = None


@dataclass(frozen=True, slots=True)
class IRWatermark:
    """VML text watermark detected in a header part.

    A VML ``v:textpath`` shape carried by a header ``w:pict`` run, captured
    out of the block stream because it applies behind the page.
    """

    # v:textpath@string - the watermark's text (never blank when detected).
    text: str
    # v:textpath style font-family, or OOXML's default body font.
    font: str = "Calibri"
    # The shape's fillcolor, normalized to ``#RRGGBB``.
    color_hex: str = "#C0C0C0"
    # The shape is turned (rotation != 0) -> drawn corner-to-corner.
    diagonal: bool = True
    # v:fill has opacity < 1 -> drawn semitransparent.
    semitransparent: bool = True


@dataclass(frozen=True, slots=True)
class IRTabStop:
    """One custom tab stop from ``w:pPr/w:tabs``."""

    pos_twips: float
    # val/leader are raw OOXML names.
    val: str | None = None
    leader: str | None = None


@dataclass(frozen=True, slots=True)
class IRParaListRef:
    """Paragraph list membership from ``w:numPr``."""

    num_id: str
    level: int
    # ``w:numberingChange``: the list marker BEFORE a tracked renumbering,
    # kept as a verbatim XML subtree - same rule as para_change_xml.
    numbering_change_xml: str | None = None


@dataclass(frozen=True, slots=True)
class IRColumnEntry:
    """Explicit width and spacing for one newspaper column, in twips."""

    w_twips: float
    space_twips: float


@dataclass(frozen=True, slots=True)
class IRColumns:
    """Newspaper column settings from ``w:cols``."""

    # Only count > 1 is meaningful.
    count: int
    space_twips: float | None = None
    # A separator line.
    sep: bool | None = None
    # Explicit per-column widths (w:equalWidth="0").
    cols: tuple[IRColumnEntry, ...] | None = None


@dataclass(frozen=True, slots=True)
class IRSectionPgSize:
    """Page dimensions from ``w:pgSz`` in twips."""

    w: float
    h: float


@dataclass(frozen=True, slots=True)
class IRLineNumbering:
    """Line numbering from ``w:lnNumType``.

    ``count_by`` and ``start`` are plain counts, ``distance`` is twips and
    ``restart`` is the raw OOXML enum.
    """

    count_by: int | None = None
    start: int | None = None
    restart: Literal["continuous", "newPage", "newSection"] | None = None
    distance_twips: float | None = None


@dataclass(frozen=True, slots=True)
class IRDocGrid:
    """The section's ``w:docGrid`` (the document/character grid).

    ``type`` is the ST_DocGrid enumeration: ``default`` (the file states a
    grid element but no grid), ``lines`` (line pitch only), ``linesAndChars``
    (line pitch plus character spacing) and ``snapToGrid`` (East-Asian
    snap-to-grid document). ``line_pitch_twips`` (``w:linePitch``) and
    ``char_space_twips`` (``w:charSpace``) stay in twips so the values a
    file carries round-trip without unit loss. ``present`` encodes that the
    element existed: a bare ``<w:docGrid/>`` states nothing yet still belongs
    to the file.
    """

    type: Literal["default", "lines", "linesAndChars", "snapToGrid"] = "default"
    line_pitch_twips: float | None = None
    char_space_twips: float | None = None
    present: bool = True


@dataclass(frozen=True, slots=True)
class IRPageBorderEdge:
    """One page-border edge: ``w:sz`` in eighth-points and ``w:space`` in points."""

    style: str
    sz: float | None = None
    space: float | None = None
    color: str | None = None


@dataclass(frozen=True, slots=True)
class IRPageBorders:
    """Page border box from ``w:sectPr/w:pgBorders``."""

    top: IRPageBorderEdge | None = None
    right: IRPageBorderEdge | None = None
    bottom: IRPageBorderEdge | None = None
    left: IRPageBorderEdge | None = None
    offset_from: Literal["page", "text"] | None = None


@dataclass(frozen=True, slots=True)
class IRParaBorders:
    """Paragraph border edges from ``w:pBdr``.

    Mirrors IRBorders but carries the inter-paragraph ``between`` edge instead
    of the table inside edges.
    """

    top: IRRawBorder | None = None
    left: IRRawBorder | None = None
    bottom: IRRawBorder | None = None
    right: IRRawBorder | None = None
    between: IRRawBorder | None = None


@dataclass(frozen=True, slots=True)
class BandRefs:
    """Header or footer relationship references by band type."""

    default: str | None = None
    first: str | None = None
    even: str | None = None


@dataclass(frozen=True, slots=True)
class IRPreferredWidthAbs:
    """Absolute preferred width in twips."""

    twips: float
    type: Literal["abs"] = "abs"


@dataclass(frozen=True, slots=True)
class IRPreferredWidthPct:
    """Relative preferred width as a 0..1 fraction of the table width."""

    # 0..1 fraction of the table width (w:w is fiftieths of a percent).
    frac: float
    type: Literal["pct"] = "pct"


IRPreferredWidth = IRPreferredWidthAbs | IRPreferredWidthPct
