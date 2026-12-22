# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Strict XML 1.0 reader for the owned XML core.

Parses a Python ``str`` (parts arrive UTF-8 decoded upstream). No DTD, no
namespace expansion, no streaming, no XPath: the reader covers the XML 1.0
constructs OOXML parts use and rejects everything else with
:class:`XmlError`.
"""

from __future__ import annotations

from typing import NoReturn

from .entities import decode_entities, xml_trim
from .model import XmlNode

__all__ = ["XmlError", "parse_strict"]

_NAME_STOP = "\r\n\t>/= "
_ATTR_WS = (32, 9, 10, 13)
_BOM = "\ufeff"


class XmlError(ValueError):
    """Raised when the input is not well-formed XML 1.0."""


def _decode(raw: str) -> str:
    """Decode the character references in one raw text run or attribute value.

    Nearly every run of a ``.docx`` part is plain text with no reference at all,
    so the ``&`` scan is the whole job for the overwhelming majority of the
    input: the decoder allocates a result list and joins it for every call, and
    the corpus crosses this function millions of times.
    """
    if "&" not in raw:
        return raw
    return decode_entities(raw)


def _is_name_start(ch: str) -> bool:
    if ch in "_:":
        return True
    o = ord(ch)
    return (0x41 <= o <= 0x5A) or (0x61 <= o <= 0x7A) or o > 0x7F


def _is_name_char(ch: str) -> bool:
    if _is_name_start(ch):
        return True
    return ch in "-.0123456789"


def _is_text_char(o: int) -> bool:
    if o in (0x09, 0x0A, 0x0D):
        return True
    return 0x20 <= o and o not in (0xFFFE, 0xFFFF) and not 0xD800 <= o <= 0xDFFF


class _Reader:
    def __init__(self, text: str) -> None:
        self.s = text
        self.n = len(text)
        self.i = 0

    def _fail(self, message: str) -> NoReturn:
        raise XmlError(message)

    def _peek(self) -> str | None:
        return self.s[self.i] if self.i < self.n else None

    def _skip_ws(self) -> None:
        while self.i < self.n and ord(self.s[self.i]) in _ATTR_WS:
            self.i += 1

    def expect(self, ch: str) -> None:
        if self._peek() != ch:
            self._fail(f"expected {ch!r} at position {self.i}")
        self.i += 1

    # --- top level -------------------------------------------------------------

    def parse_fragment(self) -> list[XmlNode | str]:
        out: list[XmlNode | str] = []
        while self.i < self.n:
            if self.s.startswith("<!--", self.i):
                self._comment()
            elif self.s.startswith("<![CDATA[", self.i):
                out.append(self._cdata())
            elif self.s.startswith("<?", self.i):
                out.append(self._pi())
            elif self.s.startswith("</", self.i):
                self._fail("closing tag without an open element")
            elif self.s.startswith("<!DOCTYPE", self.i):
                self._fail("DOCTYPE is not supported")
            elif self.s.startswith("<!", self.i):
                self._fail("markup declarations are not supported")
            elif self._peek() == "<":
                out.append(self._element())
            else:
                text = self._text()
                if text:
                    out.append(text)
        return out

    # --- text -----------------------------------------------------------------

    def _text(self) -> str:
        start = self.i
        while self.i < self.n:
            ch = self.s[self.i]
            if ch == "<":
                break
            if ch == "&":
                self.i += 1
                continue
            o = ord(ch)
            if not _is_text_char(o):
                self._fail(f"invalid character U+{o:04X} at position {self.i}")
            if ch == "]" and self.s.startswith("]]>", self.i):
                self._fail("']]>' is not allowed in text")
            self.i += 1
        try:
            return _decode(self.s[start : self.i])
        except ValueError as exc:
            raise XmlError(str(exc)) from None

    # --- comments ---------------------------------------------------------------

    def _comment(self) -> None:
        self.i += 4
        end = self.s.find("-->", self.i)
        if end == -1:
            self._fail("unterminated comment")
        body = self.s[self.i : end]
        if "--" in body:
            self._fail("'--' is not allowed in comments")
        self.i = end + 3

    # --- CDATA ------------------------------------------------------------------

    def _cdata(self) -> str:
        self.i += 9
        end = self.s.find("]]>", self.i)
        if end == -1:
            self._fail("unterminated CDATA section")
        value = self.s[self.i : end]
        self.i = end + 3
        return value

    # --- processing instructions ---------------------------------------------------

    def _pi(self) -> XmlNode:
        assert self.s.startswith("<?", self.i)
        self.i += 2
        target = self._read_name()
        if target == "xml":
            self._fail("<?xml is only allowed at the start of the document")
        end = self.s.find("?>", self.i)
        if end == -1:
            self._fail("unterminated processing instruction")
        data = self.s[self.i : end]
        self.i = end + 2
        return self._pi_like(target, data)

    @staticmethod
    def _pi_like(target: str, data: str | None) -> XmlNode:
        """Parse a processing-instruction payload into a node."""
        tag = "?" + target
        if not data:
            return XmlNode(tag + "?", {}, ())
        buf = data + "?>"
        n_buf = len(buf)
        attrs: dict[str, str | None] = {}
        children: list[str] = []
        i = 0
        while (
            i < n_buf
            and ord(buf[i]) != 62
            and not (ord(buf[i]) == 63 and i + 1 < n_buf and ord(buf[i + 1]) == 62)
        ):
            code = ord(buf[i])
            if 64 < code < 91 or 96 < code < 123:
                start = i
                while i < n_buf and buf[i] not in _NAME_STOP:
                    i += 1
                name = buf[start:i]
                value: str | None = None
                while i < n_buf and ord(buf[i]) in _ATTR_WS:
                    i += 1
                if i < n_buf and buf[i] == "=":
                    i += 1
                    while i < n_buf and ord(buf[i]) in _ATTR_WS:
                        i += 1
                    v = ord(buf[i]) if i < n_buf else 0
                    if v in (39, 34):
                        quote = buf[i]
                        k = buf.find(quote, i + 1)
                        if k == -1:
                            return XmlNode(tag, _clean_attrs(attrs), tuple(children))
                        value = _decode(buf[i + 1 : k])
                        i = k + 1
                    elif v and v != 62:
                        start2 = i
                        while i < n_buf and buf[i] not in _NAME_STOP:
                            i += 1
                        value = _decode(buf[start2:i])
                attrs[name] = value
            else:
                i += 1
        if not attrs:
            content = xml_trim(data[: min(i, len(data))])
            if content:
                children.append(content)
        return XmlNode(tag, _clean_attrs(attrs), tuple(children))

    # --- elements -----------------------------------------------------------------

    def _read_name(self) -> str:
        start = self.i
        if self.i >= self.n or not _is_name_start(self.s[self.i]):
            self._fail(f"invalid name start at position {self.i}")
        self.i += 1
        while self.i < self.n and _is_name_char(self.s[self.i]):
            self.i += 1
        return self.s[start : self.i]

    def _attributes(self) -> dict[str, str]:
        attrs: dict[str, str] = {}
        while True:
            self._skip_ws()
            ch = self._peek()
            if ch is None:
                self._fail("unterminated element tag")
            if ch in ">/":
                return attrs
            name = self._read_name()
            if name in attrs:
                self._fail(f"duplicate attribute {name!r}")
            self._skip_ws()
            if self._peek() == "=":
                self.i += 1
                self._skip_ws()
                quote = self._peek()
                if quote not in ('"', "'"):
                    self._fail(f"unquoted attribute value for {name!r}")
                self.i += 1
                start = self.i
                while self.i < self.n and self.s[self.i] != quote:
                    if self.s[self.i] == "<":
                        self._fail("'<' is not allowed in attribute values")
                    self.i += 1
                if self.i >= self.n:
                    self._fail("unterminated attribute value")
                try:
                    value = _decode(self.s[start : self.i])
                except ValueError as exc:
                    raise XmlError(str(exc)) from None
                self.i += 1
            else:
                value = ""
            attrs[name] = value

    def _element(self) -> XmlNode:
        self.expect("<")
        name = self._read_name()
        attrs = self._attributes()
        ch = self._peek()
        if ch == "/":
            self.i += 1
            if self._peek() != ">":
                self._fail(f"expected '>' after '/' at position {self.i}")
            self.i += 1
            return XmlNode(name, attrs, ())
        self.expect(">")
        children: list[XmlNode | str] = []
        while self.i < self.n:
            if self.s.startswith("<!--", self.i):
                self._comment()
            elif self.s.startswith("<![CDATA[", self.i):
                children.append(self._cdata())
            elif self.s.startswith("</", self.i):
                self.i += 2
                end_name = self._read_name()
                if end_name != name:
                    self._fail(f"mismatched end tag {end_name!r} for element {name!r}")
                self._skip_ws()
                self.expect(">")
                return XmlNode(name, attrs, tuple(children))
            elif self.s.startswith("<?", self.i):
                children.append(self._pi())
            elif self.s.startswith("<!DOCTYPE", self.i):
                self._fail("DOCTYPE is not supported")
            elif self._peek() == "<":
                children.append(self._element())
            else:
                text = self._text()
                if text:
                    children.append(text)
        self._fail(f"unterminated element {name!r}")


def _clean_attrs(attrs: dict[str, str | None]) -> dict[str, str]:
    return {k: (v if v is not None else "") for k, v in attrs.items()}


def _parse_declaration(text: str, start: int) -> tuple[XmlNode, int]:
    """Parse an ``<?xml ... ?>`` declaration at ``start``."""
    end = text.find("?>", start)
    if end == -1:
        raise XmlError("unterminated XML declaration")
    payload = text[start + 5 : end]
    stripped = payload.strip()
    node = _Reader._pi_like("xml", stripped)
    return XmlNode("?xml", node.attributes, ()), end + 2


def parse_strict(text: str) -> list[XmlNode | str]:
    """Parse ``text`` as a strict XML 1.0 fragment.

    Returns the top-level nodes and text strings in document order. A leading
    U+FEFF byte order mark is skipped only at position 0. An XML declaration
    is recognized only at position 0; anywhere else the document is rejected.
    Comments are dropped. CDATA is preserved verbatim (entities are not
    decoded inside it). DOCTYPE is rejected with :class:`XmlError`.
    """
    i = 1 if text.startswith(_BOM) else 0
    out: list[XmlNode | str] = []
    if text.startswith("<?xml", i):
        decl, i = _parse_declaration(text, i)
        out.append(decl)
    reader = _Reader(text)
    reader.i = i
    out.extend(reader.parse_fragment())
    return out
