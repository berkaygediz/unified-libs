# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors
"""Regression tests verifying unified-libs version parity and README freshness."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import unified_libs

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_pyproject_version_matches_package_init() -> None:
    meta = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert meta["project"]["version"] == unified_libs.__version__


def test_readme_documents_every_subpackage_and_avoids_hardcoded_wheel_version() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert not re.search(r"unified_libs-\d+\.\d+\.\d+-py3-none-any\.whl", readme)
    src_root = REPO_ROOT / "src" / "unified_libs"
    subpackages = sorted(
        p.name for p in src_root.iterdir() if p.is_dir() and (p / "__init__.py").is_file()
    )
    assert len(subpackages) >= 19
    for pkg in subpackages:
        assert f"unified_libs.{pkg}" in readme, f"Missing {pkg} in README.md"
