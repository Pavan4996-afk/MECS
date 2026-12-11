from pathlib import Path

import mecs.app as app_mod
from mecs.domain.entities import Entity
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.repositories import SqlAlchemyEntityRepository
from mecs.ui.timeline_view import TimelineView


class FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 0.0, 0.0] for _ in texts]


def test_timeline_view_shows_dated_event(tmp_path: Path, qtbot):
    engine = create_db_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    entity_repo = SqlAlchemyEntityRepository(session)
    services = app_mod._services_on_session(session, embedder=FakeEmbedder())

    view = TimelineView(services)
    qtbot.addWidget(view)

    inv = services.create_investigation("Case 1")
    text = "The wire cleared on 6 June 2026 per the statement."
    f = tmp_path / "memo.txt"
    f.write_text(text, encoding="utf-8")
    ev = services.import_evidence(inv.id, f)
    entity_repo.add_many(
        [
            Entity(None, inv.id, ev.id, "6 June 2026", "DATE",
                   text.index("6 June 2026"), text.index("6 June 2026") + 11),
        ]
    )

    view.load_timeline(inv.id)
    assert view.timeline_table.rowCount() == 1
    assert view.timeline_table.item(0, 0).text() == "2026-06-06"
    assert view.timeline_table.item(0, 2).text() == "memo.txt"
    # The first event opens in the detail box: date, source, full sentence.
    detail = view.detail.toPlainText()
    assert "2026-06-06" in detail and "memo.txt" in detail
    assert "The wire cleared on 6 June 2026 per the statement." in detail


def test_context_returns_neighbouring_sentences():
    from mecs.ui.timeline_view import _context

    content = "First fact. The audit began on 3 March 2026. Then the money moved."
    assert _context(content, "The audit began on 3 March 2026.") == (
        "First fact.", "The audit began on 3 March 2026.", "Then the money moved."
    )
