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

from .entities import decode_entities, is_valid_codepoint, xml_trim
from .errors import XmlError
from .limits import MAX_ELEMENT_COUNT, MAX_ELEMENT_DEPTH
from .model import XmlNode
from .names import is_name_char, is_name_start

__all__ = ["XmlError", "parse_strict"]

_ATTR_WS = (32, 9, 10, 13)
_XML_WS = " \t\r\n"
_BOM = "\ufeff"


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
    return is_name_start(ch)


def _is_name_char(ch: str) -> bool:
    return is_name_char(ch)


def _is_text_char(o: int) -> bool:
    return is_valid_codepoint(o)


def _validate_chars(text: str, what: str) -> None:
    """Reject raw characters outside the XML 1.0 Char production."""
    for offset, ch in enumerate(text):
        code = ord(ch)
        if not is_valid_codepoint(code):
            raise XmlError(f"invalid character U+{code:04X} in {what} at offset {offset}")


def _is_declaration_start(text: str, i: int) -> bool:
    """Whether an XML declaration starts at ``i``.

    Only the exact lowercase target ``xml`` followed by XML whitespace or
    ``?>`` starts a declaration. Targets such as ``xml-stylesheet``, ``xmlfoo``
    or ``XML`` are ordinary processing instructions.
    """
    if not text.startswith("<?xml", i):
        return False
    j = i + 5
    if j >= len(text):
        return False
    return text[j] in _XML_WS or text.startswith("?>", j)


class _Reader:
    def __init__(self, text: str, *, max_elements: int = MAX_ELEMENT_COUNT) -> None:
        self.s = text
        self.n = len(text)
        self.i = 0
        self.elements = 0
        self.max_elements = max_elements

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
            return _decode(self.s[start:self.i])
        except XmlError:
            raise
        except ValueError as exc:
            raise XmlError(str(exc)) from None

    # --- comments ---------------------------------------------------------------

    def _comment(self) -> None:
        self.i += 4
        end = self.s.find("-->", self.i)
        if end == -1:
            self._fail("unterminated comment")
        body = self.s[self.i:end]
        if "--" in body or body.endswith("-"):
            self._fail("'--' is not allowed in comments")
        for offset, ch in enumerate(body):
            code = ord(ch)
            if not is_valid_codepoint(code):
                self._fail(f"invalid character U+{code:04X} in comment at offset {offset}")
        self.i = end + 3

    # --- CDATA ------------------------------------------------------------------

    def _cdata(self) -> str:
        self.i += 9
        end = self.s.find("]]>", self.i)
        if end == -1:
            self._fail("unterminated CDATA section")
        value = self.s[self.i:end]
        for offset, ch in enumerate(value):
            code = ord(ch)
            if not is_valid_codepoint(code):
                self._fail(f"invalid character U+{code:04X} in CDATA at offset {offset}")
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
        data = self.s[self.i:end]
        self.i = end + 2
        return self._pi_like(target, data)

    @staticmethod
    def _pi_like(target: str, data: str, what: str = "processing instruction") -> XmlNode:
        """Parse a processing-instruction payload into a node."""
        _validate_chars(data, what)
        tag = "?" + target
        attrs: dict[str, str] = {}
        n = len(data)
        i = 0
        while i < n and ord(data[i]) in _ATTR_WS:
            i += 1
        while i < n:
            token_start = i
            if not _is_name_start(data[i]):
                break
            j = i + 1
            while j < n and _is_name_char(data[j]):
                j += 1
            name = data[i:j]
            k = j
            while k < n and ord(data[k]) in _ATTR_WS:
                k += 1
            if k >= n or data[k] != "=":
                i = token_start
                break
            k += 1
            while k < n and ord(data[k]) in _ATTR_WS:
                k += 1
            if k >= n:
                i = token_start
                break
            quote = data[k]
            if quote in ('"', "'"):
                close = data.find(quote, k + 1)
                if close == -1:
                    i = token_start
                    break
                raw_value = data[k + 1:close]
                next_i = close + 1
            else:
                value_start = k
                while k < n and ord(data[k]) not in _ATTR_WS:
                    k += 1
                raw_value = data[value_start:k]
                next_i = k
            try:
                value = _decode(raw_value)
            except XmlError:
                raise
            except ValueError as exc:
                raise XmlError(str(exc)) from None
            attrs[name] = value
            i = next_i
            while i < n and ord(data[i]) in _ATTR_WS:
                i += 1
        children: list[str] = []
        if i < n:
            content = xml_trim(data[i:])
            if content:
                children.append(content)
        return XmlNode(tag, attrs, tuple(children))

    # --- elements -----------------------------------------------------------------

    def _read_name(self) -> str:
        start = self.i
        if self.i >= self.n or not _is_name_start(self.s[self.i]):
            self._fail(f"invalid name start at position {self.i}")
        self.i += 1
        while self.i < self.n and _is_name_char(self.s[self.i]):
            self.i += 1
        return self.s[start:self.i]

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
                    value_ch = self.s[self.i]
                    if value_ch == "<":
                        self._fail("'<' is not allowed in attribute values")
                    code = ord(value_ch)
                    if not is_valid_codepoint(code):
                        self._fail(f"invalid character U+{code:04X} at position {self.i}")
                    self.i += 1
                if self.i >= self.n:
                    self._fail("unterminated attribute value")
                try:
                    value = _decode(self.s[start:self.i])
                except XmlError:
                    raise
                except ValueError as exc:
                    raise XmlError(str(exc)) from None
                self.i += 1
            else:
                value = ""
            attrs[name] = value

    def _element(self, depth: int = 1) -> XmlNode:
        if depth > MAX_ELEMENT_DEPTH:
            self._fail("maximum element nesting depth exceeded")
        self.elements += 1
        if self.elements > self.max_elements:
            self._fail("maximum element count exceeded")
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
            elif self.s.startswith("<!", self.i):
                self._fail("markup declarations are not supported")
            elif self._peek() == "<":
                children.append(self._element(depth + 1))
            else:
                text = self._text()
                if text:
                    children.append(text)
        self._fail(f"unterminated element {name!r}")


def _parse_declaration(text: str, start: int) -> tuple[XmlNode, int]:
    """Parse an ``<?xml ... ?>`` declaration at ``start``."""
    end = text.find("?>", start)
    if end == -1:
        raise XmlError("unterminated XML declaration")
    payload = text[start + 5:end]
    node = _Reader._pi_like("xml", payload, "XML declaration")
    return node, end + 2


def parse_strict(text: str, *, max_elements: int | None = None) -> list[XmlNode | str]:
    """Parse ``text`` as a strict XML 1.0 fragment.

    Returns the top-level nodes and text strings in document order. A leading
    U+FEFF byte order mark is skipped only at position 0. An XML declaration
    is recognized only at position 0 and only when the target is exactly
    ``xml`` followed by whitespace or ``?>``; anywhere else the document is
    rejected. Comments are dropped. CDATA is preserved verbatim (entities are
    not decoded inside it). DOCTYPE is rejected with :class:`XmlError`.

    ``max_elements`` overrides :data:`MAX_ELEMENT_COUNT` for callers needing a
    tighter or custom per-document element ceiling (must be >= 1).
    """
    limit = MAX_ELEMENT_COUNT if max_elements is None else max_elements
    if limit < 1:
        raise ValueError("max_elements must be >= 1")
    i = 1 if text.startswith(_BOM) else 0
    out: list[XmlNode | str] = []
    if _is_declaration_start(text, i):
        decl, i = _parse_declaration(text, i)
        out.append(decl)
    reader = _Reader(text, max_elements=limit)
    reader.i = i
    out.extend(reader.parse_fragment())
    return out
