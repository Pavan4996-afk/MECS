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
_ALLOWED_N = frozenset({2**14, 2**15, 2**16, 2**17, 2**18})


class WrongPassword(Exception):
    """The password or recovery key does not open this vault/archive."""


class VaultCorrupted(Exception):
    """The file is not a MECS vault, or it was modified after it was written."""


def password_problem(password: str) -> str | None:
    """A plain-language reason the password is not acceptable, or None."""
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
    """160 random bits as 8 groups of 4 letters/digits: XXXX-XXXX-…"""
    text = base64.b32encode(secrets.token_bytes(20)).decode("ascii")
    return "-".join(text[i : i + 4] for i in range(0, len(text), 4))


def _atomic_write(path: Path, blob: bytes) -> None:
    """Write a private temp file, then rename it over the target: a crash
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
        raise VaultCorrupted(f"{Path(path).name} is not a MECS vault")
    start = len(MAGIC) + 4
    size = int.from_bytes(data[len(MAGIC) : start], "big")
    try:
        header = json.loads(data[start : start + size])
    except ValueError:
        raise VaultCorrupted(f"{Path(path).name} has a damaged header") from None
    # The header is not secret, so a tampered file could ask for an absurd
    # scrypt cost and hang the unlock: only accept the costs MECS writes.
    if not isinstance(header, dict) or header.get("n") not in _ALLOWED_N:
        raise VaultCorrupted(f"{Path(path).name} has unsupported settings")
    return header, data[start + size :]


class Vault:
    def __init__(self, path: Path, header: dict[str, Any], dek: bytes) -> None:
        self.path = Path(path)
        self._header = header
        self._dek = dek
        # Set when the password was replaced via the recovery key, so the app can
        # put that on the audit trail once the database is open.
        self.reset_with_recovery = False

    # ---- creating and opening -------------------------------------------- #
    @classmethod
    def create(cls, path: Path, password: str, *, n: int = SCRYPT_N) -> tuple[Vault, str]:
        """A new, empty vault. Returns it with the recovery key, which is shown
        to the user once and never stored."""
        problem = password_problem(password)
        if problem:
            raise ValueError(problem)
        dek = AESGCM.generate_key(bit_length=256)
        recovery = new_recovery_key()
        salt_p, salt_r = os.urandom(16), os.urandom(16)
        header = {
            "version": 1,
            "kdf": "scrypt",
            "n": n,
            "r": 8,
            "p": 1,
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
        kek = _kdf(
            _normalise_recovery(recovery_key), _unb64(header["recovery_salt"]), header["n"]
        )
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

    def verify_recovery(self, recovery_key: str) -> bool:
        """True if this is the vault's recovery key (used by "Forgot password?")."""
        try:
            kek = _kdf(
                _normalise_recovery(recovery_key),
                _unb64(self._header["recovery_salt"]),
                self._header["n"],
            )
            return _unwrap(kek, self._header["recovery_wrapped"]) == self._dek
        except (WrongPassword, ValueError):
            return False

    def change_password(self, old: str, new: str) -> None:
        if not self.verify_password(old):
            raise WrongPassword
        self.reset_password(new)

    def reset_password(self, new: str) -> None:
        """Re-wrap the data key under a new password (also used after a
        recovery-key unlock). The data itself is not re-encrypted."""
        problem = password_problem(new)
        if problem:
            raise ValueError(problem)
        data = self.read_db()
        salt = os.urandom(16)
        self._header["password_salt"] = _b64(salt)
        self._header["password_wrapped"] = _wrap(
            _kdf(new, salt, self._header["n"]), self._dek
        )
        self.write_db(data)

    def subkey(self, purpose: str) -> bytes:
        """A separate key per job (model signing, audit chain), derived from the
        data key, so no key is ever used for two purposes."""
        return HKDF(
            algorithm=hashes.SHA256(), length=32, salt=None, info=purpose.encode("utf-8")
        ).derive(self._dek)


# ---- portable sealed archives ------------------------------------------------ #
def seal(data: bytes, password: str, *, n: int = SCRYPT_N) -> bytes:
    """Encrypt an exported case archive with its own password."""
    problem = password_problem(password)
    if problem:
        raise ValueError(problem)
    salt, nonce = os.urandom(16), os.urandom(12)
    key = _kdf(password, salt, n)
    return (
        ARCHIVE_MAGIC
        + n.to_bytes(4, "big")
        + salt
        + nonce
        + AESGCM(key).encrypt(nonce, data, ARCHIVE_MAGIC)
    )


def unseal(blob: bytes, password: str) -> bytes:
    if not blob.startswith(ARCHIVE_MAGIC) or len(blob) < len(ARCHIVE_MAGIC) + 32:
        raise VaultCorrupted("not an encrypted MECS archive")
    i = len(ARCHIVE_MAGIC)
    n = int.from_bytes(blob[i : i + 4], "big")
    if n not in _ALLOWED_N:
        raise VaultCorrupted("unsupported archive settings")
    salt, nonce, body = blob[i + 4 : i + 20], blob[i + 20 : i + 32], blob[i + 32 :]
    try:
        return AESGCM(_kdf(password, salt, n)).decrypt(nonce, body, ARCHIVE_MAGIC)
    except InvalidTag:
        raise WrongPassword from None
