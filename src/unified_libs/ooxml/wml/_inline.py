# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Inline-level IR records carried inside WordprocessingML paragraphs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from ._common import IRAnchorFloat, IRCrop
from ._run import IRRunProps
from ._shapes import IRInlineShape

if TYPE_CHECKING:
    from unified_libs.math.math_ast import MathRow

__all__ = [
    "IRInline",
    "IRInlineBreak",
    "IRInlineImage",
    "IRInlineMath",
    "IRInlinePict",
    "IRInlineRuby",
    "IRInlineRun",
]


@dataclass(frozen=True, slots=True)
class IRInlineRun:
    """A text run with its decoded run properties."""

    text: str
    props: IRRunProps
    kind: Literal["run"] = "run"
    sdt_path: tuple[str, ...] | None = None
    field_id: str | None = None


@dataclass(frozen=True, slots=True)
class IRInlineRuby:
    """A ``w:ruby`` phonetic annotation subtree kept verbatim.

    ``xml`` is the serialized ``<w:ruby>`` element.
    """

    xml: str
    kind: Literal["ruby"] = "ruby"


@dataclass(frozen=True, slots=True)
class IRInlinePict:
    """A ``w:pict`` VML subtree kept verbatim.

    Used for VML islands such as horizontal rules (``o:hr="t"``). ``xml`` is
    the serialized ``<w:pict>`` element.
    """

    xml: str
    kind: Literal["pict"] = "pict"


@dataclass(frozen=True, slots=True)
class IRInlineMath:
    """An inline equation (``w:p``-level ``m:oMath``).

    ``props`` carries run-like metadata such as hyperlink membership.
    """

    root: MathRow
    kind: Literal["mathInline"] = "mathInline"
    props: IRRunProps | None = None


@dataclass(frozen=True, slots=True)
class IRInlineBreak:
    """A ``w:br`` / ``w:cr`` line, page or column break.

    ``page=True`` for ``w:br w:type="page"`` and ``column=True`` for
    ``w:br w:type="column"``.
    """

    kind: Literal["break"] = "break"
    page: bool | None = None
    column: bool | None = None
    props: IRRunProps | None = None
    sdt_path: tuple[str, ...] | None = None
    field_id: str | None = None


@dataclass(frozen=True, slots=True)
class IRInlineImage:
    """An image referenced by a drawing or pict element in a run."""

    rel_id: str
    anchored: bool
    kind: Literal["image"] = "image"
    drawing_inline: bool = False
    width_emu: float | None = None
    height_emu: float | None = None
    crop: IRCrop | None = None
    # pic spPr a:xfrm@rot in degrees (OOXML stores 60000ths).
    rotation_deg: float | None = None
    # For wp:anchor: square = text wraps around; block = wrap mode the IR
    # cannot express further (none/topAndBottom).
    anchor_wrap: Literal["square", "block"] | None = None
    # wp:positionH/wp:align when present.
    anchor_align: Literal["left", "right", "center"] | None = None
    # wp:positionV/wp:align (or VML mso-position-vertical:center) when present.
    anchor_valign: Literal["top", "center", "bottom"] | None = None
    # wp14:anchorId / wp14:editId on the wp:inline|wp:anchor container - OOXML's
    # persistent drawing ids, preserved verbatim.
    anchor_id: str | None = None
    edit_id: str | None = None
    alt_text: str | None = None
    anchor_float: IRAnchorFloat | None = None
    # Verbatim `wp:wrap*` child of a `wp:anchor`, when present. Re-emitted
    # verbatim by a writer so wrap sides (wrapText) and polygons
    # (wrapTight/wrapThrough) survive the round trip. None keeps the
    # default emission path.
    wrap_xml: str | None = None
    # Relationship to the SVG companion of the fallback blip, in the same part.
    svg_rel_id: str | None = None
    props: IRRunProps | None = None
    sdt_path: tuple[str, ...] | None = None
    field_id: str | None = None


IRInline = (
    IRInlineRun
    | IRInlineMath
    | IRInlineBreak
    | IRInlineImage
    | IRInlineShape
    | IRInlineRuby
    | IRInlinePict
)
