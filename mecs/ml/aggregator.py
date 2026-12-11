from __future__ import annotations

from mecs.domain.entities import (
    Relationship,
    RelationshipCandidate,
    RelationshipEvidence,
)

# Relations where direction carries no meaning: A→B and B→A are the same fact,
# so reversed duplicates merge into one relationship (evidence combined).
# employed_by / located_at are directional and are NOT listed here.
_SYMMETRIC_RELATIONS = frozenset(
    {"contacted", "transacted_with", "associated_with", "co_occurs_with"}
)


class Aggregator:
    def aggregate(
        self, candidates: list[RelationshipCandidate], investigation_id: int
    ) -> list[Relationship]:
        groups: dict[tuple[str, str, str], list[RelationshipCandidate]] = {}
        display: dict[tuple[str, str, str], tuple[str, str, str]] = {}
        for c in candidates:
            subject_key, object_key = c.subject.lower(), c.object.lower()
            if c.relation in _SYMMETRIC_RELATIONS and object_key < subject_key:
                subject_key, object_key = object_key, subject_key
            key = (subject_key, c.relation, object_key)
            groups.setdefault(key, []).append(c)
            display.setdefault(key, (c.subject, c.relation, c.object))

        relationships: list[Relationship] = []
        for key, group in groups.items():
            subject, relation, obj = display[key]
            # The same algorithm quoting the same sentence is one observation,
            # not independent corroboration — keep the first.
            seen: set[tuple[str, str]] = set()
            unique: list[RelationshipCandidate] = []
            for c in group:
                if (c.algorithm, c.evidence) not in seen:
                    seen.add((c.algorithm, c.evidence))
                    unique.append(c)
            group = unique
            product = 1.0
            for c in group:
                product *= 1.0 - max(0.0, min(1.0, c.confidence))
            confidence = 1.0 - product
            evidence = [
                RelationshipEvidence(c.algorithm, c.confidence, c.evidence) for c in group
            ]
            relationships.append(
                Relationship(
                    id=None,
                    investigation_id=investigation_id,
                    subject=subject,
                    relation=relation,
                    object=obj,
                    confidence=confidence,
                    evidence=evidence,
                )
            )
        relationships.sort(key=lambda r: r.confidence, reverse=True)
        return relationships
