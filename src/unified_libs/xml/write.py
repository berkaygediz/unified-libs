# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Write XML parts with consistent namespaces and ordering."""

from __future__ import annotations

import re
from collections.abc import Mapping

from .entities import XML_WS_CLASS as _XML_WS_CLASS
from .names import is_valid_name

__all__ = [
    "Attrs",
    "XML_DECL",
    "WML_NS",
    "el",
    "escape_text",
    "xml_value_text",
    "text_el",
]

type Attrs = Mapping[str, str | int | float | bool | None]

_WS_AT_END = re.compile(_XML_WS_CLASS + r"\Z")
_WS_TWICE = re.compile(_XML_WS_CLASS + _XML_WS_CLASS)


def xml_value_text(v: str | int | float | bool) -> str:
    """``Boolean`` values stringify as ``"true"``/``"false"`` and numbers use
    their shortest round-trip form: integral values print without a fraction
    (switching to exponential at 1e21), and non-integral values stay in decimal
    notation between 1e-6 and 1e21."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return v
    # The value goes through the same shortest-roundtrip/notation machinery;
    # a huge integer overflows to ``Infinity``.
    try:
        f = float(v)
    except OverflowError:
        f = float("-inf") if v < 0 else float("inf")
    if f != f:
        return "NaN"
    if f == float("inf"):
        return "Infinity"
    if f == float("-inf"):
        return "-Infinity"
    if f == 0:
        return "0"  # also -0.0 → "0"
    neg = f < 0
    s = repr(abs(f))  # shortest round-trip digits
    if s.endswith(".0"):  # integral doubles drop their fraction, like "16.0" → "16"
        s = s[:-2]
    if "e" in s:
        mant, _, es = s.partition("e")
        exp = int(es)
        if -6 <= exp < 21:  # ECMA-262: fixed notation for exponents in [-6, 20]
            return ("-" if neg else "") + _expand(mant, exp)
        return ("-" if neg else "") + f"{mant}e{'+' if exp >= 0 else '-'}{abs(exp)}"
    return ("-" if neg else "") + s


def _expand(mant: str, exp: int) -> str:
    """Move the decimal point of a shortest-roundtrip mantissa (no sign/exponent)."""
    whole, _, frac = mant.partition(".")
    digits = whole + frac
    pos = len(whole) + exp
    if pos <= 0:
        return "0." + "0" * (-pos) + digits
    if pos >= len(digits):
        return digits + "0" * (pos - len(digits))
    return digits[:pos] + "." + digits[pos:]


def escape_text(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _escape_attr(s: str) -> str:
    return escape_text(s).replace('"', "&quot;")


def _serialize_attrs(attrs: Attrs | None) -> str:
    if not attrs:
        return ""
    parts: list[str] = []
    for k, v in attrs.items():
        if not is_valid_name(k):
            raise ValueError(f"invalid XML attribute name {k!r}")
        if v is None or v is False:
            continue
        parts.append(f' {k}="{_escape_attr(xml_value_text(v))}"')
    return "".join(parts)


def el(tag: str, attrs: Attrs | None = None, children: str | None = None) -> str:
    """Serialize an element with validated XML tag and attribute names.

    Attribute values are escaped, while ``children`` is pre-serialized XML (the
    caller joins arrays and escapes text). Pass ``""`` or ``None`` for an empty
    element (self-closing). Invalid tag or attribute names raise ``ValueError``.
    """
    if not is_valid_name(tag):
        raise ValueError(f"invalid XML tag name {tag!r}")
    a = _serialize_attrs(attrs)
    if children is None or children == "":
        return f"<{tag}{a}/>"
    return f"<{tag}{a}>{children}</{tag}>"


def _needs_preserve(s: str) -> bool:
    return bool(
        re.match(_XML_WS_CLASS, s) or _WS_AT_END.search(s) or _WS_TWICE.search(s) or "\t" in s
    )


def text_el(text: str) -> str:
    return el(
        "w:t",
        {"xml:space": "preserve"} if _needs_preserve(text) else None,
        escape_text(text),
    )


XML_DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'

WML_NS: dict[str, str] = {
    "xmlns:w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "xmlns:r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "xmlns:wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "xmlns:a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "xmlns:pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    "xmlns:wps": "http://schemas.microsoft.com/office/word/2010/wordprocessingShape",
    "xmlns:wpg": "http://schemas.microsoft.com/office/word/2010/wordprocessingGroup",
    "xmlns:w14": "http://schemas.microsoft.com/office/word/2010/wordml",
    "xmlns:wp14": "http://schemas.microsoft.com/office/word/2010/wordprocessingDrawing",
    "xmlns:mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "xmlns:m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
}
