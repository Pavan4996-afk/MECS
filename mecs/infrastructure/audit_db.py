"""Chain-of-custody audit trail stored inside the encrypted database.

Each entry carries HMAC(key, previous entry's MAC + this entry). Editing,
deleting or reordering any past entry breaks the MACs from that point on,
and ``verify`` names the first entry that no longer matches.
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
        """Append an entry with a given time (the migration keeps original times)."""
        canonical = _canonical(details)
        mac = self._mac(self._last_mac(), timestamp, action, canonical)
        self._session.add(
            AuditEventModel(timestamp=timestamp, action=action, details=canonical, mac=mac)
        )
        self._session.commit()

    def _rows(self) -> list[AuditEventModel]:
        return list(
            self._session.execute(select(AuditEventModel).order_by(AuditEventModel.id)).scalars()
        )

    def entries(self) -> list[dict[str, Any]]:
        return [
            {"timestamp": r.timestamp, "action": r.action, "details": json.loads(r.details)}
            for r in self._rows()
        ]

    def verify(self) -> int | None:
        """None if the trail is intact, else the id of the first altered entry."""
        prev = ""
        for row in self._rows():
            expected = self._mac(prev, row.timestamp, row.action, row.details)
            if not hmac.compare_digest(row.mac, expected):
                return row.id
            prev = row.mac
        return None
