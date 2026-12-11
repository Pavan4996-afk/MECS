import json

import pytest

from mecs.infrastructure.audit_db import DbAuditLogger
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.encrypted_db import EncryptedDatabase
from mecs.infrastructure.migration import legacy_files, migrate_legacy
from mecs.infrastructure.repositories import SqlAlchemyInvestigationRepository
from mecs.infrastructure.vault import Vault
from mecs.ml.registry import ModelRegistry

N = 2**14


def _legacy(data_dir):
    engine = create_db_engine(f"sqlite:///{data_dir / 'mecs.sqlite'}")
    Base.metadata.create_all(engine)
    SqlAlchemyInvestigationRepository(make_session_factory(engine)()).add(
        "Harbor Mutual claims fraud", ""
    )
    engine.dispose()
    (data_dir / "mecs.sqlite.backup-2026-11-16").write_bytes(
        (data_dir / "mecs.sqlite").read_bytes()
    )
    (data_dir / "audit.log").write_text(
        json.dumps(
            {
                "timestamp": "2026-11-01T10:00:00+00:00",
                "action": "import_evidence",
                "details": {"filename": "memo.txt"},
            }
        )
        + "\n"
    )
    model = data_dir / "models" / "20260101T000000000000"
    model.mkdir(parents=True)
    (model / "model.joblib").write_bytes(b"existing model")


def test_migration_moves_everything_and_removes_plaintext(tmp_path):
    _legacy(tmp_path)
    vault, _ = Vault.create(tmp_path / "mecs.vault", "correct horse battery", n=N)
    report = migrate_legacy(tmp_path, vault, delete_backups=True)
    assert report.cases == 1 and report.audit_entries == 1
    assert sorted(report.removed) == [
        "audit.log", "mecs.sqlite", "mecs.sqlite.backup-2026-11-16",
    ]
    assert legacy_files(tmp_path) == []
    assert b"Harbor" not in (tmp_path / "mecs.vault").read_bytes()

    # the data and the audit history are in the vault and intact
    reopened = Vault.unlock(tmp_path / "mecs.vault", "correct horse battery")
    session = EncryptedDatabase(reopened).session_factory()()
    assert [i.name for i in SqlAlchemyInvestigationRepository(session).list()] == [
        "Harbor Mutual claims fraud"
    ]
    audit = DbAuditLogger(session, reopened.subkey("audit-chain"))
    assert audit.entries()[0]["timestamp"] == "2026-11-01T10:00:00+00:00"
    assert audit.verify() is None
    # the model the user already had is adopted as trusted
    registry = ModelRegistry(tmp_path / "models", trust_key=reopened.subkey("model-integrity"))
    assert registry.is_trusted("20260101T000000000000")


def test_backups_kept_when_user_says_so(tmp_path):
    _legacy(tmp_path)
    vault, _ = Vault.create(tmp_path / "mecs.vault", "correct horse battery", n=N)
    migrate_legacy(tmp_path, vault, delete_backups=False)
    assert [p.name for p in legacy_files(tmp_path)] == ["mecs.sqlite.backup-2026-11-16"]


def test_nothing_deleted_if_verification_fails(tmp_path, monkeypatch):
    import mecs.infrastructure.migration as migration

    _legacy(tmp_path)
    vault, _ = Vault.create(tmp_path / "mecs.vault", "correct horse battery", n=N)
    real = migration._count_rows
    calls = []

    def flaky(conn, table):  # counts read from the encrypted copy come back wrong
        calls.append(table)
        return real(conn, table) if len(calls) <= len(migration._TABLES) else 0

    monkeypatch.setattr(migration, "_count_rows", flaky)
    with pytest.raises(RuntimeError, match="original files were kept"):
        migrate_legacy(tmp_path, vault, delete_backups=True)
    assert (tmp_path / "mecs.sqlite").exists()  # plaintext kept: nothing lost
    assert (tmp_path / "audit.log").exists()


def test_fresh_install_has_nothing_to_migrate(tmp_path):
    vault, _ = Vault.create(tmp_path / "mecs.vault", "correct horse battery", n=N)
    report = migrate_legacy(tmp_path, vault, delete_backups=True)
    assert report.cases == 0 and report.removed == []


def test_sqlite_side_files_are_removed(tmp_path):
    _legacy(tmp_path)
    side = tmp_path / "mecs.sqlite-wal"
    side.write_bytes(b"recent plaintext pages")
    assert side in legacy_files(tmp_path)  # detected as plaintext to remove
    vault, _ = Vault.create(tmp_path / "mecs.vault", "correct horse battery", n=N)
    migrate_legacy(tmp_path, vault, delete_backups=True)
    assert not side.exists()  # SQLite drops it on open, or the migration deletes it
    assert legacy_files(tmp_path) == []
