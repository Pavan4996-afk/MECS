from __future__ import annotations

import re
from typing import TYPE_CHECKING

import spacy

if TYPE_CHECKING:
    from spacy.language import Language
    from spacy.tokens import Span

# Labels that name a party or place — the only spans worth trimming/relabelling.
# Dates, amounts and counts keep spaCy's span exactly (e.g. "the next day").
_NAME_LABELS = frozenset({"PERSON", "ORG", "GPE", "NORP", "FAC", "LOC", "PRODUCT"})

_ROLES = (
    "director|officer|manager|employee|accountant|analyst|partner|executive|"
    "consultant|clerk|agent|broker|banker|lawyer|attorney|owner|founder|president|"
    "chairman|chairwoman|chair|secretary|treasurer|auditor|adjuster|engineer|"
    "contractor|supervisor|investigator|detective|inspector|courier|driver|"
    "assistant|associate|advisor|adviser|ceo|cfo|coo|cto|controller|cashier|teller"
)
# "Reyes, a director at …" / "Nair, a compliance officer at …" / "Hale, who …"
_ROLE_AFTER = re.compile(
    rf"^\s*,\s*(?:(?:a|an|the)\s+(?:[a-z-]+\s+){{0,3}}?(?:{_ROLES})\b|who\b)",
    re.IGNORECASE,
)
_TITLES = (
    "mr|mrs|ms|miss|dr|prof|sir|detective|det|officer|inspector|sergeant|sgt|"
    "agent|judge|captain|capt|lieutenant|lt|constable"
)
_TITLE_BEFORE = re.compile(rf"\b(?:{_TITLES})\.?\s+$", re.IGNORECASE)
_TITLE_WORD = re.compile(rf"^(?:{_TITLES})\.?$", re.IGNORECASE)
_DETERMINERS = frozenset({"the", "a", "an"})


def _trim(span: Span) -> Span:
    """Fix spaCy span edges that would otherwise invent entities:
    'Grey works' (trailing verb) → 'Grey';
    'INVOICE 4471 Orion Holdings' (OCR header) → 'Orion Holdings'."""
    while len(span) > 1 and span[-1].is_lower:
        span = span[:-1]
    # "the Northgate Financial Crimes Unit" → "Northgate Financial Crimes Unit";
    # "Detective Anna Berg" → "Anna Berg" (a title is not part of the name).
    while len(span) > 1 and (
        span[0].lower_ in _DETERMINERS
        or (_TITLE_WORD.match(span[0].text) and span[1].text[:1].isupper())
    ):
        span = span[1:]
    while len(span) > 1 and span[0].text == ".":
        span = span[1:]
    while len(span) > 1 and (
        span[0].is_digit or (span[0].is_upper and len(span[0]) > 1 and span[1].like_num)
    ):
        span = span[1:]
    return span


def _label(text: str, span: Span, label: str) -> str:
    """spaCy's small model often tags surnames as ORG. A role apposition
    ('X, a director at …') or a title ('Mr. X') is unambiguous evidence the
    span is a person."""
    if label == "PERSON":
        return label
    after = text[span.end_char : span.end_char + 80]
    before = text[max(0, span.start_char - 6) : span.start_char]
    if _ROLE_AFTER.match(after) or _TITLE_BEFORE.search(before):
        return "PERSON"
    return label


_CURRENCY = re.compile(
    r"\b(?:pounds?|dollars?|euros?|rupees?|yen|francs?|gbp|usd|eur|inr)\b|[£$€₹]",
    re.IGNORECASE,
)


def _is_bare_number(text: str) -> bool:
    """A digits-only "date" is a date only if it reads as a year."""
    digits = text.replace(",", "")
    if not digits.isdigit():
        return False
    return not (len(digits) == 4 and 1900 <= int(digits) <= 2100)


class SpacyEntityExtractor:
    def __init__(self, model: str = "en_core_web_sm") -> None:
        self._model = model
        self._nlp: Language | None = None

    def _ensure_loaded(self) -> Language:
        if self._nlp is None:
            self._nlp = spacy.load(self._model)
        return self._nlp

    def extract(self, text: str) -> list[tuple[str, str, int, int]]:
        doc = self._ensure_loaded()(text)
        out: list[tuple[str, str, int, int]] = []
        for ent in doc.ents:
            span, label = ent, ent.label_
            if label in _NAME_LABELS:
                span = _trim(ent)
                if span.text.islower():  # "the", "east coast": not a name
                    continue
                label = _label(text, span, label)
            elif label == "DATE" and _is_bare_number(ent.text):
                label = "CARDINAL"  # "48000" in an amount column is not a date
            elif label in ("QUANTITY", "CARDINAL") and _CURRENCY.search(ent.text):
                label = "MONEY"  # "180,000 pounds" is an amount of money
            out.append((span.text, label, span.start_char, span.end_char))
        return out
