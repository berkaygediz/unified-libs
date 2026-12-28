# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""DrawingML shape fill, stroke, group and inline-shape IR records."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from ..shapes import ShapePath
from ._common import IRAnchorFloat

if TYPE_CHECKING:
    from ..chart_writer import ChartPayload
    from ..diagrams import DiagramPayload
    from ._document import IRBlock

__all__ = [
    "IRInlineShape",
    "IRShapeChild",
    "IRShapeFill",
    "IRShapeFillNone",
    "IRShapeFillSolid",
    "IRShapeGroup",
    "IRShapeStroke",
    "IRShapeStrokeNone",
    "IRShapeStrokeSolid",
]


@dataclass(frozen=True, slots=True)
class IRShapeFillSolid:
    """A solid DrawingML shape fill color."""

    color: str


@dataclass(frozen=True, slots=True)
class IRShapeFillNone:
    """An explicit DrawingML no-fill marker."""

    none: Literal[True] = True


IRShapeFill = IRShapeFillSolid | IRShapeFillNone


@dataclass(frozen=True, slots=True)
class IRShapeStrokeSolid:
    """A solid DrawingML shape outline."""

    color: str
    width_pt: float
    # a:ln a:prstDash - raw OOXML name.
    dash: str | None = None


@dataclass(frozen=True, slots=True)
class IRShapeStrokeNone:
    """An explicit DrawingML no-outline marker."""

    none: Literal[True] = True


IRShapeStroke = IRShapeStrokeSolid | IRShapeStrokeNone


@dataclass(frozen=True, slots=True)
class IRShapeGroup:
    """A DrawingML shape group's child coordinate space and member records.

    The coordinate-space fields (``a:chOff`` / ``a:chExt``) are in EMU.
    """

    child_off_x_emu: float
    child_off_y_emu: float
    child_ext_x_emu: float
    child_ext_y_emu: float
    children: tuple[IRShapeChild, ...]


@dataclass(frozen=True, slots=True)
class IRShapeChild:
    """One shape member at its local rect in a group's child coordinate space.

    The member may itself be a nested group.
    """

    # a:off x/y in the child coordinate space (EMU).
    x_emu: float
    y_emu: float
    preset: str
    # a:ext cx/cy in the child coordinate space (EMU).
    width_emu: float | None
    height_emu: float | None
    # a:avLst → a:gd (name → the numeric value of its `val N` formula).
    adjust: dict[str, float] | None = None
    # a:custGeom freeform path (normalized) when this member is a custom shape.
    custom: ShapePath | None = None
    rotation_deg: float | None = None
    fill: IRShapeFill | None = None
    stroke: IRShapeStroke | None = None
    # Verbatim `<a:gradFill>` / `<a:pattFill>` child of a:spPr (capture-only;
    # not rendered yet). Re-emitted in place of a modeled fill by a writer.
    # Mutually exclusive with `fill` - when this is set, `fill` MUST be None.
    fill_extra_xml: str | None = None
    # Verbatim `<a:effectLst>` / `<a:effectDag>` child of a:spPr (capture-only;
    # no effect rendering yet). Re-emitted after a:ln by a writer.
    effect_extra_xml: str | None = None
    # Relationship id of the `<a:blipFill>` picture fill's image part (the
    # `r:embed`/`r:link` on its `a:blip`), when the shape carries one. The raw
    # rId does not survive re-export.
    fill_image_rel_id: str | None = None
    # True only for a plain `<a:stretch><a:fillRect/></a:stretch>` without
    # source-rectangle cropping or tile mode.
    fill_image_stretch: bool = False
    text: tuple[IRBlock, ...] | None = None
    text_vertical_anchor: Literal["t", "ctr", "b"] | None = None
    text_insets_emu: tuple[float | None, float | None, float | None, float | None] | None = None
    # True when wps:bodyPr carries `<a:spAutoFit/>`: the box grows to its text.
    text_auto_fit: bool | None = None
    # True when wps:bodyPr carries wrap='none': the text body never wraps.
    text_wrap_none: bool | None = None
    # Set when this member is itself a nested group.
    group: IRShapeGroup | None = None


@dataclass(frozen=True, slots=True)
class IRInlineShape:
    """A DrawingML preset or custom shape carried in a wordprocessing run.

    Built from ``w:drawing`` → …/wordprocessingShape → ``wps:wsp``. Unknown
    presets are still parsed verbatim.
    """

    # a:prstGeom@prst - the raw preset name (rect/ellipse/roundRect/…). Falls
    # back to "rect" when the shape carries custom geometry (a:custGeom) with
    # no preset.
    preset: str
    kind: Literal["shape"] = "shape"
    # a:avLst → a:gd (name → the numeric value of its `val N` formula).
    adjust: dict[str, float] | None = None
    # a:custGeom → a:pathLst/a:path parsed into a normalized (0-1) path.
    # Absent = a preset geometry.
    custom: ShapePath | None = None
    width_emu: float | None = None
    height_emu: float | None = None
    # a:xfrm@rot in degrees (OOXML stores 60000ths of a degree).
    rotation_deg: float | None = None
    # spPr's direct a:solidFill (color) / a:noFill (none); absent = default.
    fill: IRShapeFill | None = None
    # a:ln: a solid stroke (color + point width, optional a:prstDash) or an
    # explicit no-outline.
    stroke: IRShapeStroke | None = None
    # Verbatim `<a:gradFill>` / `<a:pattFill>` child of a:spPr (capture-only;
    # not rendered yet). Re-emitted in place of a modeled fill by a writer.
    # Mutually exclusive with `fill` - when this is set, `fill` MUST be None.
    fill_extra_xml: str | None = None
    # Verbatim `<a:effectLst>` / `<a:effectDag>` child of a:spPr (capture-only;
    # no effect rendering yet). Re-emitted after a:ln by a writer.
    effect_extra_xml: str | None = None
    # Relationship id of the `<a:blipFill>` picture fill's image part (the
    # `r:embed`/`r:link` on its `a:blip`), when the shape carries one. The raw
    # rId does not survive re-export.
    fill_image_rel_id: str | None = None
    # True only for a plain `<a:stretch><a:fillRect/></a:stretch>` without
    # source-rectangle cropping or tile mode.
    fill_image_stretch: bool = False
    # wps:txbx → w:txbxContent block flow (the text box body) - paragraphs
    # only. Absent = no text box.
    text: tuple[IRBlock, ...] | None = None
    text_vertical_anchor: Literal["t", "ctr", "b"] | None = None
    text_insets_emu: tuple[float | None, float | None, float | None, float | None] | None = None
    # True when wps:bodyPr carries `<a:spAutoFit/>`: the box grows to its text.
    text_auto_fit: bool | None = None
    # True when wps:bodyPr carries wrap='none': the text body never wraps.
    text_wrap_none: bool | None = None
    # wpg:wgp group container - the member drawings in their child coordinate
    # space. Absent = a leaf shape.
    group: IRShapeGroup | None = None
    # True when the shape lives in a wp:anchor (out-of-flow), False for wp:inline.
    anchored: bool | None = None
    # For wp:anchor: square = text wraps around; block = a wrap mode the IR
    # cannot express further (none/topAndBottom).
    anchor_wrap: Literal["square", "block"] | None = None
    # wp:positionH/wp:align when present.
    anchor_align: Literal["left", "right", "center"] | None = None
    # wp:positionV/wp:align (or VML mso-position-vertical:center) when present.
    anchor_valign: Literal["top", "center", "bottom"] | None = None
    anchor_float: IRAnchorFloat | None = None
    # Verbatim `wp:wrap*` child of a `wp:anchor`, when present. Re-emitted
    # verbatim by a writer so wrap sides (wrapText) and polygons
    # (wrapTight/wrapThrough) survive the round trip. None keeps the
    # default emission path.
    wrap_xml: str | None = None
    # wp14:anchorId / wp14:editId on the wp:inline|wp:anchor container - preserved verbatim.
    anchor_id: str | None = None
    edit_id: str | None = None
    alt_text: str | None = None
    chart_payload: ChartPayload | None = None
    diagram_payload: DiagramPayload | None = None
