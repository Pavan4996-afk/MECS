"""Human-facing names for machine terms.

Single source for every place a person reads a relation, signal, algorithm,
or status name — the UI and the Markdown/HTML/PDF exporters both import this.
JSON/CSV exports deliberately keep machine values (data-interchange formats).
"""

from __future__ import annotations

# The entities an investigator reads: people, organisations, places, money.
# Dates belong on the Timeline; counts ("two", "first") and vague times
# ("monthly") are noise in an entity list.
KEY_ENTITY_LABELS: frozenset[str] = frozenset(
    {"PERSON", "ORG", "GPE", "LOC", "FAC", "MONEY"}
)


def plural(count: int, word: str, many: str | None = None) -> str:
    """'1 file', '5 files' — never '5 file(s)'."""
    return f"{count} {word if count == 1 else (many or word + 's')}"


_LABELS: dict[str, str] = {
    # relations
    "employed_by": "Employed by",
    "transacted_with": "Transacted with",
    "contacted": "Contacted",
    "located_at": "Located at",
    "associated_with": "Associated with",
    "co_occurs_with": "Co-occurs with",
    "no_relation": "No relation",
    # conclusion signals
    "incriminating_language": "Incriminating language",
    "financial_flow": "Financial flow",
    "network_centrality": "Network centrality",
    "corroboration": "Corroboration",
    "timeline_presence": "Timeline presence",
    # statuses
    "prime_suspect": "Prime suspect",
    "no_persons": "No persons",
    # algorithms
    "rule": "Rule",
    "cooccurrence": "Co-occurrence",
    "embedding": "Embedding",
    "classifier": "Classifier",
    "graph": "Graph",
}


def humanize(term: str) -> str:
    """Plain-English label: known terms from the map, otherwise
    underscores → spaces with the first letter capitalized."""
    if term in _LABELS:
        return _LABELS[term]
    text = term.replace("_", " ").strip()
    return text[:1].upper() + text[1:] if text else ""


def humanize_upper(term: str) -> str:
    """Uppercase variant for the console's tracked-caps labels."""
    return humanize(term).upper()


# NER label codes → words a report reader understands.
_ENTITY_LABELS: dict[str, str] = {
    "PERSON": "Person",
    "ORG": "Organization",
    "GPE": "Place",
    "LOC": "Place",
    "FAC": "Place",
    "DATE": "Date",
    "TIME": "Time",
    "MONEY": "Money",
    "EVENT": "Event",
    "CARDINAL": "Number",
    "QUANTITY": "Quantity",
    "NORP": "Group",
    "PRODUCT": "Product",
    "LAW": "Law",
}


def entity_label(label: str) -> str:
    """Plain-English entity type for a raw NER code ('GPE' → 'Place')."""
    if label in _ENTITY_LABELS:
        return _ENTITY_LABELS[label]
    text = label.replace("_", " ").strip()
    return text[:1].upper() + text[1:].lower() if text else ""


def confidence_label(value: float) -> str:
    """Confidence as words a non-technical reader understands.

    '0.99' means nothing to a report reader; 'Very high confidence (99%)' does.
    """
    clamped = max(0.0, min(1.0, value))
    percent = round(clamped * 100)
    if clamped >= 0.9:
        band = "Very high"
    elif clamped >= 0.7:
        band = "High"
    elif clamped >= 0.5:
        band = "Moderate"
    else:
        band = "Low"
    return f"{band} confidence ({percent}%)"
