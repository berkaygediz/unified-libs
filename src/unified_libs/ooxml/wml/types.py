# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Intermediate records shared by the WordprocessingML reader and writer.

The records live in cohesive internal submodules; this module re-exports the
complete public type surface.
"""

from __future__ import annotations

from ._common import (
    BandRefs,
    IRAnchorFloat,
    IRColumnEntry,
    IRColumns,
    IRCrop,
    IRDocGrid,
    IREastAsianLayout,
    IRLang,
    IRLineNumbering,
    IRPageBorderEdge,
    IRPageBorders,
    IRParaBorders,
    IRParaListRef,
    IRPreferredWidth,
    IRPreferredWidthAbs,
    IRPreferredWidthPct,
    IRRawBorder,
    IRSectionPgSize,
    IRSymbol,
    IRTabStop,
    IRWatermark,
)
from ._document import (
    IRBlock,
    IRDocument,
    IRMath,
    IRSection,
)
from ._inline import (
    IRInline,
    IRInlineBreak,
    IRInlineImage,
    IRInlineMath,
    IRInlinePict,
    IRInlineRuby,
    IRInlineRun,
)
from ._numbering_types import (
    IRListDefinition,
    IRListLevel,
)
from ._paragraph import (
    BookmarkMarker,
    CommentMarker,
    IRParagraph,
    IRParaProps,
    RevisionMarker,
)
from ._run import (
    IRRunProps,
    IRSdtListItem,
    IRSdtProps,
    IRSdtStateSymbol,
)
from ._shapes import (
    IRInlineShape,
    IRShapeChild,
    IRShapeFill,
    IRShapeFillNone,
    IRShapeFillSolid,
    IRShapeGroup,
    IRShapeStroke,
    IRShapeStrokeNone,
    IRShapeStrokeSolid,
)
from ._table import (
    IRBorders,
    IRCellMargin,
    IRTable,
    IRTableCell,
    IRTableFloat,
    IRTableLook,
    IRTableRow,
    IRTableRowProps,
)

__all__ = [
    "BandRefs",
    "BookmarkMarker",
    "CommentMarker",
    "IRAnchorFloat",
    "IRBlock",
    "IRBorders",
    "IRCellMargin",
    "IRColumnEntry",
    "IRColumns",
    "IRCrop",
    "IRDocGrid",
    "IRDocument",
    "IREastAsianLayout",
    "IRInline",
    "IRInlineBreak",
    "IRInlineImage",
    "IRInlineMath",
    "IRInlinePict",
    "IRInlineRuby",
    "IRInlineRun",
    "IRInlineShape",
    "IRLang",
    "IRLineNumbering",
    "IRListDefinition",
    "IRListLevel",
    "IRMath",
    "IRPageBorderEdge",
    "IRPageBorders",
    "IRParaBorders",
    "IRParaListRef",
    "IRParaProps",
    "IRParagraph",
    "IRPreferredWidth",
    "IRPreferredWidthAbs",
    "IRPreferredWidthPct",
    "IRRawBorder",
    "IRRunProps",
    "IRSdtListItem",
    "IRSdtProps",
    "IRSdtStateSymbol",
    "IRSection",
    "IRSectionPgSize",
    "IRShapeChild",
    "IRShapeFill",
    "IRShapeFillNone",
    "IRShapeFillSolid",
    "IRShapeGroup",
    "IRShapeStroke",
    "IRShapeStrokeNone",
    "IRShapeStrokeSolid",
    "IRSymbol",
    "IRTabStop",
    "IRTable",
    "IRTableCell",
    "IRTableFloat",
    "IRTableLook",
    "IRTableRow",
    "IRTableRowProps",
    "IRWatermark",
    "RevisionMarker",
]
