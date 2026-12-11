"""Case-wide entity reconciliation: one person, one name.

NER works mention by mention, so a case ends up with "Daniel Kessler" and
"Kessler" as two people — and the verdict engine then (correctly, by its own
rules) refuses to separate two "evenly matched" suspects who are the same man.
This pure function reconciles a whole case's entities at read time, so every
consumer (relationship engine, verdict, entity table, graph, reports) sees the
same people. Nothing is written back; the stored mentions stay raw.

Rules, applied in order:
0. Business names — a PERSON/FAC/LOC containing an organisational word
   ("Brightline Repairs", "Sunrise Car Wash") is an organisation.
1. Label vote — a name tagged PERSON anywhere is a person everywhere.
2. Name relabel — an ORG/GPE/NORP/FAC/LOC mention with no organisational word that
   contains a known person's name ("Marcus Reyes" ⊃ "Reyes"), or is part of
   exactly one known person's name ("Hale" ⊂ "Victor Hale"), is a person.
3. Alias merge — a person name whose words are a proper subset of exactly one
   longer person name takes that name ("Kessler" → "Daniel Kessler"). Shared
   surnames ("Daniel Kessler", "Anna Kessler") are ambiguous and left alone.
"""

from __future__ import annotations

import re
from dataclasses import replace

from mecs.domain.entities import Entity

_PERSON = "PERSON"
_RELABELABLE = frozenset({"ORG", "GPE", "NORP", "FAC", "LOC"})
# Words that make a name an organisation — never turned into a person.
_ORG_WORDS = frozenset(
    "llc ltd limited inc incorporated corp corporation co company bank group "
    "trust holdings partners partnership capital fund funds foundation agency "
    "ministry department university institute association society services "
    "solutions industries enterprises labs systems technologies consulting "
    "logistics ventures insurance securities exchange authority council "
    "committee board office bureau unit police court plc gmbh ag sa "
    "repairs construction builders contractors engineering manufacturing "
    "motors wash trading imports exports shipping transport freight events "
    "properties realty estates developments media energy mining store shop "
    "market restaurant hotel clinic hospital pharmacy studio studios gallery "
    "academy school college service".split()
)


def _words(text: str) -> frozenset[str]:
    return frozenset(re.findall(r"[a-z]+", text.lower()))


def _is_org_like(text: str) -> bool:
    return bool(_words(text) & _ORG_WORDS)


def reconcile(entities: list[Entity]) -> list[Entity]:
    entities = [
        replace(e, label="ORG") if e.label == _PERSON and _is_org_like(e.text) else e
        for e in entities
    ]
    # A "place" named like a business ("Sunrise Car Wash", "Lantern Bay
    # Trading") is an organisation; a LOC that is also tagged GPE ("Cyprus") is
    # one place with one type.
    gpe_keys = {_words(e.text) for e in entities if e.label == "GPE"}
    entities = [
        replace(e, label="ORG")
        if e.label in ("FAC", "LOC") and _is_org_like(e.text)
        else replace(e, label="GPE")
        if e.label == "LOC" and _words(e.text) in gpe_keys
        else e
        for e in entities
    ]
    person_keys = {_words(e.text) for e in entities if e.label == _PERSON}

    def label_of(e: Entity) -> str:
        if e.label == _PERSON:
            return _PERSON
        if e.label not in _RELABELABLE or _is_org_like(e.text):
            return e.label
        key = _words(e.text)
        if key in person_keys or any(p and p < key for p in person_keys):
            return _PERSON
        if key and sum(1 for p in person_keys if key < p) == 1:
            return _PERSON
        return e.label

    labelled = [replace(e, label=label_of(e)) for e in entities]

    # Display text per person: first-seen spelling of each word set.
    spelling: dict[frozenset[str], str] = {}
    for e in labelled:
        if e.label == _PERSON:
            spelling.setdefault(_words(e.text), e.text)

    canonical: dict[frozenset[str], frozenset[str]] = {}
    for key in spelling:
        supersets = [k for k in spelling if key < k]
        maximal = [k for k in supersets if not any(k < other for other in supersets)]
        if key and len(maximal) == 1:
            canonical[key] = maximal[0]

    # Same words + same type = same entity ("Stonegate Ltd." / "Stonegate Ltd",
    # "ORION HOLDINGS" / "Orion Holdings"): one display spelling, first seen —
    # except a sentence's closing full stop ("Brightwave Supplies Ltd.") loses
    # to the same name written without it.
    display: dict[tuple[str, frozenset[str]], str] = {}
    for e in labelled:
        spelling_key = (e.label, _words(e.text))
        current = display.get(spelling_key)
        if current is None or (current.endswith(".") and not e.text.endswith(".")):
            display[spelling_key] = e.text

    out: list[Entity] = []
    for e in labelled:
        key = _words(e.text)
        if e.label == _PERSON and key in canonical:
            e = replace(e, text=spelling[canonical[key]])
        elif key:
            e = replace(e, text=display[(e.label, key)])
        out.append(e)
    return out


def reconcile_by_evidence(
    entities_by_evidence: list[list[Entity]],
) -> list[list[Entity]]:
    """Reconcile a case's per-document entity lists together (aliases cross
    documents), returning lists in the same shape and order."""
    flat = reconcile([e for group in entities_by_evidence for e in group])
    out: list[list[Entity]] = []
    i = 0
    for group in entities_by_evidence:
        out.append(flat[i : i + len(group)])
        i += len(group)
    return out


def propagate(
    docs: list[tuple[int, int, str]], entities_by_evidence: list[list[Entity]]
) -> list[list[Entity]]:
    """Recognise a multi-word name wherever it appears once NER has found it
    anywhere in the case. spaCy is context-sensitive: it can tag "Orion
    Holdings" in one memo and miss it in the sentence stating the payment.
    ``docs`` is (investigation_id, evidence_id, text) per document. Restricted
    to multi-word PERSON/ORG names so ordinary words ("Mark", "May") are never
    turned into entities."""
    known: dict[str, str] = {}
    for group in entities_by_evidence:
        for e in group:
            if e.label in (_PERSON, "ORG") and len(e.text.split()) > 1:
                known.setdefault(e.text, e.label)
    out: list[list[Entity]] = []
    for (investigation_id, evidence_id, text), group in zip(
        docs, entities_by_evidence, strict=True
    ):
        found = list(group)
        taken = [(e.start_char, e.end_char) for e in group]
        for name, label in known.items():
            for m in re.finditer(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text):
                if any(m.start() < b and a < m.end() for a, b in taken):
                    continue
                taken.append((m.start(), m.end()))
                found.append(
                    Entity(None, investigation_id, evidence_id, name, label,
                           m.start(), m.end())
                )
        found.sort(key=lambda e: e.start_char)
        out.append(found)
    return out
