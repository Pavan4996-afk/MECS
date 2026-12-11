from __future__ import annotations

from pathlib import Path

import mecs.app as app_mod
from mecs.application.audit import FileAuditLogger, NullAuditLogger
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory


class FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 0.0, 0.0] for _ in texts]


def test_file_audit_logger_appends_and_reads(tmp_path: Path):
    log = FileAuditLogger(tmp_path / "audit.log")
    assert log.entries() == []
    log.record("import_evidence", investigation_id=1, filename="a.txt")
    log.record("discover_relationships", investigation_id=1, count=5)
    entries = log.entries()
    assert len(entries) == 2
    assert entries[0]["action"] == "import_evidence"
    assert entries[0]["details"]["filename"] == "a.txt"
    assert "timestamp" in entries[0]
    assert entries[1]["details"]["count"] == 5


def test_null_audit_logger_is_noop():
    log = NullAuditLogger()
    log.record("anything", x=1)  # must not raise


def test_key_actions_are_audited_end_to_end(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 'a.sqlite'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    audit = FileAuditLogger(tmp_path / "audit.log")
    services = app_mod._services_on_session(session, embedder=FakeEmbedder(), audit=audit)

    inv = services.create_investigation("Audited Case")
    f = tmp_path / "memo.txt"
    f.write_text("Reyes wired funds to Arden LLC.", encoding="utf-8")
    services.import_evidence(inv.id, f)
    services.discover_relationships(inv.id)
    archive = services.export_investigation(inv.id)
    services.import_investigation_archive(archive)

    actions = [e["action"] for e in audit.entries()]
    assert "import_evidence" in actions
    assert "discover_relationships" in actions
    assert "export_investigation" in actions
    assert "import_archive" in actions
