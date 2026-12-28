# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-stdlib OOXML DrawingML diagram model, parser, and 5-part writer."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal
from xml.sax.saxutils import escape

from unified_libs.xml.fastparse import parse_with_expat
from unified_libs.xml.model import XmlNode
from unified_libs.xml.nodes import attr, el, els, find_deep, root_el


def _deep_text(node: XmlNode | None) -> str:
    if node is None:
        return ""
    parts: list[str] = []
    for ch in node.children:
        if isinstance(ch, str):
            parts.append(ch)
        else:
            parts.append(_deep_text(ch))
    return "".join(parts)


__all__ = [
    "DEFAULT_DIAGRAM_PALETTE",
    "DiagramLayoutKind",
    "DiagramNode",
    "DiagramPayload",
    "DiagramSpec",
    "emit_diagram_parts",
    "parse_diagram_data_xml",
]

DiagramLayoutKind = Literal[
    "list", "process", "cycle", "hierarchy", "pyramid", "radial", "matrix", "venn"
]

DEFAULT_DIAGRAM_PALETTE: tuple[str, ...] = (
    "#4472c4",
    "#ed7d31",
    "#70ad47",
    "#ffc000",
    "#5b9bd5",
    "#a5a5a5",
)

_XML_DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
_DGM_NS = "http://schemas.openxmlformats.org/drawingml/2006/diagram"
_A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
_DSP_NS = "http://schemas.microsoft.com/office/drawing/2008/diagram"


@dataclass(frozen=True, slots=True)
class DiagramPayload:
    """Preserved/editable 5-part OOXML diagram package for lossless DOCX round-trip."""

    data_xml: str
    layout_xml: str | None = None
    quick_style_xml: str | None = None
    colors_xml: str | None = None
    drawing_xml: str | None = None


@dataclass(frozen=True, slots=True)
class DiagramNode:
    """One semantic node in a DrawingML diagram outline."""

    id: str
    text: str
    children: tuple[DiagramNode, ...] = ()


@dataclass(frozen=True, slots=True)
class DiagramSpec:
    """Format-neutral DrawingML diagram specification across 8 canonical layouts."""

    layout: DiagramLayoutKind = "process"
    nodes: tuple[DiagramNode, ...] = ()
    palette: tuple[str, ...] = DEFAULT_DIAGRAM_PALETTE


def _guess_layout(data_root: XmlNode) -> DiagramLayoutKind:
    raw = str(data_root).lower()
    for key, kind in (
        ("cycle", "cycle"),
        ("hierarchy", "hierarchy"),
        ("orgchart", "hierarchy"),
        ("pyramid", "pyramid"),
        ("radial", "radial"),
        ("matrix", "matrix"),
        ("venn", "venn"),
        ("process", "process"),
        ("chevron", "process"),
        ("arrow", "process"),
        ("list", "list"),
    ):
        if key in raw:
            return kind  # type: ignore[return-value]
    return "process"


def parse_diagram_data_xml(data_xml: str) -> DiagramSpec | None:
    """Parse ``word/diagrams/data*.xml`` into an editable :class:`DiagramSpec` tree."""
    if not data_xml:
        return None
    nodes = parse_with_expat(data_xml)
    if not nodes:
        return None
    root = root_el([n for n in nodes if isinstance(n, XmlNode)], "dgm:dataModel")
    if root is None:
        return None
    pt_lst = el(root, "dgm:ptLst")
    if pt_lst is None:
        return None

    doc_id: str | None = None
    pt_text: dict[str, str] = {}
    pt_order: list[str] = []
    for pt in els(pt_lst, "dgm:pt"):
        mid = attr(pt, "modelId") or ""
        ptype = attr(pt, "type") or "node"
        if ptype == "doc":
            doc_id = mid
            continue
        if ptype != "node" or not mid:
            continue
        t_el = el(pt, "dgm:t")
        txt = ""
        if t_el is not None:
            paras = [_deep_text(p).strip() for p in els(t_el, "a:p")]
            txt = "\n".join(p for p in paras if p)
        pt_text[mid] = txt
        pt_order.append(mid)

    if not pt_order:
        return None

    # Build parent -> ordered children from dgm:cxnLst.
    children_map: dict[str, list[tuple[int, str]]] = {}
    cxn_lst = el(root, "dgm:cxnLst")
    if cxn_lst is not None:
        for cxn in els(cxn_lst, "dgm:cxn"):
            ctype = attr(cxn, "type") or "parOf"
            if ctype != "parOf":
                continue
            src = attr(cxn, "srcId") or ""
            dst = attr(cxn, "destId") or ""
            ord_raw = attr(cxn, "srcOrd") or "0"
            order = int(ord_raw) if ord_raw.isdigit() else 0
            if src and dst and dst in pt_text:
                children_map.setdefault(src, []).append((order, dst))

    def _build(mid: str, seen: set[str]) -> DiagramNode:
        seen.add(mid)
        kids: list[DiagramNode] = []
        for _, cid in sorted(children_map.get(mid, ()), key=lambda x: x[0]):
            if cid not in seen:
                kids.append(_build(cid, seen))
        return DiagramNode(id=mid, text=pt_text.get(mid, ""), children=tuple(kids))

    roots: list[DiagramNode] = []
    seen_all: set[str] = set()
    if doc_id and doc_id in children_map:
        for _, cid in sorted(children_map[doc_id], key=lambda x: x[0]):
            if cid not in seen_all:
                roots.append(_build(cid, seen_all))
    if not roots:
        for mid in pt_order:
            if mid not in seen_all:
                roots.append(_build(mid, seen_all))

    # Extract layout hint from loCatId / loTypeId if present.
    layout: DiagramLayoutKind = "process"
    pr_set = find_deep(root, "dgm:prSet")
    lo_id = (
        f"{attr(pr_set, 'loCatId') or ''} {attr(pr_set, 'loTypeId') or ''}".strip().lower()
        if pr_set is not None
        else ""
    )
    if lo_id:
        for key, kind in (
            ("cycle", "cycle"),
            ("hier", "hierarchy"),
            ("org", "hierarchy"),
            ("pyramid", "pyramid"),
            ("radial", "radial"),
            ("matrix", "matrix"),
            ("venn", "venn"),
            ("list", "list"),
            ("process", "process"),
            ("chevron", "process"),
        ):
            if key in lo_id:
                layout = kind  # type: ignore[assignment]
                break
    else:
        layout = _guess_layout(root)

    return DiagramSpec(layout=layout, nodes=tuple(roots))


def _clean_hex(color: str) -> str:
    h = color.lstrip("#").strip().upper()
    return h if len(h) == 6 else "4472C4"


def _guid(group: int, seq: int) -> str:
    """Return a deterministic ECMA-376 ``ST_Guid`` identifier."""
    return f"{{00000000-0000-4000-{group & 0xFFFF:04X}-{seq & 0xFFFFFFFFFFFF:012X}}}"


def _dsp_shape(
    sp_id: int,
    x: int,
    y: int,
    w: int,
    h: int,
    *,
    preset: str = "roundRect",
    fill_hex: str = "4472C4",
    stroke_hex: str | None = None,
    text: str = "",
    text_hex: str = "FFFFFF",
    font_sz_100: int = 1100,
    alpha: int | None = None,
) -> str:
    alpha_xml = f'<a:alpha val="{alpha}"/>' if alpha is not None else ""
    fill_xml = (
        f'<a:solidFill><a:srgbClr val="{_clean_hex(fill_hex)}">'
        f"{alpha_xml}</a:srgbClr></a:solidFill>"
    )
    ln_xml = (
        f'<a:ln w="12700"><a:solidFill><a:srgbClr val="{_clean_hex(stroke_hex)}"/>'
        "</a:solidFill></a:ln>"
        if stroke_hex
        else "<a:ln><a:noFill/></a:ln>"
    )
    tx_xml = ""
    if text:
        lines = text.split("\n")
        p_xml = "".join(
            '<a:p><a:pPr algn="ctr"/>'
            f'<a:r><a:rPr lang="en-US" sz="{font_sz_100}" b="1">'
            f'<a:solidFill><a:srgbClr val="{_clean_hex(text_hex)}"/></a:solidFill>'
            f"</a:rPr><a:t>{escape(ln)}</a:t></a:r></a:p>"
            for ln in lines
        )
        tx_xml = (
            '<dsp:txBody><a:bodyPr anchor="ctr" wrap="square"/>'
            f"<a:lstStyle/>{p_xml}</dsp:txBody>"
        )
    return (
        f'<dsp:sp modelId="{_guid(0x8002, sp_id)}">'
        f'<dsp:nvSpPr><dsp:cNvPr id="{sp_id}" name="Node {sp_id}"/><dsp:cNvSpPr/></dsp:nvSpPr>'
        "<dsp:spPr>"
        f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{max(1, w)}" cy="{max(1, h)}"/></a:xfrm>'
        f'<a:prstGeom prst="{preset}"><a:avLst/></a:prstGeom>'
        f"{fill_xml}{ln_xml}"
        "</dsp:spPr>"
        f"{tx_xml}"
        "</dsp:sp>"
    )


def _node_label(node: DiagramNode) -> str:
    if not node.children:
        return node.text
    sub = "\n".join(f"• {c.text}" for c in node.children if c.text)
    return f"{node.text}\n{sub}" if sub else node.text


def _layout_shapes(
    spec: DiagramSpec, width_emu: int, height_emu: int
) -> list[str]:
    nodes = spec.nodes
    if not nodes:
        return []
    pal = spec.palette or DEFAULT_DIAGRAM_PALETTE
    pad = min(width_emu, height_emu) // 20
    w = max(1, width_emu - 2 * pad)
    h = max(1, height_emu - 2 * pad)
    shapes: list[str] = []
    sid = 1

    def color(i: int) -> str:
        return pal[i % len(pal)]

    n = len(nodes)
    layout = spec.layout

    if layout == "list":
        gap = max(1, h // 24)
        row_h = max(1, (h - gap * (n - 1)) // n)
        for i, node in enumerate(nodes):
            shapes.append(
                _dsp_shape(
                    sid, pad, pad + i * (row_h + gap), w, row_h,
                    preset="roundRect", fill_hex=color(i), text=_node_label(node),
                )
            )
            sid += 1
    elif layout == "process":
        arrow_w = max(1, w // max(6, n * 4))
        gap = arrow_w // 3
        box_w = max(1, (w - (n - 1) * (arrow_w + 2 * gap)) // n)
        box_h = int(h * 0.68)
        by = pad + (h - box_h) // 2
        for i, node in enumerate(nodes):
            bx = pad + i * (box_w + arrow_w + 2 * gap)
            shapes.append(
                _dsp_shape(
                    sid, bx, by, box_w, box_h,
                    preset="roundRect", fill_hex=color(i), text=_node_label(node),
                )
            )
            sid += 1
            if i + 1 < n:
                ah = max(1, box_h // 3)
                shapes.append(
                    _dsp_shape(
                        sid, bx + box_w + gap, by + (box_h - ah) // 2, arrow_w, ah,
                        preset="rightArrow", fill_hex="A5A5A5",
                    )
                )
                sid += 1
    elif layout == "cycle":
        cx = pad + w // 2
        cy = pad + h // 2
        rad = int(min(w, h) * 0.34)
        nw = int(min(w, h) * 0.28)
        nh = int(min(w, h) * 0.22)
        for i, node in enumerate(nodes):
            ang = -math.pi / 2.0 + 2.0 * math.pi * i / n
            nx = int(cx + rad * math.cos(ang)) - nw // 2
            ny = int(cy + rad * math.sin(ang)) - nh // 2
            shapes.append(
                _dsp_shape(
                    sid, nx, ny, nw, nh,
                    preset="ellipse", fill_hex=color(i), text=_node_label(node),
                )
            )
            sid += 1
    elif layout == "hierarchy":
        root = nodes[0]
        kids = list(root.children) if root.children else list(nodes[1:])
        top_w = min(w // 2, w)
        top_h = int(h * 0.32)
        top_x = pad + (w - top_w) // 2
        shapes.append(
            _dsp_shape(
                sid, top_x, pad, top_w, top_h,
                preset="roundRect", fill_hex=color(0), text=root.text,
            )
        )
        sid += 1
        if kids:
            gap = max(1, w // 30)
            kw = max(1, (w - gap * (len(kids) - 1)) // len(kids))
            kh = int(h * 0.38)
            ky = pad + h - kh
            for i, kid in enumerate(kids):
                kx = pad + i * (kw + gap)
                shapes.append(
                    _dsp_shape(
                        sid, kx, ky, kw, kh,
                        preset="roundRect", fill_hex=color(i + 1), text=_node_label(kid),
                    )
                )
                sid += 1
    elif layout == "pyramid":
        gap = max(1, h // 40)
        tier_h = max(1, (h - gap * (n - 1)) // n)
        for i, node in enumerate(nodes):
            frac = 0.35 + 0.65 * ((i + 1) / n)
            tw = int(w * frac)
            tx = pad + (w - tw) // 2
            ty = pad + i * (tier_h + gap)
            shapes.append(
                _dsp_shape(
                    sid, tx, ty, tw, tier_h,
                    preset="trapezoid", fill_hex=color(i), text=_node_label(node),
                )
            )
            sid += 1
    elif layout == "radial":
        cx = pad + w // 2
        cy = pad + h // 2
        cw = int(min(w, h) * 0.30)
        ch = cw
        shapes.append(
            _dsp_shape(
                sid, cx - cw // 2, cy - ch // 2, cw, ch,
                preset="ellipse", fill_hex=color(0), text=nodes[0].text,
            )
        )
        sid += 1
        satellites = list(nodes[0].children) if nodes[0].children else list(nodes[1:])
        m = len(satellites)
        if m > 0:
            rad = int(min(w, h) * 0.36)
            sw = int(min(w, h) * 0.24)
            sh = int(min(w, h) * 0.20)
            for i, sat in enumerate(satellites):
                ang = -math.pi / 2.0 + 2.0 * math.pi * i / m
                sx = int(cx + rad * math.cos(ang)) - sw // 2
                sy = int(cy + rad * math.sin(ang)) - sh // 2
                shapes.append(
                    _dsp_shape(
                        sid, sx, sy, sw, sh,
                        preset="ellipse", fill_hex=color(i + 1), text=sat.text,
                    )
                )
                sid += 1
    elif layout == "matrix":
        cols = 2 if n <= 4 else math.ceil(math.sqrt(n))
        rows = max(1, math.ceil(n / cols))
        gap = max(1, min(w, h) // 25)
        cw = max(1, (w - gap * (cols - 1)) // cols)
        ch = max(1, (h - gap * (rows - 1)) // rows)
        for i, node in enumerate(nodes):
            r, c = divmod(i, cols)
            shapes.append(
                _dsp_shape(
                    sid, pad + c * (cw + gap), pad + r * (ch + gap), cw, ch,
                    preset="roundRect", fill_hex=color(i), text=_node_label(node),
                )
            )
            sid += 1
    else:  # venn
        cx = pad + w // 2
        cy = pad + h // 2
        d = int(min(w, h) * 0.56)
        rad = int(min(w, h) * 0.20)
        for i, node in enumerate(nodes):
            ang = -math.pi / 2.0 + 2.0 * math.pi * i / n
            vx = int(cx + rad * math.cos(ang)) - d // 2
            vy = int(cy + rad * math.sin(ang)) - d // 2
            shapes.append(
                _dsp_shape(
                    sid, vx, vy, d, d,
                    preset="ellipse", fill_hex=color(i), stroke_hex=color(i),
                    text=_node_label(node), alpha=72000,
                )
            )
            sid += 1
    return shapes


def emit_diagram_parts(
    spec: DiagramSpec,
    width_emu: int = 5486400,
    height_emu: int = 3200400,
) -> dict[str, str]:
    """Emit all 5 OOXML diagram parts (data, layout, quickStyle, colors, drawing)."""
    doc_id = _guid(0x8000, 0)
    pts: list[str] = [
        f'<dgm:pt modelId="{doc_id}" type="doc">'
        f'<dgm:prSet loTypeId="urn:unified:diagram:{spec.layout}"/>'
        "<dgm:spPr/></dgm:pt>"
    ]
    cxns: list[str] = []
    node_seq = 0
    cxn_seq = 0

    def _emit_node(node: DiagramNode, parent_id: str, sib_ord: int) -> None:
        nonlocal node_seq, cxn_seq
        node_seq += 1
        mid = _guid(0x8001, node_seq)
        tx = (
            "<dgm:t><a:bodyPr/><a:lstStyle/>"
            f'<a:p><a:r><a:t>{escape(node.text)}</a:t></a:r></a:p></dgm:t>'
        )
        pts.append(f'<dgm:pt modelId="{mid}"><dgm:prSet/><dgm:spPr/>{tx}</dgm:pt>')
        cxn_seq += 1
        cxns.append(
            f'<dgm:cxn modelId="{_guid(0x8003, cxn_seq)}" srcId="{parent_id}" '
            f'destId="{mid}" srcOrd="{sib_ord}" destOrd="0"/>'
        )
        for k_idx, child in enumerate(node.children):
            _emit_node(child, mid, k_idx)

    for idx, root_node in enumerate(spec.nodes):
        _emit_node(root_node, doc_id, idx)

    data_xml = (
        f"{_XML_DECL}"
        f'<dgm:dataModel xmlns:dgm="{_DGM_NS}" xmlns:a="{_A_NS}">'
        f"<dgm:ptLst>{''.join(pts)}</dgm:ptLst>"
        f"<dgm:cxnLst>{''.join(cxns)}</dgm:cxnLst>"
        "<dgm:bg/><dgm:whole/>"
        "<dgm:extLst>"
        f'<a:ext uri="{_DSP_NS}">'
        f'<dsp:dataModelExt xmlns:dsp="{_DSP_NS}" relId="rId1" minVer="{_DGM_NS}"/>'
        "</a:ext></dgm:extLst>"
        "</dgm:dataModel>"
    )
    layout_xml = (
        f"{_XML_DECL}"
        f'<dgm:layoutDef xmlns:dgm="{_DGM_NS}" xmlns:a="{_A_NS}" '
        f'uniqueId="urn:unified:diagram:{spec.layout}">'
        f'<dgm:title val="{spec.layout.title()}"/>'
        '<dgm:desc val=""/><dgm:catLst/>'
        '<dgm:layoutNode name="diagram"><dgm:alg type="composite"/></dgm:layoutNode>'
        "</dgm:layoutDef>"
    )
    quick_style_xml = (
        f"{_XML_DECL}"
        f'<dgm:styleDef xmlns:dgm="{_DGM_NS}" xmlns:a="{_A_NS}" '
        'uniqueId="urn:unified:diagram:style:default">'
        '<dgm:title val="Default"/><dgm:desc val=""/><dgm:catLst/>'
        '<dgm:styleLbl name="node0"/>'
        "</dgm:styleDef>"
    )
    pal_xml = "".join(
        f'<a:srgbClr val="{_clean_hex(c)}"/>'
        for c in (spec.palette or DEFAULT_DIAGRAM_PALETTE)
    )
    colors_xml = (
        f"{_XML_DECL}"
        f'<dgm:colorsDef xmlns:dgm="{_DGM_NS}" xmlns:a="{_A_NS}" '
        'uniqueId="urn:unified:diagram:colors:default">'
        '<dgm:title val="Colorful"/><dgm:desc val=""/><dgm:catLst/>'
        f'<dgm:styleLbl name="node0"><dgm:fillClrLst meth="repeat">{pal_xml}</dgm:fillClrLst>'
        "</dgm:styleLbl></dgm:colorsDef>"
    )
    sp_xml = "".join(_layout_shapes(spec, width_emu, height_emu))
    drawing_xml = (
        f"{_XML_DECL}"
        f'<dsp:drawing xmlns:dsp="{_DSP_NS}" xmlns:a="{_A_NS}">'
        "<dsp:spTree>"
        '<dsp:nvGrpSpPr><dsp:cNvPr id="0" name=""/><dsp:cNvGrpSpPr/></dsp:nvGrpSpPr>'
        "<dsp:grpSpPr>"
        f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="{width_emu}" cy="{height_emu}"/>'
        f'<a:chOff x="0" y="0"/><a:chExt cx="{width_emu}" cy="{height_emu}"/></a:xfrm>'
        "</dsp:grpSpPr>"
        f"{sp_xml}"
        "</dsp:spTree>"
        "</dsp:drawing>"
    )
    return {
        "data": data_xml,
        "layout": layout_xml,
        "quickStyle": quick_style_xml,
        "colors": colors_xml,
        "drawing": drawing_xml,
    }
