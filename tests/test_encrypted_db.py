import pytest
from sqlalchemy.exc import IntegrityError

from mecs.domain.entities import EvidenceType
from mecs.infrastructure.encrypted_db import EncryptedDatabase
from mecs.infrastructure.repositories import (
    SqlAlchemyEvidenceRepository,
    SqlAlchemyInvestigationRepository,
)
from mecs.infrastructure.vault import Vault

N = 2**14


def test_commit_is_encrypted_to_disk_and_reloads(tmp_path):
    path = tmp_path / "v.vault"
    vault, _ = Vault.create(path, "correct horse battery", n=N)
    db = EncryptedDatabase(vault)
    session = db.session_factory()()
    SqlAlchemyInvestigationRepository(session).add("Operation Kestrel", "secret")
    assert b"Kestrel" not in path.read_bytes()  # nothing readable on disk

    reopened = EncryptedDatabase(Vault.unlock(path, "correct horse battery"))
    repo = SqlAlchemyInvestigationRepository(reopened.session_factory()())
    assert [i.name for i in repo.list()] == ["Operation Kestrel"]


def test_search_still_works_on_encrypted_data(tmp_path):
    vault, _ = Vault.create(tmp_path / "v.vault", "correct horse battery", n=N)
    session = EncryptedDatabase(vault).session_factory()()
    inv = SqlAlchemyInvestigationRepository(session).add("Case", "")
    evidence = SqlAlchemyEvidenceRepository(session)
    evidence.add(inv.id, "memo.txt", EvidenceType.TXT, "Vasquez wired the money.", "h1")
    assert [e.filename for e in evidence.search("vasquez", inv.id)] == ["memo.txt"]


def test_foreign_keys_still_enforced(tmp_path):
    vault, _ = Vault.create(tmp_path / "v.vault", "correct horse battery", n=N)
    session = EncryptedDatabase(vault).session_factory()()
    with pytest.raises(IntegrityError):
        SqlAlchemyEvidenceRepository(session).add(999, "x.txt", EvidenceType.TXT, "t", "h")


def test_no_plaintext_files_are_created(tmp_path):
    vault, _ = Vault.create(tmp_path / "v.vault", "correct horse battery", n=N)
    session = EncryptedDatabase(vault).session_factory()()
    SqlAlchemyInvestigationRepository(session).add("Case", "")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["v.vault"]


def test_reloaded_database_keeps_growing(tmp_path):
    path = tmp_path / "v.vault"
    vault, _ = Vault.create(path, "correct horse battery", n=N)
    session = EncryptedDatabase(vault).session_factory()()
    SqlAlchemyInvestigationRepository(session).add("First", "")
    for i in range(3):  # reload, then write a lot more than the loaded size
        db = EncryptedDatabase(Vault.unlock(path, "correct horse battery"))
        s = db.session_factory()()
        inv = SqlAlchemyInvestigationRepository(s).add(f"Case {i}", "")
        SqlAlchemyEvidenceRepository(s).add(inv.id, "big.txt", EvidenceType.TXT,
                                            "word " * 200_000, f"h{i}")
    final = EncryptedDatabase(Vault.unlock(path, "correct horse battery"))
    names = [i.name for i in SqlAlchemyInvestigationRepository(final.session_factory()()).list()]
    assert names == ["First", "Case 0", "Case 1", "Case 2"]
