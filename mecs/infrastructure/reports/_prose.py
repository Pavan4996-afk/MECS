"""Plain-English helpers shared by the HUMAN-read report formats (MD/HTML/PDF).

A government reader should see words, not machine output: confidence in plain
English, entity types as words, quoted evidence verbatim, and the machine
checks summarized in one sentence instead of cos=/p=/feature dumps. The JSON
and CSV exports keep full machine detail, as does the in-app inspector.
"""

from __future__ import annotations

from mecs.application.labels import KEY_ENTITY_LABELS, confidence_label
from mecs.domain.entities import Entity, Relationship


def key_entities(entities: list[Entity]) -> list[Entity]:
    """People, organisations, places and money: what the report's
    "People, places & organizations" section is about (dates are in the
    Timeline section)."""
    return [e for e in entities if e.label in KEY_ENTITY_LABELS]


def entity_rows(entities: list[Entity]) -> list[tuple[str, str, int]]:
    """Unique (text, raw label, mention count) rows, first-seen order.

    Raw NER lists repeat every mention ('Reyes' four times); a reader wants
    one row per entity with how often it appears.
    """
    counts: dict[tuple[str, str], int] = {}
    order: list[tuple[str, str]] = []
    for entity in key_entities(entities):
        key = (entity.text, entity.label)
        if key not in counts:
            order.append(key)
            counts[key] = 0
        counts[key] += 1
    return [(text, label, counts[(text, label)]) for text, label in order]


def relationship_evidence_lines(rel: Relationship) -> list[str]:
    """Evidence sub-lines a non-technical reader can use.

    Quoted rule evidence IS the evidence — shown verbatim with plain-English
    confidence. The machine checks (classifier/embedding/co-occurrence/graph)
    collapse into one supporting sentence; their full detail stays available
    in the app's inspector and the JSON export.
    """
    lines: list[str] = []
    machine_checks = 0
    for ev in rel.evidence:
        if ev.algorithm == "rule":
            lines.append(f"Evidence ({confidence_label(ev.confidence)}): {ev.detail}")
        else:
            machine_checks += 1
    if machine_checks:
        noun = "check" if machine_checks == 1 else "checks"
        lines.append(f"Also supported by {machine_checks} automated analysis {noun}.")
    return lines
