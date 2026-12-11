# Security Hardening Implementation Plan

> **Status: implemented 2026-11-29** on `main` (322 tests). Deviations from this plan are listed in HANDOFF.md → "Security hardening".

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make MECS case data unreadable and untamperable without the owner's password: encrypt everything it stores, lock the app, verify model files before loading them, and harden every way data enters or leaves the app.

**Architecture:** A `Vault` (AES-256-GCM, key derived from the password with scrypt) owns one encrypted file on disk. The SQLite database is loaded into memory from that file after unlock and re-encrypted to it on every commit, so plaintext case data never touches the disk and all existing queries (including search) keep working unchanged. Sub-keys derived from the vault key sign trusted model files and chain the audit trail; case archives are sealed with their own password.

**Tech Stack:** Python 3.12, `cryptography` (AESGCM, Scrypt, HKDF, HMAC), stdlib `sqlite3` serialize/deserialize, SQLAlchemy `StaticPool`, PyQt6 dialogs.

## Threat model (what this plan does and does not protect against)

| Threat | Protected? | How |
|---|---|---|
| Laptop or disk stolen, another user account, cloud/backup sync copies the data folder | **Yes** | Everything on disk is AES-256-GCM encrypted; key exists only in memory after unlock |
| Someone sits at an unattended, unlocked app | **Yes** | Auto-lock after 10 minutes idle, "Lock now", lock on wrong-password back-off |
| Password guessing against a stolen vault file | **Slowed** | scrypt (n=2¹⁷, ~0.3 s + 128 MB per guess); strength rule (≥ 10 characters) |
| Someone edits the encrypted file, a model file, or the audit trail | **Detected** | GCM authentication; HMAC-signed model fingerprints; hash-chained audit trail |
| Malicious model file dropped into `~/.mecs/models` (pickle code execution) | **Blocked** | Model is hashed and its HMAC checked **before** `joblib.load` runs |
| Crafted evidence file (zip bomb DOCX, huge image, 10,000-page PDF) | **Blocked** | Size, page and pixel limits before parsing |
| Shared case archive intercepted | **Yes** | `.mecsx` archives sealed with their own password |
| Data sent over the network | **Yes** | App forces Hugging Face/Transformers offline mode; no network code runs at runtime |
| Malware already running as the same user **while the app is unlocked** (memory scraping, keylogging) | **No** | Out of scope for any application; mitigated only by OS security. Documented. |
| Forgotten password **and** lost recovery key | **No recovery possible** | By design: there is no back door. Documented in setup dialog. |

## Global Constraints

- Python 3.12 only; all existing tests must stay green; `./scripts/check.sh` (ruff + mypy + offscreen pytest) must pass after every task.
- No plaintext case data on disk after migration: no `mecs.sqlite`, no `audit.log`, no backups left unencrypted unless the user unticks deletion.
- Migration must **verify** the encrypted copy (same number of cases, evidence, entities, relationships) **before** deleting any plaintext file.
- The app must not show any case data before a successful unlock.
- Never weaken a test to make it pass; never store the password or the data key on disk.
- UI verification is done with offscreen renders only (user rule: never drive the user's screen).
- New dependency: `cryptography` only (pin the exact version installed into `requirements.txt`).
- Tests use `scrypt n=2**14` (the `n` keyword) to stay fast; the app uses the default `SCRYPT_N = 2**17`.

## File structure

| File | Responsibility |
|---|---|
| `mecs/infrastructure/vault.py` (new) | Key derivation, data-key wrapping, encrypted file format, recovery key, archive sealing, sub-keys |
| `mecs/infrastructure/encrypted_db.py` (new) | In-memory SQLite loaded from / saved to the vault on every commit |
| `mecs/infrastructure/migration.py` (new) | One-time move of legacy plaintext data into the vault, then verified deletion |
| `mecs/application/audit.py` (modify) | `DbAuditLogger`: hash-chained audit trail stored inside the encrypted database |
| `mecs/infrastructure/models.py` (modify) | `AuditEventModel` table |
| `mecs/ml/registry.py` (modify) | Signed model fingerprints; refuse untrusted models before unpickling |
| `mecs/infrastructure/importers.py`, `mecs/application/use_cases.py` (modify) | Input size / page / pixel / zip limits |
| `mecs/ui/security_dialogs.py` (new) | Create-password, recovery-key, unlock, change-password, archive-password dialogs |
| `mecs/app.py`, `mecs/ui/main_window.py`, `mecs/ui/settings_view.py` (modify) | Startup unlock flow, auto-lock, Security section, encrypted archives |
| `mecs/config.py` (modify) | Private (0700) data folder |
| `tests/test_vault.py`, `tests/test_encrypted_db.py`, `tests/test_audit_chain.py`, `tests/test_model_trust.py`, `tests/test_migration.py`, `tests/test_security_ui.py`, `tests/test_safe_imports.py` (new) | Tests per task |

---

### Task 1: Dependency, offline mode, private data folder

**Files:**
- Modify: `requirements.txt`, `mecs/config.py`, `mecs/app.py` (top of `main()`)
- Test: `tests/test_config.py` (new)

**Interfaces:**
- Produces: `load_settings()` creates `data_dir` with mode `0o700`; `Settings.vault_path: Path` (= `data_dir / "mecs.vault"`).

- [ ] **Step 1: Install the dependency and pin it**

```bash
source .venv/bin/activate
pip install "cryptography>=44"
pip freeze | grep -i '^cryptography=='   # e.g. cryptography==45.0.7
```
Add the exact printed line to `requirements.txt` (keep alphabetical order).

- [ ] **Step 2: Write the failing test**

```python
# tests/test_config.py
import stat
from mecs.config import load_settings


def test_data_dir_is_private_and_vault_path_set(tmp_path):
    settings = load_settings(tmp_path / "data")
    mode = stat.S_IMODE(settings.data_dir.stat().st_mode)
    assert mode == 0o700
    assert settings.vault_path == settings.data_dir / "mecs.vault"


def test_existing_world_readable_dir_is_tightened(tmp_path):
    d = tmp_path / "data"
    d.mkdir(mode=0o755)
    load_settings(d)
    assert stat.S_IMODE(d.stat().st_mode) == 0o700
```

- [ ] **Step 3: Run it — expect FAIL** (`AttributeError: vault_path` / mode 0o755)

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_config.py -q`

- [ ] **Step 4: Implement**

```python
# mecs/config.py
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    app_name: str
    data_dir: Path
    db_path: Path        # legacy plaintext database, only read by the migration
    db_url: str
    log_level: str
    vault_path: Path     # the encrypted store everything now lives in


def load_settings(data_dir: Path | None = None) -> Settings:
    resolved = (data_dir or (Path.home() / ".mecs")).expanduser()
    resolved.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        os.chmod(resolved, 0o700)  # other accounts on this computer cannot list or read it
    db_path = resolved / "mecs.sqlite"
    return Settings(
        app_name="MECS",
        data_dir=resolved,
        db_path=db_path,
        db_url=f"sqlite:///{db_path}",
        log_level="INFO",
        vault_path=resolved / "mecs.vault",
    )
```

In `mecs/app.py`, first lines of `main()` (before any model import happens):

```python
    # The app never needs the network: models are on disk. Refuse downloads so
    # nothing can leave the machine even if a library tries.
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
```
(add `import os` at the top of `mecs/app.py`).

- [ ] **Step 5: Run tests — expect PASS**, then the full gate: `./scripts/check.sh`
- [ ] **Step 6: Commit** — `git commit -m "feat(security): private data folder, offline mode, cryptography dependency"`

---

### Task 2: The Vault (encryption core)

**Files:**
- Create: `mecs/infrastructure/vault.py`
- Test: `tests/test_vault.py`

**Interfaces:**
- Produces:
  - `MIN_PASSWORD_LENGTH = 10`, `SCRYPT_N = 2**17`
  - `class WrongPassword(Exception)`, `class VaultCorrupted(Exception)`
  - `Vault.create(path: Path, password: str, *, n: int = SCRYPT_N) -> tuple[Vault, str]` (returns the recovery key)
  - `Vault.unlock(path, password) -> Vault`, `Vault.unlock_with_recovery(path, recovery_key) -> Vault`
  - `vault.read_db() -> bytes`, `vault.write_db(data: bytes) -> None`
  - `vault.verify_password(password) -> bool`, `vault.change_password(old, new)`, `vault.reset_password(new)`
  - `vault.subkey(purpose: str) -> bytes`, `vault.path: Path`
  - `seal(data: bytes, password: str, *, n: int = SCRYPT_N) -> bytes`, `unseal(blob: bytes, password: str) -> bytes`
  - `password_problem(password: str) -> str | None` (human message or None)

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_vault.py
import pytest

from mecs.infrastructure.vault import (
    Vault, VaultCorrupted, WrongPassword, password_problem, seal, unseal,
)

N = 2**14  # fast for tests; the app uses SCRYPT_N


def test_round_trip_and_nothing_readable_on_disk(tmp_path):
    path = tmp_path / "v.vault"
    vault, recovery = Vault.create(path, "correct horse battery", n=N)
    vault.write_db(b"SECRET CASE DATA Elena Vasquez")
    raw = path.read_bytes()
    assert b"Elena" not in raw and b"SECRET" not in raw
    again = Vault.unlock(path, "correct horse battery")
    assert again.read_db() == b"SECRET CASE DATA Elena Vasquez"
    assert len(recovery.replace("-", "")) == 32


def test_wrong_password_is_refused(tmp_path):
    path = tmp_path / "v.vault"
    Vault.create(path, "correct horse battery", n=N)
    with pytest.raises(WrongPassword):
        Vault.unlock(path, "wrong password here")


def test_recovery_key_unlocks_and_allows_reset(tmp_path):
    path = tmp_path / "v.vault"
    vault, recovery = Vault.create(path, "correct horse battery", n=N)
    vault.write_db(b"data")
    restored = Vault.unlock_with_recovery(path, recovery.lower())  # case/dashes tolerant
    restored.reset_password("a brand new password")
    assert Vault.unlock(path, "a brand new password").read_db() == b"data"
    with pytest.raises(WrongPassword):
        Vault.unlock(path, "correct horse battery")


def test_change_password_requires_old(tmp_path):
    path = tmp_path / "v.vault"
    vault, _ = Vault.create(path, "correct horse battery", n=N)
    with pytest.raises(WrongPassword):
        vault.change_password("not the old one", "new password 123")
    vault.change_password("correct horse battery", "new password 123")
    assert Vault.unlock(path, "new password 123")


def test_tampering_is_detected(tmp_path):
    path = tmp_path / "v.vault"
    vault, _ = Vault.create(path, "correct horse battery", n=N)
    vault.write_db(b"x" * 100)
    raw = bytearray(path.read_bytes())
    raw[-5] ^= 0xFF
    path.write_bytes(bytes(raw))
    with pytest.raises(VaultCorrupted):
        Vault.unlock(path, "correct horse battery").read_db()


def test_file_is_private(tmp_path):
    import stat
    path = tmp_path / "v.vault"
    Vault.create(path, "correct horse battery", n=N)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_subkeys_differ_by_purpose_and_are_stable(tmp_path):
    path = tmp_path / "v.vault"
    vault, _ = Vault.create(path, "correct horse battery", n=N)
    a, b = vault.subkey("model-integrity"), vault.subkey("audit-chain")
    assert a != b and len(a) == 32
    assert Vault.unlock(path, "correct horse battery").subkey("model-integrity") == a


def test_seal_unseal_archive():
    blob = seal(b'{"case": "x"}', "archive password", n=N)
    assert b"case" not in blob
    assert unseal(blob, "archive password") == b'{"case": "x"}'
    with pytest.raises(WrongPassword):
        unseal(blob, "wrong archive pass")


def test_password_rules():
    assert password_problem("short") is not None
    assert password_problem("long enough password") is None
```

- [ ] **Step 2: Run — expect FAIL** (`ModuleNotFoundError: mecs.infrastructure.vault`)

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_vault.py -q`

- [ ] **Step 3: Implement**

```python
# mecs/infrastructure/vault.py
"""Password-protected encryption for everything MECS keeps on disk.

File layout:  MAGIC | header length (4 bytes, big-endian) | header JSON |
              nonce (12) | AES-256-GCM(data key, database bytes)

A random 256-bit data key encrypts the database. It is stored twice, each
copy wrapped (AES-GCM) by a key derived with scrypt: once from the password,
once from a one-time recovery key shown at setup. Changing the password only
re-wraps the data key. Neither the password nor the data key is ever written.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b"MECSVLT1"
ARCHIVE_MAGIC = b"MECSARC1"
MIN_PASSWORD_LENGTH = 10
SCRYPT_N = 2**17  # ~0.3 s and 128 MB per attempt: makes guessing expensive


class WrongPassword(Exception):
    """The password or recovery key does not open this vault/archive."""


class VaultCorrupted(Exception):
    """The file is not a MECS vault, or it was modified after it was written."""


def password_problem(password: str) -> str | None:
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Use at least {MIN_PASSWORD_LENGTH} characters."
    if password.strip() != password:
        return "The password cannot start or end with a space."
    return None


def _kdf(secret: str, salt: bytes, n: int) -> bytes:
    return Scrypt(salt=salt, length=32, n=n, r=8, p=1).derive(secret.encode("utf-8"))


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.b64decode(text)


def _wrap(kek: bytes, dek: bytes) -> str:
    nonce = os.urandom(12)
    return _b64(nonce + AESGCM(kek).encrypt(nonce, dek, MAGIC))


def _unwrap(kek: bytes, blob: str) -> bytes:
    raw = _unb64(blob)
    try:
        return AESGCM(kek).decrypt(raw[:12], raw[12:], MAGIC)
    except InvalidTag:
        raise WrongPassword from None


def _normalise_recovery(key: str) -> str:
    return key.replace("-", "").replace(" ", "").upper()


def new_recovery_key() -> str:
    text = base64.b32encode(secrets.token_bytes(20)).decode("ascii")  # 160 bits
    return "-".join(text[i : i + 4] for i in range(0, len(text), 4))


def _atomic_write(path: Path, blob: bytes) -> None:
    """Write to a private temp file, then rename over the target: a crash
    mid-write never leaves a half-written vault."""
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(blob)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    if os.name == "posix":
        os.chmod(path, 0o600)


def _read(path: Path) -> tuple[dict[str, Any], bytes]:
    data = Path(path).read_bytes()
    if not data.startswith(MAGIC) or len(data) < len(MAGIC) + 4:
        raise VaultCorrupted(f"{path.name} is not a MECS vault")
    size = int.from_bytes(data[len(MAGIC) : len(MAGIC) + 4], "big")
    start = len(MAGIC) + 4
    try:
        header = json.loads(data[start : start + size])
    except ValueError:
        raise VaultCorrupted(f"{path.name} has a damaged header") from None
    return header, data[start + size :]


class Vault:
    def __init__(self, path: Path, header: dict[str, Any], dek: bytes) -> None:
        self.path = Path(path)
        self._header = header
        self._dek = dek

    # ---- creating and opening -------------------------------------------- #
    @classmethod
    def create(cls, path: Path, password: str, *, n: int = SCRYPT_N) -> tuple[Vault, str]:
        problem = password_problem(password)
        if problem:
            raise ValueError(problem)
        dek = AESGCM.generate_key(bit_length=256)
        recovery = new_recovery_key()
        salt_p, salt_r = os.urandom(16), os.urandom(16)
        header = {
            "version": 1, "kdf": "scrypt", "n": n, "r": 8, "p": 1,
            "password_salt": _b64(salt_p),
            "password_wrapped": _wrap(_kdf(password, salt_p, n), dek),
            "recovery_salt": _b64(salt_r),
            "recovery_wrapped": _wrap(_kdf(_normalise_recovery(recovery), salt_r, n), dek),
        }
        vault = cls(path, header, dek)
        vault.write_db(b"")
        return vault, recovery

    @classmethod
    def unlock(cls, path: Path, password: str) -> Vault:
        header, _ = _read(path)
        kek = _kdf(password, _unb64(header["password_salt"]), header["n"])
        return cls(path, header, _unwrap(kek, header["password_wrapped"]))

    @classmethod
    def unlock_with_recovery(cls, path: Path, recovery_key: str) -> Vault:
        header, _ = _read(path)
        kek = _kdf(_normalise_recovery(recovery_key), _unb64(header["recovery_salt"]),
                   header["n"])
        return cls(path, header, _unwrap(kek, header["recovery_wrapped"]))

    # ---- data -------------------------------------------------------------- #
    def read_db(self) -> bytes:
        _, body = _read(self.path)
        try:
            return AESGCM(self._dek).decrypt(body[:12], body[12:], MAGIC)
        except InvalidTag:
            raise VaultCorrupted("the encrypted database was modified or damaged") from None

    def write_db(self, data: bytes) -> None:
        nonce = os.urandom(12)
        body = nonce + AESGCM(self._dek).encrypt(nonce, data, MAGIC)
        header = json.dumps(self._header, sort_keys=True).encode("utf-8")
        _atomic_write(self.path, MAGIC + len(header).to_bytes(4, "big") + header + body)

    # ---- passwords ---------------------------------------------------------- #
    def verify_password(self, password: str) -> bool:
        try:
            kek = _kdf(password, _unb64(self._header["password_salt"]), self._header["n"])
            return _unwrap(kek, self._header["password_wrapped"]) == self._dek
        except WrongPassword:
            return False

    def change_password(self, old: str, new: str) -> None:
        if not self.verify_password(old):
            raise WrongPassword
        self.reset_password(new)

    def reset_password(self, new: str) -> None:
        """Re-wrap the data key under a new password (used after a recovery-key
        unlock). The data itself is not re-encrypted."""
        problem = password_problem(new)
        if problem:
            raise ValueError(problem)
        salt = os.urandom(16)
        self._header["password_salt"] = _b64(salt)
        self._header["password_wrapped"] = _wrap(_kdf(new, salt, self._header["n"]), self._dek)
        self.write_db(self.read_db())

    def subkey(self, purpose: str) -> bytes:
        """A separate key per job (model signing, audit chain) derived from the
        data key, so no key is used for two purposes."""
        return HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                    info=purpose.encode("utf-8")).derive(self._dek)


# ---- portable sealed archives ------------------------------------------------ #
def seal(data: bytes, password: str, *, n: int = SCRYPT_N) -> bytes:
    problem = password_problem(password)
    if problem:
        raise ValueError(problem)
    salt, nonce = os.urandom(16), os.urandom(12)
    key = _kdf(password, salt, n)
    return ARCHIVE_MAGIC + n.to_bytes(4, "big") + salt + nonce + AESGCM(key).encrypt(
        nonce, data, ARCHIVE_MAGIC
    )


def unseal(blob: bytes, password: str) -> bytes:
    if not blob.startswith(ARCHIVE_MAGIC):
        raise VaultCorrupted("not an encrypted MECS archive")
    i = len(ARCHIVE_MAGIC)
    n = int.from_bytes(blob[i : i + 4], "big")
    salt, nonce, body = blob[i + 4 : i + 20], blob[i + 20 : i + 32], blob[i + 32 :]
    try:
        return AESGCM(_kdf(password, salt, n)).decrypt(nonce, body, ARCHIVE_MAGIC)
    except InvalidTag:
        raise WrongPassword from None
```

- [ ] **Step 4: Run tests — expect PASS**; run `./scripts/check.sh`
- [ ] **Step 5: Commit** — `git commit -m "feat(security): AES-256-GCM vault with scrypt password, recovery key and sealed archives"`

---

### Task 3: Encrypted database (memory-only SQLite, saved on every commit)

**Files:**
- Create: `mecs/infrastructure/encrypted_db.py`
- Test: `tests/test_encrypted_db.py`

**Interfaces:**
- Consumes: `Vault` (Task 2)
- Produces: `EncryptedDatabase(vault)` with `.engine: Engine`, `.save() -> None`, `.session_factory() -> sessionmaker[Session]` (autosaves after every commit)

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_encrypted_db.py
from mecs.infrastructure.encrypted_db import EncryptedDatabase
from mecs.infrastructure.repositories import SqlAlchemyInvestigationRepository
from mecs.infrastructure.vault import Vault

N = 2**14


def test_commit_is_encrypted_to_disk_and_reloads(tmp_path):
    path = tmp_path / "v.vault"
    vault, _ = Vault.create(path, "correct horse battery", n=N)
    db = EncryptedDatabase(vault)
    session = db.session_factory()()
    SqlAlchemyInvestigationRepository(session).create("Operation Kestrel", "secret")
    raw = path.read_bytes()
    assert b"Kestrel" not in raw  # nothing readable on disk

    reopened = EncryptedDatabase(Vault.unlock(path, "correct horse battery"))
    names = [i.name for i in
             SqlAlchemyInvestigationRepository(reopened.session_factory()()).list_all()]
    assert names == ["Operation Kestrel"]


def test_foreign_keys_still_enforced(tmp_path):
    import pytest
    from sqlalchemy.exc import IntegrityError
    from mecs.domain.entities import EvidenceType
    from mecs.infrastructure.repositories import SqlAlchemyEvidenceRepository

    vault, _ = Vault.create(tmp_path / "v.vault", "correct horse battery", n=N)
    session = EncryptedDatabase(vault).session_factory()()
    with pytest.raises(IntegrityError):
        SqlAlchemyEvidenceRepository(session).add(999, "x.txt", EvidenceType.TXT, "t", "h")
```
(Before writing the test, confirm the repository method names with `grep -n "def " mecs/infrastructure/repositories.py`; adjust `create`/`list_all`/`add` to the real names if they differ.)

- [ ] **Step 2: Run — expect FAIL** (`ModuleNotFoundError`)
- [ ] **Step 3: Implement**

```python
# mecs/infrastructure/encrypted_db.py
"""SQLite that exists only in memory; the vault holds the only copy on disk.

On open, the vault is decrypted straight into an in-memory database
(``sqlite3.deserialize``); after every commit the whole database is
serialized and re-encrypted to the vault. Plaintext never reaches the disk,
and every existing query — including LIKE search — works unchanged.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import mecs.infrastructure.models  # noqa: F401  (registers every table)
from mecs.infrastructure.db import Base, _enable_sqlite_foreign_keys, make_session_factory
from mecs.infrastructure.vault import Vault


class EncryptedDatabase:
    # ponytail: re-encrypts the whole database on each commit — fine at MECS's
    # size (MBs, ~10 ms); switch to SQLCipher if cases grow to hundreds of MB.
    def __init__(self, vault: Vault) -> None:
        self._vault = vault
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
        self._vault.write_db(self._conn.serialize())

    def session_factory(self) -> sessionmaker[Session]:
        factory = make_session_factory(self.engine)

        def _after_commit(_session: Any) -> None:
            self.save()

        event.listen(factory, "after_commit", _after_commit)
        return factory
```

- [ ] **Step 4: Run tests — expect PASS**; `./scripts/check.sh`
- [ ] **Step 5: Commit** — `git commit -m "feat(security): in-memory SQLite persisted only through the encrypted vault"`

---

### Task 4: Tamper-evident audit trail inside the encrypted database

**Files:**
- Modify: `mecs/infrastructure/models.py` (add `AuditEventModel`)
- Create: `mecs/infrastructure/audit_db.py` (`DbAuditLogger` lives in the infrastructure layer because it touches the database; `mecs/application/audit.py` keeps the `AuditLogger` protocol, and `FileAuditLogger` stays only so the migration can read old `audit.log` files)
- Test: `tests/test_audit_chain.py`

**Interfaces:**
- Produces: `DbAuditLogger(session, key: bytes)` with `.record(action, **details)`, `.entries() -> list[dict]`, `.verify() -> int | None` (None = intact, else the id of the first altered entry), `.record_at(timestamp: str, action, details)` (used by migration to keep original times).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_audit_chain.py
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
```

- [ ] **Step 2: Run — expect FAIL** (`ImportError: DbAuditLogger`)
- [ ] **Step 3: Implement**

Add to `mecs/infrastructure/models.py`:

```python
class AuditEventModel(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    timestamp: Mapped[str] = mapped_column(nullable=False)
    action: Mapped[str] = mapped_column(nullable=False)
    details: Mapped[str] = mapped_column(nullable=False)  # canonical JSON
    mac: Mapped[str] = mapped_column(nullable=False)      # HMAC(prev mac + this entry)
```

Create `mecs/infrastructure/audit_db.py`:

```python
# mecs/infrastructure/audit_db.py
"""Chain-of-custody audit trail stored inside the encrypted database.

Each entry carries HMAC(key, previous entry's MAC + this entry). Editing,
deleting or reordering any past entry breaks every MAC after it, and
``verify`` names the first entry that no longer matches.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from mecs.infrastructure.models import AuditEventModel


def _canonical(details: dict[str, Any]) -> str:
    return json.dumps(details, sort_keys=True, ensure_ascii=False, default=str)


class DbAuditLogger:
    def __init__(self, session: Session, key: bytes) -> None:
        self._session = session
        self._key = key

    def _mac(self, prev: str, timestamp: str, action: str, details: str) -> str:
        message = "\x1f".join([prev, timestamp, action, details]).encode("utf-8")
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()

    def _last_mac(self) -> str:
        row = self._session.execute(
            select(AuditEventModel.mac).order_by(AuditEventModel.id.desc()).limit(1)
        ).scalar()
        return row or ""

    def record(self, action: str, **details: Any) -> None:
        self.record_at(datetime.now(UTC).isoformat(), action, details)

    def record_at(self, timestamp: str, action: str, details: dict[str, Any]) -> None:
        canonical = _canonical(details)
        mac = self._mac(self._last_mac(), timestamp, action, canonical)
        self._session.add(AuditEventModel(timestamp=timestamp, action=action,
                                          details=canonical, mac=mac))
        self._session.commit()

    def _rows(self) -> list[AuditEventModel]:
        return list(self._session.execute(
            select(AuditEventModel).order_by(AuditEventModel.id)).scalars())

    def entries(self) -> list[dict[str, Any]]:
        return [{"timestamp": r.timestamp, "action": r.action,
                 "details": json.loads(r.details)} for r in self._rows()]

    def verify(self) -> int | None:
        prev = ""
        for row in self._rows():
            if not hmac.compare_digest(row.mac,
                                       self._mac(prev, row.timestamp, row.action, row.details)):
                return row.id
            prev = row.mac
        return None
```

- [ ] **Step 4: Run tests — expect PASS**; `./scripts/check.sh`
- [ ] **Step 5: Commit** — `git commit -m "feat(security): HMAC-chained audit trail stored in the encrypted database"`

---

### Task 5: Verify model files before loading them

**Files:**
- Modify: `mecs/ml/registry.py`, `mecs/ui/ml_workspace_view.py` (pass the key when the app trains), `mecs/app.py` (`_services_on_session` accepts `model_key`)
- Test: `tests/test_model_trust.py`

**Interfaces:**
- Produces: `ModelRegistry(root, trust_key: bytes | None = None)`; `registry.trust(version)`; `registry.is_trusted(version) -> bool`; `registry.load_active(embedder)` raises `UntrustedModel` when a key is set and the active version's signature does not match. `trust_key=None` keeps today's behaviour (command-line training, tests).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_model_trust.py
import pytest

from mecs.ml.registry import ModelRegistry, UntrustedModel

KEY = b"k" * 32


def _fake_version(root, name="20260101T000000000000", payload=b"model-bytes"):
    d = root / name
    d.mkdir(parents=True)
    (d / "model.joblib").write_bytes(payload)
    (d / "metrics.json").write_text("{}")
    (d / "manifest.json").write_text("{}")
    return name


def test_signed_model_is_trusted(tmp_path):
    reg = ModelRegistry(tmp_path, trust_key=KEY)
    v = _fake_version(tmp_path)
    reg.trust(v)
    assert reg.is_trusted(v)


def test_swapped_model_file_is_refused_before_unpickling(tmp_path, monkeypatch):
    reg = ModelRegistry(tmp_path, trust_key=KEY)
    v = _fake_version(tmp_path)
    reg.trust(v)
    (tmp_path / v / "model.joblib").write_bytes(b"malicious pickle")
    loaded = []
    monkeypatch.setattr("mecs.ml.registry.RelationClassifier.load",
                        lambda *a, **k: loaded.append(1))
    with pytest.raises(UntrustedModel):
        reg.load_active(embedder=None)
    assert loaded == []  # joblib/pickle never ran


def test_unsigned_model_is_refused(tmp_path):
    reg = ModelRegistry(tmp_path, trust_key=KEY)
    _fake_version(tmp_path)
    with pytest.raises(UntrustedModel):
        reg.load_active(embedder=None)


def test_signature_made_with_another_key_is_refused(tmp_path):
    v = _fake_version(tmp_path)
    ModelRegistry(tmp_path, trust_key=b"x" * 32).trust(v)
    assert not ModelRegistry(tmp_path, trust_key=KEY).is_trusted(v)
```

- [ ] **Step 2: Run — expect FAIL** (`ImportError: UntrustedModel`)
- [ ] **Step 3: Implement** (additions to `mecs/ml/registry.py`)

```python
import hashlib
import hmac

TRUST_FILE = "TRUSTED.json"


class UntrustedModel(Exception):
    """The model file is unsigned or changed since it was signed; it is not loaded."""


def _fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()
```

In `ModelRegistry`:

```python
    def __init__(self, root: Path, trust_key: bytes | None = None) -> None:
        self._root = Path(root)
        self._key = trust_key

    def _signature(self, version: str) -> str:
        assert self._key is not None
        fp = _fingerprint(self._root / version / "model.joblib")
        return hmac.new(self._key, f"{version}:{fp}".encode(), hashlib.sha256).hexdigest()

    def _trusted(self) -> dict[str, str]:
        path = self._root / TRUST_FILE
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def trust(self, version: str) -> None:
        if self._key is None:
            return
        table = self._trusted()
        table[version] = self._signature(version)
        self._root.mkdir(parents=True, exist_ok=True)
        (self._root / TRUST_FILE).write_text(json.dumps(table, indent=2), encoding="utf-8")

    def is_trusted(self, version: str) -> bool:
        if self._key is None:
            return True
        expected = self._trusted().get(version)
        return expected is not None and hmac.compare_digest(expected, self._signature(version))
```

In `save(...)`, after writing the files: `self.trust(version)`.
In `load_active(...)` and `load_latest(...)`, before `RelationClassifier.load(...)`:

```python
        if not self.is_trusted(active.name):
            raise UntrustedModel(f"model {active.name} failed its integrity check")
```

In `mecs/app.py` `_services_on_session(...)`, add parameter `model_key: bytes | None = None`, build `ModelRegistry(models_root, trust_key=model_key)`, and wrap the load:

```python
        try:
            loaded = ModelRegistry(models_root, trust_key=model_key).load_active(embedder)
        except UntrustedModel:
            log.warning("relation model not loaded: failed integrity check")
            loaded = None
```
Pass the same key into `MLWorkspaceView` / `SettingsView` so models trained inside the app are signed (`ModelRegistry(models_root, trust_key=model_key)` in both).

- [ ] **Step 4: Run tests — expect PASS**; `./scripts/check.sh`
- [ ] **Step 5: Commit** — `git commit -m "feat(security): sign model files and refuse unsigned or altered models before unpickling"`

---

### Task 6: One-time migration of existing unencrypted data

**Files:**
- Create: `mecs/infrastructure/migration.py`
- Test: `tests/test_migration.py`

**Interfaces:**
- Consumes: `Vault`, `EncryptedDatabase`, `DbAuditLogger`, `ModelRegistry.trust`
- Produces:
  - `legacy_files(data_dir: Path) -> list[Path]` (existing `mecs.sqlite`, `mecs.sqlite.backup-*`, `audit.log`)
  - `migrate_legacy(data_dir: Path, vault: Vault, *, delete_backups: bool) -> MigrationReport`
  - `@dataclass MigrationReport(cases: int, evidence: int, audit_entries: int, removed: list[str])`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_migration.py
import json
import sqlite3

import pytest

from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.migration import legacy_files, migrate_legacy
from mecs.infrastructure.repositories import SqlAlchemyInvestigationRepository
from mecs.infrastructure.vault import Vault

N = 2**14


def _legacy(data_dir):
    engine = create_db_engine(f"sqlite:///{data_dir / 'mecs.sqlite'}")
    Base.metadata.create_all(engine)
    repo = SqlAlchemyInvestigationRepository(make_session_factory(engine)())
    repo.create("Harbor Mutual claims fraud", "")
    engine.dispose()
    (data_dir / "mecs.sqlite.backup-2026-11-16").write_bytes(
        (data_dir / "mecs.sqlite").read_bytes())
    (data_dir / "audit.log").write_text(json.dumps(
        {"timestamp": "2026-11-01T10:00:00+00:00", "action": "import_evidence",
         "details": {"filename": "memo.txt"}}) + "\n")


def test_migration_moves_everything_and_removes_plaintext(tmp_path):
    _legacy(tmp_path)
    vault, _ = Vault.create(tmp_path / "mecs.vault", "correct horse battery", n=N)
    report = migrate_legacy(tmp_path, vault, delete_backups=True)
    assert report.cases == 1 and report.audit_entries == 1
    assert legacy_files(tmp_path) == []
    raw = (tmp_path / "mecs.vault").read_bytes()
    assert b"Harbor" not in raw


def test_backups_kept_when_user_says_so(tmp_path):
    _legacy(tmp_path)
    vault, _ = Vault.create(tmp_path / "mecs.vault", "correct horse battery", n=N)
    migrate_legacy(tmp_path, vault, delete_backups=False)
    assert [p.name for p in legacy_files(tmp_path)] == ["mecs.sqlite.backup-2026-11-16"]


def test_nothing_deleted_if_verification_fails(tmp_path, monkeypatch):
    _legacy(tmp_path)
    vault, _ = Vault.create(tmp_path / "mecs.vault", "correct horse battery", n=N)
    monkeypatch.setattr("mecs.infrastructure.migration._count_rows",
                        lambda conn, table: 0 if "memory" in repr(conn) else 1)
    with pytest.raises(RuntimeError):
        migrate_legacy(tmp_path, vault, delete_backups=True)
    assert (tmp_path / "mecs.sqlite").exists()  # plaintext kept: nothing lost
```

- [ ] **Step 2: Run — expect FAIL**
- [ ] **Step 3: Implement**

```python
# mecs/infrastructure/migration.py
"""Move a pre-encryption MECS data folder into the vault, verify, then delete
the plaintext. Nothing is deleted unless the encrypted copy has the same
number of rows in every table as the original."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from mecs.application.audit import FileAuditLogger
from mecs.infrastructure.audit_db import DbAuditLogger
from mecs.infrastructure.encrypted_db import EncryptedDatabase
from mecs.infrastructure.vault import Vault
from mecs.ml.registry import ModelRegistry

_TABLES = ("investigations", "evidence", "entities", "relationships")


@dataclass
class MigrationReport:
    cases: int = 0
    evidence: int = 0
    audit_entries: int = 0
    removed: list[str] = field(default_factory=list)


def legacy_files(data_dir: Path) -> list[Path]:
    names = [data_dir / "mecs.sqlite", *sorted(data_dir.glob("mecs.sqlite.backup-*")),
             data_dir / "audit.log"]
    return [p for p in names if p.exists()]


def _count_rows(conn: sqlite3.Connection, table: str) -> int:
    return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])  # noqa: S608 (fixed names)


def migrate_legacy(data_dir: Path, vault: Vault, *, delete_backups: bool) -> MigrationReport:
    report = MigrationReport()
    legacy_db = data_dir / "mecs.sqlite"
    if legacy_db.exists():
        source = sqlite3.connect(legacy_db)
        vault.write_db(source.serialize())
        expected = {t: _count_rows(source, t) for t in _TABLES}
        source.close()
    else:
        expected = {t: 0 for t in _TABLES}

    db = EncryptedDatabase(vault)                      # adds new tables (audit_events)
    session = db.session_factory()()
    audit = DbAuditLogger(session, vault.subkey("audit-chain"))
    legacy_audit = data_dir / "audit.log"
    if legacy_audit.exists():
        for entry in FileAuditLogger(legacy_audit).entries():
            audit.record_at(entry["timestamp"], entry["action"], entry.get("details", {}))
            report.audit_entries += 1

    check = sqlite3.connect(":memory:")
    check.deserialize(vault.read_db())                 # decrypt what is on disk, not RAM
    actual = {t: _count_rows(check, t) for t in _TABLES}
    if actual != expected or len(audit.entries()) != report.audit_entries:
        raise RuntimeError(f"migration check failed: expected {expected}, found {actual}; "
                           "the original files were kept")
    report.cases, report.evidence = actual["investigations"], actual["evidence"]

    registry = ModelRegistry(data_dir / "models", trust_key=vault.subkey("model-integrity"))
    for version in registry.versions():                # trust what the user already had
        registry.trust(version)

    for path in legacy_files(data_dir):
        if path.name.startswith("mecs.sqlite.backup-") and not delete_backups:
            continue
        path.unlink()
        report.removed.append(path.name)
    return report
```
- [ ] **Step 4: Run tests — expect PASS**; `./scripts/check.sh`
- [ ] **Step 5: Commit** — `git commit -m "feat(security): verified one-time migration of plaintext data into the vault"`

---

### Task 7: Startup — create password, recovery key, unlock

**Files:**
- Create: `mecs/ui/security_dialogs.py`
- Modify: `mecs/app.py` (`main`, `build_main_window`, new `open_services`), `tests/test_app.py`
- Test: `tests/test_security_ui.py`

**Interfaces:**
- Consumes: Tasks 2–6
- Produces:
  - `lockout_seconds(failures: int) -> int` — 0 for < 3 failures, then 5, 10, 20, … capped at 300
  - `CreatePasswordDialog(parent=None, legacy=False)` → `.password() -> str`, `.delete_backups() -> bool`
  - `RecoveryKeyDialog(recovery_key: str)` (Continue enabled only after "I have saved it" is ticked)
  - `UnlockDialog(try_password: Callable[[str], bool], try_recovery: Callable[[str], bool])`
  - `open_services(settings: Settings, vault: Vault) -> tuple[Services, EncryptedDatabase]`
  - `build_main_window(app, settings: Settings, vault: Vault, seed_samples: bool = False) -> MainWindow`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_security_ui.py
from mecs.ui.security_dialogs import (
    CreatePasswordDialog, RecoveryKeyDialog, UnlockDialog, lockout_seconds,
)


def test_lockout_grows_after_repeated_failures():
    assert [lockout_seconds(n) for n in (0, 2, 3, 4, 5, 20)] == [0, 0, 5, 10, 20, 300]


def test_create_password_requires_match_and_length(qtbot):
    d = CreatePasswordDialog()
    qtbot.addWidget(d)
    d.first.setText("short")
    d.second.setText("short")
    assert not d.create_button.isEnabled()
    d.first.setText("long enough password")
    d.second.setText("long enough passwor")
    assert not d.create_button.isEnabled()
    d.second.setText("long enough password")
    assert d.create_button.isEnabled() and d.password() == "long enough password"


def test_recovery_key_needs_confirmation(qtbot):
    d = RecoveryKeyDialog("ABCD-EFGH-IJKL-MNOP-QRST-UVWX-YZ23-4567")
    qtbot.addWidget(d)
    assert not d.continue_button.isEnabled()
    d.saved.setChecked(True)
    assert d.continue_button.isEnabled()


def test_unlock_reports_wrong_password_and_locks_out(qtbot):
    d = UnlockDialog(try_password=lambda p: p == "right password",
                     try_recovery=lambda k: False)
    qtbot.addWidget(d)
    for _ in range(3):
        d.secret.setText("nope")
        d.submit()
    assert "Wrong password" in d.message.text()
    assert not d.unlock_button.isEnabled()          # 5-second back-off started
```

Update `tests/test_app.py` so it never touches `~/.mecs` (today it opens the real database):

```python
import pytest

from mecs.app import build_main_window
from mecs.config import load_settings
from mecs.infrastructure.vault import Vault
from mecs.ui.main_window import MainWindow
from mecs.ui.reports_view import ReportsView
from mecs.ui.settings_view import SettingsView


@pytest.fixture
def window(qapp, qtbot, tmp_path):
    settings = load_settings(tmp_path / "data")
    vault, _ = Vault.create(settings.vault_path, "correct horse battery", n=2**14)
    w = build_main_window(qapp, settings, vault)
    qtbot.addWidget(w)
    return w


def test_build_main_window_returns_window_and_sets_stylesheet(qapp, window):
    assert isinstance(window, MainWindow)
    assert "#000000" in qapp.styleSheet()


def test_reports_module_is_wired_to_reports_view(window):
    page = window.workspace.widget(window._module_pages["Reports"])
    assert isinstance(page, ReportsView)


def test_settings_module_is_wired_to_settings_view(window):
    page = window.workspace.widget(window._module_pages["Settings"])
    assert isinstance(page, SettingsView)
```

- [ ] **Step 2: Run — expect FAIL**
- [ ] **Step 3: Implement `mecs/ui/security_dialogs.py`**

```python
# mecs/ui/security_dialogs.py
"""The screens between launching MECS and seeing any case data."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout,
)

from mecs.infrastructure.vault import password_problem
from mecs.ui.widgets import caption, heading, mark_primary


def lockout_seconds(failures: int) -> int:
    """No wait for the first two mistakes, then 5 s doubling, at most 5 minutes."""
    return 0 if failures < 3 else min(5 * 2 ** (failures - 3), 300)


def _password_field(placeholder: str) -> QLineEdit:
    field = QLineEdit()
    field.setEchoMode(QLineEdit.EchoMode.Password)
    field.setPlaceholderText(placeholder)
    return field


class _Base(QDialog):
    def __init__(self, title: str, intro: str) -> None:
        super().__init__()
        self.setWindowTitle("MECS")
        self.setModal(True)
        self.setMinimumWidth(460)
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(28, 24, 28, 24)
        self.layout_.setSpacing(12)
        self.layout_.addWidget(heading(title))
        note = caption(intro)
        note.setWordWrap(True)
        self.layout_.addWidget(note)
        self.message = QLabel("")
        self.message.setObjectName("placeholder")
        self.message.setWordWrap(True)


class CreatePasswordDialog(_Base):
    def __init__(self, parent=None, legacy: bool = False) -> None:  # noqa: ANN001
        super().__init__(
            "Protect your cases",
            "Choose a password. All case data is encrypted with it; without it, or "
            "the recovery key shown next, the data cannot be opened by anyone — "
            "including you.",
        )
        self.first = _password_field("Password (at least 10 characters)")
        self.second = _password_field("Type it again")
        self.backups = QCheckBox("Delete the old unencrypted copies after moving them "
                                 "(recommended)")
        self.backups.setChecked(True)
        self.backups.setVisible(legacy)
        self.create_button = mark_primary(QPushButton("CREATE"))
        self.create_button.setEnabled(False)
        self.create_button.clicked.connect(self.accept)
        for w in (self.first, self.second, self.backups, self.message, self.create_button):
            self.layout_.addWidget(w)
        self.first.textChanged.connect(self._check)
        self.second.textChanged.connect(self._check)

    def _check(self) -> None:
        problem = password_problem(self.first.text())
        if problem is None and self.first.text() != self.second.text():
            problem = "The two passwords do not match." if self.second.text() else ""
        self.message.setText(problem or "")
        self.create_button.setEnabled(problem is None)

    def password(self) -> str:
        return self.first.text()

    def delete_backups(self) -> bool:
        return self.backups.isVisible() and self.backups.isChecked()


class RecoveryKeyDialog(_Base):
    def __init__(self, recovery_key: str) -> None:
        super().__init__(
            "Save your recovery key",
            "If you forget your password, this key is the only way back in. Write it "
            "down or print it and keep it somewhere safe. It is shown only once.",
        )
        key = QLabel(recovery_key)
        key.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        key.setStyleSheet("font-size: 16px; letter-spacing: 2px; color: #ffffff;")
        copy = QPushButton("COPY")
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(recovery_key))
        row = QHBoxLayout()
        row.addWidget(key, stretch=1)
        row.addWidget(copy)
        self.saved = QCheckBox("I have saved the recovery key somewhere safe")
        self.continue_button = mark_primary(QPushButton("CONTINUE"))
        self.continue_button.setEnabled(False)
        self.saved.toggled.connect(self.continue_button.setEnabled)
        self.continue_button.clicked.connect(self.accept)
        self.layout_.addLayout(row)
        self.layout_.addWidget(self.saved)
        self.layout_.addWidget(self.continue_button)


class UnlockDialog(_Base):
    def __init__(self, try_password: Callable[[str], bool],
                 try_recovery: Callable[[str], bool]) -> None:
        super().__init__("Unlock MECS", "Enter your password to open your cases.")
        self._try_password, self._try_recovery = try_password, try_recovery
        self._failures = 0
        self._recovery_mode = False
        self.used_recovery = False
        self.secret = _password_field("Password")
        self.secret.returnPressed.connect(self.submit)
        self.unlock_button = mark_primary(QPushButton("UNLOCK"))
        self.unlock_button.clicked.connect(self.submit)
        self.switch = QPushButton("USE RECOVERY KEY INSTEAD")
        self.switch.clicked.connect(self._toggle_mode)
        for w in (self.secret, self.message, self.unlock_button, self.switch):
            self.layout_.addWidget(w)

    def _toggle_mode(self) -> None:
        self._recovery_mode = not self._recovery_mode
        self.secret.clear()
        self.secret.setPlaceholderText("Recovery key" if self._recovery_mode else "Password")
        self.switch.setText("USE PASSWORD INSTEAD" if self._recovery_mode
                            else "USE RECOVERY KEY INSTEAD")

    def submit(self) -> None:
        if not self.unlock_button.isEnabled():
            return
        check = self._try_recovery if self._recovery_mode else self._try_password
        if check(self.secret.text()):
            self.used_recovery = self._recovery_mode
            self.accept()
            return
        self._failures += 1
        self.secret.clear()
        wait = lockout_seconds(self._failures)
        what = "recovery key" if self._recovery_mode else "password"
        self.message.setText(f"Wrong {what}." + (f" Try again in {wait} s." if wait else ""))
        if wait:
            self.unlock_button.setEnabled(False)
            QTimer.singleShot(wait * 1000, lambda: self.unlock_button.setEnabled(True))
```

- [ ] **Step 4: Implement the startup flow in `mecs/app.py`**

```python
def open_services(settings: Settings, vault: Vault) -> tuple[Services, EncryptedDatabase]:
    db = EncryptedDatabase(vault)
    session = db.session_factory()()
    SqlAlchemyAppMetaRepository(session).set("last_started", datetime.now(UTC).isoformat())
    services = _services_on_session(
        session,
        models_root=settings.data_dir / "models",
        audit=DbAuditLogger(session, vault.subkey("audit-chain")),
        model_key=vault.subkey("model-integrity"),
    )
    return services, db


def obtain_vault(settings: Settings) -> Vault | None:
    """Unlock the existing vault, or create one (moving any old plaintext data in).
    Returns None if the user closes the dialog."""
    if settings.vault_path.exists():
        holder: dict[str, Vault] = {}

        def try_password(secret: str) -> bool:
            try:
                holder["v"] = Vault.unlock(settings.vault_path, secret)
                return True
            except WrongPassword:
                return False

        def try_recovery(secret: str) -> bool:
            try:
                holder["v"] = Vault.unlock_with_recovery(settings.vault_path, secret)
                return True
            except WrongPassword:
                return False

        dialog = UnlockDialog(try_password, try_recovery)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        vault = holder["v"]
        if dialog.used_recovery:          # recovery key used: a new password is mandatory
            create = CreatePasswordDialog()
            if create.exec() != QDialog.DialogCode.Accepted:
                return None
            vault.reset_password(create.password())
        return vault

    legacy = bool(legacy_files(settings.data_dir))
    create = CreatePasswordDialog(legacy=legacy)
    if create.exec() != QDialog.DialogCode.Accepted:
        return None
    vault, recovery = Vault.create(settings.vault_path, create.password())
    RecoveryKeyDialog(recovery).exec()
    if legacy:
        migrate_legacy(settings.data_dir, vault, delete_backups=create.delete_backups())
    return vault


def build_main_window(app: QApplication, settings: Settings, vault: Vault,
                      seed_samples: bool = False) -> MainWindow:
    configure_logging(settings.log_level)
    services, db = open_services(settings, vault)
    app.setStyleSheet(load_stylesheet())
    # ... existing sample-seeding block unchanged ...
    window = MainWindow(services, models_root=settings.data_dir / "models",
                        settings=settings, vault=vault, database=db)
    return window


def main() -> int:
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    app = QApplication(sys.argv)
    app.setStyleSheet(load_stylesheet())
    settings = load_settings()
    vault = obtain_vault(settings)
    if vault is None:
        return 0
    window = build_main_window(app, settings, vault, seed_samples=True)
    window.show()
    return app.exec()
```
Remove `build_services(settings)` (plaintext path) — grep for callers first (`grep -rn build_services mecs tests`) and switch any to `open_services`.

- [ ] **Step 5: Run tests — expect PASS**; `./scripts/check.sh`
- [ ] **Step 6: Render the three dialogs offscreen** (`widget.grab().save(...)`) and inspect them for spacing and wording; fix any layout issue found.
- [ ] **Step 7: Commit** — `git commit -m "feat(security): password setup, recovery key and unlock before any case data is shown"`

---

### Task 8: Auto-lock, Lock now, change password, Security status in Settings

**Files:**
- Modify: `mecs/ui/main_window.py`, `mecs/ui/settings_view.py`, `mecs/ui/security_dialogs.py` (add `ChangePasswordDialog`)
- Test: add to `tests/test_security_ui.py`

**Interfaces:**
- Consumes: `Vault.verify_password`, `Vault.change_password`, `DbAuditLogger.verify/entries`, `ModelRegistry.is_trusted`
- Produces: `MainWindow(..., vault: Vault | None = None, database: EncryptedDatabase | None = None, idle_minutes: int = 10)`, `MainWindow.lock() -> None`, `MainWindow.is_locked: bool`

- [ ] **Step 1: Write the failing tests**

```python
def test_lock_hides_case_data_until_password(qapp, qtbot, tmp_path, monkeypatch):
    from mecs.app import build_main_window
    from mecs.config import load_settings
    from mecs.infrastructure.vault import Vault

    settings = load_settings(tmp_path / "data")
    vault, _ = Vault.create(settings.vault_path, "correct horse battery", n=2**14)
    w = build_main_window(qapp, settings, vault)
    qtbot.addWidget(w)
    monkeypatch.setattr("mecs.ui.main_window.UnlockDialog.exec", lambda self: 0)  # user cancels
    w.lock()
    assert w.is_locked and not w.centralWidget().isVisible()


def test_idle_timer_is_armed(qapp, qtbot, tmp_path):
    from mecs.app import build_main_window
    from mecs.config import load_settings
    from mecs.infrastructure.vault import Vault

    settings = load_settings(tmp_path / "data")
    vault, _ = Vault.create(settings.vault_path, "correct horse battery", n=2**14)
    w = build_main_window(qapp, settings, vault)
    qtbot.addWidget(w)
    assert w._idle_timer.isActive() and w._idle_timer.interval() == 10 * 60 * 1000


def test_security_section_reports_status(qapp, qtbot, tmp_path):
    from mecs.app import build_main_window
    from mecs.config import load_settings
    from mecs.infrastructure.vault import Vault

    settings = load_settings(tmp_path / "data")
    vault, _ = Vault.create(settings.vault_path, "correct horse battery", n=2**14)
    w = build_main_window(qapp, settings, vault)
    qtbot.addWidget(w)
    page = w.workspace.widget(w._module_pages["Settings"])
    assert "Encrypted" in page.security_storage.text()
    assert "Intact" in page.security_audit.text()
```

- [ ] **Step 2: Run — expect FAIL**
- [ ] **Step 3: Implement**

In `MainWindow.__init__` (after the layout is built):

```python
        self._vault, self._database = vault, database
        self.is_locked = False
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.setInterval(idle_minutes * 60 * 1000)
        self._idle_timer.timeout.connect(self.lock)
        if vault is not None:
            QApplication.instance().installEventFilter(self)
            self._idle_timer.start()
            lock_action = QAction("Lock", self)
            lock_action.setShortcut(QKeySequence("Ctrl+L"))
            lock_action.triggered.connect(self.lock)
            self.addAction(lock_action)
```

```python
    def eventFilter(self, obj, event):  # noqa: N802 — any input restarts the idle clock
        if event.type() in (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress,
                            QEvent.Type.MouseMove, QEvent.Type.Wheel):
            if self._vault is not None and not self.is_locked:
                self._idle_timer.start()
        return False

    def lock(self) -> None:
        if self._vault is None or self.is_locked:
            return
        self.is_locked = True
        self.centralWidget().setVisible(False)          # nothing readable behind the dialog
        vault = self._vault
        dialog = UnlockDialog(vault.verify_password, lambda _k: False)
        dialog.switch.setVisible(False)                  # recovery is only offered at startup
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.centralWidget().setVisible(True)
            self.is_locked = False
            self._idle_timer.start()

    def closeEvent(self, event):  # noqa: N802
        for view in self._worker_views:
            cleanup = getattr(view, "_cleanup_thread", None)
            if callable(cleanup):
                cleanup()
        if self._database is not None:
            self._database.save()                        # last state is encrypted to disk
        super().closeEvent(event)
```

`ChangePasswordDialog` in `security_dialogs.py`: three password fields (current, new, repeat), OK enabled when `password_problem(new) is None and new == repeat`; on accept the caller runs `vault.change_password(current, new)` and shows "Password changed" or "Current password is wrong".

In `SettingsView`, replace the "Audit log" file rows with a **Security** section:

```python
        self.security_storage = _value()   # "Encrypted (AES-256-GCM) · mecs.vault"
        self.security_audit = _value()     # "Intact · 128 actions"  /  "Altered at entry 42"
        self.security_model = _value()     # "Verified"  /  "Not loaded — failed integrity check"
        self.security_lock = _value()      # "After 10 minutes of inactivity"
        self.lock_button = QPushButton("LOCK NOW")
        self.change_password_button = QPushButton("CHANGE PASSWORD…")
```
and in `refresh()`:

```python
        audit = self._services.audit
        verify = getattr(audit, "verify", None)
        count = len(getattr(audit, "entries", lambda: [])())
        bad = verify() if callable(verify) else None
        self.security_storage.setText("Encrypted (AES-256-GCM) · " + self._settings.vault_path.name)
        self.security_audit.setText(f"Intact · {count} actions" if bad is None
                                    else f"Altered at entry {bad} — investigate")
```
`SettingsView` receives `vault` (for change password), `lock: Callable[[], None]` (MainWindow.lock) and `model_key` via its constructor; wire them in `MainWindow`.

- [ ] **Step 4: Run tests — expect PASS**; `./scripts/check.sh`
- [ ] **Step 5: Render Settings + the lock state offscreen at 1200×760 and inspect**
- [ ] **Step 6: Commit** — `git commit -m "feat(security): auto-lock, lock now, change password and security status"`

---

### Task 9: Password-protected case archives

**Files:**
- Modify: `mecs/ui/settings_view.py` (`export_to`, `import_from`, the two button handlers), `mecs/ui/security_dialogs.py` (add `ArchivePasswordDialog`)
- Test: `tests/test_backup.py` (extend)

**Interfaces:**
- Consumes: `seal`, `unseal`, `WrongPassword`
- Produces: `SettingsView.export_to(investigation_id, path, password: str) -> Path` writes a `.mecsx` file; `SettingsView.import_from(path, password: str | None = None) -> Investigation` reads `.mecsx` (password required) or legacy `.json`.

- [ ] **Step 1: Write the failing test**

```python
def test_archive_is_encrypted_and_round_trips(qtbot, tmp_path):
    view, services = _settings_view(qtbot, tmp_path)   # existing helper in tests/test_backup.py
    inv = services.create_investigation("Operation Driftwood", "wire fraud")
    out = view.export_to(inv.id, tmp_path / "case.mecsx", password="archive password 1")
    assert b"Driftwood" not in out.read_bytes()
    services.delete_investigation(inv.id)
    restored = view.import_from(out, password="archive password 1")
    assert restored.name == "Operation Driftwood"


def test_archive_wrong_password(qtbot, tmp_path):
    import pytest
    from mecs.infrastructure.vault import WrongPassword
    view, services = _settings_view(qtbot, tmp_path)
    inv = services.create_investigation("Case", "")
    out = view.export_to(inv.id, tmp_path / "case.mecsx", password="archive password 1")
    with pytest.raises(WrongPassword):
        view.import_from(out, password="not the password")
```
(Read `tests/test_backup.py` first and reuse its existing setup helper; if none exists, create `_settings_view` there that builds services the same way its current tests do.)

- [ ] **Step 2: Run — expect FAIL**
- [ ] **Step 3: Implement**

```python
    def export_to(self, investigation_id: int, path: Path, password: str) -> Path:
        archive = self._services.export_investigation(investigation_id)
        data = json.dumps(archive, ensure_ascii=False).encode("utf-8")
        path = Path(path).with_suffix(".mecsx")
        path.write_bytes(seal(data, password))
        return path

    def import_from(self, path: Path, password: str | None = None) -> Investigation:
        path = Path(path)
        if path.suffix == ".mecsx":
            if password is None:
                raise WrongPassword
            archive = json.loads(unseal(path.read_bytes(), password))
        else:  # archives exported before encryption existed
            archive = json.loads(path.read_text(encoding="utf-8"))
        restored = self._services.import_investigation_archive(archive)
        self.refresh()
        self.refresh_investigations()
        return restored
```
Button handlers: export asks for the archive password twice (`ArchivePasswordDialog(confirm=True)`), file filter `"MECS encrypted archive (*.mecsx)"`; import accepts `*.mecsx *.json`, asks for the password for `.mecsx`, and for `.json` shows a warning: "This archive is not encrypted. Anyone who had the file could read it."

- [ ] **Step 4: Run tests — expect PASS**; `./scripts/check.sh`
- [ ] **Step 5: Commit** — `git commit -m "feat(security): password-protected case archives (.mecsx)"`

---

### Task 10: Safe evidence import (no crafted-file attacks)

**Files:**
- Modify: `mecs/application/use_cases.py` (`ImportEvidence`), `mecs/infrastructure/importers.py`
- Test: `tests/test_safe_imports.py`

**Interfaces:**
- Produces: `MAX_EVIDENCE_BYTES = 50 * 1024 * 1024` (use_cases), `MAX_DOCX_UNCOMPRESSED = 200 * 1024 * 1024`, `MAX_PDF_PAGES = 2000`, `MAX_OCR_PAGES = 200`, `MAX_IMAGE_PIXELS = 80_000_000` (importers). Each limit raises `ValueError` with a plain message.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_safe_imports.py
import zipfile

import pytest

from mecs.infrastructure.importers import MAX_DOCX_UNCOMPRESSED, DocxImporter


def test_oversized_file_is_refused(tmp_path, monkeypatch):
    import mecs.application.use_cases as uc
    from mecs.app import _services_on_session
    from mecs.infrastructure.db import Base, create_db_engine, make_session_factory

    monkeypatch.setattr(uc, "MAX_EVIDENCE_BYTES", 10)
    engine = create_db_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(engine)

    class FE:
        def encode(self, t):
            return [[0.0] * 3 for _ in t]

    services = _services_on_session(make_session_factory(engine)(), embedder=FE())
    inv = services.create_investigation("Case")
    f = tmp_path / "big.txt"
    f.write_text("x" * 100)
    with pytest.raises(ValueError, match="too large"):
        services.import_evidence(inv.id, f)


def test_docx_zip_bomb_is_refused(tmp_path):
    bomb = tmp_path / "bomb.docx"
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", b"0" * (MAX_DOCX_UNCOMPRESSED + 1))
    with pytest.raises(ValueError, match="too large"):
        DocxImporter().extract(bomb)


def test_huge_image_is_refused(tmp_path):
    from PIL import Image
    import mecs.infrastructure.importers as imp
    p = tmp_path / "big.png"
    Image.new("L", (3000, 3000)).save(p)
    old = imp.MAX_IMAGE_PIXELS
    imp.MAX_IMAGE_PIXELS = 1_000_000
    try:
        with pytest.raises(ValueError, match="too large"):
            imp.ImageImporter().extract(p)
    finally:
        imp.MAX_IMAGE_PIXELS = old
```

- [ ] **Step 2: Run — expect FAIL**
- [ ] **Step 3: Implement**

`mecs/application/use_cases.py` — module constant and first check in `ImportEvidence.__call__`:

```python
MAX_EVIDENCE_BYTES = 50 * 1024 * 1024  # 50 MB: far above any document, blocks memory attacks
...
        size = path.stat().st_size
        if size > MAX_EVIDENCE_BYTES:
            raise ValueError(
                f"{path.name} is too large to import ({size // (1024 * 1024)} MB; "
                f"limit {MAX_EVIDENCE_BYTES // (1024 * 1024)} MB)"
            )
```

`mecs/infrastructure/importers.py`:

```python
MAX_DOCX_UNCOMPRESSED = 200 * 1024 * 1024
MAX_PDF_PAGES = 2000
MAX_OCR_PAGES = 200
MAX_IMAGE_PIXELS = 80_000_000
```

`DocxImporter.extract` — before opening with python-docx:

```python
        import zipfile

        with zipfile.ZipFile(path) as archive:
            total = sum(info.file_size for info in archive.infolist())
        if total > MAX_DOCX_UNCOMPRESSED:
            raise ValueError(f"{path.name} is too large once unpacked (possible zip bomb)")
```

`PdfImporter.extract` — after `reader = PdfReader(...)`:

```python
        if len(reader.pages) > MAX_PDF_PAGES:
            raise ValueError(f"{path.name} has too many pages ({len(reader.pages)})")
```
`_ocr_pdf` — `convert_from_path(str(path), first_page=1, last_page=MAX_OCR_PAGES)`.

`ImageImporter.extract`:

```python
        with Image.open(path) as image:
            width, height = image.size
            if width * height > MAX_IMAGE_PIXELS:
                raise ValueError(f"{path.name} is too large an image ({width}×{height})")
            return pytesseract.image_to_string(image).strip()
```
(`Image.open` only reads the header, so the size check happens before any pixel data is decoded.)

- [ ] **Step 4: Run tests — expect PASS**; `./scripts/check.sh`
- [ ] **Step 5: Commit** — `git commit -m "feat(security): size, page, pixel and zip-bomb limits on imported evidence"`

---

### Task 11: Verify everything, migrate the real data, document

**Files:**
- Modify: `README.md` (Security section), `HANDOFF.md`, `samples` seeding (must run after unlock — already true because seeding happens in `build_main_window`)

- [ ] **Step 1: Full gate** — `./scripts/check.sh` must print `All checks passed.`
- [ ] **Step 2: Grep for leaks** — confirm nothing logs evidence text:
  `grep -rn "log\.\(info\|warning\|debug\|error\)" mecs | grep -iv "path\|version\|started\|sample"` — review each hit; no evidence content, passwords, keys or recovery keys may be logged.
- [ ] **Step 3: Dependency check (needs network, run once):**
  `pip install pip-audit && pip-audit -r requirements.txt` — report any known-vulnerable package to the user with the fixed version; do not upgrade silently.
- [ ] **Step 4: End-to-end in a throwaway HOME (offscreen):** create a vault, migrate a copy of a legacy folder, seed the 15 samples, conclude all 15 (expected suspects and confidence ranges unchanged), export a `.mecsx`, lock/unlock, change password, restart and unlock with the new password, unlock with the recovery key. Then check on disk: `grep -c "Vasquez" -r <throwaway>/.mecs` must print `0` matches in every file.
- [ ] **Step 5: Render** the create-password, recovery-key, unlock and Settings → Security screens offscreen at 1200×760 and inspect spacing and wording.
- [ ] **Step 6: Ask the user before migrating their real `~/.mecs`** (it deletes `mecs.sqlite`, `audit.log` and the four `mecs.sqlite.backup-*` files after a verified copy). The migration itself happens in the app on next launch, with the user typing their own password.
- [ ] **Step 7: Docs** — README "Security" section: what is encrypted, the recovery key, auto-lock, `.mecsx` archives, the threat-model table (including what is *not* protected), and the recommendation to also turn on FileVault/BitLocker. Update HANDOFF.
- [ ] **Step 8: Commit and merge** — `git commit -m "docs(security): threat model, setup and recovery"`; merge the branch into `main` with `--no-ff`.

---

## Self-review

- **Spec coverage:** data at rest (Tasks 2–3, 6), app access (7–8), tampering (2, 4, 5), malicious files (5, 10), data leaving the app (1, 9), verification (11). No requirement without a task.
- **Placeholder scan:** every code step has code; the two "read the file first" notes (Task 3 repository names, Task 9 test helper) are verification instructions with the exact command, not deferred work.
- **Type consistency:** `Vault.create(path, password, *, n)`, `vault.subkey("model-integrity" | "audit-chain")`, `DbAuditLogger(session, key)`, `ModelRegistry(root, trust_key=...)`, `EncryptedDatabase(vault).session_factory()`, `build_main_window(app, settings, vault, seed_samples=False)` are used identically in every task.
