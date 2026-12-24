# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""LaTeX (math mode) -> MathML AST. The parser half of the equation authoring round-trip."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import NamedTuple

from unified_libs.math.math_ast import (
    MathFenced,
    MathFrac,
    MathIdent,
    MathLimit,
    MathMatrix,
    MathNary,
    MathNode,
    MathNumber,
    MathOperator,
    MathPhantom,
    MathRadical,
    MathRow,
    MathScript,
    MathSpace,
    MathText,
    MathVariant,
    empty_math_row,
)
from unified_libs.unicode_text.utf16 import u16_len
from unified_libs.xml.entities import XML_WS_CLASS as _XML_WS_CLASS

__all__ = [
    "ACCENTS",
    "BIG",
    "GREEK",
    "OPS",
    "latex_to_math",
]

# ── Symbol tables ────────────────────────────────────────────────────────────

GREEK: dict[str, str] = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ",
    "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ", "eta": "η",
    "theta": "θ", "vartheta": "ϑ", "iota": "ι", "kappa": "κ",
    "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ",
    "omicron": "ο", "pi": "π", "varpi": "ϖ", "rho": "ρ",
    "varrho": "ϱ", "sigma": "σ", "varsigma": "ς", "tau": "τ",
    "upsilon": "υ", "phi": "φ", "varphi": "ϕ", "chi": "χ",
    "psi": "ψ", "omega": "ω", "Gamma": "Γ", "Delta": "Δ",
    "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π",
    "Sigma": "Σ", "Upsilon": "Υ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
}

# Commands that become a single operator/relation/fence glyph (an `mo`).
OPS: dict[str, str] = {
    "times": "×", "div": "÷", "pm": "±", "mp": "∓", "cdot": "⋅",
    "ast": "∗", "star": "⋆", "leq": "≤", "le": "≤", "geq": "≥",
    "ge": "≥", "neq": "≠", "ne": "≠", "approx": "≈", "equiv": "≡",
    "cong": "≅", "sim": "∼", "simeq": "≃", "propto": "∝", "asymp": "≍",
    "subset": "⊂", "supset": "⊃", "subseteq": "⊆", "supseteq": "⊇",
    "in": "∈", "notin": "∉", "ni": "∋", "cup": "∪", "cap": "∩",
    "vee": "∨", "wedge": "∧", "oplus": "⊕", "otimes": "⊗", "to": "→",
    "rightarrow": "→", "leftarrow": "←", "gets": "←", "leftrightarrow": "↔",
    "Rightarrow": "⇒", "Leftarrow": "⇐", "Leftrightarrow": "⇔",
    "implies": "⟹", "iff": "⟺", "mapsto": "↦", "uparrow": "↑",
    "downarrow": "↓", "infty": "∞", "partial": "∂", "nabla": "∇",
    "forall": "∀", "exists": "∃", "nexists": "∄", "emptyset": "∅",
    "varnothing": "∅", "angle": "∠", "perp": "⊥", "parallel": "∥",
    "mid": "∣", "cdots": "⋯", "ldots": "…", "dots": "…", "vdots": "⋮",
    "ddots": "⋱", "prime": "′", "circ": "∘", "bullet": "∙",
    "setminus": "∖", "smallsetminus": "∖", "oslash": "⊘",
    "langle": "⟨", "rangle": "⟩", "lfloor": "⌊", "rfloor": "⌋",
    "lceil": "⌈", "rceil": "⌉", "backslash": "\\", "land": "∧",
    "lor": "∨", "neg": "¬", "lnot": "¬", "top": "⊤", "bot": "⊥",
    "Re": "ℜ", "Im": "ℑ", "aleph": "ℵ", "hbar": "ℏ", "ell": "ℓ",
    "wp": "℘", "Box": "□", "dagger": "†", "ddagger": "‡", "surd": "√",
    "triangle": "△", "square": "□", "cong2": "≅", "doteq": "≐",
    "models": "⊨", "vdash": "⊢", "dashv": "⊣", "because": "∵",
    "therefore": "∴", "colon": ":", "semicolon": ";", "lbrace": "{",
    "rbrace": "}",
}

# Big operators (∑ ∫ …) - rendered as `mo`; limits handled by the layout engine.
BIG: dict[str, str] = {
    "sum": "∑", "prod": "∏", "coprod": "∐", "int": "∫", "iint": "∬",
    "iiint": "∭", "oint": "∮", "bigcup": "⋃", "bigcap": "⋂",
    "bigvee": "⋁", "bigwedge": "⋀", "bigoplus": "⨁", "bigotimes": "⨂",
    "bigodot": "⨀", "biguplus": "⨄", "bigsqcup": "⨆",
}

# Function names - multi-letter identifiers, rendered upright.
FUNCS: frozenset[str] = frozenset(
    (
        "sin", "cos", "tan", "cot", "sec", "csc", "sinh", "cosh", "tanh",
        "coth", "arcsin", "arccos", "arctan", "log", "ln", "lg", "exp",
        "lim", "limsup", "liminf", "max", "min", "sup", "inf", "det",
        "gcd", "deg", "dim", "ker", "hom", "arg", "Pr", "mod",
    )
)

# \mathXX style commands → mathvariant.
STYLES: dict[str, MathVariant] = {
    "mathbb": "double-struck", "mathbf": "bold", "boldsymbol": "bold",
    "mathit": "italic", "mathrm": "normal", "mathsf": "sans-serif",
    "mathtt": "monospace", "mathcal": "script", "mathscr": "script",
    "mathfrak": "fraktur",
}

# Accent commands → the over-glyph placed on the base.
ACCENTS: dict[str, str] = {
    "hat": "^", "widehat": "^", "bar": "‾", "overline": "‾",
    "vec": "→", "overrightarrow": "→", "tilde": "~", "widetilde": "~",
    "dot": "˙", "ddot": "¨", "check": "ˇ", "breve": "˘",
    "acute": "´", "grave": "`", "mathring": "˚",
}

FENCES: dict[str, str] = {
    "(": "(", ")": ")", "[": "[", "]": "]", "\\{": "{", "\\}": "}",
    "\\langle": "⟨", "\\rangle": "⟩", "\\lfloor": "⌊", "\\rfloor": "⌋",
    "\\lceil": "⌈", "\\rceil": "⌉", "|": "|", "\\|": "‖", ".": "",
    "\\vert": "|", "\\Vert": "‖", "\\lvert": "|", "\\rvert": "|",
}

ENV_FENCES: dict[str, tuple[str, str]] = {
    "matrix": ("", ""), "pmatrix": ("(", ")"), "bmatrix": ("[", "]"),
    "Bmatrix": ("{", "}"), "vmatrix": ("|", "|"), "Vmatrix": ("‖", "‖"),
    "cases": ("{", ""), "smallmatrix": ("", ""),
}

# ── Tokenizer ────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class Tok:
    """``k`` is one of "cmd" / "char" / "rawtext" / "{" / "}" / "^" / "_" / "&" /
    "\\\\"; ``v`` only carries meaning for the first three."""

    k: str
    v: str = ""


# Commands whose `{...}` argument is TEXT, not math: whitespace inside is
# significant (`\text{hello world}`). The tokenizer captures that brace group
# verbatim as a single `rawtext` token instead of math-tokenizing it (which
# would drop the spaces). Nested braces are kept as literal characters.
RAW_TEXT_CMDS: frozenset[str] = frozenset({"text", "mbox", "operatorname"})

# Whitespace class shared with the owned XML core: the XML set, not
# Python's broader str.isspace().
_WS = re.compile(_XML_WS_CLASS)
_WORD_RE = re.compile("[A-Za-z]+")


class BraceText(NamedTuple):

    text: str
    end: int


def capture_brace_text(src: str, start: int) -> BraceText | None:
    r"""Capture a `{...}` group starting at `src[start]` ("{") as its inner text,
    whitespace preserved, balancing nested braces. An ESCAPED brace (`\{` / `\}`)
    is copied verbatim and never counted toward nesting - that pairs with the
    escaping done by math_to_latex so `\text{a\_b}` / `\text{a\}b}` round-trip. Returns
    the inner string and the index just past the closing brace. If `src[start]`
    isn't "{", returns null.

    """
    if start >= len(src) or src[start] != "{":
        return None
    depth = 0
    buf: list[str] = []
    k = start
    n = len(src)
    while k < n:
        c = src[k]
        if c == "\\" and k + 1 < n:
            buf.append(c)
            buf.append(src[k + 1])  # escaped char - copy both, skip brace counting
            k += 2
            continue
        if c == "{":
            depth += 1
            if depth == 1:
                k += 1  # skip the outermost opening brace
                continue
        elif c == "}":
            depth -= 1
            if depth == 0:
                return BraceText(text="".join(buf), end=k + 1)
        buf.append(c)
        k += 1
    # Unbalanced - take the rest.
    return BraceText(text="".join(buf), end=u16_len(src))


# Inverse of math_to_latex's `\text{…}` escaping. Single-pass so a decoded char isis
# never re-scanned. Longest control words first to avoid prefix ambiguity.
TEXT_UNESCAPES: tuple[tuple[str, str], ...] = (
    ("\\textbackslash{}", "\\"),
    ("\\textasciitilde{}", "~"),
    ("\\textasciicircum{}", "^"),
    ("\\{", "{"),
    ("\\}", "}"),
    ("\\$", "$"),
    ("\\&", "&"),
    ("\\#", "#"),
    ("\\_", "_"),
    ("\\%", "%"),
)


def unescape_text_latex(s: str) -> str:
    """Inverse of math_to_latex's `\\text{…}` escaping (single-pass, longest-first).

    """
    out: list[str] = []
    i = 0
    while i < len(s):
        if s[i] == "\\":
            hit = False
            for frm, to in TEXT_UNESCAPES:
                if s.startswith(frm, i):
                    out.append(to)
                    i += u16_len(frm)  
                    hit = True
                    break
            if hit:
                continue
        out.append(s[i])
        i += 1
    return "".join(out)


def tokenize(src: str) -> list[Tok]:
    out: list[Tok] = []
    i = 0
    n = len(src)  # code-point length
    while i < n:
        ch = src[i]
        if ch == "\\":
            # Control word (\alpha) or control symbol (\{, \\, \,).
            rest = src[i + 1 :]
            word = _WORD_RE.match(rest)
            if word is not None:
                w = word.group(0)
                out.append(Tok(k="cmd", v=w))
                i += 1 + u16_len(w)  
                # \text{…}-family: grab the following brace group as raw (spaced) text.
                if w in RAW_TEXT_CMDS:
                    j = i
                    while j < n and _WS.match(src[j]) is not None:
                        j += 1  # skip space before {
                    grp = capture_brace_text(src, j)
                    if grp is not None:
                        out.append(Tok(k="rawtext", v=unescape_text_latex(grp.text)))
                        i = grp.end
            elif rest[:1] == "\\":
                out.append(Tok(k="\\\\"))
                i += 2
            else:
                out.append(Tok(k="cmd", v=rest[0] if rest else ""))  # \{ \} \, \; \! \space
                i += 2
            continue
        if ch == "{":
            out.append(Tok(k="{"))
            i += 1
            continue
        if ch == "}":
            out.append(Tok(k="}"))
            i += 1
            continue
        if ch == "^":
            out.append(Tok(k="^"))
            i += 1
            continue
        if ch == "_":
            out.append(Tok(k="_"))
            i += 1
            continue
        if ch == "&":
            out.append(Tok(k="&"))
            i += 1
            continue
        if _WS.match(ch) is not None:
            i += 1  # whitespace is not significant in math
            continue
        out.append(Tok(k="char", v=ch))
        i += 1
    return out


# ── Parser ───────────────────────────────────────────────────────────────────


class Parser:

    __slots__ = ("i", "toks")

    def __init__(self, toks: list[Tok]) -> None:
        self.toks = toks
        self.i = 0

    def peek(self) -> Tok | None:
        return self.toks[self.i] if self.i < len(self.toks) else None

    def next(self) -> Tok | None:
        """Return the next token and advance, or ``None`` past the end."""
        t = self.peek()
        self.i += 1
        return t

    def parse_list(self, stop: Callable[[Tok], bool] | None = None) -> list[MathNode]:
        """Parse a list of atoms until a stop predicate (or end), applying scripts.

        """
        out: list[MathNode] = []
        while True:
            t = self.peek()
            if t is None or (stop is not None and stop(t)):
                break
            if t.k in ("^", "_"):
                self.apply_script(out, t.k)
                continue
            node = self.parse_atom()
            if node is not None:
                out.append(node)
        return out

    def apply_script(self, out: list[MathNode], kind: str) -> None:
        """
        x^a_b style, or \\sum_a^b - for a script/n-ary base the bound slot is
        filled in place (this is what gives \\sum/\\int real OMML limits instead
        of scripts).
        """
        self.next()  # consume ^ or _
        arg = self.parse_atom()
        if arg is None:
            arg = empty_math_row()
        base = out.pop() if out else empty_math_row()
        if isinstance(base, (MathScript, MathNary)):
            if kind == "^":
                out.append(replace(base, sup=arg))
            else:
                out.append(replace(base, sub=arg))
        elif kind == "^":
            out.append(MathScript(base=base, sup=arg))
        else:
            out.append(MathScript(base=base, sub=arg))

    def nary_op(self, op: str) -> MathNode:
        r"""Parse a big operator (∑ ∫ ∏ …) into a real n-ary node: consume its bounds (`_`/`^`, in
        either order) and then the operand it applies to.

        The operand binds as the immediately following FACTOR (an atom plus any of its own
        scripts), which lands in `nary.body` so OMML export fills the `<m:e>` base instead of
        letting the summand float outside the `<m:nary>`. `\sum_{i=1}^{n} i`, `\int_a^b f`,
        and `\sum_i x^2` all bind correctly.
        """
        nary = MathNary(op=op, body=empty_math_row())
        while True:
            t = self.peek()
            if t is None or t.k not in ("_", "^"):
                break
            self.next()
            bound = self.parse_atom()
            if bound is None:
                bound = empty_math_row()
            if t.k == "^":
                nary = replace(nary, sup=bound)
            else:
                nary = replace(nary, sub=bound)
        nxt = self.peek()
        if nxt is not None and starts_nary_body(nxt):
            body = self.parse_factor()
            if body is not None:
                nary = replace(nary, body=body)
        return nary

    def parse_factor(self) -> MathNode | None:
        """Parse one factor - an atom together with any scripts applied to it
        (`x`, `x^2`, `a_i^2`). Reuses the same script-folding as parseList.

        """
        atom = self.parse_atom()
        if atom is None:
            return None
        stack: list[MathNode] = [atom]
        while True:
            t = self.peek()
            if t is None or t.k not in ("^", "_"):
                break
            self.apply_script(stack, t.k)
        return stack[-1]

    def parse_atom(self) -> MathNode | None:
        """Parse a single atom (group, command, or character).

        """
        t = self.next()
        if t is None:
            return None
        if t.k == "{":
            lst = self.parse_list(lambda x: x.k == "}")
            nxt = self.peek()
            if nxt is not None and nxt.k == "}":
                self.next()  # consume closing brace
            return self.row(lst, True)
        if t.k == "}":
            return None  # unbalanced - ignore
        if t.k in ("&", "\\\\"):
            return None  # only meaningful inside environments
        if t.k == "char":
            return char_node(t.v)
        if t.k == "rawtext":
            return MathText(text=t.v)  # stray text group (no preceding \text)
        if t.k == "cmd":
            return self.command(t.v)
        return None

    def row(self, children: list[MathNode], collapse: bool = False) -> MathNode:
        if collapse and len(children) == 1:
            return children[0]
        return MathRow(children=tuple(children))

    def arg(self) -> MathNode:
        """Consume one mandatory `{...}` argument (or the next single atom).

        """
        t = self.peek()
        if t is not None and t.k == "{":
            self.next()
            lst = self.parse_list(lambda x: x.k == "}")
            nxt = self.peek()
            if nxt is not None and nxt.k == "}":
                self.next()  # consume closing brace
            return self.row(lst, True)
        atom = self.parse_atom()
        return atom if atom is not None else empty_math_row()

    def raw_text_arg(self) -> str:
        """Consume a `\\text`-family argument as raw (whitespace-preserving)
        text. The tokenizer already captured the brace group as one `rawtext`
        token; fall back to a math atom flattened to text if it wasn't
        (e.g. `\\text x`).

        """
        t = self.peek()
        if t is not None and t.k == "rawtext":
            self.next()
            return t.v
        return plain_text(self.arg())

    def opt_arg(self) -> MathNode | None:
        """Consume an optional `[...]` argument; returns null if absent.

        """
        t = self.peek()
        if t is not None and t.k == "char" and t.v == "[":
            self.next()
            inner = self.parse_list(lambda x: x.k == "char" and x.v == "]")
            nxt = self.peek()
            if nxt is not None and nxt.k == "char" and nxt.v == "]":
                self.next()
            return self.row(inner, True)
        return None

    def command(self, name: str) -> MathNode | None:
        if name in GREEK:
            return MathIdent(text=GREEK[name])
        if name in OPS:
            return MathOperator(text=OPS[name])
        # Big operators are true n-ary objects: `_`/`^` fill their bounds and the
        # following operand (summand / integrand) binds into the body, so OMML
        # export emits a real `<m:nary>` with a populated `<m:e>` base.
        if name in BIG:
            return self.nary_op(BIG[name])
        if name in FUNCS:
            return MathIdent(text=name, variant="normal")
        if name in STYLES:
            variant = STYLES[name]
            inner = self.arg()
            return apply_variant(inner, variant)
        if name in ACCENTS:
            base = self.arg()
            return MathLimit(
                base=base, over=MathOperator(text=ACCENTS[name]), accent=True
            )
        if name in ("frac", "dfrac", "tfrac"):
            num = self.arg()
            den = self.arg()
            return MathFrac(num=num, den=den)
        if name in ("binom", "choose"):
            num = self.arg()
            den = self.arg()
            return MathFenced(
                open="(", close=")", child=MathFrac(num=num, den=den, thickness="0")
            )
        if name == "sqrt":
            index = self.opt_arg()
            radicand = self.arg()
            if index is not None:
                return MathRadical(radicand=radicand, index=index)
            return MathRadical(radicand=radicand)
        if name in ("text", "mbox", "operatorname"):
            return MathText(text=self.raw_text_arg())
        if name in ("overset", "stackrel"):
            over = self.arg()
            return MathLimit(base=self.arg(), over=over)
        if name == "underset":
            under = self.arg()
            return MathLimit(base=self.arg(), under=under)
        if name == "phantom":
            # Only full \phantom maps cleanly: the model has no horizontal/vertical
            # axis, so \hphantom / \vphantom are left to fall through (they would
            # change meaning if round-tripped back as a plain \phantom).
            return MathPhantom(child=self.arg())
        if name == "left":
            return self.left_right()
        if name == "right":
            return None  # handled by leftRight
        if name == "begin":
            return self.environment()
        if name == "end":
            return None
        if name == "quad":
            return MathSpace(width_em=1.0)
        if name == "qquad":
            return MathSpace(width_em=2.0)
        if name == ",":
            return MathSpace(width_em=0.167)
        if name in (":", ">"):
            return MathSpace(width_em=0.222)
        if name == ";":
            return MathSpace(width_em=0.278)
        if name == "!":
            return MathSpace(width_em=-0.167)
        if name == " ":
            return MathSpace(width_em=0.25)
        if name == "{":
            return MathOperator(text="{")
        if name == "}":
            return MathOperator(text="}")
        if name == "|":
            return MathOperator(text="‖")
        if name == "lim":
            return MathIdent(text="lim", variant="normal")
        # Unknown command - show its name as text rather than failing.
        return MathText(text=name)

    def left_right(self) -> MathNode:
        r"""\left<delim> … \right<delim>.

        """
        open_ = self.delim()
        inner = self.parse_list(lambda t: t.k == "cmd" and t.v == "right")
        nxt = self.peek()
        if nxt is not None and nxt.k == "cmd" and nxt.v == "right":
            self.next()
        close = self.delim()
        return MathFenced(open=open_, close=close, child=self.row(inner))

    def delim(self) -> str:
        r"""Read a delimiter token after \left / \right (a char like ( or a
        command).

        """
        t = self.next()
        if t is None:
            return ""
        if t.k == "char":
            return FENCES.get(t.v, t.v)
        if t.k == "cmd":
            return FENCES.get("\\" + t.v, OPS.get(t.v, ""))
        return ""

    def environment(self) -> MathNode:
        r"""\begin{env} … \end{env} - matrices and cases.

        """
        env_name = plain_text(self.arg())
        fence = ENV_FENCES.get(env_name, ("", ""))
        rows: list[tuple[MathNode, ...]] = []
        row: list[MathNode] = []
        cell: list[MathNode] = []

        def flush_cell() -> None:
            nonlocal cell
            row.append(self.row(cell))
            cell = []

        def flush_row() -> None:
            nonlocal row
            flush_cell()
            rows.append(tuple(row))
            row = []

        while True:
            t = self.peek()
            if t is None:
                break
            if t.k == "cmd" and t.v == "end":
                self.next()
                self.arg()
                break
            if t.k == "&":
                self.next()
                flush_cell()
                continue
            if t.k == "\\\\":
                self.next()
                flush_row()
                continue
            node = self.parse_atom()
            if node is not None:
                cell.append(node)
        if cell or row:
            flush_row()
        matrix: MathNode = MathMatrix(rows=tuple(rows))
        if not fence[0] and not fence[1]:
            return matrix
        return MathFenced(open=fence[0], close=fence[1], child=matrix)


# ── Helpers ──────────────────────────────────────────────────────────────────

OP_CHARS: frozenset[str] = frozenset("+-*/=<>(),.;:!|[]'±×÷")

# Commands that do NOT yield an operand: explicit spacing (`\quad \, \; \! …`,
# which become `space` nodes) and the structural enders `\right` / `\end`
# (handled by their openers, not standalone). Mirrors `command()` - these must
# not be pulled into a big operator's body.
NON_OPERAND_CMDS: frozenset[str] = frozenset(
    {"quad", "qquad", ",", ":", ">", ";", "!", " ", "right", "end"}
)

_ALPHA_RE = re.compile("[A-Za-z]")
_ALNUM_RE = re.compile("[A-Za-z0-9]")
_DIGIT_RE = re.compile("[0-9]")


def starts_nary_body(t: Tok) -> bool:
    """Whether `t` begins an operand that a big operator should bind as its body.
    Groups, `\\text` runs, and operand-producing commands do; so do alphanumeric
    atoms. Operators, relations, punctuation, fences, spacing/structural commands,
    and the structural tokens (`^ _ } & \\`) do NOT - they parse as ordinary
    siblings, leaving the body empty (e.g. the trailing `= S` in
    `\\sum_{i} a_i = S`).

    """
    if t.k in ("{", "rawtext"):
        return True
    if t.k == "cmd":
        return t.v not in NON_OPERAND_CMDS
    if t.k == "char":
        return _ALNUM_RE.match(t.v) is not None
    return False


def char_node(ch: str) -> MathNode:
    if _DIGIT_RE.match(ch) is not None:
        return MathNumber(text=ch)
    if _ALPHA_RE.match(ch) is not None:
        return MathIdent(text=ch)
    if ch in OP_CHARS:
        return MathOperator(text=ch)
    return MathOperator(text=ch)


def apply_variant(node: MathNode, variant: MathVariant) -> MathNode:
    """Re-tag identifiers/numbers inside a node with a math variant (for
    `\\mathbb{R}`, `\\mathbb{1}`, `\\mathtt{0}`, …). Numbers carry the style too
    so blackboard / monospace digits survive (mirrors the identifier path).

    """
    if isinstance(node, (MathIdent, MathNumber)):
        return replace(node, variant=variant)
    if isinstance(node, MathRow):
        return replace(
            node, children=tuple(apply_variant(c, variant) for c in node.children)
        )
    return node


def plain_text(node: MathNode) -> str:
    """Flatten a node to plain text (for \\text / env names).

    """
    if isinstance(node, (MathIdent, MathNumber, MathOperator, MathText)):
        return node.text
    if isinstance(node, MathRow):
        return "".join(plain_text(c) for c in node.children)
    return ""


def latex_to_math(src: str) -> MathRow:
    """Parse a LaTeX math string into an equation root row.

    """
    parser = Parser(tokenize(src))
    return MathRow(children=tuple(parser.parse_list()))
