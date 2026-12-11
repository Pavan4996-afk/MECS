from pathlib import Path

import mecs.app as app_mod
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.ui.evidence_view import EvidenceView


def _services(tmp_path: Path) -> app_mod.Services:
    engine = create_db_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    return app_mod._services_on_session(session)


def test_evidence_view_lists_imported_evidence(tmp_path: Path, qtbot):
    services = _services(tmp_path)
    view = EvidenceView(services)
    qtbot.addWidget(view)

    inv = services.create_investigation("Case 1")
    assert inv.id is not None

    f = tmp_path / "n.txt"
    f.write_text("Reyes employed_by Vantage", encoding="utf-8")
    services.import_evidence(inv.id, f)
    view.set_investigation(inv.id)
    assert view.evidence_list.count() == 1
    assert "n.txt" in view.evidence_list.item(0).text()
    assert view.import_btn.isEnabled()


def test_evidence_view_clears_without_a_case(tmp_path: Path, qtbot):
    services = _services(tmp_path)
    view = EvidenceView(services)
    qtbot.addWidget(view)

    inv = services.create_investigation("Case 1")
    f = tmp_path / "n.txt"
    f.write_text("Reyes employed_by Vantage", encoding="utf-8")
    services.import_evidence(inv.id, f)
    view.set_investigation(inv.id)

    view.set_investigation(None)
    assert view.evidence_list.count() == 0
    assert not view.import_btn.isEnabled()
