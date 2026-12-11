from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from mecs.application.services import Services
from mecs.domain.entities import Evidence
from mecs.ui.widgets import caption, heading, mark_primary


class EvidenceView(QWidget):
    """Case evidence: file list on the left, reading pane on the right."""

    #: emitted after evidence is added or removed, so sibling tabs can refresh
    data_changed = pyqtSignal()

    def __init__(self, services: Services) -> None:
        super().__init__()
        self._services = services
        self._evidence: list[Evidence] = []
        self._current_investigation_id: int | None = None

        self.evidence_list = QListWidget()
        self.evidence_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.evidence_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.evidence_list.setFixedWidth(320)
        self.import_btn = mark_primary(QPushButton("IMPORT FILE"))
        self.import_btn.clicked.connect(self._on_import)
        self.import_btn.setEnabled(False)
        self.remove_btn = QPushButton("REMOVE")
        self.remove_btn.setObjectName("dangerAction")
        self.remove_btn.clicked.connect(self._on_remove)
        self.remove_btn.setEnabled(False)
        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setObjectName("preview")
        self.preview.setPlaceholderText("Select an evidence file to read its contents.")

        self.heading = heading("Evidence")
        header = QHBoxLayout()
        header.addWidget(self.heading)
        header.addStretch(1)
        header.addWidget(self.remove_btn)
        header.addWidget(self.import_btn)

        panes = QHBoxLayout()
        panes.setSpacing(16)
        panes.addWidget(self.evidence_list)
        panes.addWidget(self.preview, stretch=1)

        self.status = QLabel("")
        self.status.setObjectName("placeholder")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addLayout(header)
        layout.addWidget(
            caption("TXT · PDF · CSV · JSON · DOCX · images (OCR) · scanned PDFs (OCR)")
        )
        layout.addLayout(panes, stretch=1)
        layout.addWidget(self.status)

        self.evidence_list.currentRowChanged.connect(self._on_evidence_selected)

    def set_investigation(self, investigation_id: int | None) -> None:
        self.status.setText("")
        if investigation_id is None:
            self._current_investigation_id = None
            self._evidence = []
            self.evidence_list.clear()
            self.preview.clear()
            self.import_btn.setEnabled(False)
            self.remove_btn.setEnabled(False)
            return
        self.load_evidence(investigation_id)

    def load_evidence(self, investigation_id: int) -> None:
        self._current_investigation_id = investigation_id
        self.import_btn.setEnabled(True)
        self._evidence = self._services.list_evidence(investigation_id)
        count = len(self._evidence)
        self.heading.setText(f"EVIDENCE · {count}" if count else "EVIDENCE")
        self.evidence_list.clear()
        for ev in self._evidence:
            self.evidence_list.addItem(f"{ev.filename}  ·  {ev.evidence_type.value}")
        self.preview.clear()
        self.remove_btn.setEnabled(False)
        if self._evidence:
            self.evidence_list.setCurrentRow(0)  # open on the first file (the case story)

    def remove_evidence(self, evidence_id: int) -> None:
        """Delete an evidence file and refresh (used by the button + tests)."""
        self._services.delete_evidence(evidence_id)
        if self._current_investigation_id is not None:
            self.load_evidence(self._current_investigation_id)
        self.data_changed.emit()

    def import_and_extract(self, investigation_id: int, path: Path) -> int:
        """Import a file and immediately extract its entities (the full intake step).

        Returns the number of entities extracted.
        """
        evidence = self._services.import_evidence(investigation_id, path)
        entities = []
        if evidence.id is not None:
            entities = self._services.extract_entities(evidence.id)
        self.load_evidence(investigation_id)
        self.status.setText(
            f"Imported {evidence.filename} · {len(entities)} entities extracted"
        )
        return len(entities)

    def _on_import(self) -> None:
        if self._current_investigation_id is None:
            return
        path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Import evidence",
            "",
            "Evidence (*.txt *.pdf *.csv *.json *.docx *.png *.jpg *.jpeg *.tif *.tiff *.bmp)",
        )
        if path_str:
            self.status.setText("Importing — reading the file and extracting entities…")
            QApplication.processEvents()
            try:
                self.import_and_extract(self._current_investigation_id, Path(path_str))
            except Exception as exc:  # a refused file must never take the app down
                self.status.setText(f"Could not import {Path(path_str).name}: {exc}")
                return
            self.data_changed.emit()

    def _on_remove(self) -> None:
        row = self.evidence_list.currentRow()
        if not (0 <= row < len(self._evidence)):
            return
        evidence = self._evidence[row]
        if evidence.id is None:
            return
        confirm = QMessageBox.question(
            self,
            "Remove evidence",
            f"Remove “{evidence.filename}” and the entities extracted from it?\n"
            "This cannot be undone.",
            QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Yes,
            QMessageBox.StandardButton.Cancel,
        )
        if confirm == QMessageBox.StandardButton.Yes:
            self.remove_evidence(evidence.id)
            self.status.setText(f"Removed {evidence.filename}")

    def _on_evidence_selected(self, row: int) -> None:
        if 0 <= row < len(self._evidence):
            self.preview.setPlainText(self._evidence[row].content)
            self.remove_btn.setEnabled(True)
        else:
            self.remove_btn.setEnabled(False)
