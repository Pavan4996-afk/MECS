from pathlib import Path

from mecs.domain.entities import EvidenceType
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.repositories import (
    SqlAlchemyEvidenceRepository,
    SqlAlchemyInvestigationRepository,
)


def _session(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(engine)
    return make_session_factory(engine)()


def test_investigation_add_list_get(tmp_path: Path):
    repo = SqlAlchemyInvestigationRepository(_session(tmp_path))
    created = repo.add("Case 1", "desc")
    assert created.id is not None
    assert [i.name for i in repo.list()] == ["Case 1"]
    got = repo.get(created.id)
    assert got is not None and got.description == "desc"


def test_evidence_add_and_list_for(tmp_path: Path):
    session = _session(tmp_path)
    inv = SqlAlchemyInvestigationRepository(session).add("C", "")
    assert inv.id is not None
    erepo = SqlAlchemyEvidenceRepository(session)
    ev = erepo.add(inv.id, "a.txt", EvidenceType.TXT, "hello", "deadbeef")
    assert ev.id is not None and ev.evidence_type is EvidenceType.TXT
    listed = erepo.list_for(inv.id)
    assert len(listed) == 1 and listed[0].content == "hello"
