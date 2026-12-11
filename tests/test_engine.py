from mecs.domain.entities import Entity, RelationshipCandidate
from mecs.ml.aggregator import Aggregator
from mecs.ml.algorithms import GraphInferenceAlgorithm, RuleAlgorithm
from mecs.ml.engine import RelationshipEngine


def _ent(text: str, start: int, label: str = "ORG") -> Entity:
    return Entity(None, 1, 1, text, label, start, start + len(text))


def test_aggregator_merges_and_combines_confidence():
    cands = [
        RelationshipCandidate("Reyes", "employed_by", "Vantage", 0.8, "rule", "r"),
        RelationshipCandidate("reyes", "employed_by", "vantage", 0.5, "embedding", "e"),
    ]
    rels = Aggregator().aggregate(cands, investigation_id=1)
    assert len(rels) == 1
    r = rels[0]
    assert r.subject == "Reyes" and r.relation == "employed_by"
    # combined: 1 - (1-0.8)(1-0.5) = 0.9
    assert abs(r.confidence - 0.9) < 1e-9
    assert {ev.algorithm for ev in r.evidence} == {"rule", "embedding"}


def test_aggregator_merges_reversed_symmetric_duplicates():
    """A→contacted→B and B→contacted→A are the same fact: one relationship,
    evidence merged, confidence combined."""
    cands = [
        RelationshipCandidate("Reyes", "contacted", "Sven Holm", 0.6, "rule", "r"),
        RelationshipCandidate("Sven Holm", "contacted", "Reyes", 0.5, "cooccurrence", "c"),
    ]
    rels = Aggregator().aggregate(cands, investigation_id=1)
    assert len(rels) == 1
    r = rels[0]
    assert {r.subject, r.object} == {"Reyes", "Sven Holm"}
    # combined: 1 - (1-0.6)(1-0.5) = 0.8
    assert abs(r.confidence - 0.8) < 1e-9
    assert {ev.algorithm for ev in r.evidence} == {"rule", "cooccurrence"}


def test_aggregator_keeps_directional_relations_directed():
    """employed_by IS directional: A employed_by B ≠ B employed_by A —
    reversed duplicates must NOT be merged for typed/directional relations."""
    cands = [
        RelationshipCandidate("Reyes", "employed_by", "Vantage", 0.8, "rule", "r"),
        RelationshipCandidate("Vantage", "employed_by", "Reyes", 0.5, "rule", "r"),
    ]
    rels = Aggregator().aggregate(cands, investigation_id=1)
    assert len(rels) == 2


def test_engine_end_to_end():
    text = "Reyes, a director at Vantage Holdings, signed the deal."
    ents = [
        _ent("Reyes", text.index("Reyes"), "PERSON"),
        _ent("Vantage Holdings", text.index("Vantage"), "ORG"),
    ]
    engine = RelationshipEngine([RuleAlgorithm()], GraphInferenceAlgorithm(), Aggregator())
    rels = engine.discover([(text, ents)], investigation_id=1)
    assert any(r.relation == "employed_by" for r in rels)


def test_engine_excludes_dates_as_actors():
    """Dates/times are temporal context (they drive the Timeline), never the
    subject or object of a relationship. 'June 2026 transacted_with Reyes' is
    nonsense and must not be produced."""
    from mecs.ml.algorithms import CooccurrenceAlgorithm

    text = "On 6 June 2026, Reyes wired funds to Arden LLC."
    di = text.index("6 June")
    date = Entity(None, 1, 1, "6 June 2026", "DATE", di, di + 11)
    reyes = Entity(None, 1, 1, "Reyes", "PERSON", text.index("Reyes"), text.index("Reyes") + 5)
    arden = Entity(None, 1, 1, "Arden LLC", "ORG", text.index("Arden"), text.index("Arden") + 9)
    engine = RelationshipEngine(
        [RuleAlgorithm(), CooccurrenceAlgorithm()], GraphInferenceAlgorithm(), Aggregator()
    )
    rels = engine.discover([(text, [date, reyes, arden])], investigation_id=1)
    assert rels, "should still find the person/org relationship"
    for r in rels:
        assert "6 June 2026" not in (r.subject, r.object)


def test_engine_drops_type_inconsistent_typed_relations():
    """employed_by needs an organization object; located_at needs a place.
    'Reyes employed_by Geneva' (a place) and 'Reyes employed_by Voss' (a person)
    are type errors the engine must drop."""
    from mecs.ml.algorithms import EmbeddingAlgorithm

    class ProtoEmbedder:
        # makes every sentence look like the employed_by prototype
        def encode(self, texts):
            return [[1.0, 0.0, 0.0] for _ in texts]

    text = "Reyes, a director at Arden LLC, met Voss in Geneva."
    reyes = Entity(None, 1, 1, "Reyes", "PERSON", 0, 5)
    arden = Entity(None, 1, 1, "Arden LLC", "ORG", 20, 29)
    voss = Entity(None, 1, 1, "Voss", "PERSON", 35, 39)
    geneva = Entity(None, 1, 1, "Geneva", "GPE", 43, 49)
    engine = RelationshipEngine(
        [EmbeddingAlgorithm(ProtoEmbedder())], GraphInferenceAlgorithm(), Aggregator()
    )
    rels = engine.discover([(text, [reyes, arden, voss, geneva])], investigation_id=1)
    for r in rels:
        if r.relation == "employed_by":
            assert r.object == "Arden LLC", f"employed_by must target an org, got {r.object}"
