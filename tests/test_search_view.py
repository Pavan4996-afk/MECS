from pathlib import Path

import mecs.app as app_mod
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.ui.main_window import MainWindow
from mecs.ui.search_view import SearchView


class FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 0.0, 0.0] for _ in texts]


def _services(tmp_path: Path) -> app_mod.Services:
    engine = create_db_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    return app_mod._services_on_session(session, embedder=FakeEmbedder())


def test_search_view_lists_matches(tmp_path: Path, qtbot):
    services = _services(tmp_path)
    inv = services.create_investigation("Case 1")
    f = tmp_path / "memo.txt"
    f.write_text("Reyes wired funds to Vantage Holdings.", encoding="utf-8")
    services.import_evidence(inv.id, f)

    view = SearchView(services)
    qtbot.addWidget(view)
    view.run_search("vantage")
    assert view.results_list.count() >= 1
    assert "1 result for" in view.summary.text()

    view.run_search("zzz-no-match")
    assert view.results_list.count() == 0
    assert "No results" in view.summary.text()


def test_topbar_search_switches_to_results_page(tmp_path: Path, qtbot):
    services = _services(tmp_path)
    inv = services.create_investigation("Case 1")
    f = tmp_path / "memo.txt"
    f.write_text("Reyes wired funds to Vantage Holdings.", encoding="utf-8")
    services.import_evidence(inv.id, f)

    window = MainWindow(services)
    qtbot.addWidget(window)
    window.search_box.setText("vantage")
    window._on_search()
    assert window.workspace.currentIndex() == window._search_index
    assert window.search_view.results_list.count() >= 1


def test_search_shows_reconciled_entities_not_surname_ghosts(tmp_path: Path, qtbot):
    services = _services(tmp_path)
    inv = services.create_investigation("Case 1")
    f = tmp_path / "memo.txt"
    f.write_text(
        "Daniel Kessler, a director at Arden Holdings, wired the money. "
        "Kessler concealed the transfer.",
        encoding="utf-8",
    )
    ev = services.import_evidence(inv.id, f)
    services.extract_entities(ev.id)
    results = services.search("Kessler", inv.id)
    assert {e.text for e in results.entities} == {"Daniel Kessler"}
