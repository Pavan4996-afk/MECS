from __future__ import annotations

import html
from collections import Counter

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from mecs.application.labels import humanize, humanize_upper, plural
from mecs.application.services import Services
from mecs.ml.conclusion import (
    CaseConclusion,
    ConclusionStatus,
    Finding,
    PersonAssessment,
)
from mecs.ui.widgets import heading, mark_primary

_UNBOUNDED = 16777215  # Qt's QWIDGETSIZE_MAX


_LABEL = 'style="margin:16px 0 0 0; color:#666666; letter-spacing:2px;"'


def _why_lines(prime: PersonAssessment) -> list[str]:
    """One plain-English line per signal, aggregated from the findings."""
    by_signal: dict[str, list[Finding]] = {}
    for f in prime.findings:
        by_signal.setdefault(f.signal, []).append(f)
    lines: list[str] = []
    incriminating = by_signal.get("incriminating_language", [])
    if incriminating:
        terms: Counter[str] = Counter()
        for f in incriminating:
            terms.update(t.strip() for t in f.detail.split(":", 1)[-1].split(","))
        top = ", ".join(t for t, _ in terms.most_common(8) if t)
        lines.append(
            f"Named in {plural(len(incriminating), 'incriminating sentence')}"
            f" — words such as {top}."
        )
    for f in by_signal.get("corroboration", []):
        lines.append(f"{f.detail} — the account holds up across independent sources.")
    flows = [f.detail.removeprefix("Party to a transaction with ") for f in
             by_signal.get("financial_flow", [])]
    if flows:
        lines.append("Money moved between them and " + ", ".join(dict.fromkeys(flows)) + ".")
    if by_signal.get("network_centrality"):
        lines.append("Sits at the centre of the network, connecting otherwise separate groups.")
    for f in by_signal.get("timeline_presence", []):
        lines.append(f"{f.detail.replace('Present in', 'Appears in')} on the case timeline.")
    return lines


def _key_evidence(prime: PersonAssessment, limit: int = 3) -> list[tuple[str, str]]:
    """The strongest quotes, at most one per evidence file: (file, quote)."""
    out: list[tuple[str, str]] = []
    files: set[str] = set()
    for f in prime.findings:
        if f.signal != "incriminating_language" or ": " not in f.source:
            continue
        filename, quote = f.source.split(": ", 1)
        if filename in files:
            continue
        files.add(filename)
        out.append((filename, quote))
        if len(out) == limit:
            break
    return out


def _top_signal(person: PersonAssessment) -> str:
    """The signal that contributed the most points in total (22 sentences at
    3 points beat one 6-point corroboration finding)."""
    totals: dict[str, float] = {}
    for f in person.findings:
        totals[f.signal] = totals.get(f.signal, 0.0) + f.points
    return max(totals, key=lambda s: (totals[s], s))


def _verdict_html(conclusion: CaseConclusion, details: bool) -> str:
    rationale = html.escape(conclusion.rationale)
    if conclusion.status is ConclusionStatus.PRIME_SUSPECT and conclusion.prime:
        prime = conclusion.prime
        lines = [
            '<p style="margin:0; color:#666666; letter-spacing:2px;">PRIME SUSPECT</p>',
            f'<p style="margin:4px 0 0 0; font-size:20px; letter-spacing:2px;'
            f' color:#ffffff; font-weight:700;">{html.escape(prime.name.upper())}</p>',
            f'<p style="margin:10px 0 0 0; color:#666666; letter-spacing:1px;">'
            f'CONFIDENCE <span style="color:#ffffff; font-weight:700;">'
            f"{prime.score:.0f}%</span>"
            f' &nbsp;·&nbsp; LEAD <span style="color:#e2e8f0;">+{conclusion.margin:.0f}'
            "</span>"
            f' &nbsp;·&nbsp; FINDINGS <span style="color:#e2e8f0;">{len(prime.findings)}'
            "</span></p>",
            f'<p style="margin:10px 0 0 0; color:#a3a3a3;">{rationale}</p>',
        ]
        why = _why_lines(prime)
        if why:
            lines.append(f"<p {_LABEL}>WHY</p>")
            lines += [
                f'<p style="margin:6px 0 0 0; color:#e2e8f0;">—&nbsp; {html.escape(w)}</p>'
                for w in why
            ]
        quotes = _key_evidence(prime)
        if quotes:
            lines.append(f"<p {_LABEL}>KEY EVIDENCE</p>")
            lines += [
                f'<p style="margin:6px 0 0 0; color:#ffffff;">{html.escape(q)}'
                f' <span style="color:#666666;">— {html.escape(fn)}</span></p>'
                for fn, q in quotes
            ]
        if details:
            lines.append(f"<p {_LABEL}>ALL FINDINGS</p>")
            for i, f in enumerate(prime.findings, 1):
                lines.append(
                    f'<p style="margin:10px 0 0 0;">'
                    f'<span style="color:#e2e8f0; font-weight:600;">{i:02d}</span> '
                    f'<span style="color:#666666; letter-spacing:1px;">'
                    f"[{html.escape(humanize_upper(f.signal))}]</span> "
                    f"{html.escape(f.detail)}<br/>"
                    f'<span style="color:#666666;">{html.escape(f.source)}</span></p>'
                )
        return "".join(lines)
    return (
        '<p style="margin:0; letter-spacing:2px; color:#666666;">'
        "NO PERSONS EXTRACTED</p>"
        f'<p style="margin:8px 0 0 0; color:#a3a3a3;">{rationale}</p>'
    )


def _findings_html(person: PersonAssessment) -> str:
    lines = [
        f'<p style="margin:0;"><span style="color:#ffffff; font-weight:700;">'
        f"{html.escape(person.name)}</span>"
        f' <span style="color:#666666;">CONFIDENCE {person.score:.0f}%</span></p>'
    ]
    if not person.findings:
        lines.append('<p style="margin:8px 0 0 0; color:#666666;">No findings.</p>')
    for f in person.findings:
        lines.append(
            f'<p style="margin:10px 0 0 0;">'
            f'<span style="color:#666666; letter-spacing:1px;">'
            f"[{html.escape(humanize(f.signal))}]</span> "
            f'<span style="color:#a3a3a3;">{html.escape(f.detail)}</span><br/>'
            f'<span style="color:#666666;">{html.escape(f.source)}</span></p>'
        )
    return "".join(lines)


class ConclusionView(QWidget):
    """The case's final output: an evidence-cited prime-suspect determination."""

    def __init__(self, services: Services) -> None:
        super().__init__()
        self._services = services
        self._investigation_id: int | None = None
        self._conclusion: CaseConclusion | None = None

        self.focus_box = QLineEdit()
        self.focus_box.setPlaceholderText("FOCUS (OPTIONAL) — E.G. ESCROW FUNDS")
        self.analyze_btn = mark_primary(QPushButton("ANALYZE CASE"))
        self.analyze_btn.setEnabled(False)
        self.analyze_btn.clicked.connect(self.analyze)

        self.details_btn = QPushButton("SHOW DETAILS")
        self.details_btn.setCheckable(True)
        self.details_btn.toggled.connect(self._on_details_toggled)

        self.verdict = QTextEdit()
        self.verdict.setReadOnly(True)
        self.verdict.setObjectName("inspector")
        self.verdict.setPlaceholderText(
            "ANALYZE CASE weighs every person against the evidence and renders "
            "a determination — every finding cites its source."
        )

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Rank", "Person", "Confidence", "Findings", "Top signal"]
        )
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        header = self.table.horizontalHeader()
        if header is not None:
            # Headers sit over their column's text, like every other table.
            header.setDefaultAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            )
            for col in (0, 2, 3, 4):
                header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
            header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        vertical = self.table.verticalHeader()
        if vertical is not None:
            vertical.setVisible(False)  # the RANK column already numbers the rows
        self.table.itemSelectionChanged.connect(self._on_person_selected)

        self.detail = QTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setObjectName("inspector")
        self.detail.setPlaceholderText("Select a person of interest to see their findings.")
        self._detail_heading = heading("Findings")

        top = QHBoxLayout()
        top.addWidget(heading("Case conclusion"))
        top.addStretch(1)
        top.addWidget(self.focus_box, stretch=1)
        top.addWidget(self.analyze_btn)
        top.addWidget(self.details_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addLayout(top)
        layout.addWidget(self.verdict, stretch=3)
        layout.addWidget(heading("Persons of interest"))
        layout.addWidget(self.table, stretch=2)
        layout.addWidget(self._detail_heading)
        layout.addWidget(self.detail, stretch=2)
        # Takes the leftover space only while details are hidden, so the compact
        # view sits at the top instead of stretching empty boxes down the page.
        layout.addStretch(0)
        self._layout = layout
        self._apply_details_visibility()

    def set_investigation(self, investigation_id: int | None) -> None:
        self._investigation_id = investigation_id
        self._conclusion = None
        self.verdict.clear()
        self.table.setRowCount(0)
        self.detail.clear()
        self.analyze_btn.setEnabled(investigation_id is not None)

    def analyze(self) -> None:
        if self._investigation_id is None:
            return
        conclusion = self._services.conclude_case(
            self._investigation_id, self.focus_box.text().strip()
        )
        self._conclusion = conclusion
        self.verdict.setHtml(_verdict_html(conclusion, self.details_visible))
        self.table.setRowCount(len(conclusion.ranked))
        for row, person in enumerate(conclusion.ranked):
            top_signal = humanize(_top_signal(person)) if person.findings else "—"
            for col, value in enumerate(
                [
                    str(row + 1),
                    person.name,
                    f"{person.score:.0f}%",
                    str(len(person.findings)),
                    top_signal,
                ]
            ):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, col, item)
        self._apply_details_visibility()

    def _table_fit_height(self) -> int:
        header = self.table.horizontalHeader()
        rows = sum(self.table.rowHeight(r) for r in range(self.table.rowCount()))
        head = header.height() if header is not None else 0
        return head + max(rows, 30) + 2 * self.table.frameWidth() + 2

    def _on_person_selected(self) -> None:
        if self._conclusion is None:
            return
        row = self.table.currentRow()
        if 0 <= row < len(self._conclusion.ranked):
            self.detail.setHtml(_findings_html(self._conclusion.ranked[row]))

    @property
    def details_visible(self) -> bool:
        return self.details_btn.isChecked()

    def _on_details_toggled(self, checked: bool) -> None:
        self.details_btn.setText("HIDE DETAILS" if checked else "SHOW DETAILS")
        self._apply_details_visibility()
        if self._conclusion is not None:
            self.verdict.setHtml(_verdict_html(self._conclusion, checked))
            self._apply_details_visibility()

    def _verdict_fit_height(self) -> int:
        """Height that shows the whole verdict, capped so the table stays visible."""
        doc = self.verdict.document()
        if doc is None or doc.isEmpty():
            return 120
        viewport = self.verdict.viewport()
        doc.setTextWidth(max(viewport.width() if viewport is not None else 0, 200))
        return min(int(doc.size().height()) + 2 * self.verdict.frameWidth() + 28, 600)

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._apply_details_visibility()  # text rewraps: refit the verdict box

    def _apply_details_visibility(self) -> None:
        show = self.details_visible
        # Collapsed, every box is exactly as tall as its content: no empty bands.
        fit = self._verdict_fit_height()
        self.verdict.setMaximumHeight(_UNBOUNDED if show else fit)
        # Never squeezed below its text (scrollbar + clipped evidence) when collapsed.
        self.verdict.setMinimumHeight(0 if show else min(fit, 440))
        # The table is always exactly as tall as its rows; spare space goes to
        # the verdict and findings text instead of an empty band under the rows.
        self.table.setMaximumHeight(self._table_fit_height())
        self._layout.setStretch(self._layout.count() - 1, 0 if show else 1)
        self.detail.setVisible(show)
        self._detail_heading.setVisible(show)
