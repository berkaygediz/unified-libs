# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Validated scalar parsers shared by WordprocessingML decoders."""

from __future__ import annotations

import re
from typing import Final

from unified_libs.xml.entities import xml_trim

__all__ = [
    "INT32_MAX",
    "INT32_MIN",
    "bounded_int",
    "hex_color",
]

INT32_MIN: Final[int] = -(2**31)
INT32_MAX: Final[int] = 2**31 - 1

#: ASCII decimal integer with a bounded digit count. The cap keeps ``int()``
#: away from Python's huge-string conversion limit while still covering every
#: signed 32-bit schema value (and rejecting overflow cleanly).
_INT_RE = re.compile(r"[+-]?[0-9]{1,20}\Z")
_HEX_RE = re.compile(r"(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})\Z")


def bounded_int(value: str | None, low: int, high: int) -> int | None:
    """Parse an ASCII decimal integer within ``low..high``, or return ``None``.

    Fractional, exponential, prefixed, non-ASCII, and over-long values are
    rejected without raising; XML whitespace around the token is ignored.
    """
    if value is None:
        return None
    text = xml_trim(value)
    if _INT_RE.fullmatch(text) is None:
        return None
    try:
        parsed = int(text)
    except ValueError:
        return None
    if low <= parsed <= high:
        return parsed
    return None


def hex_color(value: str | None, *, allow_auto: bool = True) -> str | None:
    """Return a validated OOXML colour token, or ``None`` when invalid.

    Accepts three or six ASCII hex digits (case preserved) and, when
    ``allow_auto`` is true, the literal token ``"auto"``.
    """
    if not value:
        return None
    if allow_auto and value == "auto":
        return value
    if _HEX_RE.fullmatch(value) is None:
        return None
    return value
