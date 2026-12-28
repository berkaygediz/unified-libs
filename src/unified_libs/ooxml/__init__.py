# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""unified-libs OOXML helpers: units, schema order, themes, font embedding,
shared sentinels/geometry, and the WordprocessingML IR and decoders.

The package has documented one-way dependencies on :mod:`unified_libs.xml` for
node helpers and parsing, :mod:`unified_libs.odttf` for font obfuscation, and
:mod:`unified_libs.math` for math records. Re-exports are loaded lazily so
importing a lightweight helper such as :mod:`unified_libs.ooxml.units` does
not eagerly pull those dependency trees or the WordprocessingML subpackage.
"""

from __future__ import annotations

from importlib import import_module
from typing import Any

# Root-owned helpers are re-exported from sibling modules directly under the
# package; the WordprocessingML names remain available through ``__getattr__``
# for backwards-compatible ``from unified_libs.ooxml import <wml name>`` use.
_ROOT_MODULE_EXPORTS: dict[str, tuple[str, ...]] = {
    "charts": (
        "DEFAULT_CHART_PALETTE",
        "ChartAxis",
        "ChartKind",
        "ChartSeries",
        "ChartSpec",
        "LegendPosition",
        "parse_chart_xml",
    ),
    "chart_writer": (
        "ChartPayload",
        "build_embedded_chart_xlsx",
        "emit_chart_xml",
        "parse_chartex_xml",
        "parse_embedded_chart_xlsx",
        "update_chart_spec_from_xlsx",
    ),
    "diagrams": (
        "DEFAULT_DIAGRAM_PALETTE",
        "DiagramLayoutKind",
        "DiagramNode",
        "DiagramPayload",
        "DiagramSpec",
        "emit_diagram_parts",
        "parse_diagram_data_xml",
    ),
    "export_units": (
        "multiplier_to_line",
        "px_to_eighth_points",
        "px_to_emu",
        "px_to_half_points",
        "px_to_points",
        "px_to_twips",
    ),
    "font_embedding": (
        "ODTTF_CONTENT_TYPE",
        "EmbeddedFace",
        "EmbeddingParts",
        "build_embedding",
        "font_table_xml",
    ),
    "missing": (
        "MISSING",
        "MissingType",
        "is_missing",
    ),
    "schema_order": (
        "PPR_ORDER",
        "RPR_ORDER",
        "SECTPR_ORDER",
        "TCPR_ORDER",
        "order_children",
        "tag_of",
    ),
    "shapes": (
        "PathClose",
        "PathCubicBezierTo",
        "PathLineTo",
        "PathMoveTo",
        "ShapePath",
        "ShapePathSegment",
    ),
    "symbol_fonts": (
        "SYMBOL_FONT_NAMES",
        "decode_symbol_codepoint",
        "decode_symbol_text",
        "is_symbol_font",
    ),
    "theme": (
        "EMPTY_THEME",
        "Theme",
        "apply_tint_shade",
        "outline_width_emu",
        "parse_theme_xml",
        "theme_color",
        "theme_font",
    ),
    "units": (
        "TwipsBox",
        "emu_to_px",
        "half_points_to_px",
        "line_auto_to_multiplier",
        "margin_twips_to_px",
        "round2",
        "round4",
        "twips_to_px",
    ),
}

_EXPORTS: dict[str, str] = {
    name: module
    for module, names in _ROOT_MODULE_EXPORTS.items()
    for name in names
}

_SUBMODULES: frozenset[str] = frozenset(
    {*_ROOT_MODULE_EXPORTS, "wml"}
)

_WML_EXPORTS: frozenset[str] = frozenset(
    {
        "EDGES",
        "EMPTY_NUMBERING",
        "EMPTY_STYLES",
        "JC_MAP",
        "BandRefs",
        "BookmarkMarker",
        "BorderSources",
        "CellPosition",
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
        "IRTable",
        "IRTableCell",
        "IRTableFloat",
        "IRTableLook",
        "IRTableRow",
        "IRTableRowProps",
        "IRTabStop",
        "IRWatermark",
        "NumberingData",
        "ResolvedTableStyle",
        "RevisionMarker",
        "StyleDef",
        "StyleResolver",
        "StylesData",
        "TblCondDef",
        "WmlXmlError",
        "create_style_resolver",
        "decode_borders",
        "decode_doc_grid",
        "decode_line_numbering",
        "decode_para_props",
        "decode_run_props",
        "decode_shd_fill",
        "merge_borders",
        "merge_props",
        "merge_run",
        "parse_level",
        "parse_levels",
        "parse_numbering_xml",
        "parse_styles_xml",
        "parse_wml_xml",
        "resolve_table_style",
    }
)

__all__ = sorted(_EXPORTS)


def __getattr__(name: str) -> Any:
    """Lazily resolve a re-exported helper on first attribute access."""
    module = _EXPORTS.get(name)
    if module is None:
        if name in _SUBMODULES:
            value = import_module(f".{name}", __name__)
            globals()[name] = value
            return value
        if name not in _WML_EXPORTS:
            raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
        module = "wml"
    value = getattr(import_module(f".{module}", __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    """Return module globals plus lazy export and submodule names."""
    return sorted(
        set(globals()) | set(__all__) | _WML_EXPORTS | set(_SUBMODULES)
    )
