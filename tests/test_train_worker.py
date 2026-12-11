from __future__ import annotations

from mecs.ui.train_worker import TrainWorker


def test_worker_emits_finished_with_version(qtbot):
    worker = TrainWorker(lambda: "v-123")
    with qtbot.waitSignal(worker.finished, timeout=1000) as blocker:
        worker.run()
    assert blocker.args == ["v-123"]


def test_worker_emits_failed_on_exception(qtbot):
    def boom() -> str:
        raise RuntimeError("training blew up")

    worker = TrainWorker(boom)
    with qtbot.waitSignal(worker.failed, timeout=1000) as blocker:
        worker.run()
    assert "training blew up" in blocker.args[0]
