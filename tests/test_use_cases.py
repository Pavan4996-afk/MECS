from pathlib import Path

from mecs.application.use_cases import (
    CreateInvestigation,
    ImportEvidence,
    ListEvidence,
    ListInvestigations,
)
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.importers import build_default_registry
from mecs.infrastructure.repositories import (
    SqlAlchemyEvidenceRepository,
    SqlAlchemyInvestigationRepository,
)


def _session(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(engine)
    return make_session_factory(engine)()


def test_full_flow(tmp_path: Path):
    session = _session(tmp_path)
    inv_repo = SqlAlchemyInvestigationRepository(session)
    ev_repo = SqlAlchemyEvidenceRepository(session)

    inv = CreateInvestigation(inv_repo)("Case 1")
    assert inv.id is not None
    assert ListInvestigations(inv_repo)()[0].id == inv.id

    f = tmp_path / "n.txt"
    f.write_text("Reyes employed_by Vantage", encoding="utf-8")
    ev = ImportEvidence(ev_repo, build_default_registry())(inv.id, f)
    assert ev.sha256
    assert "Vantage" in ev.content
    assert ev.filename == "n.txt"

    listed = ListEvidence(ev_repo)(inv.id)
    assert len(listed) == 1
