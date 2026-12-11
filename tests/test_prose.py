"""Direct unit tests for the shared plain-English report helpers.

All three human-read exporters (markdown/html/pdf) render through these, so
locking the logic here covers the PDF path (which can't be text-asserted
without a PDF parser) as well as MD/HTML.
"""

from __future__ import annotations

from mecs.domain.entities import Entity, Relationship, RelationshipEvidence
from mecs.infrastructure.reports._prose import (
    entity_rows,
    relationship_evidence_lines,
)


def test_entity_rows_dedupe_and_count_in_first_seen_order():
    entities = [
        Entity(1, 1, 1, "Reyes", "PERSON", 0, 5),
        Entity(2, 1, 1, "Arden LLC", "ORG", 10, 19),
        Entity(3, 1, 1, "Reyes", "PERSON", 20, 25),
        Entity(4, 1, 1, "Reyes", "PERSON", 30, 35),
    ]
    rows = entity_rows(entities)
    assert rows == [("Reyes", "PERSON", 3), ("Arden LLC", "ORG", 1)]


def test_same_text_different_type_are_separate_rows():
    entities = [
        Entity(1, 1, 1, "Mercury", "ORG", 0, 7),
        Entity(2, 1, 1, "Mercury", "GPE", 10, 17),
    ]
    assert entity_rows(entities) == [("Mercury", "ORG", 1), ("Mercury", "GPE", 1)]


def _rel(evidence: list[RelationshipEvidence]) -> Relationship:
    return Relationship(1, 1, "A", "transacted_with", "B", 0.9, evidence)


def test_rule_evidence_is_verbatim_and_machine_checks_summarized():
    rel = _rel([
        RelationshipEvidence("rule", 0.8, "trigger 'wired' present"),
        RelationshipEvidence("classifier", 0.7, "predicted transacted_with"),
        RelationshipEvidence("embedding", 0.4, "cos=0.4"),
    ])
    lines = relationship_evidence_lines(rel)
    assert lines[0] == "Evidence (High confidence (80%)): trigger 'wired' present"
    assert lines[1] == "Also supported by 2 automated analysis checks."
    # no machine jargon leaks
    assert not any("cos=" in line or "predicted" in line for line in lines)


def test_single_machine_check_is_singular():
    rel = _rel([RelationshipEvidence("classifier", 0.7, "predicted x")])
    assert relationship_evidence_lines(rel) == ["Also supported by 1 automated analysis check."]


def test_rule_only_relationship_has_no_summary_line():
    rel = _rel([RelationshipEvidence("rule", 0.8, "trigger present")])
    lines = relationship_evidence_lines(rel)
    assert lines == ["Evidence (High confidence (80%)): trigger present"]
