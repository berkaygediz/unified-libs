# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Known-answer, boundary, and validation tests for ODTTF obfuscation."""

from __future__ import annotations

import re

import pytest

from unified_libs.odttf import deobfuscate_odttf, new_font_key, obfuscate_odttf

KEY = "00112233-4455-6677-8899-aabbccddeeff"
KEY_COMPACT = KEY.replace("-", "")
KNOWN_CIPHERTEXT = bytes.fromhex(
    "ffefdfcfbfaf9f8f7f6f5f4f3f2f1f0"
    "fefffcfdfafbf8f9f6f7f4f5f2f3f0f1f"
)


def test_known_answer_vector_and_equivalent_key_formats() -> None:
    plain = bytes(range(32))
    protected = obfuscate_odttf(plain, KEY)
    assert protected == KNOWN_CIPHERTEXT
    assert obfuscate_odttf(plain, KEY_COMPACT) == KNOWN_CIPHERTEXT
    assert obfuscate_odttf(plain, KEY.upper()) == KNOWN_CIPHERTEXT
    assert deobfuscate_odttf(protected, KEY) == plain
    assert deobfuscate_odttf(protected, KEY_COMPACT) == plain


def test_exactly_32_bytes_is_the_boundary_and_trailing_bytes_are_untouched() -> None:
    plain = bytes(range(48))
    protected = obfuscate_odttf(plain, KEY)
    assert protected[:32] != plain[:32]
    assert protected[:32] == KNOWN_CIPHERTEXT
    assert protected[32:] == plain[32:]
    assert deobfuscate_odttf(protected, KEY) == plain

    with pytest.raises(ValueError, match="at least 32 bytes"):
        obfuscate_odttf(bytes(range(31)), KEY)
    assert deobfuscate_odttf(bytes(range(32)), KEY) == KNOWN_CIPHERTEXT


@pytest.mark.parametrize(
    "bad_key",
    [
        "",
        "00112233445566778899aabbccddee",
        "00112233445566778899aabbccddeeff0",
        "00112233-4455-6677-8899-aabbccddee-ff",
        "{00112233-4455-6677-8899-aabbccddeeff}",
        " 00112233-4455-6677-8899-aabbccddeeff",
        "00112233-4455-6677-8899-aabbccddeeff ",
        "00112233 4455 6677 8899 aabbccddeeff",
        "00112233-4455-6677-8899-aabbccddeegg",
        "00112233-4455-6677-8899-aabbccddeef\u00e9",
        "\uff10\uff10\uff11\uff11\uff12\uff12\uff13\uff13\uff14\uff14\uff15\uff15"
        "\uff16\uff16\uff17\uff17\uff18\uff18\uff19\uff19\uff1a\uff1a\uff1b\uff1b"
        "\uff1c\uff1c\uff1d\uff1d\uff1e\uff1e\uff1f\uff1f",
    ],
)
def test_invalid_keys_raise_clear_value_error(bad_key: str) -> None:
    with pytest.raises(ValueError, match="fontKey"):
        obfuscate_odttf(bytes(range(32)), bad_key)


def test_non_string_key_is_rejected() -> None:
    with pytest.raises(ValueError, match="fontKey"):
        obfuscate_odttf(bytes(range(32)), None)  # type: ignore[arg-type]


def test_new_font_key_is_a_valid_standard_guid() -> None:
    key = new_font_key()
    assert re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", key
    )
    plain = bytes(range(32))
    assert deobfuscate_odttf(obfuscate_odttf(plain, key), key) == plain
