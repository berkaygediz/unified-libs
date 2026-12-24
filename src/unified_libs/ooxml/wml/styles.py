# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Parse and resolve WordprocessingML paragraph, character, table and numbering styles.

The implementation is split across the internal ``_style_parse``,
``_style_merge`` and ``_style_resolver`` modules; this module preserves the
complete import surface.
"""

from __future__ import annotations

from ._style_merge import _FIELD_CACHE as _FIELD_CACHE
from ._style_merge import RUN_TOGGLES as RUN_TOGGLES
from ._style_merge import _defined as _defined
from ._style_merge import _fields_of as _fields_of
from ._style_merge import _overrides as _overrides
from ._style_merge import (
    merge_props,
    merge_run,
)
from ._style_parse import (
    EMPTY_STYLES,
    ResolvedTableStyle,
    StyleDef,
    StylesData,
    TblCondDef,
    parse_styles_xml,
)
from ._style_resolver import _LAYER_CACHE_MAX as _LAYER_CACHE_MAX
from ._style_resolver import _MAX_CHAIN_DEPTH as _MAX_CHAIN_DEPTH
from ._style_resolver import _PARA_RESULT_CACHE_MAX as _PARA_RESULT_CACHE_MAX
from ._style_resolver import _RUN_RESULT_CACHE_MAX as _RUN_RESULT_CACHE_MAX
from ._style_resolver import (
    StyleResolver,
    create_style_resolver,
    resolve_table_style,
)
from ._style_resolver import _chain_of as _chain_of
from ._style_resolver import _is_heading_label as _is_heading_label
from ._style_resolver import _StyleResolver as _StyleResolver
from ._style_resolver import _translate_theme as _translate_theme

__all__ = [
    "EMPTY_STYLES",
    "ResolvedTableStyle",
    "StyleDef",
    "StyleResolver",
    "StylesData",
    "TblCondDef",
    "create_style_resolver",
    "merge_props",
    "merge_run",
    "parse_styles_xml",
    "resolve_table_style",
]
