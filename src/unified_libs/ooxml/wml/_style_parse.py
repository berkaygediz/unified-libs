# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Parse WordprocessingML style definitions into immutable IR records."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from unified_libs.xml.emitter import stringify_verbatim
from unified_libs.xml.nodes import attr, el, els, root_el, val

from ._values import INT32_MAX, bounded_int
from .borders import decode_borders, decode_shd_fill
from .props import decode_para_props, decode_run_props
from .types import IRBorders, IRParaProps, IRRunProps
from .xmlparse import parse_wml_xml

__all__ = [
    "EMPTY_STYLES",
    "ResolvedTableStyle",
    "StyleDef",
    "StylesData",
    "TblCondDef",
    "parse_styles_xml",
]


@dataclass(frozen=True, slots=True)
class StyleDef:
    """One parsed ``w:style`` definition."""

    id: str
    # "paragraph" | "character" | "table" | "numbering"
    type: str
    r_pr: IRRunProps
    p_pr: IRParaProps
    # w:name - the human-readable name ("Heading 2"); generated documents use
    # opaque numeric styleIds, so the NAME is what the style gallery shows.
    name: str | None = None
    based_on_id: str | None = None
    # w:next - the style a new paragraph takes after this one (e.g. "Heading 1"
    # is followed by "Normal").
    next_style: str | None = None
    # w:link - linked twin styleId for the paragraph/character pair view.
    linked_style: str | None = None
    # w:qFormat - the style belongs in OOXML's Quick Styles gallery. Present
    # (True) only when the file writes the marker; absent otherwise.
    quick: bool | None = None
    # Table styles only: w:tblPr/w:tblBorders.
    tbl_borders: IRBorders | None = None
    tbl_shd: str | None = None
    # Table styles only: each w:tblStylePr conditional band, keyed by its w:type
    # (firstRow, band1Horz, …) - these map 1:1 to the model's TableCond.
    tbl_style_pr: dict[str, TblCondDef] | None = None
    # Table styles only: w:tblStyleRowBandSize / w:tblStyleColBandSize.
    row_band_size: int | None = None
    col_band_size: int | None = None


@dataclass(frozen=True, slots=True)
class TblCondDef:
    """One conditional table-style band (``w:tblStylePr``)."""

    r_pr: IRRunProps
    p_pr: IRParaProps
    borders: IRBorders | None = None
    shd: str | None = None


@dataclass(frozen=True, slots=True)
class ResolvedTableStyle:
    """
    A table style's borders/shd, with its basedOn chain already collapsed.
    """

    borders: IRBorders | None = None
    shd: str | None = None


@dataclass(frozen=True, slots=True)
class StylesData:
    """Parsed styles part: document defaults and style definitions."""

    doc_defaults_run: IRRunProps
    doc_defaults_para: IRParaProps
    styles: dict[str, StyleDef]
    # The w:default="1" paragraph style (usually "Normal") - applies to
    # paragraphs that carry no w:pStyle at all.
    default_para_style_id: str | None = None
    # Verbatim serialized <w:docDefaults> element from the source document;
    # re-emitted byte-for-byte by the writer. None for producers without it.
    doc_defaults_xml: str | None = None
    # Verbatim serialized <w:latentStyles> element from the source document;
    # OOXML fills it on every load/save, and it is never interpreted - so it is
    # kept as bytes, not as data. None for producers without it.
    latent_styles_xml: str | None = None


#: Empty styles part shared as the default for documents without styles.
EMPTY_STYLES = StylesData(
    doc_defaults_run=IRRunProps(), doc_defaults_para=IRParaProps(), styles={}
)


def parse_styles_xml(xml_text: str, warnings: Any) -> StylesData:
    """Parse a ``styles.xml`` part into defaults and style definitions.

    ``warnings`` is accepted for interface compatibility and forwarded to the
    paragraph-props decoder.
    """
    data = StylesData(
        doc_defaults_run=IRRunProps(), doc_defaults_para=IRParaProps(), styles={}
    )
    root = root_el(parse_wml_xml(xml_text, "styles.xml"), "w:styles")
    if root is None:
        return data

    doc_defaults = el(root, "w:docDefaults")
    if doc_defaults is not None:
        try:
            data = replace(data, doc_defaults_xml=stringify_verbatim(doc_defaults))
        except Exception:  # docDefaults capture is cosmetic; never block import over it
            data = replace(data, doc_defaults_xml=None)
        r_pr_default = el(doc_defaults, "w:rPrDefault")
        r_pr = el(r_pr_default, "w:rPr") if r_pr_default is not None else None
        if r_pr is not None:
            data = replace(data, doc_defaults_run=decode_run_props(r_pr))
        p_pr_default = el(doc_defaults, "w:pPrDefault")
        p_pr = el(p_pr_default, "w:pPr") if p_pr_default is not None else None
        if p_pr is not None:
            data = replace(data, doc_defaults_para=decode_para_props(p_pr, warnings))

    latent = el(root, "w:latentStyles")
    if latent is not None:
        try:
            data = replace(data, latent_styles_xml=stringify_verbatim(latent))
        except Exception:  # latentStyles capture is cosmetic; never block import over it
            data = replace(data, latent_styles_xml=None)

    styles: dict[str, StyleDef] = {}
    default_para_style_id: str | None = None
    for style in els(root, "w:style"):
        style_id = attr(style, "w:styleId")
        style_type = attr(style, "w:type")
        if not style_id or not style_type:
            continue
        r_pr_el = el(style, "w:rPr")
        p_pr_el = el(style, "w:pPr")
        kwargs: dict[str, Any] = {
            "id": style_id,
            "type": style_type,
            "r_pr": decode_run_props(r_pr_el) if r_pr_el is not None else IRRunProps(),
            "p_pr": (
                decode_para_props(p_pr_el, warnings) if p_pr_el is not None else IRParaProps()
            ),
        }
        name = val(style, "w:name")
        if name:
            kwargs["name"] = name
        based_on_id = val(style, "w:basedOn")
        if based_on_id:
            kwargs["based_on_id"] = based_on_id
        next_id = val(style, "w:next")
        if next_id:
            kwargs["next_style"] = next_id
        link_id = val(style, "w:link")
        if link_id:
            kwargs["linked_style"] = link_id
        if el(style, "w:qFormat") is not None:
            kwargs["quick"] = True
        if style_type == "table":
            tbl_pr = el(style, "w:tblPr")
            if tbl_pr is not None:
                borders = decode_borders(el(tbl_pr, "w:tblBorders"))
                if borders:
                    kwargs["tbl_borders"] = borders
                shd = decode_shd_fill(el(tbl_pr, "w:shd"))
                if shd:
                    kwargs["tbl_shd"] = shd
                row_band = val(tbl_pr, "w:tblStyleRowBandSize")
                row_n = bounded_int(row_band, 0, INT32_MAX)
                if row_n is not None:
                    kwargs["row_band_size"] = row_n
                col_band = val(tbl_pr, "w:tblStyleColBandSize")
                col_n = bounded_int(col_band, 0, INT32_MAX)
                if col_n is not None:
                    kwargs["col_band_size"] = col_n
            conds: dict[str, TblCondDef] = {}
            for sp in els(style, "w:tblStylePr"):
                cond_type = attr(sp, "w:type")
                if not cond_type:
                    continue
                r_pr_el = el(sp, "w:rPr")
                p_pr_el = el(sp, "w:pPr")
                tc_pr = el(sp, "w:tcPr")
                cond_kwargs: dict[str, Any] = {
                    "r_pr": (
                        decode_run_props(r_pr_el) if r_pr_el is not None else IRRunProps()
                    ),
                    "p_pr": (
                        decode_para_props(p_pr_el, warnings)
                        if p_pr_el is not None
                        else IRParaProps()
                    ),
                }
                if tc_pr is not None:
                    cb = decode_borders(el(tc_pr, "w:tcBorders"))
                    if cb:
                        cond_kwargs["borders"] = cb
                    cs = decode_shd_fill(el(tc_pr, "w:shd"))
                    if cs:
                        cond_kwargs["shd"] = cs
                conds[cond_type] = TblCondDef(**cond_kwargs)
            if conds:
                kwargs["tbl_style_pr"] = conds
        styles[style_id] = StyleDef(**kwargs)
        is_default = attr(style, "w:default")
        if style_type == "paragraph" and is_default in ("1", "true"):
            default_para_style_id = style_id

    data = replace(
        data, styles=styles, default_para_style_id=default_para_style_id
    )
    return data
