from __future__ import annotations

import html
import re

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from mecs.application.dates import display_date
from mecs.application.services import Services
from mecs.domain.entities import TimelineEvent
from mecs.ui.widgets import caption, heading

_SENTENCE = re.compile(r"[^.!?\n]*[.!?]|[^.!?\n]+")


def _context(content: str, snippet: str) -> tuple[str, str, str]:
    """(sentence before, the event's full sentence, sentence after) from the
    evidence text, so the detail box reads as a passage, not a fragment.
    Falls back to the snippet alone when it can't be located."""
    sentences = [m.group().strip() for m in _SENTENCE.finditer(content)]
    sentences = [" ".join(s.split()) for s in sentences if s.strip()]
    key = snippet.rstrip("…").strip()[:60]
    for i, sentence in enumerate(sentences):
        if key and key in sentence:
            before = sentences[i - 1] if i > 0 else ""
            after = sentences[i + 1] if i + 1 < len(sentences) else ""
            return before, sentence, after
    return "", snippet, ""


def _detail_html(event: TimelineEvent, content: str) -> str:
    when = html.escape(display_date(event.date_text, event.date_value))
    before, sentence, after = _context(content, event.snippet)
    parts = [
        f'<p style="margin:0; font-size:16px; letter-spacing:2px; color:#ffffff;'
        f' font-weight:700;">{when}</p>',
        f'<p style="margin:6px 0 0 0; color:#666666; letter-spacing:1px;">'
        f"SOURCE <span style=\"color:#e2e8f0;\">{html.escape(event.evidence_filename)}"
        "</span></p>",
        '<p style="margin:16px 0 0 0; color:#666666; letter-spacing:1px;">WHAT HAPPENED</p>',
        f'<p style="margin:6px 0 0 0; color:#ffffff; font-size:14px;">'
        f"{html.escape(sentence)}</p>",
    ]
    if before or after:
        parts.append(
            '<p style="margin:16px 0 0 0; color:#666666; letter-spacing:1px;">'
            "IN CONTEXT</p>"
        )
        passage = " ".join(
            filter(
                None,
                [
                    html.escape(before),
                    f'<span style="color:#ffffff;">{html.escape(sentence)}</span>',
                    html.escape(after),
                ],
            )
        )
        parts.append(f'<p style="margin:6px 0 0 0; color:#a3a3a3;">{passage}</p>')
    return "".join(parts)


class TimelineView(QWidget):
    """Dated events reconstructed from the evidence, in chronological order.
    Selecting an event opens it in full in the box below the table."""

    def __init__(self, services: Services) -> None:
        super().__init__()
        self._services = services
        self._events: list[TimelineEvent] = []
        self._contents: dict[int | None, str] = {}

        self.timeline_table = QTableWidget(0, 3)
        self.timeline_table.setHorizontalHeaderLabels(["Date", "Event", "Source"])
        self.timeline_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.timeline_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.timeline_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        v_header = self.timeline_table.verticalHeader()
        assert v_header is not None
        v_header.setVisible(False)
        h_header = self.timeline_table.horizontalHeader()
        assert h_header is not None
        h_header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        h_header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        h_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        h_header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.timeline_table.currentCellChanged.connect(self._on_event_selected)

        self.detail = QTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setObjectName("inspector")
        self.detail.setPlaceholderText("Select an event to read it in full.")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        self.heading = heading("Timeline")
        layout.addWidget(self.heading)
        layout.addWidget(
            caption("Dated events reconstructed from the evidence, in chronological order.")
        )
        layout.addWidget(self.timeline_table, stretch=3)
        layout.addWidget(heading("Event details"))
        layout.addWidget(self.detail, stretch=2)

    def set_investigation(self, investigation_id: int | None) -> None:
        if investigation_id is None:
            self._events = []
            self.timeline_table.setRowCount(0)
            self.detail.clear()
            return
        self.load_timeline(investigation_id)

    def load_timeline(self, investigation_id: int) -> None:
        self._events = self._services.build_timeline(investigation_id)
        self._contents = {
            ev.id: ev.content for ev in self._services.list_evidence(investigation_id)
        }
        count = len(self._events)
        self.heading.setText(f"TIMELINE · {count} EVENTS" if count else "TIMELINE")
        self.detail.clear()
        self.timeline_table.setRowCount(count)
        for row, event in enumerate(self._events):
            when = display_date(event.date_text, event.date_value)
            self.timeline_table.setItem(row, 0, QTableWidgetItem(when))
            event_item = QTableWidgetItem(event.snippet)
            event_item.setToolTip(event.snippet)
            self.timeline_table.setItem(row, 1, event_item)
            self.timeline_table.setItem(row, 2, QTableWidgetItem(event.evidence_filename))
        if count:
            self.timeline_table.selectRow(0)  # open on the first event

    def _on_event_selected(self, row: int, *_: int) -> None:
        if 0 <= row < len(self._events):
            event = self._events[row]
            self.detail.setHtml(
                _detail_html(event, self._contents.get(event.evidence_id, ""))
            )
