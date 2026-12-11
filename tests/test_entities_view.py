from pathlib import Path

import mecs.app as app_mod
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.ui.entities_view import EntitiesView


def _services(tmp_path: Path) -> app_mod.Services:
    engine = create_db_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    return app_mod._services_on_session(session)


def test_entities_view_shows_extracted_entities(tmp_path: Path, qtbot):
    services = _services(tmp_path)
    view = EntitiesView(services)
    qtbot.addWidget(view)

    inv = services.create_investigation("Case 1")
    f = tmp_path / "memo.txt"
    f.write_text("Reyes signed for Vantage Holdings in Lisbon.", encoding="utf-8")
    services.import_evidence(inv.id, f)

    view.extract_for(inv.id)
    view.load_entities(inv.id)

    assert view.entity_table.rowCount() >= 1
    cells = [
        view.entity_table.item(r, 0).text()
        for r in range(view.entity_table.rowCount())
    ]
    assert any("Vantage" in c for c in cells)


def test_entities_view_lists_only_people_orgs_places_and_money(tmp_path: Path, qtbot):
    services = _services(tmp_path)
    view = EntitiesView(services)
    qtbot.addWidget(view)
    inv = services.create_investigation("Case 1")
    f = tmp_path / "memo.txt"
    f.write_text(
        "On 3 March 2026, Daniel Kessler of Vantage Holdings wired 180,000 pounds "
        "to Lisbon twice, monthly.",
        encoding="utf-8",
    )
    services.import_evidence(inv.id, f)
    view.extract_for(inv.id)
    view.load_entities(inv.id)
    types = {view.entity_table.item(r, 1).text() for r in range(view.entity_table.rowCount())}
    assert types <= {"person", "organization", "place", "money"}
    assert "person" in types
