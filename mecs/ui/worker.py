from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QObject, pyqtSignal


class Worker(QObject):
    """Runs a callable and reports the outcome via signals.

    Move onto a ``QThread`` to keep the UI responsive; ``run()`` is also safe to
    call directly (used in tests). The callable must not touch the SQLite
    session — gather inputs before, persist results after, on the main thread.
    """

    finished = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self._fn = fn

    def run(self) -> None:
        try:
            result = self._fn()
        except Exception as exc:  # noqa: BLE001 - surfaced to the UI as text
            self.failed.emit(str(exc))
        else:
            self.finished.emit(result)
