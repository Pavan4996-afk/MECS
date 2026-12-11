from __future__ import annotations

import re
from datetime import date

_MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9, "october": 10,
    "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}

_ISO = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
_SLASH = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_D_MON_Y = re.compile(r"^(\d{1,2})\s+([A-Za-z]+)\.?,?\s+(\d{4})$")
_MON_D_Y = re.compile(r"^([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})$")
_MON_Y = re.compile(r"^([A-Za-z]+)\.?\s+(\d{4})$")
_YEAR = re.compile(r"^(\d{4})$")
_ORDINAL = re.compile(r"(\d{1,2})(?:st|nd|rd|th)\b", re.IGNORECASE)


def _normalise(text: str) -> str:
    """'the 5th of May 2026' → '5 May 2026'; 'May 5th, 2026' → 'May 5, 2026'."""
    s = re.sub(r"^the\s+", "", text.strip(), flags=re.IGNORECASE)
    s = _ORDINAL.sub(r"\1", s)
    return re.sub(r"\s+of\s+", " ", s, flags=re.IGNORECASE)


def parse_date_with_precision(text: str) -> tuple[date | None, str]:
    """(date, precision) where precision is 'day', 'month', 'year' or ''.

    Month- or year-only dates get a placeholder day/month so they sort, and the
    precision says so — they must never be displayed as a specific day."""
    s = _normalise(text)
    try:
        m = _ISO.match(s)
        if m:
            return date(int(m[1]), int(m[2]), int(m[3])), "day"
        m = _SLASH.match(s)
        if m:
            a, b, y = int(m[1]), int(m[2]), int(m[3])
            if a > 12 >= b:
                return date(y, b, a), "day"  # day/month/year
            if b > 12 >= a or a == b:
                return date(y, a, b), "day"  # month/day/year
            return None, ""  # 05/06/2026: genuinely ambiguous — don't guess
        m = _D_MON_Y.match(s)
        if m and m[2].lower() in _MONTHS:
            return date(int(m[3]), _MONTHS[m[2].lower()], int(m[1])), "day"
        m = _MON_D_Y.match(s)
        if m and m[1].lower() in _MONTHS:
            return date(int(m[3]), _MONTHS[m[1].lower()], int(m[2])), "day"
        m = _MON_Y.match(s)
        if m and m[1].lower() in _MONTHS:
            return date(int(m[2]), _MONTHS[m[1].lower()], 1), "month"
        m = _YEAR.match(s)
        if m:
            return date(int(m[1]), 1, 1), "year"
    except ValueError:
        return None, ""
    return None, ""


def parse_date(text: str) -> date | None:
    return parse_date_with_precision(text)[0]


def display_date(text: str, value: date | None) -> str:
    """How a timeline date is shown to a person: exact dates as ISO; partial
    dates in their original words (no invented day); unparseable ones flagged."""
    if value is None:
        return f"{text} (date unclear)"
    return value.isoformat() if parse_date_with_precision(text)[1] == "day" else text
