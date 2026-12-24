# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Read OPC relationship parts (``.rels``)."""

from __future__ import annotations

from dataclasses import dataclass

from ._names import resolve_relationship_target
from ._xml import attr, children, parse_part_xml, root_el

__all__ = [
    "Relationship",
    "Relationships",
    "find_by_type",
    "parse_relationships",
    "rels_part_for",
]


@dataclass(frozen=True, slots=True)
class Relationship:
    """One relationship entry from an OPC relationship part."""

    id: str
    # Full relationship type URI; match with find_by_type() on the trailing segment.
    type: str
    # Internal: resolved zip part name. External: the raw target (URL/path) -
    # hyperlinks always, but also linked ("Link to File") images and OLE objects.
    target: str
    # TargetMode="External" - target lives outside the package.
    external: bool


Relationships = dict[str, Relationship]


def parse_relationships(rels_xml: str, source_part: str) -> Relationships:
    """Parse relationship entries for ``source_part``.

    ``source_part`` is the part these rels belong to, e.g.
    "word/document.xml" - relative targets resolve against its directory.
    Invalid, escaping, or duplicate relationship entries are skipped; the
    first valid entry for each id wins.
    """
    source = source_part[1:] if source_part.startswith("/") else source_part
    if "/" in source:
        base_dir = source[: source.rfind("/")]
    else:
        base_dir = ""
    out: Relationships = {}
    root = root_el(parse_part_xml(rels_xml, f"{source_part} rels"), "Relationships")
    if root is None:
        return out
    for rel in children(root):
        if rel.tagName != "Relationship":
            continue
        id_ = attr(rel, "Id")
        type_ = attr(rel, "Type")
        target = attr(rel, "Target")
        if not id_ or not type_ or not target or id_ in out:
            continue
        external = attr(rel, "TargetMode") == "External"
        resolved = target if external else resolve_relationship_target(base_dir, target)
        if resolved is None:
            continue
        out[id_] = Relationship(
            id=id_,
            type=type_,
            target=resolved,
            external=external,
        )
    return out


def _resolve_target(base_dir: str, target: str) -> str | None:
    """Resolve an internal target against ``base_dir``, or ``None`` if unsafe."""
    return resolve_relationship_target(base_dir, target)


def find_by_type(rels: Relationships, kind: str) -> Relationship | None:
    """Return the first relationship whose type ends with ``/kind``."""
    if not kind:
        return None
    suffix = f"/{kind}"
    for rel in rels.values():
        if rel.type.endswith(suffix):
            return rel
    return None


def rels_part_for(part_name: str) -> str:
    """Return the relationship part name that belongs to ``part_name``."""
    name = part_name[1:] if part_name.startswith("/") else part_name
    slash = name.rfind("/")
    dir_ = name[: slash + 1] if slash >= 0 else ""
    base = name[slash + 1 :] if slash >= 0 else name
    return f"{dir_}_rels/{base}.rels"
