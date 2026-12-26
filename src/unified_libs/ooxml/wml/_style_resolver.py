# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Resolve effective WordprocessingML style properties across the cascade."""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any, Protocol

from ..theme import Theme, apply_tint_shade, theme_color, theme_font
from ._style_merge import RUN_TOGGLES, merge_props, merge_run
from ._style_parse import ResolvedTableStyle, StyleDef, StylesData
from .borders import merge_borders
from .types import IRBorders, IRParaProps, IRRunProps

__all__ = [
    "StyleResolver",
    "_LAYER_CACHE_MAX",
    "_MAX_CHAIN_DEPTH",
    "_PARA_RESULT_CACHE_MAX",
    "_RUN_RESULT_CACHE_MAX",
    "_StyleResolver",
    "_chain_of",
    "_is_heading_label",
    "_translate_theme",
    "create_style_resolver",
    "resolve_table_style",
]


#: Maximum number of basedOn ancestors walked for one style. Corrupt or
#: adversarial files cannot create an unbounded resolution walk.
_MAX_CHAIN_DEPTH = 256


def _chain_of(data: StylesData, style_id: str) -> list[StyleDef]:
    """
    Cycle-guarded (corrupt files exist): a style already seen stops the walk.

    The chain is collected leaf→root iteratively and reversed once (root first)
    instead of inserting at the front, and its depth is capped.
    """
    chain: list[StyleDef] = []
    seen: set[str] = set()
    cur = data.styles.get(style_id)
    while (
        cur is not None
        and cur.id not in seen
        and len(chain) < _MAX_CHAIN_DEPTH
    ):
        seen.add(cur.id)
        chain.append(cur)
        cur = data.styles.get(cur.based_on_id) if cur.based_on_id else None
    chain.reverse()
    return chain


def resolve_table_style(data: StylesData, style_id: str) -> ResolvedTableStyle:
    """
    Collapse a table style's basedOn chain into one borders/shd spec
    (root → leaf, child overriding per edge). Cycle-guarded.
    """
    borders: IRBorders | None = None
    shd: str | None = None
    for d in _chain_of(data, style_id):
        borders = merge_borders(borders, d.tbl_borders)
        if d.tbl_shd is not None:
            shd = d.tbl_shd
    return ResolvedTableStyle(borders=borders, shd=shd)


# ---------------------------------------------------------------------------
# Resolver


class StyleResolver(Protocol):
    """Effective-property resolver over document defaults, styles and direct formatting."""

    def run(self, p_style_id: str | None, direct: IRRunProps) -> IRRunProps:
        """Effective run props: cascade + direct formatting, theme refs translated."""
        ...

    def para(self, direct: IRParaProps) -> IRParaProps:
        """Effective paragraph props: cascade + direct formatting."""
        ...

    def para_in_cell(
        self, direct: IRParaProps, table_style_id: str | None = None
    ) -> IRParaProps:
        """Effective paragraph props for text inside a table cell."""
        ...

    def is_heading(self, p_style_id: str | None) -> bool:
        """True when this style (or a basedOn ancestor) is a built-in heading - its
        w:name is "Heading 1".."Heading 9". Would decide whether a section break
        starts a real new (heading-led) section, which page-breaks, vs flows."""
        ...


_HEADING_RE = re.compile(r"(^|\s)heading(\s|\d|\Z)", re.I)


def _is_heading_label(s: str | None) -> bool:
    """
    "heading" as a whole word, or immediately before a level digit - matches
    "Heading 1" / "Heading1" (name or styleId) and named variants like "TOC
    Heading Custom" (the TOC's own title style), but NOT "toc 1" (the entry
    style) or "Subheading". OOXML's built-in headings use either name or id;
    generated docs keep the human name on an opaque numeric id.
    """
    if s is None:
        return False
    return _HEADING_RE.search(s) is not None


# Caps for the _StyleResolver.run()/para() result memos - bounded so a
# pathological document cannot grow the resolver without limit. Measured
# distinct-pair counts on a 19k-paragraph corpus are 3,165 / 841, so both
# stay well under these caps and never clear in practice.
_RUN_RESULT_CACHE_MAX = 8192
_PARA_RESULT_CACHE_MAX = 4096
_LAYER_CACHE_MAX = 4096


class _StyleResolver:
    """Concrete :class:`StyleResolver` with bounded result memoization."""

    def __init__(self, data: StylesData, theme: Theme) -> None:
        self._data = data
        self._theme = theme
        # basedOn chains resolved root→leaf with override semantics, memoized per style.
        self._chain_run_cache: dict[str, IRRunProps] = {}
        self._chain_para_cache: dict[str, IRParaProps] = {}
        # Style-layer run props (no direct formatting) memoized by
        # (pStyle, rStyle) - a 70-page document reuses a handful of combinations
        # thousands of times.
        self._layer_cache: dict[tuple[str | None, str | None], IRRunProps] = {}
        # run()/para() are pure functions of their arguments against the fixed
        # docDefaults + theme, and the corpus repeats those argument pairs ~30x
        # (measured on schema sample: 101,140 run() calls collapse to 3,165 distinct
        # (styleId, props) pairs, 19,330 para() calls to 841 distinct props).
        # IRRunProps/IRParaProps are frozen+slots, so they are safe keys.
        self._run_result_cache: dict[tuple[str | None, IRRunProps], IRRunProps] = {}
        self._para_result_cache: dict[IRParaProps, IRParaProps] = {}

    # --- memoized chain merges ------------------------------------------------

    def _chain_run(self, style_id: str) -> IRRunProps:
        """Effective run properties of one basedOn chain (memoized)."""
        out = self._chain_run_cache.get(style_id)
        if out is None:
            out = IRRunProps()
            for d in _chain_of(self._data, style_id):
                out = merge_run(out, d.r_pr)
            self._chain_run_cache[style_id] = out
        return out

    def _chain_para(self, style_id: str) -> IRParaProps:
        """Effective paragraph properties of one basedOn chain (memoized)."""
        out = self._chain_para_cache.get(style_id)
        if out is None:
            out = IRParaProps()
            for d in _chain_of(self._data, style_id):
                out = merge_props(out, d.p_pr)
            self._chain_para_cache[style_id] = out
        return out

    def _style_layer_run(
        self, p_style_id: str | None, r_style_id: str | None
    ) -> IRRunProps:
        """Document defaults + paragraph style + character style run layer."""
        key = (p_style_id, r_style_id)
        cached = self._layer_cache.get(key)
        if cached is not None:
            return cached

        data = self._data
        p = self._chain_run(p_style_id) if p_style_id else IRRunProps()
        r = self._chain_run(r_style_id) if r_style_id else IRRunProps()
        out = merge_run(merge_run(data.doc_defaults_run, p), r)

        # Toggles: XOR across levels, overriding what the plain merge produced.
        # Collect updates and apply them with dataclasses.replace.
        updates: dict[str, Any] = {}
        for t in RUN_TOGGLES:
            d_v = getattr(data.doc_defaults_run, t)
            p_v = getattr(p, t)
            r_v = getattr(r, t)
            if d_v is None and p_v is None and r_v is None:
                continue
            base = False if d_v is None else d_v
            updates[t] = (base != (p_v is True)) != (r_v is True)
        if updates:
            out = replace(out, **updates)
        if len(self._layer_cache) >= _LAYER_CACHE_MAX:
            self._layer_cache.clear()
        self._layer_cache[key] = out
        return out

    # --- StyleResolver --------------------------------------------------------

    def run(self, p_style_id: str | None, direct: IRRunProps) -> IRRunProps:
        """Effective run props: cascade + direct formatting, theme refs translated."""
        cache = self._run_result_cache
        key = (p_style_id, direct)
        try:
            return cache[key]  # 96.9% hit rate measured - keep this path cheapest
        except KeyError:
            pass
        effective_pid = (
            p_style_id if p_style_id is not None else self._data.default_para_style_id
        )
        layer = self._style_layer_run(effective_pid, direct.style_id)
        # Direct formatting is absolute - toggles included (§17.7.3 exempts it from XOR).
        out = _translate_theme(merge_run(layer, direct), self._theme)
        if len(cache) >= _RUN_RESULT_CACHE_MAX:
            cache.clear()
        cache[key] = out
        return out

    def para(self, direct: IRParaProps) -> IRParaProps:
        """Effective paragraph props: cascade + direct formatting."""
        cache = self._para_result_cache
        try:
            return cache[direct]  # 95.6% hit rate measured
        except KeyError:
            pass
        data = self._data
        pid = (
            direct.style_id
            if direct.style_id is not None
            else data.default_para_style_id
        )
        chain = self._chain_para(pid) if pid else IRParaProps()
        eff = merge_props(merge_props(data.doc_defaults_para, chain), direct)
        # named_style in the model should reflect the document's own reference.
        out = replace(eff, style_id=direct.style_id if direct.style_id else None)
        if len(cache) >= _PARA_RESULT_CACHE_MAX:
            cache.clear()
        cache[direct] = out
        return out

    def para_in_cell(
        self, direct: IRParaProps, table_style_id: str | None = None
    ) -> IRParaProps:
        """Resolve cell paragraphs with the table style's cell-specific defaults."""
        eff = self.para(direct)
        data = self._data
        table = IRParaProps()
        whole_table = IRParaProps()
        if table_style_id:
            for definition in _chain_of(data, table_style_id):
                if definition.type == "table":
                    table = merge_props(table, definition.p_pr)
                    conditional = (definition.tbl_style_pr or {}).get("wholeTable")
                    if conditional is not None:
                        whole_table = merge_props(whole_table, conditional.p_pr)
        pid = (
            direct.style_id
            if direct.style_id is not None
            else data.default_para_style_id
        )
        chain = self._chain_para(pid) if pid else IRParaProps()
        resolved = merge_props(
            merge_props(data.doc_defaults_para, table),
            chain,
        )
        # OOXML's wholeTable paragraph indent/alignment replaces the Normal
        # paragraph defaults in cells. Keep the established line-spacing
        # precedence (paragraph style over table style), then let direct pPr
        # override both layers.
        table_overrides: dict[str, Any] = {}
        if whole_table.align is not None:
            table_overrides["align"] = whole_table.align
        if whole_table.indent_first_line_twips is not None:
            table_overrides["indent_first_line_twips"] = (
                whole_table.indent_first_line_twips
            )
        if table_overrides:
            resolved = replace(resolved, **table_overrides)
        resolved = merge_props(resolved, direct)
        return replace(resolved, style_id=eff.style_id)

    def is_heading(self, p_style_id: str | None) -> bool:
        """True when the style or a basedOn ancestor is a built-in heading."""
        if not p_style_id:
            return False
        return any(
            _is_heading_label(d.name) or _is_heading_label(d.id)
            for d in _chain_of(self._data, p_style_id)
        )


def create_style_resolver(data: StylesData, theme: Theme) -> StyleResolver:
    """Create a resolver over parsed style data and theme mappings."""
    return _StyleResolver(data, theme)


def _translate_theme(props: IRRunProps, theme: Theme) -> IRRunProps:
    """Resolve theme font/color references to concrete values."""
    updates: dict[str, Any] = {}
    if not props.font_ascii and props.font_theme_ascii:
        font = theme_font(theme, props.font_theme_ascii)
        if font:
            updates["font_ascii"] = font
    if not props.font_h_ansi and props.font_theme_h_ansi:
        font = theme_font(theme, props.font_theme_h_ansi)
        if font:
            updates["font_h_ansi"] = font
    if not props.font_cs and props.font_theme_cs:
        font = theme_font(theme, props.font_theme_cs)
        if font:
            updates["font_cs"] = font
    if not props.font_east_asia and props.font_theme_east_asia:
        font = theme_font(theme, props.font_theme_east_asia)
        if font:
            updates["font_east_asia"] = font
    if (props.color is None or props.color == "auto") and props.color_theme:
        base = theme_color(theme, props.color_theme)
        # Apply w:themeTint / w:themeShade so a tinted/shaded theme color resolves to
        # its actual shade, not the flat base hex.
        if base:
            updates["color"] = apply_tint_shade(
                base, props.color_theme_tint, props.color_theme_shade
            )
    if (
        props.underline_color is None or props.underline_color == "auto"
    ) and props.underline_color_theme:
        color = theme_color(theme, props.underline_color_theme)
        if color:
            updates["underline_color"] = color
    if not updates:
        return props
    return replace(props, **updates)
