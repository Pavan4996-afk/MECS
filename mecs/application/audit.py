"""Append-only audit log for chain-of-custody of key investigative actions.

Records are JSON-lines: ``{timestamp, action, details}``. The logger is injected
into the use-cases that mutate evidence/findings; tests and headless callers get
a :class:`NullAuditLogger` no-op by default so nothing is written.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class AuditLogger(Protocol):
    def record(self, action: str, **details: Any) -> None: ...


class NullAuditLogger:
    """Default no-op logger (used in tests and headless contexts)."""

    def record(self, action: str, **details: Any) -> None:
        return None


class FileAuditLogger:
    """Appends JSON-line audit records to a file."""

    def __init__(self, path: Path) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def record(self, action: str, **details: Any) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            "action": action,
            "details": details,
        }
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def entries(self) -> list[dict[str, Any]]:
        if not self._path.exists():
            return []
        return [
            json.loads(line)
            for line in self._path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
