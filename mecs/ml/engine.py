from __future__ import annotations

from mecs.application.ports import RelationshipAlgorithm
from mecs.domain.entities import Entity, Relationship, RelationshipCandidate
from mecs.ml.aggregator import Aggregator
from mecs.ml.algorithms import GraphInferenceAlgorithm

# Only parties and places take part in relationships. Dates belong to the
# Timeline; money, counts and percentages are amounts, not counterparties —
# "Kessler wired $2,000,000 to Orion" must link Kessler→Orion, not →$2,000,000.
_PARTY = frozenset({"PERSON", "ORG"})
_PLACE = frozenset({"GPE", "LOC", "FAC"})
_ACTOR_LABELS = _PARTY | _PLACE

# (allowed subject labels, allowed object labels) per typed relation. A city
# can't be paid or phoned; only a person is employed. co_occurs_with is
# untyped and accepts any actor.
_SIGNATURES: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "employed_by": (frozenset({"PERSON"}), frozenset({"ORG"})),
    "transacted_with": (_PARTY, _PARTY),
    "contacted": (_PARTY, _PARTY),
    "located_at": (_PARTY | frozenset({"FAC"}), _PLACE),
    "associated_with": (_PARTY, _PARTY),
}


def _actors(entities: list[Entity]) -> list[Entity]:
    return [e for e in entities if e.label in _ACTOR_LABELS]


class RelationshipEngine:
    def __init__(
        self,
        text_algorithms: list[RelationshipAlgorithm],
        graph_algorithm: GraphInferenceAlgorithm,
        aggregator: Aggregator,
    ) -> None:
        self._text_algorithms = text_algorithms
        self._graph_algorithm = graph_algorithm
        self._aggregator = aggregator

    def discover(
        self, docs: list[tuple[str, list[Entity]]], investigation_id: int
    ) -> list[Relationship]:
        label_of: dict[str, str] = {}
        candidates: list[RelationshipCandidate] = []
        for text, entities in docs:
            actors = _actors(entities)
            for entity in actors:
                label_of.setdefault(entity.text, entity.label)
            for algorithm in self._text_algorithms:
                candidates.extend(algorithm.find(text, actors))
        candidates = [c for c in candidates if self._type_ok(c, label_of)]
        # Infer only from explicit person/organisation links: bridging through
        # places or loose co-occurrence connected everything to everything
        # ("Geneva associated_with Lisbon").
        explicit = [
            c for c in candidates
            if c.relation != "co_occurs_with"
            and label_of.get(c.subject) in _PARTY
            and label_of.get(c.object) in _PARTY
        ]
        candidates.extend(self._graph_algorithm.infer(explicit))
        return self._aggregator.aggregate(candidates, investigation_id)

    @staticmethod
    def _type_ok(c: RelationshipCandidate, label_of: dict[str, str]) -> bool:
        signature = _SIGNATURES.get(c.relation)
        if signature is None:
            return True
        subject_label, object_label = label_of.get(c.subject), label_of.get(c.object)
        # keep when a type is unknown; drop only known-incompatible.
        return (subject_label is None or subject_label in signature[0]) and (
            object_label is None or object_label in signature[1]
        )
