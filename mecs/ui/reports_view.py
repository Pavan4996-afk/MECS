from __future__ import annotations

import hashlib
from pathlib import Path

from PyQt6.QtGui import QColor, QTextTable
from PyQt6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from mecs.application.services import Services
from mecs.infrastructure.reports import ReportFormat, extension_for, render
from mecs.ui.widgets import caption, heading, mark_primary, styled_combo


def _theme_document_tables(document) -> None:
    """Restyle markdown-rendered tables to the dark theme.

    Qt draws markdown table borders from the table *format*, which CSS can't
    override — the default is a bright 1px border that clashes with the console.
    We replace it with a hairline border, header/body cell padding, and no
    inter-cell gaps so the preview matches what the exporters produce.
    """
    root = document.rootFrame()
    if root is None:
        return
    hairline = QColor("#222222")
    for frame in root.childFrames():
        if isinstance(frame, QTextTable):
            fmt = frame.format()
            fmt.setBorder(1)
            fmt.setBorderBrush(hairline)
            fmt.setBorderStyle(fmt.BorderStyle.BorderStyle_Solid)
            fmt.setCellSpacing(0)
            fmt.setCellPadding(6)
            frame.setFormat(fmt)


class ReportsView(QWidget):
    """Live preview of the case report, with export in the format you need."""

    def __init__(self, services: Services) -> None:
        super().__init__()
        self._services = services
        self._current_investigation_id: int | None = None
        self._current_investigation_name: str = ""

        self.format_combo = styled_combo()
        for fmt in ReportFormat:
            self.format_combo.addItem(fmt.label, fmt)
        self.format_combo.setMinimumWidth(170)

        self.generate_button = mark_primary(QPushButton("GENERATE REPORT…"))
        self.generate_button.setEnabled(False)
        self.generate_button.clicked.connect(self._on_generate_clicked)

        self.status = QLabel("")
        self.status.setObjectName("placeholder")

        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setObjectName("reportPreview")
        self.preview.setPlaceholderText("Select a case to preview its report.")
        document = self.preview.document()
        assert document is not None
        document.setDefaultStyleSheet(
            "h1 { color: #ffffff; font-size: 18px; letter-spacing: 2px; } "
            "h2 { color: #e2e8f0; font-size: 13px; letter-spacing: 2px; } "
            "table { border-color: #222222; background-color: #0a0a0a; "
            "border-collapse: collapse; } "
            "th { background-color: #050505; color: #666666; "
            "border-color: #222222; padding: 5px 9px; } "
            "td { color: #d4d4d4; border-color: #222222; padding: 5px 9px; } "
            "p, li { color: #d4d4d4; line-height: 1.5; } "
            "code { background-color: #000000; color: #e2e8f0; } "
            "em { color: #666666; }"
        )

        header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(heading("Reports"))
        header.addStretch(1)
        header.addWidget(self.format_combo)
        header.addWidget(self.generate_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addLayout(header)
        layout.addWidget(
            caption(
                "The full case report — evidence, entities, relationships with their "
                "reasoning, and the timeline. What you see is what exports."
            )
        )
        layout.addWidget(self.preview, stretch=1)
        layout.addWidget(self.status)

    def set_investigation(self, investigation_id: int | None) -> None:
        if investigation_id is None:
            self._current_investigation_id = None
            self._current_investigation_name = ""
            self.generate_button.setEnabled(False)
            self.preview.clear()
            self.status.setText("")
            return
        self._current_investigation_id = investigation_id
        for inv in self._services.list_investigations():
            if inv.id == investigation_id:
                self._current_investigation_name = inv.name
                break
        self.generate_button.setEnabled(True)
        self.status.setText("")
        self.refresh_preview()

    def refresh_preview(self) -> None:
        if self._current_investigation_id is None:
            return
        data = self._services.build_report_data(self._current_investigation_id)
        rendered = render(data, ReportFormat.MARKDOWN)
        if isinstance(rendered, str):
            self.preview.setMarkdown(rendered)
            document = self.preview.document()
            if document is not None:
                _theme_document_tables(document)

    def generate(self, investigation_id: int, fmt: ReportFormat, path: Path) -> Path:
        """Build the report and write it to ``path``. Returns the path written."""
        data = self._services.build_report_data(investigation_id)
        rendered = render(data, fmt)
        path = Path(path)
        if isinstance(rendered, bytes):
            path.write_bytes(rendered)
        else:
            path.write_text(rendered, encoding="utf-8")
        self._services.audit.record(
            "export_report",
            investigation_id=investigation_id,
            format=fmt.value,
            path=str(path),
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        )
        return path

    def _selected_format(self) -> ReportFormat:
        return self.format_combo.currentData()

    def _on_generate_clicked(self) -> None:
        if self._current_investigation_id is None:
            self.status.setText("Select a case first.")
            return
        fmt = self._selected_format()
        name = self._current_investigation_name or "case"
        suggested = f"{name.replace(' ', '_')}{extension_for(fmt)}"
        path_str, _ = QFileDialog.getSaveFileName(self, "Save report", suggested)
        if not path_str:
            return
        written = self.generate(self._current_investigation_id, fmt, Path(path_str))
        self.status.setText(f"Saved {written.name}")
