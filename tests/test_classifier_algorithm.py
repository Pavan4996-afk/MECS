from pathlib import Path

import mecs.app as app_mod
from mecs.domain.entities import Entity
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.repositories import SqlAlchemyEntityRepository
from mecs.ml.algorithms import ClassifierAlgorithm
from mecs.ml.classifier import RelationClassifier
from mecs.ml.dataset import generate_synthetic, split_dataset
from mecs.ml.registry import ModelRegistry


class FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 0.0, 0.0] for _ in texts]


def _ent(text: str, start: int) -> Entity:
    return Entity(None, 1, 1, text, "ENT", start, start + len(text))


def _small_classifier() -> RelationClassifier:
    train, _v, _t = split_dataset(generate_synthetic(360, seed=2), seed=2)
    return RelationClassifier.train(train, FakeEmbedder(), seed=2)


def test_none_classifier_is_noop():
    assert ClassifierAlgorithm(None).find("Reyes met Okafor.", [_ent("Reyes", 0)]) == []


def test_classifier_algorithm_emits_candidate():
    clf = _small_classifier()
    text = "Reyes is a director at Vantage Holdings."
    ents = [_ent("Reyes", text.index("Reyes")), _ent("Vantage Holdings", text.index("Vantage"))]
    cands = ClassifierAlgorithm(clf, threshold=0.3).find(text, ents)
    assert any(c.relation == "employed_by" and c.algorithm == "classifier" for c in cands)


def test_services_loads_classifier_from_registry(tmp_path: Path):
    # save a small model into a registry
    clf = _small_classifier()
    registry = ModelRegistry(tmp_path / "models")
    registry.save(clf, {"macro_f1": 1.0}, {"seed": 2})

    engine = create_db_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    ent_repo = SqlAlchemyEntityRepository(session)
    services = app_mod._services_on_session(
        session, embedder=FakeEmbedder(), models_root=tmp_path / "models"
    )

    inv = services.create_investigation("Case 1")
    text = "Reyes is a director at Vantage Holdings."
    f = tmp_path / "m.txt"
    f.write_text(text, encoding="utf-8")
    ev = services.import_evidence(inv.id, f)
    ent_repo.add_many(
        [
            Entity(None, inv.id, ev.id, "Reyes", "PERSON",
                   text.index("Reyes"), text.index("Reyes") + 5),
            Entity(None, inv.id, ev.id, "Vantage Holdings", "ORG",
                   text.index("Vantage"), text.index("Vantage") + 16),
        ]
    )
    rels = services.discover_relationships(inv.id)
    assert any(
        ev.algorithm == "classifier" for rel in rels for ev in rel.evidence
    )
