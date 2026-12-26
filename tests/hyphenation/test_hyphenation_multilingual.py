# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Multilingual hyphenation regression tests (Turkish TDK + European scripts)."""

from __future__ import annotations

import pytest

from unified_libs.hyphenation import (
    SOFT_HYPHEN,
    break_positions,
    hyphenate_text,
    is_language_supported,
    normalize_language,
    supported_languages,
)


def _split(word: str, lang: str, **kwargs: int) -> str:
    return hyphenate_text(word, lang=lang, **kwargs).replace(SOFT_HYPHEN, "-")


@pytest.mark.parametrize(
    ("word", "expected"),
    [
        ("bilgisayar", "bil-gi-sa-yar"),
        ("türkçe", "türk-çe"),
        ("araba", "ara-ba"),  # TDK: never leave a single letter at line start/end
        ("uçurtma", "uçurt-ma"),
        ("saat", "sa-at"),
        ("müdafaa", "mü-da-faa"),  # TDK: never leave trailing single vowel
        ("ilkokul", "il-ko-kul"),
        ("başöğretmen", "ba-şöğ-ret-men"),
        ("kontrol", "kont-rol"),
        ("santral", "sant-ral"),
        ("elektrik", "elekt-rik"),
        ("gençlik", "genç-lik"),
        ("altlık", "alt-lık"),
        ("İSTANBUL", "İS-TAN-BUL"),
        ("ISPARTA", "IS-PAR-TA"),
        ("öğrencilerimiz", "öğ-ren-ci-le-ri-miz"),
        ("Cumhuriyet", "Cum-hu-ri-yet"),
    ],
)
def test_turkish_tdk_syllabification(word: str, expected: str) -> None:
    assert _split(word, "tr") == expected
    assert _split(word, "tr-TR") == expected


def test_turkish_min_bounds_and_skip_all_caps() -> None:
    assert _split("araba", "tr", min_left=1, min_right=1) == "a-ra-ba"
    assert _split("aile", "tr", min_left=1, min_right=1) == "a-i-le"
    assert hyphenate_text("İSTANBUL bilgisayar TBMM", lang="tr", skip_all_caps=True) == (
        f"İSTANBUL bil{SOFT_HYPHEN}gi{SOFT_HYPHEN}sa{SOFT_HYPHEN}yar TBMM"
    )
    assert hyphenate_text("POSITION teachers", lang="en", skip_all_caps=True) == (
        f"POSITION teach{SOFT_HYPHEN}ers"
    )


@pytest.mark.parametrize(
    ("lang", "word"),
    [
        ("az-AZ", "Azərbaycan"),
        ("de-DE", "Verarbeitung"),
        ("fr-FR", "ordinateur"),
        ("es-ES", "documento"),
        ("it-IT", "documento"),
        ("pt-BR", "documento"),
        ("pl-PL", "dokumentacja"),
        ("ru-RU", "программа"),
        ("ru-RU", "компьютер"),
        ("nl-NL", "documentatie"),
        ("sv-SE", "dokumentation"),
    ],
)
def test_multilingual_european_and_cyrillic_languages_produce_valid_breaks(
    lang: str, word: str
) -> None:
    assert is_language_supported(lang) is True
    positions = break_positions(word, lang=lang)
    assert len(positions) >= 1
    assert all(2 <= p <= len(word) - 2 for p in positions)
    # Russian breaks must never start a continuation line with ь, ъ, or й.
    if lang.startswith("ru"):
        for p in positions:
            assert word[p].lower() not in ("ь", "ъ", "й")


def test_language_normalization_and_unsupported_languages() -> None:
    assert normalize_language("tr-TR") == "tr"
    assert normalize_language("pt_BR") == "pt"
    assert normalize_language(None) == "en"
    assert "tr" in supported_languages()
    assert "en" in supported_languages()
    assert is_language_supported("ja-JP") is False
    assert is_language_supported("zh-CN") is False
    assert break_positions("日本語テスト", lang="ja-JP") == ()
