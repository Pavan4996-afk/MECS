from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from mecs.application.labels import KEY_ENTITY_LABELS, humanize, plural
from mecs.application.services import Services
from mecs.ui.entity_types import type_for
from mecs.ui.widgets import heading

_HEADER_INK = QColor("#7d8798")


class SearchView(QWidget):
    """Global search results, grouped by what matched: evidence, entities, relationships."""

    def __init__(self, services: Services) -> None:
        super().__init__()
        self._services = services

        self.summary = QLabel("Type a query in the search bar above.")
        self.summary.setObjectName("placeholder")
        self.results_list = QListWidget()
        self.results_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.results_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addWidget(heading("Search"))
        layout.addWidget(self.summary)
        layout.addWidget(self.results_list, stretch=1)

    def _add_section(self, title: str, entries: list[tuple[str, str]]) -> None:
        """Add a section header and its result rows. Entries are (text, tooltip)."""
        if not entries:
            return
        header = QListWidgetItem(f"{title} · {len(entries)}")
        header.setFlags(Qt.ItemFlag.NoItemFlags)
        header.setForeground(_HEADER_INK)
        font = header.font()
        font.setPixelSize(11)
        font.setWeight(QFont.Weight.DemiBold)
        header.setFont(font)
        self.results_list.addItem(header)
        for text, tooltip in entries:
            item = QListWidgetItem(text)
            if tooltip:
                item.setToolTip(tooltip)
            self.results_list.addItem(item)

    def run_search(
        self, query: str, investigation_id: int | None = None, scope: str = ""
    ) -> None:
        """``scope`` names the case being searched ("" = all cases), so the
        summary always says where the results come from."""
        self.results_list.clear()
        results = self._services.search(query, investigation_id)

        evidence_entries = [
            (f"{ev.filename} — {' '.join(ev.content[:160].split())}", ev.content[:400])
            for ev in results.evidence
        ]
        entity_entries = list(
            dict.fromkeys(
                (f"{entity.text} — {type_for(entity.label)}", "")
                for entity in results.entities
                if entity.label in KEY_ENTITY_LABELS
            )
        )
        relationship_entries = list(
            dict.fromkeys(
                (f"{rel.subject} → {humanize(rel.relation)} → {rel.object}", "")
                for rel in results.relationships
            )
        )

        self._add_section("Evidence", evidence_entries)
        self._add_section("Entities", entity_entries)
        self._add_section("Relationships", relationship_entries)

        total = len(evidence_entries) + len(entity_entries) + len(relationship_entries)
        q = query.strip()
        where = f"in {scope}" if scope else "across all cases"
        if not q:
            self.summary.setText("Type a query in the search bar above.")
        elif total == 0:
            self.summary.setText(f"No results for “{q}” {where}.")
        else:
            self.summary.setText(f"{plural(total, 'result')} for “{q}” {where}.")
