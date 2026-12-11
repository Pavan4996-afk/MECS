"""SQLite that exists only in memory; the vault holds the only copy on disk.

On open, the vault is decrypted straight into an in-memory database
(``sqlite3.deserialize``); after every commit the whole database is
serialized and re-encrypted to the vault. Plaintext never reaches the disk,
and every existing query, including LIKE search, works unchanged.
"""

from __future__ import annotations

import sqlite3
import threading
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import mecs.infrastructure.models  # noqa: F401  (registers every table on Base)
from mecs.infrastructure.db import Base, _enable_sqlite_foreign_keys, make_session_factory
from mecs.infrastructure.vault import Vault


class EncryptedDatabase:
    # ponytail: re-encrypts the whole database on each commit; fine at MECS's
    # size (a few MB, milliseconds). Switch to SQLCipher if cases reach hundreds of MB.
    def __init__(self, vault: Vault) -> None:
        self._vault = vault
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        data = vault.read_db()
        if data:
            self._conn.deserialize(data)
        self.engine: Engine = create_engine(
            "sqlite://", creator=lambda: self._conn, poolclass=StaticPool, future=True
        )
        event.listen(self.engine, "connect", _enable_sqlite_foreign_keys)
        Base.metadata.create_all(self.engine)
        self.save()

    def save(self) -> None:
        """Encrypt the current database to disk (atomic replace)."""
        with self._lock:
            self._vault.write_db(self._conn.serialize())

    def session_factory(self) -> sessionmaker[Session]:
        """Sessions whose every commit is immediately encrypted to the vault."""
        factory = make_session_factory(self.engine)

        def _after_commit(_session: Any) -> None:
            self.save()

        event.listen(factory, "after_commit", _after_commit)
        return factory
