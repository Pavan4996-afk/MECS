from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from mecs.application.labels import KEY_ENTITY_LABELS
from mecs.application.services import Services
from mecs.ui.entity_types import TYPE_TEXT_COLORS, type_for
from mecs.ui.widgets import caption, heading, mark_primary


class EntitiesView(QWidget):
    """Unique entities across the case evidence, with mention counts and sources."""

    def __init__(self, services: Services) -> None:
        super().__init__()
        self._services = services
        self._current_investigation_id: int | None = None

        self.extract_btn = mark_primary(QPushButton("EXTRACT ENTITIES"))
        self.extract_btn.setEnabled(False)
        self.extract_btn.clicked.connect(self._on_extract)

        self.entity_table = QTableWidget(0, 4)
        self.entity_table.setHorizontalHeaderLabels(["Entity", "Type", "Mentions", "Sources"])
        self.entity_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.entity_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        v_header = self.entity_table.verticalHeader()
        assert v_header is not None
        v_header.setVisible(False)
        header = self.entity_table.horizontalHeader()
        assert header is not None
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        mentions_header = self.entity_table.horizontalHeaderItem(2)
        assert mentions_header is not None
        mentions_header.setTextAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        self.heading = heading("Entities")
        top = QHBoxLayout()
        top.addWidget(self.heading)
        top.addStretch(1)
        top.addWidget(self.extract_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addLayout(top)
        layout.addWidget(
            caption(
                "People, organizations, places and money found in the evidence. "
                "Dates are on the Timeline."
            )
        )
        layout.addWidget(self.entity_table, stretch=1)

    def set_investigation(self, investigation_id: int | None) -> None:
        if investigation_id is None:
            self._current_investigation_id = None
            self.entity_table.setRowCount(0)
            self.extract_btn.setEnabled(False)
            return
        self.load_entities(investigation_id)

    def extract_for(self, investigation_id: int) -> None:
        for evidence in self._services.list_evidence(investigation_id):
            if evidence.id is not None:
                self._services.extract_entities(evidence.id)

    def load_entities(self, investigation_id: int) -> None:
        self._current_investigation_id = investigation_id
        self.extract_btn.setEnabled(True)
        filenames = {
            ev.id: ev.filename for ev in self._services.list_evidence(investigation_id)
        }
        counts: dict[tuple[str, str], int] = {}
        sources: dict[tuple[str, str], list[str]] = {}
        for ent in self._services.list_entities(investigation_id):
            if ent.label not in KEY_ENTITY_LABELS:
                continue
            key = (ent.text, type_for(ent.label))
            counts[key] = counts.get(key, 0) + 1
            filename = filenames.get(ent.evidence_id, "")
            names = sources.setdefault(key, [])
            if filename and filename not in names:
                names.append(filename)
        self.heading.setText(f"ENTITIES · {len(counts)}" if counts else "ENTITIES")
        self.entity_table.setRowCount(len(counts))
        for row, ((text, entity_type), count) in enumerate(counts.items()):
            type_item = QTableWidgetItem(entity_type)
            type_item.setForeground(QColor(TYPE_TEXT_COLORS[entity_type]))
            mentions_item = QTableWidgetItem(str(count))
            mentions_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            sources_text = ", ".join(sources[(text, entity_type)])
            self.entity_table.setItem(row, 0, QTableWidgetItem(text))
            self.entity_table.setItem(row, 1, type_item)
            self.entity_table.setItem(row, 2, mentions_item)
            self.entity_table.setItem(row, 3, QTableWidgetItem(sources_text))

    def _on_extract(self) -> None:
        if self._current_investigation_id is not None:
            self.extract_for(self._current_investigation_id)
            self.load_entities(self._current_investigation_id)
