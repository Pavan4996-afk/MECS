from sqlalchemy import text

from mecs.infrastructure.audit_db import DbAuditLogger
from mecs.infrastructure.encrypted_db import EncryptedDatabase
from mecs.infrastructure.vault import Vault

N = 2**14


def _logger(tmp_path):
    vault, _ = Vault.create(tmp_path / "v.vault", "correct horse battery", n=N)
    session = EncryptedDatabase(vault).session_factory()()
    return DbAuditLogger(session, vault.subkey("audit-chain")), session


def test_records_are_chained_and_verify(tmp_path):
    audit, _ = _logger(tmp_path)
    audit.record("import_evidence", filename="memo.txt")
    audit.record("export_report", format="pdf")
    assert [e["action"] for e in audit.entries()] == ["import_evidence", "export_report"]
    assert audit.entries()[0]["details"] == {"filename": "memo.txt"}
    assert audit.verify() is None


def test_editing_a_past_entry_is_detected(tmp_path):
    audit, session = _logger(tmp_path)
    audit.record("import_evidence", filename="memo.txt")
    audit.record("delete_evidence", filename="memo.txt")
    session.execute(text("UPDATE audit_events SET details = '{\"filename\": \"x\"}' WHERE id = 1"))
    session.commit()
    assert audit.verify() == 1


def test_deleting_an_entry_is_detected(tmp_path):
    audit, session = _logger(tmp_path)
    for i in range(3):
        audit.record("step", n=i)
    session.execute(text("DELETE FROM audit_events WHERE id = 2"))
    session.commit()
    assert audit.verify() == 3


def test_record_at_keeps_original_timestamp(tmp_path):
    audit, _ = _logger(tmp_path)
    audit.record_at("2026-11-01T10:00:00+00:00", "import_evidence", {"filename": "a.txt"})
    assert audit.entries()[0]["timestamp"] == "2026-11-01T10:00:00+00:00"
    assert audit.verify() is None


def test_non_json_details_are_stored_as_text(tmp_path):
    from pathlib import Path

    audit, _ = _logger(tmp_path)
    audit.record("export_report", path=Path("/tmp/report.pdf"))
    assert audit.entries()[0]["details"] == {"path": "/tmp/report.pdf"}
