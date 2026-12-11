from pathlib import Path

from mecs.domain.entities import Relationship, RelationshipEvidence
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.repositories import (
    SqlAlchemyInvestigationRepository,
    SqlAlchemyRelationshipRepository,
)


def _session(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(engine)
    return make_session_factory(engine)()


def test_replace_and_list_roundtrips_evidence(tmp_path: Path):
    session = _session(tmp_path)
    inv = SqlAlchemyInvestigationRepository(session).add("C", "")
    repo = SqlAlchemyRelationshipRepository(session)
    rel = Relationship(
        id=None,
        investigation_id=inv.id,
        subject="Reyes",
        relation="employed_by",
        object="Vantage",
        confidence=0.9,
        evidence=[
            RelationshipEvidence("rule", 0.8, "matched"),
            RelationshipEvidence("embedding", 0.5, "cos=0.6"),
        ],
    )
    saved = repo.replace_for_investigation(inv.id, [rel])
    assert saved[0].id is not None

    listed = repo.list_for_investigation(inv.id)
    assert len(listed) == 1
    assert listed[0].subject == "Reyes"
    assert [ev.algorithm for ev in listed[0].evidence] == ["rule", "embedding"]

    # replace clears previous
    repo.replace_for_investigation(inv.id, [])
    assert repo.list_for_investigation(inv.id) == []
