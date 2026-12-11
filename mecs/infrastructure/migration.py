"""Move a pre-encryption MECS data folder into the vault, verify, then delete
the plaintext. Nothing is deleted unless the encrypted copy, read back from
disk, has the same number of rows in every table as the original and holds
every audit entry."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from mecs import samples
from mecs.application.audit import FileAuditLogger
from mecs.infrastructure.audit_db import DbAuditLogger
from mecs.infrastructure.encrypted_db import EncryptedDatabase
from mecs.infrastructure.vault import Vault
from mecs.ml.registry import ModelRegistry

_TABLES = ("investigations", "evidence", "entities", "relationships")
_BACKUP_PREFIX = "mecs.sqlite.backup-"


@dataclass
class MigrationReport:
    cases: int = 0
    evidence: int = 0
    audit_entries: int = 0
    removed: list[str] = field(default_factory=list)


def legacy_files(data_dir: Path) -> list[Path]:
    """Unencrypted files left by MECS versions before encryption."""
    names = [
        data_dir / "mecs.sqlite",
        # SQLite side files can hold recent pages of the database in plaintext
        *(data_dir / f"mecs.sqlite{suffix}" for suffix in ("-journal", "-wal", "-shm")),
        *sorted(data_dir.glob(_BACKUP_PREFIX + "*")),
        data_dir / "audit.log",
    ]
    return [p for p in names if p.exists()]


def _count_rows(conn: sqlite3.Connection, table: str) -> int:
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
    ).fetchone()
    if not exists:
        return 0
    return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])  # fixed names


def migrate_legacy(data_dir: Path, vault: Vault, *, delete_backups: bool) -> MigrationReport:
    report = MigrationReport()
    legacy_db = data_dir / "mecs.sqlite"
    if legacy_db.exists():
        source = sqlite3.connect(legacy_db)
        expected = {t: _count_rows(source, t) for t in _TABLES}
        vault.write_db(source.serialize())
        source.close()
    else:
        expected = {t: 0 for t in _TABLES}

    db = EncryptedDatabase(vault)  # adds tables the old file lacked (audit_events)
    session = db.session_factory()()
    audit = DbAuditLogger(session, vault.subkey("audit-chain"))
    legacy_audit = data_dir / "audit.log"
    if legacy_audit.exists():
        for entry in FileAuditLogger(legacy_audit).entries():
            audit.record_at(
                str(entry.get("timestamp", "")),
                str(entry.get("action", "")),
                dict(entry.get("details", {})),
            )
            report.audit_entries += 1

    check = sqlite3.connect(":memory:")
    check.deserialize(vault.read_db())  # decrypt what is on disk, not what is in memory
    actual = {t: _count_rows(check, t) for t in _TABLES}
    check.close()
    if actual != expected or len(audit.entries()) != report.audit_entries:
        raise RuntimeError(
            f"migration check failed (expected {expected}, found {actual}); "
            "the original files were kept"
        )
    report.cases, report.evidence = actual["investigations"], actual["evidence"]

    registry = ModelRegistry(data_dir / "models", trust_key=vault.subkey("model-integrity"))
    for version in registry.versions():  # adopt the models the user already had
        registry.trust(version)

    samples.fingerprint_marker(data_dir)  # no case names left readable on disk

    for path in legacy_files(data_dir):
        if path.name.startswith(_BACKUP_PREFIX) and not delete_backups:
            continue
        path.unlink()
        report.removed.append(path.name)
    return report
