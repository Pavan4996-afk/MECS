import stat

import pytest

from mecs.infrastructure.vault import (
    Vault,
    VaultCorrupted,
    WrongPassword,
    password_problem,
    seal,
    unseal,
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


def test_wrong_recovery_key_is_refused(tmp_path):
    path = tmp_path / "v.vault"
    Vault.create(path, "correct horse battery", n=N)
    with pytest.raises(WrongPassword):
        Vault.unlock_with_recovery(path, "AAAA-BBBB-CCCC-DDDD-EEEE-FFFF-GGGG-HHHH")


def test_change_password_requires_old(tmp_path):
    path = tmp_path / "v.vault"
    vault, _ = Vault.create(path, "correct horse battery", n=N)
    vault.write_db(b"keep me")
    with pytest.raises(WrongPassword):
        vault.change_password("not the old one", "new password 123")
    vault.change_password("correct horse battery", "new password 123")
    assert Vault.unlock(path, "new password 123").read_db() == b"keep me"


def test_tampering_is_detected(tmp_path):
    path = tmp_path / "v.vault"
    vault, _ = Vault.create(path, "correct horse battery", n=N)
    vault.write_db(b"x" * 100)
    raw = bytearray(path.read_bytes())
    raw[-5] ^= 0xFF
    path.write_bytes(bytes(raw))
    with pytest.raises(VaultCorrupted):
        Vault.unlock(path, "correct horse battery").read_db()


def test_not_a_vault_is_reported(tmp_path):
    path = tmp_path / "v.vault"
    path.write_bytes(b"SQLite format 3\x00 something else")
    with pytest.raises(VaultCorrupted):
        Vault.unlock(path, "correct horse battery")


def test_file_is_private(tmp_path):
    path = tmp_path / "v.vault"
    Vault.create(path, "correct horse battery", n=N)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_subkeys_differ_by_purpose_and_are_stable(tmp_path):
    path = tmp_path / "v.vault"
    vault, _ = Vault.create(path, "correct horse battery", n=N)
    a, b = vault.subkey("model-integrity"), vault.subkey("audit-chain")
    assert a != b and len(a) == 32
    assert Vault.unlock(path, "correct horse battery").subkey("model-integrity") == a


def test_verify_password(tmp_path):
    vault, _ = Vault.create(tmp_path / "v.vault", "correct horse battery", n=N)
    assert vault.verify_password("correct horse battery")
    assert not vault.verify_password("correct horse batterY")


def test_seal_unseal_archive():
    blob = seal(b'{"case": "x"}', "archive password", n=N)
    assert b"case" not in blob
    assert unseal(blob, "archive password") == b'{"case": "x"}'
    with pytest.raises(WrongPassword):
        unseal(blob, "wrong archive pass")


def test_password_rules():
    assert password_problem("short") is not None
    assert password_problem(" leading space pw") is not None
    assert password_problem("long enough password") is None
    with pytest.raises(ValueError):
        seal(b"x", "short", n=N)


def test_tampered_cost_setting_is_refused(tmp_path):
    import json

    path = tmp_path / "v.vault"
    Vault.create(path, "correct horse battery", n=N)
    raw = path.read_bytes()
    size = int.from_bytes(raw[8:12], "big")
    header = json.loads(raw[12 : 12 + size])
    header["n"] = 2**30  # would need 1 TB of memory
    new = json.dumps(header, sort_keys=True).encode()
    path.write_bytes(raw[:8] + len(new).to_bytes(4, "big") + new + raw[12 + size :])
    with pytest.raises(VaultCorrupted):
        Vault.unlock(path, "correct horse battery")


def test_verify_recovery_key(tmp_path):
    vault, recovery = Vault.create(tmp_path / "v.vault", "correct horse battery", n=N)
    assert vault.verify_recovery(recovery)
    assert vault.verify_recovery(recovery.lower().replace("-", " "))  # forgiving format
    assert not vault.verify_recovery("AAAA-BBBB-CCCC-DDDD-EEEE-FFFF-GGGG-HHHH")
