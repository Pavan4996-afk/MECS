from pathlib import Path

from mecs.application.use_cases import SearchEverything
from mecs.domain.entities import Entity, EvidenceType, Relationship, RelationshipEvidence
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.repositories import (
    SqlAlchemyEntityRepository,
    SqlAlchemyEvidenceRepository,
    SqlAlchemyInvestigationRepository,
    SqlAlchemyRelationshipRepository,
)


def _session(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(engine)
    return make_session_factory(engine)()


def _seed(session):
    inv = SqlAlchemyInvestigationRepository(session).add("Case 1", "")
    ev = SqlAlchemyEvidenceRepository(session).add(
        inv.id, "memo.txt", EvidenceType.TXT, "Reyes wired funds to Vantage Holdings.", "h"
    )
    SqlAlchemyEntityRepository(session).add_many(
        [Entity(None, inv.id, ev.id, "Vantage Holdings", "ORG", 21, 37)]
    )
    SqlAlchemyRelationshipRepository(session).replace_for_investigation(
        inv.id,
        [
            Relationship(None, inv.id, "Reyes", "transacted_with", "Vantage Holdings", 0.9,
                         [RelationshipEvidence("rule", 0.8, "matched")])
        ],
    )
    return inv


def test_search_matches_each_group(tmp_path: Path):
    session = _session(tmp_path)
    _seed(session)
    search = SearchEverything(
        SqlAlchemyEvidenceRepository(session),
        SqlAlchemyEntityRepository(session),
        SqlAlchemyRelationshipRepository(session),
    )
    results = search("vantage")
    assert any("memo.txt" == e.filename for e in results.evidence)
    assert any(e.text == "Vantage Holdings" for e in results.entities)
    assert any(r.object == "Vantage Holdings" for r in results.relationships)


def test_empty_query_returns_nothing(tmp_path: Path):
    session = _session(tmp_path)
    _seed(session)
    search = SearchEverything(
        SqlAlchemyEvidenceRepository(session),
        SqlAlchemyEntityRepository(session),
        SqlAlchemyRelationshipRepository(session),
    )
    results = search("   ")
    assert results.evidence == [] and results.entities == [] and results.relationships == []
