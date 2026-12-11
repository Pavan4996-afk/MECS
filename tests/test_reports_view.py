from __future__ import annotations

from pathlib import Path

import mecs.app as app_mod
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.reports import ReportFormat
from mecs.ui.reports_view import ReportsView


class FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 0.0, 0.0] for _ in texts]


def _services(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 'r.sqlite'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    return app_mod._services_on_session(session, embedder=FakeEmbedder())


def test_reports_view_generates_file(tmp_path: Path, qtbot):
    services = _services(tmp_path)
    inv = services.create_investigation("Case Report", "for the file")
    f = tmp_path / "memo.txt"
    f.write_text("Reyes wired funds to Arden LLC.", encoding="utf-8")
    services.import_evidence(inv.id, f)

    view = ReportsView(services)
    qtbot.addWidget(view)

    out = tmp_path / "report.md"
    view.generate(inv.id, ReportFormat.MARKDOWN, out)
    assert out.exists()
    assert "Case Report" in out.read_text(encoding="utf-8")


def test_reports_view_generates_pdf_bytes(tmp_path: Path, qtbot):
    services = _services(tmp_path)
    inv = services.create_investigation("PDF Case")
    view = ReportsView(services)
    qtbot.addWidget(view)

    out = tmp_path / "report.pdf"
    view.generate(inv.id, ReportFormat.PDF, out)
    assert out.exists()
    assert out.read_bytes().startswith(b"%PDF")


def test_reports_view_lists_formats(tmp_path: Path, qtbot):
    services = _services(tmp_path)
    view = ReportsView(services)
    qtbot.addWidget(view)
    assert view.format_combo.count() == len(list(ReportFormat))
