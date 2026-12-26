# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Merge WordprocessingML run and paragraph property layers for styles."""

from __future__ import annotations

from dataclasses import fields, replace
from typing import Any

from ..missing import MISSING
from .types import IRParaListRef, IRParaProps, IRRunProps

__all__ = [
    "RUN_TOGGLES",
    "_FIELD_CACHE",
    "_defined",
    "_fields_of",
    "_overrides",
    "merge_props",
    "merge_run",
]


#: Boolean run properties toggled by XOR across defaults, paragraph style and
#: character style layers (ECMA-376 §17.7.3).
RUN_TOGGLES: tuple[str, ...] = (
    "bold",
    "italic",
    "strikethrough",
    "vanish",
    "caps",
    "small_caps",
)


def _defined(value: Any, f: Any) -> bool:
    """Return whether a dataclass field value is an explicit override."""
    if f.default is MISSING:
        return value is not MISSING
    if f.default is None:
        return value is not None
    return value != f.default


#: ``dataclasses.fields`` rebuilds its tuple on every call. ``_overrides`` runs
#: ~140k times per document import, so hoist the per-class tuples once.
_FIELD_CACHE: dict[type, tuple[Any, ...]] = {}


def _fields_of(cls: type) -> tuple[Any, ...]:
    """Return the cached dataclass field tuple for ``cls``."""
    got = _FIELD_CACHE.get(cls)
    if got is None:
        got = fields(cls)
        _FIELD_CACHE[cls] = got
    return got


def _overrides(add: IRRunProps | IRParaProps) -> dict[str, Any]:
    """Collect the explicitly defined fields of an override layer."""
    # One getattr per field (the comprehension below read the same attribute
    # twice: once for the guard, once for the value).
    out: dict[str, Any] = {}
    for f in _fields_of(type(add)):
        value = getattr(add, f.name)
        if _defined(value, f):
            out[f.name] = value
    return out


def merge_props(base: IRParaProps, add: IRParaProps) -> IRParaProps:
    """Merge paragraph props, with defined fields of ``add`` overriding ``base``.

    ``w:numPr`` merges partially: a child carrying only a level inherits the
    inherited ``numId``.
    """
    overrides = _overrides(add)
    if not overrides:
        return base
    # w:numPr is the one field that merges PARTIALLY down a basedOn chain: OOXML's
    # heading styles name the number series once on the top style and the level on
    # every derived one. A child that carries only w:ilvl keeps the inherited
    # numId and overrides just the level; a child that names its own numId
    # replaces the whole list (and numId 0 still clears it).
    add_list = add.list
    if (
        "list" in overrides
        and isinstance(add_list, IRParaListRef)
        and not add_list.num_id
        and isinstance(base.list, IRParaListRef)
        and base.list.num_id
    ):
        overrides["list"] = replace(add_list, num_id=base.list.num_id)
    return replace(base, **overrides)


def merge_run(base: IRRunProps, add: IRRunProps) -> IRRunProps:
    """
    Font and color each span two linked fields (concrete + theme ref). A layer
    that specifies either form of the slot replaces the whole slot - otherwise a
    child's concrete font would lose to a grandparent's lingering theme ref.
    """
    overrides = _overrides(add)
    cleared: dict[str, Any] = {}

    def clear_slot(*names: str) -> None:
        for name in names:
            cleared[name] = None

    # Each w:rFonts slot (ascii / hAnsi / cs / eastAsia) cascades independently; a
    # layer that respecifies a slot (concrete or theme ref) replaces just that slot.
    if add.font_ascii is not None or add.font_theme_ascii is not None:
        clear_slot("font_ascii", "font_theme_ascii")
    if add.font_h_ansi is not None or add.font_theme_h_ansi is not None:
        clear_slot("font_h_ansi", "font_theme_h_ansi")
    if add.font_cs is not None or add.font_theme_cs is not None:
        clear_slot("font_cs", "font_theme_cs")
    if add.font_east_asia is not None or add.font_theme_east_asia is not None:
        clear_slot("font_east_asia", "font_theme_east_asia")
    if add.color is not None or add.color_theme is not None:
        # tint/shade belong to the color slot - drop with it
        clear_slot("color", "color_theme", "color_theme_tint", "color_theme_shade")
    # A w:u in `add` re-declares the WHOLE underline (style + color), so a child's
    # bare underline mustn't inherit a grandparent's lingering underline color.
    if (
        add.underline is not None
        or add.underline_style is not None
        or add.underline_color is not None
        or add.underline_color_theme is not None
    ):
        clear_slot("underline_style", "underline_color", "underline_color_theme")
    cleared.update(overrides)
    if not cleared:
        return base
    return replace(base, **cleared)
