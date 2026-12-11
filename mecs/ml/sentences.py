from __future__ import annotations

import re

from mecs.domain.entities import Entity

_SENT_RE = re.compile(r"[^.!?]*[.!?]|[^.!?]+$")


def split_sentences(text: str) -> list[tuple[str, int, int]]:
    """Split text into (sentence_text, start_char, end_char) spans."""
    spans: list[tuple[str, int, int]] = []
    for match in _SENT_RE.finditer(text):
        chunk = match.group()
        if chunk.strip():
            spans.append((chunk, match.start(), match.end()))
    return spans


def entities_in(start: int, end: int, entities: list[Entity]) -> list[Entity]:
    """Entities whose start_char falls within [start, end), one per name.

    A name repeated in one sentence ("Kessler (yes, Kessler) transferred…") is
    one participant: counting each mention made every algorithm emit the same
    candidate twice and inflated confidence (0.56 → 0.82)."""
    seen: set[str] = set()
    out: list[Entity] = []
    for e in entities:
        if start <= e.start_char < end and e.text not in seen:
            seen.add(e.text)
            out.append(e)
    return out
