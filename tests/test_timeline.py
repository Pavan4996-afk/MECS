from datetime import date
from pathlib import Path

from mecs.application.dates import parse_date
from mecs.application.use_cases import BuildTimeline, CreateInvestigation, ImportEvidence
from mecs.domain.entities import Entity
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.importers import build_default_registry
from mecs.infrastructure.repositories import (
    SqlAlchemyEntityRepository,
    SqlAlchemyEvidenceRepository,
    SqlAlchemyInvestigationRepository,
)


def test_parse_date_formats():
    assert parse_date("2026-06-29") == date(2026, 6, 29)
    assert parse_date("6 June 2026") == date(2026, 6, 6)
    assert parse_date("June 6, 2026") == date(2026, 6, 6)
    assert parse_date("June 2026") == date(2026, 6, 1)
    assert parse_date("2026") == date(2026, 1, 1)
    assert parse_date("sometime later") is None


def _session(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(engine)
    return make_session_factory(engine)()


def test_build_timeline_orders_dated_first(tmp_path: Path):
    session = _session(tmp_path)
    inv_repo = SqlAlchemyInvestigationRepository(session)
    ev_repo = SqlAlchemyEvidenceRepository(session)
    ent_repo = SqlAlchemyEntityRepository(session)

    inv = CreateInvestigation(inv_repo)("Case 1")
    text = "The transfer happened on 6 June 2026 according to the memo. See also later."
    f = tmp_path / "memo.txt"
    f.write_text(text, encoding="utf-8")
    ev = ImportEvidence(ev_repo, build_default_registry())(inv.id, f)
    ent_repo.add_many(
        [
            Entity(None, inv.id, ev.id, "6 June 2026", "DATE",
                   text.index("6 June 2026"), text.index("6 June 2026") + 11),
            Entity(None, inv.id, ev.id, "later", "DATE",
                   text.index("later"), text.index("later") + 5),
        ]
    )

    events = BuildTimeline(ent_repo, ev_repo)(inv.id)
    assert len(events) == 1  # "later" names no point in time: not an event
    assert events[0].date_value == date(2026, 6, 6)
    assert events[0].evidence_filename == "memo.txt"
    assert "transfer" in events[0].snippet


def test_vague_date_with_a_year_is_kept_last(tmp_path: Path):
    session = _session(tmp_path)
    inv_repo = SqlAlchemyInvestigationRepository(session)
    ev_repo = SqlAlchemyEvidenceRepository(session)
    ent_repo = SqlAlchemyEntityRepository(session)
    inv = CreateInvestigation(inv_repo)("Case 1")
    text = "In early 2026 the losses began. It was paid on 6 June 2026. It ran monthly."
    f = tmp_path / "memo.txt"
    f.write_text(text, encoding="utf-8")
    ev = ImportEvidence(ev_repo, build_default_registry())(inv.id, f)
    ent_repo.add_many(
        [
            Entity(None, inv.id, ev.id, t, "DATE", text.index(t), text.index(t) + len(t))
            for t in ("early 2026", "6 June 2026", "monthly")
        ]
    )
    events = BuildTimeline(ent_repo, ev_repo)(inv.id)
    assert [e.date_text for e in events] == ["6 June 2026", "early 2026"]


def test_timeline_snippet_is_the_whole_sentence():
    from mecs.application.use_cases import _sentence_around

    text = "Intro line.\nFirst point here. On 3 March 2026 the audit began. Next one."
    start = text.index("3 March 2026")
    assert _sentence_around(text, start, start + 12) == "On 3 March 2026 the audit began."
    csv = "date,amount\n2026-03-05,48000\n2026-03-11,52500"
    start = csv.index("2026-03-11")
    assert _sentence_around(csv, start, start + 10) == "2026-03-11,52500"
