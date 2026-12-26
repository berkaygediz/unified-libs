# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Rule-based multilingual hyphenation tables and algorithms (pure stdlib).

Covers Turkish (TDK syllabification rules) and Azerbaijani, plus Western/Central/
Eastern European Latin and Cyrillic scripts (``de``, ``fr``, ``es``, ``it``,
``pt``, ``pl``, ``ru``, ``nl``, ``sv``). English (``en``) continues to use the
committed Moby Hyphenator II table in :mod:`unified_libs.hyphenation.hyphenation`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

__all__ = [
    "SUPPORTED_LANGUAGES",
    "is_language_supported",
    "language_min_bounds",
    "normalize_language",
    "rule_break_positions",
    "supported_languages",
    "turkish_lower",
]


@dataclass(frozen=True, slots=True)
class _LanguageSpec:
    code: str
    vowels: frozenset[str]
    min_left: int
    min_right: int
    #: Two-letter consonant clusters that stay together as a syllable onset.
    onset_clusters: frozenset[str] = frozenset()
    #: Indivisible digraphs/trigraphs (never split internally).
    indivisible: frozenset[str] = frozenset()
    #: Extra trailing characters that attach to the preceding syllable (e.g. Russian ь, ъ, й).
    coda_attach: frozenset[str] = frozenset()


_LATIN_ONSETS: Final[frozenset[str]] = frozenset(
    {
        "bl",
        "br",
        "cl",
        "cr",
        "dr",
        "fl",
        "fr",
        "gl",
        "gr",
        "kl",
        "kr",
        "pl",
        "pr",
        "tr",
        "vr",
    }
)

_TR_VOWELS: Final[frozenset[str]] = frozenset("aeıioöuüâîû")
_AZ_VOWELS: Final[frozenset[str]] = frozenset("aeəıioöuüâîû")

_LANG_SPECS: Final[dict[str, _LanguageSpec]] = {
    "tr": _LanguageSpec(
        code="tr",
        vowels=_TR_VOWELS,
        min_left=2,
        min_right=2,
    ),
    "az": _LanguageSpec(
        code="az",
        vowels=_AZ_VOWELS,
        min_left=2,
        min_right=2,
    ),
    "de": _LanguageSpec(
        code="de",
        vowels=frozenset("aeiouyäöü"),
        min_left=2,
        min_right=2,
        onset_clusters=_LATIN_ONSETS | frozenset({"ch", "pf", "ph", "qu", "sp", "st", "th", "tr"}),
        indivisible=frozenset({"sch", "ch", "ck", "ph", "qu", "st", "th", "pf"}),
    ),
    "fr": _LanguageSpec(
        code="fr",
        vowels=frozenset("aeiouyàâäéèêëîïôöùûüÿœæ"),
        min_left=2,
        min_right=2,
        onset_clusters=_LATIN_ONSETS | frozenset({"ch", "gn", "ph", "qu", "th"}),
        indivisible=frozenset({"ch", "gn", "ph", "qu", "th"}),
    ),
    "es": _LanguageSpec(
        code="es",
        vowels=frozenset("aeiouyáéíóúü"),
        min_left=2,
        min_right=2,
        onset_clusters=_LATIN_ONSETS | frozenset({"ch", "ll", "rr", "qu", "gu"}),
        indivisible=frozenset({"ch", "ll", "rr", "qu", "gu"}),
    ),
    "it": _LanguageSpec(
        code="it",
        vowels=frozenset("aeiouàèéìíîòóùú"),
        min_left=2,
        min_right=2,
        onset_clusters=_LATIN_ONSETS | frozenset({"ch", "gh", "gl", "gn", "qu", "sc"}),
        indivisible=frozenset({"ch", "gh", "gl", "gn", "qu", "sc"}),
    ),
    "pt": _LanguageSpec(
        code="pt",
        vowels=frozenset("aeiouyáàâãéêíóôõúü"),
        min_left=2,
        min_right=2,
        onset_clusters=_LATIN_ONSETS | frozenset({"ch", "lh", "nh", "qu", "gu"}),
        indivisible=frozenset({"ch", "lh", "nh", "qu", "gu"}),
    ),
    "pl": _LanguageSpec(
        code="pl",
        vowels=frozenset("aeiouyąęó"),
        min_left=2,
        min_right=2,
        onset_clusters=_LATIN_ONSETS | frozenset({"ch", "cz", "dz", "dź", "dż", "rz", "sz"}),
        indivisible=frozenset({"ch", "cz", "dz", "dź", "dż", "rz", "sz"}),
    ),
    "ru": _LanguageSpec(
        code="ru",
        vowels=frozenset("аеёиоуыэюя"),
        min_left=2,
        min_right=2,
        onset_clusters=frozenset(
            {
                "бл",
                "бр",
                "вл",
                "вр",
                "гл",
                "гр",
                "дл",
                "др",
                "кл",
                "кр",
                "пл",
                "пр",
                "сл",
                "см",
                "сн",
                "сп",
                "ст",
                "тр",
                "фл",
                "фр",
                "хл",
                "хр",
            }
        ),
        coda_attach=frozenset("ьъй"),
    ),
    "nl": _LanguageSpec(
        code="nl",
        vowels=frozenset("aeiouyáéíóúäëïöü"),
        min_left=2,
        min_right=2,
        onset_clusters=_LATIN_ONSETS | frozenset({"ch", "kw", "qu", "sp", "st"}),
        indivisible=frozenset({"sch", "ch", "ng", "qu"}),
    ),
    "sv": _LanguageSpec(
        code="sv",
        vowels=frozenset("aeiouyåäö"),
        min_left=2,
        min_right=2,
        onset_clusters=_LATIN_ONSETS | frozenset({"sk", "sp", "st", "sv", "tr"}),
        indivisible=frozenset({"sch", "sj", "sk", "stj", "tj", "ch", "ng", "ck"}),
    ),
}

SUPPORTED_LANGUAGES: Final[tuple[str, ...]] = ("en", *sorted(_LANG_SPECS))


def supported_languages() -> tuple[str, ...]:
    """Return sorted BCP-47 primary language codes supported by hyphenation."""
    return SUPPORTED_LANGUAGES


def normalize_language(lang: str | None) -> str:
    """Normalize a BCP-47 tag (e.g. ``'tr-TR'``, ``'en_US'``) to its primary code."""
    if not lang:
        return "en"
    cleaned = lang.strip().replace("_", "-").lower()
    if not cleaned:
        return "en"
    return cleaned.split("-", 1)[0]


def is_language_supported(lang: str | None) -> bool:
    """Return ``True`` when ``lang`` resolves to a supported hyphenation language."""
    if not lang:
        return False
    code = normalize_language(lang)
    return code == "en" or code in _LANG_SPECS


def language_min_bounds(lang: str) -> tuple[int, int]:
    """Return default ``(min_left, min_right)`` letter counts for ``lang``."""
    code = normalize_language(lang)
    if code == "en":
        return (3, 3)
    spec = _LANG_SPECS.get(code)
    if spec is None:
        return (3, 3)
    return (spec.min_left, spec.min_right)


def turkish_lower(text: str) -> str:
    """Locale-aware lowercase for Turkish/Azerbaijani preserving ``I->ı`` and ``İ->i``."""
    out: list[str] = []
    for ch in text:
        if ch == "I":
            out.append("ı")
        elif ch == "İ":
            out.append("i")
        else:
            out.append(ch.lower())
    return "".join(out)


def _break_turkic(word: str, vowels: frozenset[str]) -> tuple[int, ...]:
    """TDK syllabification algorithm for Turkish and Azerbaijani.

    In Turkish orthography no syllable starts with two consonants:
    - 0 consonants between vowels (V-V): break after V1 (sa-at, a-i-le)
    - 1 consonant (V-CV): consonant starts the next syllable (a-ra-ba, ka-lem)
    - 2 consonants (VC-CV): split between them (el-ma, bil-gi-sa-yar)
    - 3+ consonants (VCC-CV): only the final consonant starts the next syllable
      (türk-çe, alt-lık, kont-rol, sant-ral, elekt-rik, ant-ren-man)
    """
    lower = turkish_lower(word)
    vowel_positions = [idx for idx, ch in enumerate(lower) if ch in vowels]
    if len(vowel_positions) < 2:
        return ()

    points: list[int] = []
    for idx in range(len(vowel_positions) - 1):
        v1 = vowel_positions[idx]
        v2 = vowel_positions[idx + 1]
        consonants = v2 - v1 - 1
        if consonants <= 1:
            points.append(v1 + 1)
        else:
            points.append(v2 - 1)
    return tuple(points)


def _splits_indivisible(lower: str, pos: int, indivisible: frozenset[str]) -> bool:
    for group in indivisible:
        g_len = len(group)
        start = max(0, pos - g_len + 1)
        end = min(len(lower) - g_len, pos - 1)
        for s in range(start, end + 1):
            if lower[s : s + g_len] == group:
                return True
    return False


def _break_european(word: str, spec: _LanguageSpec) -> tuple[int, ...]:
    """Sonority/cluster-aware syllabification for European Latin and Cyrillic scripts."""
    lower = word.lower()
    vowels = spec.vowels
    # Group contiguous vowel digraphs/diphthongs into syllable nuclei so vowel
    # pairs like German "ie/ei/au/eu" or French "ou/ai/eau" are not split blindly.
    nuclei: list[tuple[int, int]] = []
    i = 0
    n = len(lower)
    while i < n:
        if lower[i] in vowels:
            start = i
            while i + 1 < n and lower[i + 1] in vowels:
                i += 1
            nuclei.append((start, i))
        i += 1

    if len(nuclei) < 2:
        return ()

    points: list[int] = []
    for idx in range(len(nuclei) - 1):
        _s1, e1 = nuclei[idx]
        s2, _e2 = nuclei[idx + 1]
        c_start = e1 + 1
        c_end = s2
        k = c_end - c_start
        if k <= 0:
            continue
        if k == 1:
            candidate = c_start
            if lower[c_start] in spec.coda_attach:
                candidate = c_start + 1
        elif k == 2:
            cluster = lower[c_start:c_end]
            if lower[c_start] in spec.coda_attach:
                candidate = c_start + 1
            elif cluster in spec.onset_clusters or cluster in spec.indivisible:
                candidate = c_start
            else:
                candidate = c_start + 1
        else:
            # 3+ consonants: keep a valid 2-char onset or 3-char indivisible onset together.
            if c_end - c_start >= 3 and lower[c_end - 3 : c_end] in spec.indivisible:
                candidate = c_end - 3
            elif lower[c_end - 2 : c_end] in spec.onset_clusters:
                candidate = c_end - 2
            else:
                candidate = c_end - 1
            # Attach trailing coda markers (e.g. Russian ь/ъ/й) to the left syllable.
            while candidate < c_end and lower[candidate] in spec.coda_attach:
                candidate += 1
            if candidate <= c_start:
                candidate = c_start + 1

        # Avoid splitting an indivisible digraph/trigraph when a safe shift exists.
        if spec.indivisible and _splits_indivisible(lower, candidate, spec.indivisible):
            if candidate > c_start and not _splits_indivisible(
                lower, candidate - 1, spec.indivisible
            ):
                candidate -= 1
            elif candidate + 1 < c_end and not _splits_indivisible(
                lower, candidate + 1, spec.indivisible
            ):
                candidate += 1
            else:
                continue

        # Never start a Russian syllable with ь, ъ, or й.
        if candidate < n and lower[candidate] in spec.coda_attach:
            continue

        if 0 < candidate < n:
            points.append(candidate)
    return tuple(points)


def rule_break_positions(word: str, lang: str) -> tuple[int, ...]:
    """Return unfiltered syllable break offsets for ``word`` in rule-based ``lang``."""
    code = normalize_language(lang)
    spec = _LANG_SPECS.get(code)
    if spec is None:
        return ()
    if code in ("tr", "az"):
        return _break_turkic(word, spec.vowels)
    return _break_european(word, spec)
