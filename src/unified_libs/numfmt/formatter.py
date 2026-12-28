# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""4-section spreadsheet number and date/time formatter."""

from __future__ import annotations

import datetime
import math
import re

__all__ = [
    "BUILTIN_NUMFMTS",
    "format_value",
    "is_date_format",
    "resolve_numfmt",
]

BUILTIN_NUMFMTS: dict[int, str] = {
    0: "General",
    1: "0",
    2: "0.00",
    3: "#,##0",
    4: "#,##0.00",
    9: "0%",
    10: "0.00%",
    11: "0.00E+00",
    12: "# ?/?",
    13: "# ??/??",
    14: "yyyy-mm-dd",
    15: "d-mmm-yy",
    16: "d-mmm",
    17: "mmm-yy",
    18: "h:mm AM/PM",
    19: "h:mm:ss AM/PM",
    20: "h:mm",
    21: "h:mm:ss",
    22: "yyyy-mm-dd h:mm",
    37: "#,##0;(#,##0)",
    38: "#,##0;[Red](#,##0)",
    39: "#,##0.00;(#,##0.00)",
    40: "#,##0.00;[Red](#,##0.00)",
    44: '_($* #,##0.00_);_($* (#,##0.00);_($* "-"??_);_(@_)',
    45: "mm:ss",
    46: "[h]:mm:ss",
    47: "mmss.0",
    48: "##0.0E+0",
    49: "@",
}

_EPOCH_1900 = datetime.datetime(1899, 12, 31)
_EPOCH_1904 = datetime.datetime(1904, 1, 1)

_BRACKET_RE = re.compile(r"\[([^\]]*)\]")
_QUOTED_RE = re.compile(r'"([^"]*)"')
_MONTH_SHORT = (
    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)
_MONTH_LONG = (
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
_DAY_SHORT = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_DAY_LONG = (
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"
)


def resolve_numfmt(fmt_id: int | None, custom_fmts: dict[int, str] | None = None) -> str:
    """Resolve a numeric format id to its format string."""
    if fmt_id is None:
        return "General"
    if custom_fmts and fmt_id in custom_fmts:
        return custom_fmts[fmt_id]
    return BUILTIN_NUMFMTS.get(fmt_id, "General")


def _strip_literals(section: str) -> str:
    out = _QUOTED_RE.sub("", section)
    out = _BRACKET_RE.sub(
        lambda m: m.group(0) if m.group(1).lower() in ("h", "hh", "m", "mm", "s", "ss") else "",
        out,
    )
    out = re.sub(r"\\.", "", out)
    out = re.sub(r"_.|\*.", "", out)
    return out


def is_date_format(fmt: str | None) -> bool:
    """Return True when ``fmt`` formats numeric serials as dates or times."""
    if not fmt:
        return False
    low = fmt.strip().lower()
    if low in ("general", "@"):
        return False
    first = _split_sections(fmt)[0]
    cleaned = _strip_literals(first).lower()
    if any(ch in cleaned for ch in ("0", "#", "?")):
        # Allow fractional seconds like ss.00 if date/time tokens are also present.
        if not any(tok in cleaned for tok in ("yy", "dd", "hh", "ss", "am/pm")):
            return False
    return any(tok in cleaned for tok in ("yy", "dd", "mm", "hh", "ss", "am/pm", "h:", ":m"))


def _split_sections(fmt: str) -> list[str]:
    sections: list[str] = []
    buf: list[str] = []
    in_quote = False
    i = 0
    while i < len(fmt):
        ch = fmt[i]
        if ch == "\\" and i + 1 < len(fmt) and not in_quote:
            buf.append(ch)
            buf.append(fmt[i + 1])
            i += 2
            continue
        if ch == '"':
            in_quote = not in_quote
            buf.append(ch)
        elif ch == ";" and not in_quote:
            sections.append("".join(buf))
            buf.clear()
        else:
            buf.append(ch)
        i += 1
    sections.append("".join(buf))
    return sections


def _serial_to_dt(serial: float, date_1904: bool) -> datetime.datetime:
    if date_1904:
        return _EPOCH_1904 + datetime.timedelta(days=serial)
    adjusted = serial - 1.0 if serial >= 60.0 else serial
    return _EPOCH_1900 + datetime.timedelta(days=adjusted)


def _format_general(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return "#NUM!"
        if abs(value - round(value)) < 1e-12 and abs(value) < 1e15:
            return str(int(round(value)))
        return f"{value:.12g}"
    return str(value)


def _format_date_section(serial: float, section: str, date_1904: bool) -> str:
    try:
        dt = _serial_to_dt(serial, date_1904)
    except (OverflowError, ValueError):
        return "###"
    has_ampm = "am/pm" in section.lower() or "a/p" in section.lower()
    out: list[str] = []
    i = 0
    n = len(section)
    saw_hour = False
    while i < n:
        ch = section[i]
        if ch == '"':
            end = section.find('"', i + 1)
            if end < 0:
                out.append(section[i + 1 :])
                break
            out.append(section[i + 1 : end])
            i = end + 1
            continue
        if ch == "\\" and i + 1 < n:
            out.append(section[i + 1])
            i += 2
            continue
        if ch == "[":
            end = section.find("]", i + 1)
            if end > i:
                inner = section[i + 1 : end].lower()
                if inner in ("h", "hh"):
                    total_h = int(serial * 24)
                    out.append(f"{total_h:02d}" if inner == "hh" else str(total_h))
                    saw_hour = True
                elif inner in ("m", "mm"):
                    total_m = int(serial * 1440)
                    out.append(f"{total_m:02d}" if inner == "mm" else str(total_m))
                elif inner in ("s", "ss"):
                    total_s = int(serial * 86400)
                    out.append(f"{total_s:02d}" if inner == "ss" else str(total_s))
                i = end + 1
                continue
        if ch in ("_", "*") and i + 1 < n:
            if ch == "_":
                out.append(" ")
            i += 2
            continue
        low_rest = section[i:].lower()
        if low_rest.startswith("am/pm"):
            out.append("AM" if dt.hour < 12 else "PM")
            i += 5
            continue
        if low_rest.startswith("a/p"):
            out.append("A" if dt.hour < 12 else "P")
            i += 3
            continue
        if ch.lower() in ("y", "m", "d", "h", "s"):
            j = i
            while j < n and section[j].lower() == ch.lower():
                j += 1
            tok = section[i:j].lower()
            c = tok[0]
            k = len(tok)
            if c == "y":
                out.append(f"{dt.year:04d}" if k >= 3 else f"{dt.year % 100:02d}")
                saw_hour = False
            elif c == "d":
                if k == 1:
                    out.append(str(dt.day))
                elif k == 2:
                    out.append(f"{dt.day:02d}")
                elif k == 3:
                    out.append(_DAY_SHORT[dt.weekday()])
                else:
                    out.append(_DAY_LONG[dt.weekday()])
                saw_hour = False
            elif c == "h":
                hr = dt.hour % 12 if has_ampm else dt.hour
                if has_ampm and hr == 0:
                    hr = 12
                out.append(f"{hr:02d}" if k >= 2 else str(hr))
                saw_hour = True
            elif c == "s":
                out.append(f"{dt.second:02d}" if k >= 2 else str(dt.second))
                saw_hour = False
            elif c == "m":
                next_s = j < n and section[j:].lstrip(": ").lower().startswith("s")
                if saw_hour or next_s:
                    out.append(f"{dt.minute:02d}" if k >= 2 else str(dt.minute))
                elif k == 1:
                    out.append(str(dt.month))
                elif k == 2:
                    out.append(f"{dt.month:02d}")
                elif k == 3:
                    out.append(_MONTH_SHORT[dt.month])
                elif k == 4:
                    out.append(_MONTH_LONG[dt.month])
                else:
                    out.append(_MONTH_LONG[dt.month][0])
            i = j
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _extract_currency_prefix(section: str) -> tuple[str, str]:
    """Extract currency/literal prefix and suffix from a numeric section."""
    # Replace [$SYM-LOCALE] with SYM.
    def _bracket_sub(m: re.Match[str]) -> str:
        inner = m.group(1)
        if inner.startswith("$"):
            sym = inner[1:].split("-", 1)[0]
            return f'"{sym}"' if sym else ""
        return ""

    cleaned = _BRACKET_RE.sub(_bracket_sub, section)
    cleaned = re.sub(r"\*.", "", cleaned)
    cleaned = re.sub(r"_.", "", cleaned)
    # Find first and last numeric placeholder.
    first_num = -1
    last_num = -1
    in_q = False
    i = 0
    while i < len(cleaned):
        ch = cleaned[i]
        if ch == "\\" and not in_q:
            i += 2
            continue
        if ch == '"':
            in_q = not in_q
        elif not in_q and ch in ("0", "#", "?", ".", "E", "e"):
            if first_num < 0:
                first_num = i
            last_num = i
        i += 1
    if first_num < 0:
        return cleaned.replace('"', "").replace("\\", ""), ""
    prefix = cleaned[:first_num].replace('"', "").replace("\\", "")
    suffix = cleaned[last_num + 1 :].replace('"', "").replace("\\", "")
    return prefix, suffix


def _format_number_section(value: float, section: str, *, explicit_neg: bool) -> str:
    if section.strip().lower() == "general":
        return _format_general(value)
    if section.strip() == "":
        return ""
    v = abs(value) if explicit_neg else value
    # Percentage scaling
    pct_count = _strip_literals(section).count("%")
    if pct_count:
        v *= 100.0**pct_count
    stripped = _strip_literals(section)
    # Scientific notation
    if "e+" in stripped.lower() or "e-" in stripped.lower():
        m = re.search(r"\.([0#?]+)", stripped)
        dec = len(m.group(1)) if m else 2
        return f"{v:.{dec}E}"
    # Trailing scaling commas (each divides by 1000)
    m_scale = re.search(r"[0#?](,+)(?:[^0#?,]|$)", stripped)
    if m_scale:
        v /= 1000.0 ** len(m_scale.group(1))
    use_thousands = bool(re.search(r"[0#?],[0#?]", stripped))
    dec_match = re.search(r"\.([0#?]+)", stripped)
    decimals = len(dec_match.group(1)) if dec_match else 0
    prefix, suffix = _extract_currency_prefix(section)
    if use_thousands:
        num_str = f"{v:,.{decimals}f}"
    else:
        num_str = f"{v:.{decimals}f}"
    if dec_match and "#" in dec_match.group(1) and "." in num_str:
        min_zeros = dec_match.group(1).count("0")
        int_p, frac_p = num_str.split(".", 1)
        while len(frac_p) > min_zeros and frac_p.endswith("0"):
            frac_p = frac_p[:-1]
        num_str = f"{int_p}.{frac_p}" if frac_p else int_p
    return f"{prefix}{num_str}{suffix}"


def format_value(
    value: object,
    fmt: str | None = "General",
    *,
    date_1904: bool = False,
) -> str:
    """Format a spreadsheet cell value using a 4-section number/date format string."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, str):
        if not fmt or fmt.strip().lower() in ("general", "@"):
            return value
        sections = _split_sections(fmt)
        if len(sections) >= 4:
            return sections[3].replace("@", value).replace('"', "")
        return value
    if not isinstance(value, (int, float)):
        return str(value)
    num = float(value)
    if math.isnan(num) or math.isinf(num):
        return "#NUM!"
    if not fmt or fmt.strip().lower() == "general":
        return _format_general(value)
    sections = _split_sections(fmt)
    if is_date_format(fmt):
        return _format_date_section(num, sections[0], date_1904)
    if num > 0:
        return _format_number_section(num, sections[0], explicit_neg=False)
    if num < 0:
        if len(sections) >= 2:
            return _format_number_section(num, sections[1], explicit_neg=True)
        return "-" + _format_number_section(abs(num), sections[0], explicit_neg=False)
    # zero
    if len(sections) >= 3:
        return _format_number_section(0.0, sections[2], explicit_neg=False)
    return _format_number_section(0.0, sections[0], explicit_neg=False)
