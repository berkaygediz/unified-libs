# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Unicode mapping tables for legacy proprietary symbol fonts.

Maps Microsoft/Adobe symbol-encoded code points (both 8-bit ``0x20..0xFF`` and
Windows Private Use Area ``U+F020..U+F0FF``) from ``Symbol``, ``Wingdings``,
``Wingdings 2``, ``Wingdings 3``, and ``Webdings`` to standard Unicode
equivalents so documents render legible glyphs on platforms without proprietary
Windows symbol fonts (Linux, Android, Web).
"""

from __future__ import annotations

from typing import Final

__all__ = [
    "SYMBOL_FONT_NAMES",
    "decode_symbol_codepoint",
    "decode_symbol_text",
    "is_symbol_font",
]

# ---------------------------------------------------------------------------
# Adobe Symbol Encoding (0x20..0xFF) -> Unicode

_SYMBOL_MAP: Final[dict[int, str]] = {
    0x20: " ",
    0x21: "!",
    0x22: "\u2200",  # ∀
    0x23: "#",
    0x24: "\u2203",  # ∃
    0x25: "%",
    0x26: "&",
    0x27: "\u220D",  # ∍
    0x28: "(",
    0x29: ")",
    0x2A: "\u2217",  # ∗
    0x2B: "+",
    0x2C: ",",
    0x2D: "\u2212",  # −
    0x2E: ".",
    0x2F: "/",
    0x30: "0",
    0x31: "1",
    0x32: "2",
    0x33: "3",
    0x34: "4",
    0x35: "5",
    0x36: "6",
    0x37: "7",
    0x38: "8",
    0x39: "9",
    0x3A: ":",
    0x3B: ";",
    0x3C: "<",
    0x3D: "=",
    0x3E: ">",
    0x3F: "?",
    0x40: "\u2245",  # ≅
    0x41: "\u0391",  # Α
    0x42: "\u0392",  # Β
    0x43: "\u03A7",  # Χ
    0x44: "\u0394",  # Δ
    0x45: "\u0395",  # Ε
    0x46: "\u03A6",  # Φ
    0x47: "\u0393",  # Γ
    0x48: "\u0397",  # Η
    0x49: "\u0399",  # Ι
    0x4A: "\u03D1",  # ϑ
    0x4B: "\u039A",  # Κ
    0x4C: "\u039B",  # Λ
    0x4D: "\u039C",  # Μ
    0x4E: "\u039D",  # Ν
    0x4F: "\u039F",  # Ο
    0x50: "\u03A0",  # Π
    0x51: "\u0398",  # Θ
    0x52: "\u03A1",  # Ρ
    0x53: "\u03A3",  # Σ
    0x54: "\u03A4",  # Τ
    0x55: "\u03A5",  # Υ
    0x56: "\u03C2",  # ς
    0x57: "\u03A9",  # Ω
    0x58: "\u039E",  # Ξ
    0x59: "\u03A8",  # Ψ
    0x5A: "\u0396",  # Ζ
    0x5B: "[",
    0x5C: "\u2234",  # ∴
    0x5D: "]",
    0x5E: "\u22A5",  # ⊥
    0x5F: "_",
    0x60: "\u203E",  # ‾
    0x61: "\u03B1",  # α
    0x62: "\u03B2",  # β
    0x63: "\u03C7",  # χ
    0x64: "\u03B4",  # δ
    0x65: "\u03B5",  # ε
    0x66: "\u03C6",  # φ
    0x67: "\u03B3",  # γ
    0x68: "\u03B7",  # η
    0x69: "\u03B9",  # ι
    0x6A: "\u03D5",  # ϕ
    0x6B: "\u03BA",  # κ
    0x6C: "\u03BB",  # λ
    0x6D: "\u03BC",  # μ
    0x6E: "\u03BD",  # ν
    0x6F: "\u03BF",  # ο
    0x70: "\u03C0",  # π
    0x71: "\u03B8",  # θ
    0x72: "\u03C1",  # ρ
    0x73: "\u03C3",  # σ
    0x74: "\u03C4",  # τ
    0x75: "\u03C5",  # υ
    0x76: "\u03D6",  # ϖ
    0x77: "\u03C9",  # ω
    0x78: "\u03BE",  # ξ
    0x79: "\u03C8",  # ψ
    0x7A: "\u03B6",  # ζ
    0x7B: "{",
    0x7C: "|",
    0x7D: "}",
    0x7E: "\u223C",  # ∼
    0xA0: "\u20AC",  # €
    0xA1: "\u03D2",  # ϒ
    0xA2: "\u2032",  # ′
    0xA3: "\u2264",  # ≤
    0xA4: "\u2044",  # ⁄
    0xA5: "\u221E",  # ∞
    0xA6: "\u0192",  # ƒ
    0xA7: "\u2663",  # ♣
    0xA8: "\u2666",  # ♦
    0xA9: "\u2665",  # ♥
    0xAA: "\u2660",  # ♠
    0xAB: "\u2194",  # ↔
    0xAC: "\u2190",  # ←
    0xAD: "\u2191",  # ↑
    0xAE: "\u2192",  # →
    0xAF: "\u2193",  # ↓
    0xB0: "\u00B0",  # °
    0xB1: "\u00B1",  # ±
    0xB2: "\u2033",  # ″
    0xB3: "\u2265",  # ≥
    0xB4: "\u00D7",  # ×
    0xB5: "\u221D",  # ∝
    0xB6: "\u2202",  # ∂
    0xB7: "\u2022",  # •
    0xB8: "\u00F7",  # ÷
    0xB9: "\u2260",  # ≠
    0xBA: "\u2261",  # ≡
    0xBB: "\u2248",  # ≈
    0xBC: "\u2026",  # …
    0xBD: "\u23D0",  # ⏐
    0xBE: "\u23AF",  # ⎯
    0xBF: "\u21B5",  # ↵
    0xC0: "\u2135",  # ℵ
    0xC1: "\u2111",  # ℑ
    0xC2: "\u211C",  # ℜ
    0xC3: "\u2118",  # ℘
    0xC4: "\u2297",  # ⊗
    0xC5: "\u2295",  # ⊕
    0xC6: "\u2205",  # ∅
    0xC7: "\u2229",  # ∩
    0xC8: "\u222A",  # ∪
    0xC9: "\u2283",  # ⊃
    0xCA: "\u2287",  # ⊇
    0xCB: "\u2284",  # ⊄
    0xCC: "\u2282",  # ⊂
    0xCD: "\u2286",  # ⊆
    0xCE: "\u2208",  # ∈
    0xCF: "\u2209",  # ∉
    0xD0: "\u2220",  # ∠
    0xD1: "\u2207",  # ∇
    0xD2: "\u00AE",  # ®
    0xD3: "\u00A9",  # ©
    0xD4: "\u2122",  # ™
    0xD5: "\u220F",  # ∏
    0xD6: "\u221A",  # √
    0xD7: "\u22C5",  # ⋅
    0xD8: "\u00AC",  # ¬
    0xD9: "\u2227",  # ∧
    0xDA: "\u2228",  # ∨
    0xDB: "\u21D4",  # ⇔
    0xDC: "\u21D0",  # ⇐
    0xDD: "\u21D1",  # ⇑
    0xDE: "\u21D2",  # ⇒
    0xDF: "\u21D3",  # ⇓
    0xE0: "\u25CA",  # ◊
    0xE1: "\u2329",  # 〈
    0xE2: "\u00AE",  # ®
    0xE3: "\u00A9",  # ©
    0xE4: "\u2122",  # ™
    0xE5: "\u2211",  # ∑
    0xE6: "\u239B",  # ⎛
    0xE7: "\u239C",  # ⎜
    0xE8: "\u239D",  # ⎝
    0xE9: "\u23A1",  # ⎡
    0xEA: "\u23A2",  # ⎢
    0xEB: "\u23A3",  # ⎣
    0xEC: "\u23A7",  # ⎧
    0xED: "\u23A8",  # ⎨
    0xEE: "\u23A9",  # ⎩
    0xEF: "\u23AA",  # ⎪
    0xF1: "\u232A",  # 〉
    0xF2: "\u222B",  # ∫
    0xF3: "\u2320",  # ⌠
    0xF4: "\u23AE",  # ⎮
    0xF5: "\u2321",  # ⌡
    0xF6: "\u239E",  # ⎞
    0xF7: "\u239F",  # ⎟
    0xF8: "\u23A0",  # ⎠
    0xF9: "\u23A4",  # ⎤
    0xFA: "\u23A5",  # ⎥
    0xFB: "\u23A6",  # ⎦
    0xFC: "\u23AB",  # ⎫
    0xFD: "\u23AC",  # ⎬
    0xFE: "\u23AD",  # ⎭
}

# ---------------------------------------------------------------------------
# Microsoft Wingdings (0x20..0xFF) -> Unicode

_WINGDINGS_MAP: Final[dict[int, str]] = {
    0x20: " ",
    0x21: "\u270F",  # ✏
    0x22: "\u2702",  # ✂
    0x23: "\u2701",  # ✁
    0x24: "\U0001F453",  # 👓
    0x25: "\U0001F56D",  # 🕭
    0x26: "\U0001F56E",  # 🕮
    0x27: "\U0001F56F",  # 🕯
    0x28: "\u260E",  # ☎
    0x29: "\u2706",  # ✆
    0x2A: "\u2709",  # ✉
    0x2B: "\U0001F582",  # 🖂
    0x2C: "\U0001F4EA",  # 📪
    0x2D: "\U0001F4EB",  # 📫
    0x2E: "\U0001F4EC",  # 📬
    0x2F: "\U0001F4ED",  # 📭
    0x30: "\U0001F4C1",  # 📁
    0x31: "\U0001F4C2",  # 📂
    0x32: "\U0001F4C4",  # 📄
    0x33: "\U0001F5CF",  # 🗏
    0x34: "\U0001F5D0",  # 🗐
    0x35: "\U0001F5C4",  # 🗄
    0x36: "\u231B",  # ⌛
    0x37: "\u2328",  # ⌨
    0x38: "\U0001F5B1",  # 🖱
    0x39: "\U0001F5B2",  # 🖲
    0x3A: "\U0001F4BB",  # 💻
    0x3B: "\U0001F5B4",  # 🖴
    0x3C: "\U0001F4BE",  # 💾
    0x3D: "\U0001F5AB",  # 🖫
    0x3E: "\u2707",  # ✇
    0x3F: "\u270D",  # ✍
    0x40: "\u270D",  # ✍
    0x41: "\u270C",  # ✌
    0x42: "\U0001F44C",  # 👌
    0x43: "\U0001F44D",  # 👍
    0x44: "\U0001F44E",  # 👎
    0x45: "\u261C",  # ☜
    0x46: "\u261E",  # ☞
    0x47: "\u261D",  # ☝
    0x48: "\U0001F447",  # 👇
    0x49: "\u270B",  # ✋
    0x4A: "\u263A",  # ☺
    0x4B: "\U0001F610",  # 😐
    0x4C: "\u2639",  # ☹
    0x4D: "\U0001F4A3",  # 💣
    0x4E: "\u2620",  # ☠
    0x4F: "\u2690",  # ⚐
    0x50: "\U0001F3F1",  # 🏱
    0x51: "\u2708",  # ✈
    0x52: "\u263C",  # ☼
    0x53: "\U0001F4A7",  # 💧
    0x54: "\u2744",  # ❄
    0x55: "\u271E",  # ✞
    0x56: "\u271E",  # ✞
    0x57: "\u271F",  # ✟
    0x58: "\u2720",  # ✠
    0x59: "\u2721",  # ✡
    0x5A: "\u262A",  # ☪
    0x5B: "\u262F",  # ☯
    0x5C: "\U0001F549",  # 🕉
    0x5D: "\u2638",  # ☸
    0x5E: "\u2648",  # ♈
    0x5F: "\u2649",  # ♉
    0x60: "\u264A",  # ♊
    0x61: "\u264B",  # ♋
    0x62: "\u264C",  # ♌
    0x63: "\u264D",  # ♍
    0x64: "\u264E",  # ♎
    0x65: "\u264F",  # ♏
    0x66: "\u2650",  # ♐
    0x67: "\u2651",  # ♑
    0x68: "\u2652",  # ♒
    0x69: "\u2653",  # ♓
    0x6A: "&",
    0x6B: "&",
    0x6C: "\u25CF",  # ●
    0x6D: "\u274D",  # ❍
    0x6E: "\u25A0",  # ■
    0x6F: "\u25A1",  # □
    0x70: "\u25FB",  # ◻
    0x71: "\u2751",  # ❑
    0x72: "\u2752",  # ❒
    0x73: "\u29EB",  # ⧫
    0x74: "\u25C6",  # ◆
    0x75: "\u2756",  # ❖
    0x76: "\u25C6",  # ◆
    0x77: "\u2327",  # ⌧
    0x78: "\u2353",  # ⍓
    0x79: "\u2318",  # ⌘
    0x7A: "\u2740",  # ❀
    0x7B: "\u273F",  # ✿
    0x7C: "\u275D",  # ❝
    0x7D: "\u275E",  # ❞
    0x7E: "\u25AF",  # ▯
    0x80: "\u24EA",  # ⓪
    0x81: "\u2460",  # ①
    0x82: "\u2461",  # ②
    0x83: "\u2462",  # ③
    0x84: "\u2463",  # ④
    0x85: "\u2464",  # ⑤
    0x86: "\u2465",  # ⑥
    0x87: "\u2466",  # ⑦
    0x88: "\u2467",  # ⑧
    0x89: "\u2468",  # ⑨
    0x8A: "\u2469",  # ⑩
    0x8B: "\u24FF",  # ⓿
    0x8C: "\u2776",  # ❶
    0x8D: "\u2777",  # ❷
    0x8E: "\u2778",  # ❸
    0x8F: "\u2779",  # ❹
    0x90: "\u277A",  # ❺
    0x91: "\u277B",  # ❻
    0x92: "\u277C",  # ❼
    0x93: "\u277D",  # ❽
    0x94: "\u277E",  # ❾
    0x95: "\u277F",  # ❿
    0x9E: "\u00B7",  # ·
    0x9F: "\u2022",  # •
    0xA0: "\u25AA",  # ▪
    0xA1: "\u25CB",  # ○
    0xA2: "\u25CB",  # ○
    0xA3: "\u25CB",  # ○
    0xA4: "\u25C9",  # ◉
    0xA5: "\u25CE",  # ◎
    0xA6: "\u25FD",  # ◽
    0xA7: "\u25AA",  # ▪
    0xA8: "\u25FB",  # ◻
    0xA9: "\u2726",  # ✦
    0xAA: "\u2605",  # ★
    0xAB: "\u2605",  # ★
    0xAC: "\u2736",  # ✶
    0xAD: "\u2737",  # ✷
    0xAE: "\u2739",  # ✹
    0xAF: "\u2735",  # ✵
    0xB0: "\u2316",  # ⌖
    0xB1: "\u2316",  # ⌖
    0xB2: "\u2727",  # ✧
    0xB3: "\u2311",  # ⌘/square lozenge
    0xB4: "\u2753",  # ❓
    0xB5: "\u272A",  # ✪
    0xB6: "\u2730",  # ✰
    0xB7: "\U0001F550",  # 🕐
    0xB8: "\U0001F551",  # 🕑
    0xB9: "\U0001F552",  # 🕒
    0xBA: "\U0001F553",  # 🕓
    0xBB: "\U0001F554",  # 🕔
    0xBC: "\U0001F555",  # 🕕
    0xBD: "\U0001F556",  # 🕖
    0xBE: "\U0001F557",  # 🕗
    0xBF: "\U0001F558",  # 🕘
    0xC0: "\U0001F559",  # 🕙
    0xC1: "\U0001F55A",  # 🕚
    0xC2: "\U0001F55B",  # 🕛
    0xD5: "\u232B",  # ⌫
    0xD6: "\u2326",  # ⌦
    0xD7: "\u2B98",  # ⮘
    0xD8: "\u27A2",  # ➢
    0xD9: "\u2B99",  # ⮙
    0xDA: "\u2B9B",  # ⮛
    0xDB: "\u27B2",  # ➲
    0xDC: "\u27B2",  # ➲
    0xDF: "\u2190",  # ←
    0xE0: "\u2192",  # →
    0xE1: "\u2191",  # ↑
    0xE2: "\u2193",  # ↓
    0xE3: "\u2196",  # ↖
    0xE4: "\u2197",  # ↗
    0xE5: "\u2199",  # ↙
    0xE6: "\u2198",  # ↘
    0xE7: "\u2794",  # ➔
    0xE8: "\u2794",  # ➔
    0xE9: "\u21E7",  # ⇧
    0xEA: "\u21E9",  # ⇩
    0xEB: "\u21D0",  # ⇐
    0xEC: "\u21D2",  # ⇒
    0xED: "\u21D1",  # ⇑
    0xEE: "\u21D3",  # ⇓
    0xEF: "\u21E6",  # ⇦
    0xF0: "\u21E8",  # ⇨
    0xF1: "\u21E7",  # ⇧
    0xF2: "\u21E9",  # ⇩
    0xF3: "\u2194",  # ↔
    0xF4: "\u2195",  # ↕
    0xF5: "\u2196",  # ↖
    0xF6: "\u2197",  # ↗
    0xF7: "\u2199",  # ↙
    0xF8: "\u2198",  # ↘
    0xF9: "\u25AD",  # ▭
    0xFA: "\u25AA",  # ▪
    0xFB: "\u2717",  # ✗
    0xFC: "\u2714",  # ✔
    0xFD: "\u2612",  # ☒
    0xFE: "\u2611",  # ☑
}

# ---------------------------------------------------------------------------
# Microsoft Wingdings 2 (0x20..0xFF) -> Unicode

_WINGDINGS_2_MAP: Final[dict[int, str]] = {
    0x20: " ",
    0x21: "\u270F",  # ✏
    0x22: "\u2702",  # ✂
    0x23: "\u2701",  # ✁
    0x24: "\u2704",  # ✄
    0x25: "\U0001F57E",  # 🕷
    0x26: "\u260E",  # ☎
    0x27: "\u2706",  # ✆
    0x28: "\u2709",  # ✉
    0x29: "\U0001F5C4",  # 🗄
    0x2A: "\U0001F4CB",  # 📋
    0x2B: "\U0001F4CC",  # 📌
    0x2C: "\U0001F4CE",  # 📎
    0x2D: "\U0001F58A",  # 🖊
    0x2E: "\U0001F58B",  # 🖋
    0x2F: "\U0001F58C",  # 🖌
    0x30: "\U0001F58D",  # 🖍
    0x4F: "\u2717",  # ✗
    0x50: "\u2713",  # ✓
    0x51: "\u2612",  # ☒
    0x52: "\u2611",  # ☑
    0x53: "\u2717",  # ✗
    0x54: "\u2718",  # ✘
    0x55: "\u2612",  # ☒
    0x56: "\u2611",  # ☑
    0x57: "\u2610",  # ☐
    0x58: "\u2610",  # ☐
    0x59: "\u2720",  # ✠
    0x5A: "\u271D",  # ✝
    0x69: "\u24EA",  # ⓪
    0x6A: "\u2460",  # ①
    0x6B: "\u2461",  # ②
    0x6C: "\u2462",  # ③
    0x6D: "\u2463",  # ④
    0x6E: "\u2464",  # ⑤
    0x6F: "\u2465",  # ⑥
    0x70: "\u2466",  # ⑦
    0x71: "\u2467",  # ⑧
    0x72: "\u2468",  # ⑨
    0x73: "\u2469",  # ⑩
    0x74: "\u24FF",  # ⓿
    0x75: "\u2776",  # ❶
    0x76: "\u2777",  # ❷
    0x77: "\u2778",  # ❸
    0x78: "\u2779",  # ❹
    0x79: "\u277A",  # ❺
    0x7A: "\u277B",  # ❻
    0x7B: "\u277C",  # ❼
    0x7C: "\u277D",  # ❽
    0x7D: "\u277E",  # ❾
    0x7E: "\u277F",  # ❿
    0x97: "\u25CF",  # ●
    0x98: "\u25CB",  # ○
    0x99: "\u25CF",  # ●
    0x9A: "\u25CB",  # ○
    0xA2: "\u25A0",  # ■
    0xA3: "\u25A1",  # □
    0xA4: "\u25AA",  # ▪
    0xA5: "\u25AB",  # ▫
    0xAA: "\u25C6",  # ◆
    0xAB: "\u25C7",  # ◇
    0xD2: "\u2605",  # ★
    0xD3: "\u2606",  # ☆
    0xE0: "\u2736",  # ✶
    0xE1: "\u2737",  # ✷
    0xE2: "\u2738",  # ✸
    0xE3: "\u2739",  # ✹
    0xE4: "\u273A",  # ✺
}

# ---------------------------------------------------------------------------
# Microsoft Wingdings 3 (0x20..0xFF) -> Unicode

_WINGDINGS_3_MAP: Final[dict[int, str]] = {
    0x20: " ",
    0x21: "\u2190",  # ←
    0x22: "\u2192",  # →
    0x23: "\u2191",  # ↑
    0x24: "\u2193",  # ↓
    0x25: "\u2196",  # ↖
    0x26: "\u2197",  # ↗
    0x27: "\u2199",  # ↙
    0x28: "\u2198",  # ↘
    0x29: "\u21E4",  # ⇤
    0x2A: "\u21E5",  # ⇥
    0x2B: "\u2912",  # ⤒
    0x2C: "\u2913",  # ⤓
    0x2D: "\u21B0",  # ↰
    0x2E: "\u21B1",  # ↱
    0x2F: "\u21B2",  # ↲
    0x30: "\u21B3",  # ↳
    0x31: "\u21B5",  # ↵
    0x32: "\u21A9",  # ↩
    0x33: "\u21AA",  # ↪
    0x34: "\u21BA",  # ↺
    0x35: "\u21BB",  # ↻
    0x36: "\u2194",  # ↔
    0x37: "\u2195",  # ↕
    0x61: "\u25B2",  # ▲
    0x62: "\u25BC",  # ▼
    0x63: "\u25B3",  # △
    0x64: "\u25BD",  # ▽
    0x65: "\u25C0",  # ◀
    0x66: "\u25B6",  # ▶
    0x67: "\u25C1",  # ◁
    0x68: "\u25B7",  # ▷
    0x69: "\u25E3",  # ◣
    0x6A: "\u25E2",  # ◢
    0x6B: "\u25E4",  # ◤
    0x6C: "\u25E5",  # ◥
    0x70: "\u25B4",  # ▴
    0x71: "\u25BE",  # ▾
    0x72: "\u25C2",  # ◂
    0x73: "\u25B8",  # ▸
    0x74: "\u25B2",  # ▲
    0x75: "\u25BC",  # ▼
    0x76: "\u25C4",  # ◄
    0x77: "\u25BA",  # ►
    0x80: "\u2190",  # ←
    0x81: "\u2192",  # →
    0x82: "\u2191",  # ↑
    0x83: "\u2193",  # ↓
    0x84: "\u2196",  # ↖
    0x85: "\u2197",  # ↗
    0x86: "\u2199",  # ↙
    0x87: "\u2198",  # ↘
    0x88: "\u2194",  # ↔
    0x89: "\u2195",  # ↕
    0x90: "\u21D0",  # ⇐
    0x91: "\u21D2",  # ⇒
    0x92: "\u21D1",  # ⇑
    0x93: "\u21D3",  # ⇓
    0x94: "\u21D4",  # ⇔
    0x95: "\u21D5",  # ⇕
    0x96: "\u21E6",  # ⇦
    0x97: "\u21E8",  # ⇨
    0x98: "\u21E7",  # ⇧
    0x99: "\u21E9",  # ⇩
    0xA0: "\u27A1",  # ➡
    0xA1: "\u2B05",  # ⬅
    0xA2: "\u2B06",  # ⬆
    0xA3: "\u2B07",  # ⬇
}

# ---------------------------------------------------------------------------
# Microsoft Webdings (0x20..0xFF) -> Unicode

_WEBDINGS_MAP: Final[dict[int, str]] = {
    0x20: " ",
    0x21: "\U0001F577",  # 🕷
    0x22: "\U0001F578",  # 🕸
    0x23: "\U0001F572",  # 🕲
    0x24: "\U0001F576",  # 🕶
    0x25: "\U0001F3C6",  # 🏆
    0x26: "\U0001F396",  # 🎖
    0x27: "\U0001F587",  # 🖇
    0x28: "\U0001F5E8",  # 🗨
    0x29: "\U0001F5E9",  # 🗩
    0x2A: "\U0001F5F0",  # 🗰
    0x2B: "\U0001F5F1",  # 🗱
    0x2C: "\U0001F336",  # 🌶
    0x2D: "\U0001F397",  # 🎗
    0x2E: "\U0001F67E",  # 🙾
    0x2F: "\U0001F67C",  # 🙼
    0x30: "\U0001F5D5",  # 🗕
    0x31: "\U0001F5D6",  # 🗖
    0x32: "\U0001F5D7",  # 🗗
    0x33: "\u23F4",  # ⏴
    0x34: "\u23F5",  # ⏵
    0x35: "\u23F6",  # ⏶
    0x36: "\u23F7",  # ⏷
    0x37: "\u23EA",  # ⏪
    0x38: "\u23E9",  # ⏩
    0x39: "\u23EE",  # ⏮
    0x3A: "\u23ED",  # ⏭
    0x3B: "\u23F8",  # ⏸
    0x3C: "\u23F9",  # ⏹
    0x3D: "\u23FA",  # ⏺
    0x3E: "\u23CF",  # ⏏
    0x3F: "\U0001F5E8",  # 🗨
    0x40: "\u270D",  # ✍
    0x41: "\U0001F5B0",  # 🖰
    0x42: "\U0001F3D4",  # 🏔
    0x43: "\U0001F3D6",  # 🏖
    0x44: "\U0001F3DD",  # 🏝
    0x45: "\U0001F3E2",  # 🏢
    0x46: "\U0001F3ED",  # 🏭
    0x47: "\U0001F3DB",  # 🏛
    0x48: "\U0001F3E0",  # 🏠
    0x49: "\U0001F3D8",  # 🏘
    0x4A: "\U0001F3D9",  # 🏙
    0x4B: "\U0001F6F0",  # 🛰
    0x4C: "\U0001F50D",  # 🔍
    0x4D: "\U0001F3D5",  # 🏕
    0x4E: "\U0001F5FA",  # 🗺
    0x4F: "\u26F5",  # ⛵
    0x50: "\U0001F3DC",  # 🏜
    0x51: "\u2708",  # ✈
    0x52: "\u2600",  # ☀
    0x53: "\u2601",  # ☁
    0x54: "\u2602",  # ☂
    0x55: "\u26C5",  # ⛅
    0x56: "\u26A1",  # ⚡
    0x57: "\u2744",  # ❄
    0x58: "\U0001F525",  # 🔥
    0x59: "\u2764",  # ❤
    0x5A: "\U0001F490",  # 💐
    0x61: "\u2714",  # ✔
    0x62: "\U0001F6B2",  # 🚲
    0x63: "\u25A1",  # □
    0x64: "\U0001F6E1",  # 🛡
    0x65: "\U0001F4E6",  # 📦
    0x66: "\U0001F692",  # 🚒
    0x67: "\u25A0",  # ■
    0x68: "\U0001F691",  # 🚑
    0x69: "\u2139",  # ℹ
    0x6A: "\U0001F6E9",  # 🛩
    0x6B: "\U0001F6F0",  # 🛰
    0x6C: "\U0001F6C8",  # 🛈
    0x6D: "\U0001F6B9",  # 🚹
    0x6E: "\u25CF",  # ●
    0x6F: "\U0001F6A2",  # 🚢
    0x70: "\U0001F694",  # 🚔
    0x71: "\u2753",  # ❓
    0x72: "\u2715",  # ✕
    0x73: "\u2753",  # ❓
    0x74: "\U0001F69A",  # 🚚
    0x75: "\U0001F68C",  # 🚌
    0x76: "\U0001F687",  # 🚇
    0x77: "\U0001F682",  # 🚂
    0x78: "\U0001F6AB",  # 🚫
    0x79: "\u2764",  # ❤
    0x7A: "\U0001F30E",  # 🌎
    0x7E: "\u26A1",  # ⚡
    0x99: "\U0001F4F7",  # 📷
    0xA5: "\U0001F514",  # 🔔
    0xB6: "\U0001F512",  # 🔒
    0xB7: "\U0001F513",  # 🔓
    0xC9: "\U0001F30D",  # 🌍
    0xCA: "\U0001F30E",  # 🌎
    0xCB: "\U0001F30F",  # 🌏
    0xCC: "\U0001F310",  # 🌐
}

_FONT_TABLES: Final[dict[str, dict[int, str]]] = {
    "symbol": _SYMBOL_MAP,
    "symbolmt": _SYMBOL_MAP,
    "wingdings": _WINGDINGS_MAP,
    "wingdings 2": _WINGDINGS_2_MAP,
    "wingdings2": _WINGDINGS_2_MAP,
    "wingdings 3": _WINGDINGS_3_MAP,
    "wingdings3": _WINGDINGS_3_MAP,
    "webdings": _WEBDINGS_MAP,
}

SYMBOL_FONT_NAMES: Final[frozenset[str]] = frozenset(_FONT_TABLES)


def _norm_font(font_name: str | None) -> str:
    if not font_name:
        return ""
    primary = font_name.split(",", 1)[0].strip().strip("'\"").lower()
    return primary


def is_symbol_font(font_name: str | None) -> bool:
    """Return ``True`` when ``font_name`` is a supported legacy symbol font."""
    return _norm_font(font_name) in _FONT_TABLES


def decode_symbol_codepoint(font_name: str, codepoint: int) -> str | None:
    """Map a legacy symbol-font code point (8-bit or PUA ``0xF020..0xF0FF``) to Unicode."""
    table = _FONT_TABLES.get(_norm_font(font_name))
    if table is None:
        return None
    if 0xF020 <= codepoint <= 0xF0FF:
        codepoint -= 0xF000
    return table.get(codepoint)


def decode_symbol_text(font_name: str, text: str) -> str:
    """Translate every mapped code point in ``text`` for ``font_name`` to Unicode.

    Returns ``text`` unchanged when ``font_name`` is not a known symbol font or
    when no code point in ``text`` has a mapping.
    """
    table = _FONT_TABLES.get(_norm_font(font_name))
    if table is None or not text:
        return text
    changed = False
    out: list[str] = []
    for ch in text:
        cp = ord(ch)
        if 0xF020 <= cp <= 0xF0FF:
            cp -= 0xF000
        mapped = table.get(cp)
        if mapped is not None and mapped != ch:
            out.append(mapped)
            changed = True
        else:
            out.append(ch)
    return "".join(out) if changed else text
