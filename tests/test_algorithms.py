from mecs.domain.entities import Entity, RelationshipCandidate
from mecs.ml.algorithms import (
    CooccurrenceAlgorithm,
    EmbeddingAlgorithm,
    GraphInferenceAlgorithm,
    RuleAlgorithm,
)


def _ent(text: str, start: int) -> Entity:
    return Entity(None, 1, 1, text, "ENT", start, start + len(text))


class FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            tl = t.lower()
            out.append(
                [
                    1.0 if ("director" in tl or "employee" in tl) else 0.0,
                    1.0 if ("wired" in tl or "transferred" in tl or "money" in tl) else 0.0,
                    1.0 if ("met" in tl or "called" in tl) else 0.0,
                ]
            )
        return out


def test_rule_finds_employed_by():
    text = "Reyes, a director at Vantage Holdings, signed."
    ents = [_ent("Reyes", text.index("Reyes")), _ent("Vantage Holdings", text.index("Vantage"))]
    cands = RuleAlgorithm().find(text, ents)
    assert any(c.relation == "employed_by" for c in cands)


def test_rule_is_directional_and_deduped():
    # "wired" + "funds to" both match transacted_with -> still a single directional edge
    text = "Reyes wired funds to Arden LLC."
    ents = [_ent("Reyes", text.index("Reyes")), _ent("Arden LLC", text.index("Arden"))]
    cands = RuleAlgorithm().find(text, ents)
    assert len(cands) == 1
    c = cands[0]
    assert (c.subject, c.relation, c.object) == ("Reyes", "transacted_with", "Arden LLC")


def test_rule_does_not_overgenerate_across_unrelated_entities():
    # Okafor is in the sentence but the trigger links only the entities
    # immediately surrounding it (Reyes -> Arden LLC).
    text = "Okafor noted that Reyes wired funds to Arden LLC."
    ents = [
        _ent("Okafor", text.index("Okafor")),
        _ent("Reyes", text.index("Reyes")),
        _ent("Arden LLC", text.index("Arden")),
    ]
    cands = RuleAlgorithm().find(text, ents)
    assert all("Okafor" not in (c.subject, c.object) for c in cands)
    assert any(
        (c.subject, c.relation, c.object) == ("Reyes", "transacted_with", "Arden LLC")
        for c in cands
    )


def test_rule_requires_trigger_between_entities():
    # trigger sits before both entities -> no edge (no entity precedes it)
    text = "Wired earlier; Reyes and Arden LLC are unrelated here."
    ents = [_ent("Reyes", text.index("Reyes")), _ent("Arden LLC", text.index("Arden"))]
    cands = RuleAlgorithm().find(text, ents)
    assert cands == []


def test_cooccurrence_finds_pair():
    text = "Reyes and Vantage appear together."
    ents = [_ent("Reyes", text.index("Reyes")), _ent("Vantage", text.index("Vantage"))]
    cands = CooccurrenceAlgorithm().find(text, ents)
    assert any(c.relation == "co_occurs_with" for c in cands)


def test_embedding_with_fake_embedder():
    text = "Reyes, a director at Vantage Holdings, signed."
    ents = [_ent("Reyes", text.index("Reyes")), _ent("Vantage Holdings", text.index("Vantage"))]
    cands = EmbeddingAlgorithm(FakeEmbedder()).find(text, ents)
    assert any(c.relation == "employed_by" and c.algorithm == "embedding" for c in cands)


def test_graph_infers_shared_neighbor():
    cands = [
        RelationshipCandidate("A", "x", "B", 0.5, "rule", "e"),
        RelationshipCandidate("C", "x", "B", 0.5, "rule", "e"),
    ]
    inferred = GraphInferenceAlgorithm().infer(cands)
    assert any(
        c.relation == "associated_with" and {c.subject, c.object} == {"A", "C"}
        for c in inferred
    )
