from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QObject, pyqtSignal


class TrainWorker(QObject):
    """Runs a training callable and reports the outcome via signals.

    The callable returns the saved model version string. Designed to be moved
    onto a ``QThread`` so the UI stays responsive, but ``run()`` is also safe to
    call directly (used in tests).
    """

    finished = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, train_fn: Callable[[], str]) -> None:
        super().__init__()
        self._train_fn = train_fn

    def run(self) -> None:
        try:
            version = self._train_fn()
        except Exception as exc:  # noqa: BLE001 - surfaced to the UI as text
            self.failed.emit(str(exc))
        else:
            self.finished.emit(version)
