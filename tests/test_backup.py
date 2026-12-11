from __future__ import annotations

import json
from pathlib import Path

import mecs.app as app_mod
from mecs.application.archive import ARCHIVE_VERSION, build_archive
from mecs.domain.entities import (
    Entity,
    Evidence,
    EvidenceType,
    Investigation,
    Relationship,
    RelationshipEvidence,
)
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.repositories import (
    SqlAlchemyEntityRepository,
    SqlAlchemyRelationshipRepository,
)


class FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 0.0, 0.0] for _ in texts]


def _session(db_path: Path):
    engine = create_db_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(engine)
    return make_session_factory(engine)()


def test_build_archive_is_pure_and_versioned():
    inv = Investigation(id=1, name="Case", description="d", created_at=None)  # type: ignore[arg-type]
    ev = Evidence(1, 1, "a.txt", EvidenceType.TXT, "Reyes paid Arden", "sha", None)  # type: ignore[arg-type]
    entities = {1: [Entity(1, 1, 1, "Reyes", "PERSON", 0, 5)]}
    rels = [
        Relationship(
            1, 1, "Reyes", "transacted_with", "Arden", 0.9,
            [RelationshipEvidence("rule", 0.8, "trigger")],
        )
    ]
    arc = build_archive(inv, [ev], entities, rels)
    assert arc["version"] == ARCHIVE_VERSION
    assert arc["investigation"]["name"] == "Case"
    assert arc["evidence"][0]["entities"][0]["text"] == "Reyes"
    assert arc["relationships"][0]["relation"] == "transacted_with"
    # fully JSON-serialisable
    json.dumps(arc)


def test_export_import_roundtrip(tmp_path: Path):
    session = _session(tmp_path / "src.sqlite")
    services = app_mod._services_on_session(session, embedder=FakeEmbedder())
    entity_repo = SqlAlchemyEntityRepository(session)
    rel_repo = SqlAlchemyRelationshipRepository(session)

    inv = services.create_investigation("Operation Driftwood", "wire fraud")
    f = tmp_path / "memo.txt"
    f.write_text("Reyes wired funds to Arden LLC.", encoding="utf-8")
    ev = services.import_evidence(inv.id, f)
    entity_repo.add_many(
        [
            Entity(None, inv.id, ev.id, "Reyes", "PERSON", 0, 5),
            Entity(None, inv.id, ev.id, "Arden LLC", "ORG", 21, 30),
        ]
    )
    rel_repo.replace_for_investigation(
        inv.id,
        [
            Relationship(
                None, inv.id, "Reyes", "transacted_with", "Arden LLC", 0.91,
                [RelationshipEvidence("rule", 0.8, "trigger 'wired'")],
            )
        ],
    )

    archive = services.export_investigation(inv.id)

    # import into a fresh database
    session2 = _session(tmp_path / "dst.sqlite")
    services2 = app_mod._services_on_session(session2, embedder=FakeEmbedder())
    restored = services2.import_investigation_archive(archive)

    assert restored.id is not None
    assert restored.name == "Operation Driftwood"
    ev2 = services2.list_evidence(restored.id)
    assert len(ev2) == 1
    assert ev2[0].filename == "memo.txt"
    assert ev2[0].content == "Reyes wired funds to Arden LLC."
    assert ev2[0].evidence_type is EvidenceType.TXT

    ents2 = services2.list_entities(restored.id)
    assert {e.text for e in ents2} == {"Reyes", "Arden LLC"}
    # entities are re-linked to the NEW evidence id
    assert all(e.evidence_id == ev2[0].id for e in ents2)

    rels2 = services2.list_relationships(restored.id)
    assert len(rels2) == 1
    assert rels2[0].subject == "Reyes"
    assert rels2[0].relation == "transacted_with"
    assert rels2[0].object == "Arden LLC"
    assert rels2[0].evidence[0].algorithm == "rule"


def test_export_import_via_files(tmp_path: Path):
    session = _session(tmp_path / "a.sqlite")
    services = app_mod._services_on_session(session, embedder=FakeEmbedder())
    inv = services.create_investigation("File Case")
    f = tmp_path / "n.txt"
    f.write_text("hello", encoding="utf-8")
    services.import_evidence(inv.id, f)

    archive = services.export_investigation(inv.id)
    out = tmp_path / "case.mecs.json"
    out.write_text(json.dumps(archive), encoding="utf-8")

    session2 = _session(tmp_path / "b.sqlite")
    services2 = app_mod._services_on_session(session2, embedder=FakeEmbedder())
    loaded = json.loads(out.read_text(encoding="utf-8"))
    restored = services2.import_investigation_archive(loaded)
    assert restored.name == "File Case"
    assert services2.list_evidence(restored.id)[0].content == "hello"
