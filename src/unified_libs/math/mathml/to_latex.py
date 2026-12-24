# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Convert the MathML abstract syntax tree to LaTeX."""

from __future__ import annotations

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
    MathUnknown,
    MathVariant,
)

from .latex import ACCENTS, BIG, GREEK, OPS

__all__ = ["math_to_latex"]


def _invert(table: dict[str, str]) -> dict[str, str]:
    """Invert a name-to-glyph table, keeping the first name as canonical.

    Table order puts the preferred spelling first, so ``leq`` wins over ``le``.
    """

    out: dict[str, str] = {}
    for name, glyph in table.items():
        if glyph not in out:
            out[glyph] = "\\" + name
    return out


GREEK_R: dict[str, str] = _invert(GREEK)
OPS_R: dict[str, str] = _invert(OPS)
BIG_R: dict[str, str] = _invert(BIG)
ACCENT_R: dict[str, str] = _invert(ACCENTS)

VARIANT_CMD: dict[MathVariant, str] = {
    "double-struck": "mathbb",
    "bold": "mathbf",
    "bold-italic": "boldsymbol",
    "normal": "mathrm",
    "sans-serif": "mathsf",
    "monospace": "mathtt",
    "script": "mathcal",
    "fraktur": "mathfrak",
    # Compound variants fromOmml can emit (m:scr + m:sty). LaTeX has no single
    # command for the bold/italic-qualified families, so we map to the family
    # command - the alphanumeric style survives; the bold/italic qualifier is the
    # documented lossy edge (better than dropping back to a plain identifier).
    "bold-fraktur": "mathfrak",
    "bold-script": "mathcal",
    "bold-sans-serif": "mathsf",
    "sans-serif-italic": "mathsf",
    "sans-serif-bold-italic": "mathsf",
}

ENV_FOR_FENCE: dict[str, str] = {
    "(": "pmatrix",
    "[": "bmatrix",
    "{": "Bmatrix",
    "|": "vmatrix",
    "‖": "Vmatrix",
}

TEXT_ESCAPES: dict[str, str] = {
    "\\": "\\textbackslash{}",
    "~": "\\textasciitilde{}",
    "^": "\\textasciicircum{}",
    "{": "\\{",
    "}": "\\}",
    "$": "\\$",
    "&": "\\&",
    "#": "\\#",
    "_": "\\_",
    "%": "\\%",
}


def _escape_text_latex(s: str) -> str:

    out = ""
    for ch in s:
        out += TEXT_ESCAPES.get(ch, ch)
    return out


def _space_cmd(em: float) -> str:

    if em >= 2:
        return "\\qquad"
    if em >= 1:
        return "\\quad"
    if em >= 0.27:
        return "\\;"
    if em >= 0.2:
        return "\\:"
    if em > 0:
        return "\\,"
    if em < 0:
        return "\\!"
    return ""


def _delim(ch: str) -> str:

    if ch == "{" or ch == "}":
        return "\\" + ch
    if ch == "‖":
        return "\\|"
    if ch == "⟨":
        return "\\langle"
    if ch == "⟩":
        return "\\rangle"
    if ch == "⌊":
        return "\\lfloor"
    if ch == "⌋":
        return "\\rfloor"
    if ch == "⌈":
        return "\\lceil"
    if ch == "⌉":
        return "\\rceil"
    return ch


def _matrix(rows: tuple[tuple[MathNode, ...], ...], env: str) -> str:

    body = " \\\\ ".join(" & ".join(_inner(cell) for cell in row) for row in rows)
    return f"\\begin{{{env}}} {body} \\end{{{env}}}"


def _fenced(n: MathFenced) -> str:

    if isinstance(n.child, MathMatrix):
        # `{` with no closing delimiter is the cases form; `{`+`}` is Bmatrix. Key
        # on BOTH delimiters so cases doesn't serialize back as \begin{Bmatrix}.
        env = "cases" if n.open == "{" and not n.close else ENV_FOR_FENCE.get(n.open)
        if env:
            return _matrix(n.child.rows, env)
    open_ch = n.open or "."
    close_ch = n.close or "."
    return f"\\left{_delim(open_ch)} {_inner(n.child)} \\right{_delim(close_ch)}"


def _inner(n: MathNode) -> str:

    return _node(n)[0]


def _arg(n: MathNode) -> str:

    tex, tight = _node(n)
    return tex if tight else f"{{{tex}}}"


def _node(n: MathNode) -> tuple[str, bool]:
    """Return the LaTeX for a node and whether it is a single atom.

    A single atom needs no braces when used as a script or an argument.
    """

    if isinstance(n, MathRow):
        parts = [_node(child) for child in n.children]
        return (" ".join(p[0] for p in parts), len(parts) <= 1)
    if isinstance(n, MathIdent):
        base = GREEK_R.get(n.text, n.text)
        if n.variant and n.variant != "italic" and n.variant in VARIANT_CMD:
            return (f"\\{VARIANT_CMD[n.variant]}{{{base}}}", True)
        return (base, len(base) == 1)
    if isinstance(n, MathNumber):
        # Numbers are upright by default, so EVERY variant is meaningful - `italic`
        # included (`\mathit{1}`), unlike identifiers where italic is the default.
        if n.variant == "italic":
            cmd: str | None = "mathit"
        elif n.variant:
            cmd = VARIANT_CMD.get(n.variant)
        else:
            cmd = None
        if cmd:
            return (f"\\{cmd}{{{n.text}}}", True)
        return (n.text, len(n.text) == 1)
    if isinstance(n, MathOperator):
        tex = OPS_R.get(n.text) or BIG_R.get(n.text) or n.text
        return (tex, len(n.text) == 1)
    if isinstance(n, MathText):
        # Special LaTeX chars in ordinary text must be escaped or the output is
        # invalid LaTeX. The LaTeX parser's raw-text capture unescapes the inverse,
        # so `\text{…}` still round-trips through the parser.
        return (f"\\text{{{_escape_text_latex(n.text)}}}", True)
    if isinstance(n, MathSpace):
        return (_space_cmd(n.width_em if n.width_em is not None else 0.0), True)
    if isinstance(n, MathFrac):
        if n.linear:
            return (f"{{{_inner(n.num)}}}/{{{_inner(n.den)}}}", False)
        head = "\\binom" if n.thickness == "0" else "\\frac"
        return (f"{head}{{{_inner(n.num)}}}{{{_inner(n.den)}}}", True)
    if isinstance(n, MathScript):
        base = _arg(n.base)
        sub = f"_{{{_inner(n.sub)}}}" if n.sub is not None else ""
        sup = f"^{{{_inner(n.sup)}}}" if n.sup is not None else ""
        return (f"{base}{sub}{sup}", False)
    if isinstance(n, MathRadical):
        if n.index is not None:
            return (f"\\sqrt[{_inner(n.index)}]{{{_inner(n.radicand)}}}", True)
        return (f"\\sqrt{{{_inner(n.radicand)}}}", True)
    if isinstance(n, MathFenced):
        return (_fenced(n), True)
    if isinstance(n, MathLimit):
        # Accent (hat/bar/vec…) → the accent command.
        if n.accent and n.over is not None and isinstance(n.over, (MathOperator, MathIdent)):
            cmd = ACCENT_R.get(n.over.text)
            if cmd:
                return (f"{cmd}{{{_inner(n.base)}}}", True)
        # Big operator with limits → the natural ∑_{}^{} form (round-trips, and
        # the layout puts the scripts under/over in display style).
        if isinstance(n.base, MathOperator) and n.base.text in BIG_R:
            sub = f"_{{{_inner(n.under)}}}" if n.under is not None else ""
            sup = f"^{{{_inner(n.over)}}}" if n.over is not None else ""
            return (f"{BIG_R[n.base.text]}{sub}{sup}", False)
        t = _arg(n.base)
        if n.under is not None:
            t = f"\\underset{{{_inner(n.under)}}}{{{t}}}"
        if n.over is not None:
            t = f"\\overset{{{_inner(n.over)}}}{{{t}}}"
        return (t, True)
    if isinstance(n, MathNary):  
        sub = f"_{{{_inner(n.sub)}}}" if n.sub is not None else ""
        sup = f"^{{{_inner(n.sup)}}}" if n.sup is not None else ""
        if n.hide_op:
            # Keep the bounds and body, but omit the operator glyph. A leading
            # empty group gives the scripts a valid LaTeX base.
            if sub or sup:
                return (f"{{}}{sub}{sup} {_inner(n.body)}", False)
            return (_inner(n.body), False)
        op = BIG_R.get(n.op) or OPS_R.get(n.op) or n.op
        return (f"{op}{sub}{sup} {_inner(n.body)}", False)
    if isinstance(n, MathMatrix):  
        return (_matrix(n.rows, "matrix"), True)
    if isinstance(n, MathPhantom):  
        return (f"\\phantom{{{_inner(n.child)}}}", True)
    if isinstance(n, MathUnknown):  
        # Don't silently erase - emit a visible placeholder so the equation isn't
        # quietly truncated when re-serialized to LaTeX.
        return ("\\square", True)
    raise AssertionError(f"unhandled math node: {n!r}")  # exhaustiveness


def math_to_latex(root: MathRow) -> str:
    """
    LaTeX string. NB: no global whitespace collapse - that would rewrite the
    spaces inside ``\\text{…}`` (which the LaTeX parser now preserves), so
    ``\\text{a  b}`` round-trips verbatim."""

    return " ".join(_inner(child) for child in root.children).strip()
