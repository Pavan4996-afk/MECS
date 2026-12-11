from pathlib import Path

from mecs.application.use_cases import (
    CreateInvestigation,
    ExtractEntities,
    ImportEvidence,
    ListEntities,
)
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.importers import build_default_registry
from mecs.infrastructure.nlp import SpacyEntityExtractor
from mecs.infrastructure.repositories import (
    SqlAlchemyEntityRepository,
    SqlAlchemyEvidenceRepository,
    SqlAlchemyInvestigationRepository,
)


def _session(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(engine)
    return make_session_factory(engine)()


def test_extract_and_list_entities_idempotent(tmp_path: Path):
    session = _session(tmp_path)
    inv_repo = SqlAlchemyInvestigationRepository(session)
    ev_repo = SqlAlchemyEvidenceRepository(session)
    ent_repo = SqlAlchemyEntityRepository(session)
    extractor = SpacyEntityExtractor()

    inv = CreateInvestigation(inv_repo)("Case 1")
    f = tmp_path / "memo.txt"
    f.write_text("Reyes signed for Vantage Holdings in Lisbon.", encoding="utf-8")
    ev = ImportEvidence(ev_repo, build_default_registry())(inv.id, f)

    extract = ExtractEntities(ev_repo, ent_repo, extractor)
    first = extract(ev.id)
    assert len(first) >= 1
    assert all(e.evidence_id == ev.id and e.investigation_id == inv.id for e in first)

    # running again must not duplicate
    second = extract(ev.id)
    assert len(second) == len(first)
    assert len(ListEntities(ent_repo)(inv.id)) == len(first)
