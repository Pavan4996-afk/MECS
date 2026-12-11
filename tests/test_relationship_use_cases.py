from pathlib import Path

import pytest

from mecs.application.use_cases import (
    CreateInvestigation,
    DiscoverRelationships,
    ImportEvidence,
    ListRelationships,
)
from mecs.domain.entities import Entity
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.embeddings import SentenceTransformerEmbedder
from mecs.infrastructure.importers import build_default_registry
from mecs.infrastructure.repositories import (
    SqlAlchemyEntityRepository,
    SqlAlchemyEvidenceRepository,
    SqlAlchemyInvestigationRepository,
    SqlAlchemyRelationshipRepository,
)
from mecs.ml.aggregator import Aggregator
from mecs.ml.algorithms import (
    CooccurrenceAlgorithm,
    GraphInferenceAlgorithm,
    RuleAlgorithm,
)
from mecs.ml.engine import RelationshipEngine


def _session(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(engine)
    return make_session_factory(engine)()


def _minilm_cached() -> bool:
    from huggingface_hub import try_to_load_from_cache

    hit = try_to_load_from_cache("sentence-transformers/all-MiniLM-L6-v2", "config.json")
    return isinstance(hit, str)


@pytest.mark.skipif(
    not _minilm_cached(),
    reason="all-MiniLM-L6-v2 not downloaded (offline machine) — copy offline_models/ "
    "into ~/.cache/huggingface to run this test",
)
def test_real_embedder_smoke():
    vecs = SentenceTransformerEmbedder().encode(["Reyes is employed by Vantage."])
    assert len(vecs) == 1 and len(vecs[0]) == 384


def test_discover_relationships_end_to_end(tmp_path: Path):
    session = _session(tmp_path)
    inv_repo = SqlAlchemyInvestigationRepository(session)
    ev_repo = SqlAlchemyEvidenceRepository(session)
    ent_repo = SqlAlchemyEntityRepository(session)
    rel_repo = SqlAlchemyRelationshipRepository(session)

    inv = CreateInvestigation(inv_repo)("Case 1")
    text = "Reyes, a director at Vantage Holdings, signed the deal."
    f = tmp_path / "memo.txt"
    f.write_text(text, encoding="utf-8")
    ev = ImportEvidence(ev_repo, build_default_registry())(inv.id, f)
    # seed entities deterministically (don't depend on the spaCy model here)
    ent_repo.add_many(
        [
            Entity(None, inv.id, ev.id, "Reyes", "PERSON", text.index("Reyes"),
                   text.index("Reyes") + 5),
            Entity(None, inv.id, ev.id, "Vantage Holdings", "ORG",
                   text.index("Vantage"), text.index("Vantage") + 16),
        ]
    )

    engine = RelationshipEngine(
        [RuleAlgorithm(), CooccurrenceAlgorithm()], GraphInferenceAlgorithm(), Aggregator()
    )
    discover = DiscoverRelationships(ev_repo, ent_repo, rel_repo, engine)
    rels = discover(inv.id)
    assert any(r.relation == "employed_by" for r in rels)
    assert ListRelationships(rel_repo)(inv.id)
