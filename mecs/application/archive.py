"""Pure (de)serialisation for portable investigation archives.

An archive is a plain JSON-able dict. Entities are nested under their evidence so
that, on restore, they can be re-linked to the evidence's *new* database id
without any id remapping. Relationships are keyed only by the investigation
(subject/object are plain strings), so they just need the new investigation id.
"""

from __future__ import annotations

from typing import Any

from mecs.domain.entities import (
    Entity,
    Evidence,
    Investigation,
    Relationship,
)

ARCHIVE_VERSION = 1


def build_archive(
    investigation: Investigation,
    evidence: list[Evidence],
    entities_by_evidence: dict[int | None, list[Entity]],
    relationships: list[Relationship],
) -> dict[str, Any]:
    return {
        "version": ARCHIVE_VERSION,
        "investigation": {
            "name": investigation.name,
            "description": investigation.description,
        },
        "evidence": [
            {
                "filename": ev.filename,
                "evidence_type": ev.evidence_type.value,
                "content": ev.content,
                "sha256": ev.sha256,
                "entities": [
                    {
                        "text": en.text,
                        "label": en.label,
                        "start_char": en.start_char,
                        "end_char": en.end_char,
                    }
                    for en in entities_by_evidence.get(ev.id, [])
                ],
            }
            for ev in evidence
        ],
        "relationships": [
            {
                "subject": rel.subject,
                "relation": rel.relation,
                "object": rel.object,
                "confidence": rel.confidence,
                "evidence": [
                    {
                        "algorithm": e.algorithm,
                        "confidence": e.confidence,
                        "detail": e.detail,
                    }
                    for e in rel.evidence
                ],
            }
            for rel in relationships
        ],
    }
