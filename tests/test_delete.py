from __future__ import annotations

from pathlib import Path

import mecs.app as app_mod
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory


class FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 0.0, 0.0] for _ in texts]


def _services(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 'd.sqlite'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    return app_mod._services_on_session(session, embedder=FakeEmbedder())


def test_delete_evidence_removes_file_and_its_entities(tmp_path: Path):
    services = _services(tmp_path)
    inv = services.create_investigation("Case")
    a = tmp_path / "a.txt"
    a.write_text("Reyes met Okafor.", encoding="utf-8")
    b = tmp_path / "b.txt"
    b.write_text("Voss called Holm.", encoding="utf-8")
    ev_a = services.import_evidence(inv.id, a)
    services.import_evidence(inv.id, b)
    services.extract_entities(ev_a.id)
    assert len(services.list_evidence(inv.id)) == 2
    assert len(services.list_entities(inv.id)) >= 1

    services.delete_evidence(ev_a.id)

    remaining = services.list_evidence(inv.id)
    assert len(remaining) == 1
    assert remaining[0].filename == "b.txt"
    # entities that came from the deleted evidence are gone
    assert all(e.evidence_id != ev_a.id for e in services.list_entities(inv.id))


def test_delete_investigation_removes_everything(tmp_path: Path):
    services = _services(tmp_path)
    keep = services.create_investigation("Keep")
    drop = services.create_investigation("Drop")
    f = tmp_path / "m.txt"
    f.write_text("Reyes wired funds to Arden LLC.", encoding="utf-8")
    services.import_evidence(drop.id, f)
    services.extract_entities(services.list_evidence(drop.id)[0].id)
    services.discover_relationships(drop.id)
    assert services.list_evidence(drop.id)
    assert services.list_relationships(drop.id)

    services.delete_investigation(drop.id)

    names = [i.name for i in services.list_investigations()]
    assert names == ["Keep"]
    assert services.list_evidence(drop.id) == []
    assert services.list_entities(drop.id) == []
    assert services.list_relationships(drop.id) == []
    # unrelated case untouched
    assert services.list_investigations()[0].id == keep.id
