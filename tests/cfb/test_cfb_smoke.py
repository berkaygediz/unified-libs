# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

from unified_libs.cfb import CfbEntry, CfbError, CfbFile


def test_cfb_rejects_invalid_container() -> None:
    try:
        CfbFile(b"not a compound file")
    except CfbError as exc:
        assert "signature" in str(exc).lower() or "compound" in str(exc).lower()
    else:
        raise AssertionError("CfbFile accepted invalid bytes")
    assert CfbEntry.__name__ == "CfbEntry"
