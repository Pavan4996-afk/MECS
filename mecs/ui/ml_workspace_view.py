from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PyQt6.QtCore import Qt, QThread
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from mecs.application.labels import humanize
from mecs.ml.registry import ModelRegistry, friendly_version
from mecs.ui import widgets
from mecs.ui.train_worker import TrainWorker

_EMPTY = "No trained model yet — Train model builds one from the labeled datasets."

_NUMERIC_ALIGN = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


_PROJECT_ROOT = Path(__file__).resolve().parents[2]
# Where the real (SemEval + Wiki80) corpus lives: the repo layout and the
# distribution-zip layout. Absolute, so launching from another folder works.
REAL_DATA_CANDIDATES: tuple[Path, ...] = (
    _PROJECT_ROOT / "data" / "external" / "real.jsonl",
    _PROJECT_ROOT / "training_data" / "real.jsonl",
)


def find_real_training_data(candidates: tuple[Path, ...] | list[Path]) -> Path | None:
    return next((p for p in candidates if p.is_file()), None)


def _build_default_train_fn(
    models_root: Path, model_key: bytes | None = None
) -> Callable[[], str]:
    """Production trainer: synthetic 12k + the real corpus. Refuses to run
    without the real corpus — synthetic templates alone score a meaningless
    F1 of 1.000 and would produce a worse model."""

    def train() -> str:
        from mecs.infrastructure.embeddings import SentenceTransformerEmbedder
        from mecs.ml.train import run_training

        jsonl = find_real_training_data(REAL_DATA_CANDIDATES)
        if jsonl is None:
            raise RuntimeError(
                "real training data not found (expected data/external/real.jsonl "
                "or training_data/real.jsonl) — run "
                "'python -m mecs.ml.datasets_external --out data/external/real.jsonl'"
            )
        version, _metrics = run_training(
            12000, 42, SentenceTransformerEmbedder(),
            ModelRegistry(models_root, trust_key=model_key),  # signs the new model
            extra_jsonl=jsonl,
        )
        return version

    return train


def _count(value: object) -> str:
    return f"{value:,}" if isinstance(value, int) else "?"


def _fmt(score: object) -> str:
    return f"{score:.3f}" if isinstance(score, float) else str(score)


class MLWorkspaceView(QWidget):
    def __init__(
        self,
        models_root: Path,
        train_fn: Callable[[], str] | None = None,
        model_key: bytes | None = None,
    ) -> None:
        super().__init__()
        self._registry = ModelRegistry(models_root, trust_key=model_key)
        self._train_fn = train_fn or _build_default_train_fn(models_root, model_key)
        self._thread: QThread | None = None
        self._worker: TrainWorker | None = None

        self.heading = QLabel()
        self.heading.setProperty("role", "mono")
        self.heading.setWordWrap(True)  # never cut off at the panel edge
        self.empty_label = QLabel(_EMPTY)
        self.empty_label.setObjectName("placeholder")

        self.train_button = widgets.mark_primary(QPushButton("TRAIN MODEL"))
        self.train_button.clicked.connect(self.start_training)
        self.status = QLabel("")
        self.status.setObjectName("placeholder")
        self.status.setVisible(False)  # appears only while training / after it

        self.metrics_table = QTableWidget(0, 4)
        self.metrics_table.setHorizontalHeaderLabels(["Relation", "Precision", "Recall", "F1"])
        self.metrics_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        v_header = self.metrics_table.verticalHeader()
        assert v_header is not None
        v_header.setVisible(False)
        h_header = self.metrics_table.horizontalHeader()
        assert h_header is not None
        h_header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        h_header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for column in (1, 2, 3):
            header_item = self.metrics_table.horizontalHeaderItem(column)
            assert header_item is not None
            header_item.setTextAlignment(_NUMERIC_ALIGN)

        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(widgets.heading("Per-relation scores"))
        top.addStretch(1)
        top.addWidget(self.train_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addLayout(top)
        layout.addWidget(self.heading)
        layout.addWidget(self.status)
        layout.addWidget(self.empty_label)
        layout.addWidget(self.metrics_table)

        self.refresh()

    def _set_status(self, text: str) -> None:
        self.status.setText(text)
        self.status.setVisible(bool(text))

    def _fit_table(self) -> None:
        """Exactly as tall as its rows: no empty block under the last relation."""
        header = self.metrics_table.horizontalHeader()
        rows = sum(
            self.metrics_table.rowHeight(r) for r in range(self.metrics_table.rowCount())
        )
        head = header.sizeHint().height() if header is not None else 0
        self.metrics_table.setFixedHeight(head + rows + 2 * self.metrics_table.frameWidth())

    def start_training(self) -> None:
        if self._thread is not None:  # already running
            return
        self.train_button.setEnabled(False)
        self._set_status("Training… (this can take a few minutes)")
        self._thread = QThread()
        self._worker = TrainWorker(self._train_fn)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._on_train_finished)
        self._worker.failed.connect(self._on_train_failed)
        self._thread.start()

    def _cleanup_thread(self) -> None:
        if self._thread is not None:
            self._thread.quit()  # stop the event loop before waiting (avoid deadlock)
            self._thread.wait()
            self._thread = None
        self._worker = None
        self.train_button.setEnabled(True)

    def _on_train_finished(self, version: str) -> None:
        self._cleanup_thread()
        self._set_status(
            f"New model ready ({friendly_version(version)}). Choose it under Active "
            "model to use it."
        )
        self.refresh()

    def _on_train_failed(self, message: str) -> None:
        self._cleanup_thread()
        self._set_status(f"Training failed: {message}")

    def refresh(self) -> None:
        report = self._registry.active_report()  # what the engine actually uses
        if report is None:
            self.heading.setText("")
            self.empty_label.setVisible(True)
            self.metrics_table.setVisible(False)
            self.metrics_table.setRowCount(0)
            return

        self.empty_label.setVisible(False)
        self.metrics_table.setVisible(True)
        metrics = report["metrics"]
        manifest = report["manifest"]
        macro = _fmt(metrics.get("macro_f1", "?"))
        micro = _fmt(metrics.get("micro_f1", "?"))
        self.heading.setText(
            f"Active model  ·  {friendly_version(report['version'])}\n"
            f"Trained on {_count(manifest.get('n_train'))} examples  ·  macro F1 {macro}"
            f"  ·  micro F1 {micro}"
        )
        per_relation = metrics.get("per_relation", {})
        self.metrics_table.setRowCount(len(per_relation))
        for row, (relation, scores) in enumerate(per_relation.items()):
            self.metrics_table.setItem(row, 0, QTableWidgetItem(humanize(relation)))
            for column, key in ((1, "precision"), (2, "recall"), (3, "f1")):
                item = QTableWidgetItem(_fmt(scores[key]))
                item.setTextAlignment(_NUMERIC_ALIGN)
                self.metrics_table.setItem(row, column, item)
        self._fit_table()
