# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Character-reference handling and trim primitives for the owned XML core."""

from __future__ import annotations

import re

from .errors import XmlError

__all__ = ["XML_WS_CLASS", "decode_entities", "is_valid_codepoint", "xml_trim"]


# XML 1.0 whitespace plus Unicode space-like code points (ES \s parity).
XML_WS_CLASS = (
    "[ \t\n\r\f\v\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]"
)


_NAMED_ENTITIES = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}
_DECIMAL_REF_RE = re.compile(r"[0-9]+")
_HEX_REF_RE = re.compile(r"[0-9a-fA-F]+")


# XML 1.0 section 2.2 Char production.
def is_valid_codepoint(cp: int) -> bool:
    """Whether ``cp`` is an XML 1.0 Char."""
    return (
        cp in (0x09, 0x0A, 0x0D)
        or 0x20 <= cp <= 0xD7FF
        or 0xE000 <= cp <= 0xFFFD
        or 0x10000 <= cp <= 0x10FFFF
    )


def decode_entities(s: str) -> str:
    """Decode the supported entity subset.

    Named references for the five built-in entities and numeric character
    references are decoded. Numeric references must use decimal digits
    (``&#[0-9]+;``) or hexadecimal ``x``/``X`` digits (``&#x[0-9a-fA-F]+;``).
    Malformed numeric references and references outside the XML 1.0 Char
    production (including surrogate code points) raise :class:`XmlError`.
    Unknown named references and stray ampersands are preserved verbatim.
    """
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        start = s.find("&", i)
        if start == -1:
            out.append(s[i:])
            break
        out.append(s[i:start])
        end = s.find(";", start)
        if end == -1:
            out.append(s[start:])
            break
        body = s[start + 1 : end]
        named = _NAMED_ENTITIES.get(body)
        if named is not None:
            out.append(named)
            i = end + 1
            continue
        if body.startswith("#"):
            if body[1:2] in ("x", "X"):
                digits = body[2:]
                valid = _HEX_REF_RE.fullmatch(digits) is not None
                base = 16
            else:
                digits = body[1:]
                valid = _DECIMAL_REF_RE.fullmatch(digits) is not None
                base = 10
            if not valid:
                raise XmlError(f"invalid character reference {s[start : end + 1]}")
            try:
                value = int(digits, base)
            except ValueError:
                raise XmlError(
                    f"character reference {s[start : end + 1]} is out of range"
                ) from None
            if is_valid_codepoint(value):
                out.append(chr(value))
            else:
                raise XmlError(
                    f"character reference {s[start : end + 1]} is not an XML 1.0 Char"
                )
            i = end + 1
            continue
        out.append(s[start : end + 1])
        i = end + 1
    return "".join(out)


# ES WhiteSpace (Tab, VT, FF, SP, NBSP, USP/Zs, ZWNBSP) + LineTerminator set.
_TRIM_CP = frozenset(
    {
        0x09,
        0x0A,
        0x0B,
        0x0C,
        0x0D,
        0x20,
        0xA0,
        0x1680,
        *range(0x2000, 0x200B),
        0x2028,
        0x2029,
        0x202F,
        0x205F,
        0x3000,
        0xFEFF,
    }
)


def xml_trim(s: str) -> str:
    """Trim XML whitespace from both ends of ``s``.

    Strips the XML whitespace and line-terminator code-point set rather than
    Python's ``str.strip()`` default set.
    """
    start = 0
    end = len(s)
    while start < end and ord(s[start]) in _TRIM_CP:
        start += 1
    while end > start and ord(s[end - 1]) in _TRIM_CP:
        end -= 1
    return s[start:end]
