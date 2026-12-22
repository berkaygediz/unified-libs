# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""unified-libs MathML, OMML, and LaTeX conversion library."""

from __future__ import annotations

from .from_omml import omml_to_mathml
from .latex import ACCENTS, BIG, GREEK, OPS, latex_to_math
from .parse import parse_mathml
from .serialize import math_node_to_mathml, serialize_mathml
from .to_latex import math_to_latex
from .to_omml import mathml_to_omml
from .xml_node import (
    attr,
    child_by_local,
    child_els,
    local,
    math_on,
    math_val,
    text,
)

__all__ = [
    "ACCENTS",
    "BIG",
    "GREEK",
    "OPS",
    "attr",
    "child_by_local",
    "child_els",
    "latex_to_math",
    "local",
    "math_node_to_mathml",
    "math_on",
    "math_to_latex",
    "math_val",
    "mathml_to_omml",
    "omml_to_mathml",
    "parse_mathml",
    "serialize_mathml",
    "text",
]
