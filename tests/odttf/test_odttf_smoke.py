# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

import uuid

from unified_libs.odttf import deobfuscate_odttf, new_font_key, obfuscate_odttf


def test_odttf_roundtrip_and_key_validation() -> None:
    data = bytes(range(64))
    key = str(uuid.UUID("00112233-4455-6677-8899-aabbccddeeff"))
    protected = obfuscate_odttf(data, key)
    assert protected != data
    assert deobfuscate_odttf(protected, key) == data
    assert len(new_font_key()) == 36
    try:
        obfuscate_odttf(b"short", key)
    except ValueError:
        pass
    else:
        raise AssertionError("short data accepted")
