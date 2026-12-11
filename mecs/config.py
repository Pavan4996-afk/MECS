from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    app_name: str
    data_dir: Path
    db_path: Path  # legacy plaintext database: only read by the one-time migration
    db_url: str
    log_level: str
    vault_path: Path  # the encrypted store all case data lives in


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
