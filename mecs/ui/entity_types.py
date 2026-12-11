"""Shared entity-type vocabulary.

One mapping from raw NER labels to the categorical palette, used everywhere an
entity type is shown (graph canvas, entities table, search results) so the whole
console speaks one visual language. Color never rides alone: every use pairs the
hue with the type name or the entity's own label.
"""

from __future__ import annotations

# Canvas palette — tuned for the graph, where the date type is deliberately dim.
TYPE_COLORS: dict[str, str] = {
    "person": "#4da3ff",
    "organization": "#2dd4bf",
    "place": "#fbbf24",
    "money": "#a78bfa",
    "number": "#8a93a6",
    "event": "#f472b6",
    "date": "#4d5567",
    "other": "#8a93a6",
}

# Text palette — same hues, but dim types lifted to stay ≥4.5:1 on panel surfaces.
TYPE_TEXT_COLORS: dict[str, str] = {**TYPE_COLORS, "date": "#8a93a6"}

SPACY_TO_TYPE: dict[str, str] = {
    "PERSON": "person",
    "ORG": "organization",
    "GPE": "place",
    "LOC": "place",
    "FAC": "place",
    "MONEY": "money",
    "CARDINAL": "number",
    "QUANTITY": "number",
    "EVENT": "event",
    "DATE": "date",
    "TIME": "date",
}


def type_for(label: str | None) -> str:
    """Map a raw NER label onto the shared type vocabulary."""
    return SPACY_TO_TYPE.get(label or "", "other")
