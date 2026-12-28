#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Verify a built and installed unified-libs wheel.

Checks the wheel archive for the expected metadata version, all 19 library
packages, their ``py.typed`` markers, and the license/notice files, then
verifies that the currently installed ``unified_libs`` package resolves from
the environment's ``site-packages`` and imports all 19 subpackages at the
expected version.
"""

from __future__ import annotations

import argparse
import importlib
import re
import sysconfig
import tomllib
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

def _default_version() -> str:
    """Return the project version declared in ``pyproject.toml``."""
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return str(data["project"]["version"])
PACKAGES = (
    "cfb",
    "hyphenation",
    "math",
    "metafile",
    "msdoc",
    "numfmt",
    "ods",
    "odttf",
    "ooxml",
    "ooxml_crypto",
    "opc",
    "sheet",
    "svg",
    "table_formula",
    "textprep",
    "unicode_text",
    "xls",
    "xlsx",
    "xml",
)
LICENSE_FILES = (
    "LICENSE",
    "NOTICE",
    "THIRD_PARTY_NOTICES.md",
    "STIX-Two-Math-LICENSE.txt",
)
_VERSION_RE = re.compile(r"^Version:\s*(.+?)\s*$", re.MULTILINE)


def _is_within(path: Path, root: Path) -> bool:
    path = path.resolve()
    root = root.resolve()
    return path == root or root in path.parents


def _find_wheel(expected: str, explicit: Path | None) -> Path:
    if explicit is not None:
        if not explicit.is_file():
            raise SystemExit(f"wheel not found: {explicit}")
        return explicit
    matches = sorted((REPO_ROOT / "dist").glob(f"unified_libs-{expected}-*.whl"))
    if len(matches) != 1:
        raise SystemExit(f"expected one wheel for {expected} in dist/, found {matches}")
    return matches[0]


def check_wheel(wheel: Path, expected: str) -> None:
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        metadata_files = [n for n in names if n.endswith(".dist-info/METADATA")]
        if len(metadata_files) != 1:
            raise SystemExit(f"expected one METADATA file in {wheel}, found {metadata_files}")
        metadata = archive.read(metadata_files[0]).decode("utf-8")
        match = _VERSION_RE.search(metadata)
        if match is None:
            raise SystemExit("wheel METADATA has no Version field")
        wheel_version = match.group(1)
        if wheel_version != expected:
            raise SystemExit(f"wheel version {wheel_version!r} != expected {expected!r}")
        if "unified_libs/py.typed" not in names:
            raise SystemExit("wheel is missing unified_libs/py.typed")
        for package in PACKAGES:
            init_name = f"unified_libs/{package}/__init__.py"
            typed_name = f"unified_libs/{package}/py.typed"
            if init_name not in names:
                raise SystemExit(f"wheel is missing {init_name}")
            if typed_name not in names:
                raise SystemExit(f"wheel is missing {typed_name}")
        basenames = {Path(name).name for name in names}
        for license_file in LICENSE_FILES:
            if license_file not in basenames:
                raise SystemExit(f"wheel is missing license file {license_file}")


def check_installed(expected: str) -> None:
    import unified_libs

    if unified_libs.__version__ != expected:
        raise SystemExit(
            f"installed unified_libs version {unified_libs.__version__!r} != {expected!r}"
        )
    purelib = Path(sysconfig.get_paths()["purelib"])
    package_root = Path(unified_libs.__file__).resolve().parent
    if not _is_within(package_root, purelib):
        raise SystemExit(
            f"unified_libs resolves from {package_root}, outside site-packages {purelib.resolve()}"
        )
    if not (package_root / "py.typed").is_file():
        raise SystemExit(f"installed package is missing {package_root / 'py.typed'}")
    for package in PACKAGES:
        module = importlib.import_module(f"unified_libs.{package}")
        module_file = Path(module.__file__ or "").resolve()
        if not _is_within(module_file, purelib):
            raise SystemExit(
                f"unified_libs.{package} resolves from {module_file}, outside {purelib.resolve()}"
            )
        typed = module_file.parent / "py.typed"
        if not typed.is_file():
            raise SystemExit(f"installed package is missing {typed}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "version",
        nargs="?",
        help="expected package version (defaults to pyproject.toml)",
    )
    parser.add_argument("--wheel", type=Path, help="path to the built wheel")
    args = parser.parse_args(argv)
    version = args.version or _default_version()
    wheel = _find_wheel(version, args.wheel)
    check_wheel(wheel, version)
    check_installed(version)
    print(
        f"wheel smoke OK: unified-libs {version} "
        f"({len(PACKAGES)} packages, py.typed, licenses) from {wheel.name}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
