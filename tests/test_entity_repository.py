from pathlib import Path

from mecs.domain.entities import Entity, EvidenceType
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.repositories import (
    SqlAlchemyEntityRepository,
    SqlAlchemyEvidenceRepository,
    SqlAlchemyInvestigationRepository,
)


def _session(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(engine)
    return make_session_factory(engine)()


def _seed(session):
    inv = SqlAlchemyInvestigationRepository(session).add("C", "")
    ev = SqlAlchemyEvidenceRepository(session).add(
        inv.id, "a.txt", EvidenceType.TXT, "text", "hash"
    )
    return inv, ev


def test_add_many_and_lists(tmp_path: Path):
    session = _session(tmp_path)
    inv, ev = _seed(session)
    repo = SqlAlchemyEntityRepository(session)
    saved = repo.add_many(
        [
            Entity(None, inv.id, ev.id, "Vantage Holdings", "ORG", 0, 16),
            Entity(None, inv.id, ev.id, "Lisbon", "GPE", 20, 26),
        ]
    )
    assert all(e.id is not None for e in saved)
    assert len(repo.list_for_investigation(inv.id)) == 2
    assert len(repo.list_for_evidence(ev.id)) == 2


def test_delete_for_evidence(tmp_path: Path):
    session = _session(tmp_path)
    inv, ev = _seed(session)
    repo = SqlAlchemyEntityRepository(session)
    repo.add_many([Entity(None, inv.id, ev.id, "X", "ORG", 0, 1)])
    repo.delete_for_evidence(ev.id)
    assert repo.list_for_evidence(ev.id) == []
