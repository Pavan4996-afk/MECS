from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from mecs.application.archive import ARCHIVE_VERSION, build_archive
from mecs.application.audit import AuditLogger, NullAuditLogger
from mecs.application.dates import parse_date
from mecs.application.entity_resolution import (
    propagate,
    reconcile,
    reconcile_by_evidence,
)
from mecs.application.importers import ImporterRegistry
from mecs.application.ports import (
    EntityExtractor,
    EntityRepository,
    EvidenceRepository,
    InvestigationRepository,
    RelationshipRepository,
)
from mecs.domain.entities import (
    Entity,
    Evidence,
    EvidenceType,
    Investigation,
    Relationship,
    RelationshipEvidence,
    ReportData,
    SearchResults,
    TimelineEvent,
)
from mecs.ml.conclusion import CaseConclusion, ConclusionEngine
from mecs.ml.engine import RelationshipEngine


class CreateInvestigation:
    def __init__(self, repo: InvestigationRepository) -> None:
        self._repo = repo

    def __call__(self, name: str, description: str = "") -> Investigation:
        return self._repo.add(name, description)


class ListInvestigations:
    def __init__(self, repo: InvestigationRepository) -> None:
        self._repo = repo

    def __call__(self) -> list[Investigation]:
        return self._repo.list()


# 50 MB: far above any real document, small enough that a hostile file cannot
# exhaust memory. Checked before the file is read.
MAX_EVIDENCE_BYTES = 50 * 1024 * 1024


class ImportEvidence:
    def __init__(
        self,
        evidence_repo: EvidenceRepository,
        registry: ImporterRegistry,
        audit: AuditLogger | None = None,
        investigation_repo: InvestigationRepository | None = None,
    ) -> None:
        self._repo = evidence_repo
        self._registry = registry
        self._audit = audit or NullAuditLogger()
        self._investigation_repo = investigation_repo

    def __call__(self, investigation_id: int, path: Path) -> Evidence:
        if (
            self._investigation_repo is not None
            and self._investigation_repo.get(investigation_id) is None
        ):
            raise ValueError(f"case not found: {investigation_id}")
        size = path.stat().st_size
        if size > MAX_EVIDENCE_BYTES:
            raise ValueError(
                f"{path.name} is too large to import ({size / (1024 * 1024):.0f} MB; "
                f"the limit is {MAX_EVIDENCE_BYTES // (1024 * 1024)} MB)"
            )
        sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        for existing in self._repo.list_for(investigation_id):
            if existing.sha256 == sha256:
                # A copy is not independent corroboration — counting it would
                # inflate the verdict (3 copies of one memo raised it 56 → 94).
                raise ValueError(
                    f"{path.name} is already imported in this case "
                    f"(identical to {existing.filename})"
                )
        evidence_type, content = self._registry.extract(path)
        if not content.strip():
            raise ValueError(f"{path.name} has no readable text")
        evidence = self._repo.add(investigation_id, path.name, evidence_type, content, sha256)
        self._audit.record(
            "import_evidence",
            investigation_id=investigation_id,
            evidence_id=evidence.id,
            filename=evidence.filename,
            evidence_type=evidence_type.value,
            sha256=sha256,
        )
        return evidence


class ListEvidence:
    def __init__(self, evidence_repo: EvidenceRepository) -> None:
        self._repo = evidence_repo

    def __call__(self, investigation_id: int) -> list[Evidence]:
        return self._repo.list_for(investigation_id)


class DeleteEvidence:
    """Remove one evidence file and the entities extracted from it.

    Relationships are derived from all of a case's evidence, so when the case
    has any they are recomputed — otherwise edges that came only from the
    deleted file linger in the graph, the report and the verdict."""

    def __init__(
        self,
        evidence_repo: EvidenceRepository,
        entity_repo: EntityRepository,
        audit: AuditLogger | None = None,
        relationship_repo: RelationshipRepository | None = None,
        rediscover: Callable[[int], object] | None = None,
    ) -> None:
        self._evidence_repo = evidence_repo
        self._entity_repo = entity_repo
        self._audit = audit or NullAuditLogger()
        self._relationship_repo = relationship_repo
        self._rediscover = rediscover

    def __call__(self, evidence_id: int) -> None:
        evidence = self._evidence_repo.get(evidence_id)
        had_relationships = (
            evidence is not None
            and self._relationship_repo is not None
            and bool(self._relationship_repo.list_for_investigation(evidence.investigation_id))
        )
        self._entity_repo.delete_for_evidence(evidence_id)
        self._evidence_repo.delete(evidence_id)
        if had_relationships and evidence is not None and self._rediscover is not None:
            self._rediscover(evidence.investigation_id)
        if evidence is not None:
            self._audit.record(
                "delete_evidence",
                evidence_id=evidence_id,
                filename=evidence.filename,
            )


class DeleteInvestigation:
    """Delete a case and everything derived from it (evidence, entities,
    relationships)."""

    def __init__(
        self,
        investigation_repo: InvestigationRepository,
        evidence_repo: EvidenceRepository,
        entity_repo: EntityRepository,
        relationship_repo: RelationshipRepository,
        audit: AuditLogger | None = None,
    ) -> None:
        self._investigation_repo = investigation_repo
        self._evidence_repo = evidence_repo
        self._entity_repo = entity_repo
        self._relationship_repo = relationship_repo
        self._audit = audit or NullAuditLogger()

    def __call__(self, investigation_id: int) -> None:
        investigation = self._investigation_repo.get(investigation_id)
        self._relationship_repo.replace_for_investigation(investigation_id, [])
        self._entity_repo.delete_for_investigation(investigation_id)
        self._evidence_repo.delete_for_investigation(investigation_id)
        self._investigation_repo.delete(investigation_id)
        if investigation is not None:
            self._audit.record(
                "delete_investigation",
                investigation_id=investigation_id,
                name=investigation.name,
            )


class ExtractEntities:
    def __init__(
        self,
        evidence_repo: EvidenceRepository,
        entity_repo: EntityRepository,
        extractor: EntityExtractor,
        audit: AuditLogger | None = None,
    ) -> None:
        self._evidence_repo = evidence_repo
        self._entity_repo = entity_repo
        self._extractor = extractor
        self._audit = audit or NullAuditLogger()

    def __call__(self, evidence_id: int) -> list[Entity]:
        evidence = self._evidence_repo.get(evidence_id)
        if evidence is None:
            raise ValueError(f"evidence not found: {evidence_id}")
        spans = self._extractor.extract(evidence.content)
        entities = [
            Entity(
                id=None,
                investigation_id=evidence.investigation_id,
                evidence_id=evidence_id,
                text=text,
                label=label,
                start_char=start,
                end_char=end,
            )
            for text, label, start, end in spans
        ]
        self._entity_repo.delete_for_evidence(evidence_id)
        saved = self._entity_repo.add_many(entities)
        self._audit.record(
            "extract_entities", evidence_id=evidence_id, count=len(saved)
        )
        return saved


class ListEntities:
    def __init__(self, entity_repo: EntityRepository) -> None:
        self._repo = entity_repo

    def __call__(self, investigation_id: int) -> list[Entity]:
        return reconcile(self._repo.list_for_investigation(investigation_id))


class DiscoverRelationships:
    def __init__(
        self,
        evidence_repo: EvidenceRepository,
        entity_repo: EntityRepository,
        relationship_repo: RelationshipRepository,
        engine: RelationshipEngine,
        audit: AuditLogger | None = None,
    ) -> None:
        self._evidence_repo = evidence_repo
        self._entity_repo = entity_repo
        self._relationship_repo = relationship_repo
        self._engine = engine
        self._audit = audit or NullAuditLogger()

    def gather_docs(self, investigation_id: int) -> list[tuple[str, list[Entity]]]:
        """Read the evidence + entities to analyze (main thread; touches the DB)."""
        evidence = [
            ev for ev in self._evidence_repo.list_for(investigation_id) if ev.id is not None
        ]
        groups = reconcile_by_evidence(
            propagate(
                [(ev.investigation_id, ev.id, ev.content) for ev in evidence if ev.id],
                [self._entity_repo.list_for_evidence(ev.id) for ev in evidence if ev.id],
            )
        )
        return [(ev.content, ents) for ev, ents in zip(evidence, groups, strict=True)]

    def compute(
        self, docs: list[tuple[str, list[Entity]]], investigation_id: int
    ) -> list[Relationship]:
        """Run the engine over gathered docs (DB-free; safe on a worker thread)."""
        return self._engine.discover(docs, investigation_id)

    def persist(
        self, investigation_id: int, relationships: list[Relationship]
    ) -> list[Relationship]:
        """Store the discovered relationships (main thread; touches the DB)."""
        saved = self._relationship_repo.replace_for_investigation(
            investigation_id, relationships
        )
        self._audit.record(
            "discover_relationships",
            investigation_id=investigation_id,
            count=len(saved),
        )
        return saved

    def __call__(self, investigation_id: int) -> list[Relationship]:
        docs = self.gather_docs(investigation_id)
        relationships = self.compute(docs, investigation_id)
        return self.persist(investigation_id, relationships)


class ListRelationships:
    def __init__(self, relationship_repo: RelationshipRepository) -> None:
        self._repo = relationship_repo

    def __call__(self, investigation_id: int) -> list[Relationship]:
        return self._repo.list_for_investigation(investigation_id)


_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")


def _sentence_around(text: str, start: int, end: int, limit: int = 220) -> str:
    """The whole sentence (within its line) that contains text[start:end], so a
    timeline event reads as a sentence instead of a window cut mid-word."""
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    line_end = len(text) if line_end < 0 else line_end
    left = max(text.rfind(c, line_start, start) for c in ".!?") + 1
    left = max(left, line_start)
    rights = [i for i in (text.find(c, end, line_end) for c in ".!?") if i >= 0]
    right = min(rights) + 1 if rights else line_end
    sentence = " ".join(text[left:right].split())
    return sentence if len(sentence) <= limit else sentence[: limit - 1] + "…"


class BuildTimeline:
    def __init__(
        self, entity_repo: EntityRepository, evidence_repo: EvidenceRepository
    ) -> None:
        self._entity_repo = entity_repo
        self._evidence_repo = evidence_repo

    def __call__(self, investigation_id: int) -> list[TimelineEvent]:
        evidence_by_id = {
            ev.id: ev for ev in self._evidence_repo.list_for(investigation_id)
        }
        events: list[TimelineEvent] = []
        seen: set[tuple[str, str, int | None]] = set()
        for entity in self._entity_repo.list_for_investigation(investigation_id):
            if entity.label != "DATE":
                continue
            evidence = evidence_by_id.get(entity.evidence_id)
            if evidence is None:
                continue
            date_value = parse_date(entity.text)
            # "monthly", "this week", "six months": no point in time to place.
            # Keep anything we can date, or that at least names a year.
            if date_value is None and not _YEAR.search(entity.text):
                continue
            snippet = _sentence_around(evidence.content, entity.start_char, entity.end_char)
            key = (entity.text, snippet, entity.evidence_id)
            if key in seen:  # the same date in the same sentence is one event
                continue
            seen.add(key)
            events.append(
                TimelineEvent(
                    investigation_id=investigation_id,
                    evidence_id=entity.evidence_id,
                    evidence_filename=evidence.filename,
                    date_text=entity.text,
                    date_value=date_value,
                    snippet=snippet,
                )
            )

        def sort_key(event: TimelineEvent) -> tuple[int, date, str]:
            if event.date_value is not None:
                return (0, event.date_value, event.evidence_filename)
            return (1, date.max, event.evidence_filename)

        events.sort(key=sort_key)
        return events


class BuildReportData:
    def __init__(
        self,
        investigation_repo: InvestigationRepository,
        evidence_repo: EvidenceRepository,
        entity_repo: EntityRepository,
        relationship_repo: RelationshipRepository,
        build_timeline: BuildTimeline,
        conclude_case: ConcludeCase,
    ) -> None:
        self._investigation_repo = investigation_repo
        self._evidence_repo = evidence_repo
        self._entity_repo = entity_repo
        self._relationship_repo = relationship_repo
        self._build_timeline = build_timeline
        self._conclude_case = conclude_case

    def __call__(self, investigation_id: int) -> ReportData:
        investigation = self._investigation_repo.get(investigation_id)
        if investigation is None:
            raise ValueError(f"investigation not found: {investigation_id}")
        return ReportData(
            investigation=investigation,
            evidence=self._evidence_repo.list_for(investigation_id),
            entities=reconcile(self._entity_repo.list_for_investigation(investigation_id)),
            relationships=self._relationship_repo.list_for_investigation(investigation_id),
            timeline=self._build_timeline(investigation_id),
            generated_at=datetime.now(UTC),
            conclusion=self._conclude_case(investigation_id),
        )


class ConcludeCase:
    """Run the conclusion engine over everything a case holds (audited)."""

    def __init__(
        self,
        evidence_repo: EvidenceRepository,
        entity_repo: EntityRepository,
        relationship_repo: RelationshipRepository,
        build_timeline: BuildTimeline,
        engine: ConclusionEngine,
        audit: AuditLogger | None = None,
    ) -> None:
        self._evidence_repo = evidence_repo
        self._entity_repo = entity_repo
        self._relationship_repo = relationship_repo
        self._build_timeline = build_timeline
        self._engine = engine
        self._audit = audit or NullAuditLogger()

    def __call__(self, investigation_id: int, focus: str = "") -> CaseConclusion:
        docs: list[tuple[str, str]] = []
        entities_by_doc: list[list[Entity]] = []
        for evidence in self._evidence_repo.list_for(investigation_id):
            if evidence.id is None:
                continue
            docs.append((evidence.filename, evidence.content))
            entities_by_doc.append(self._entity_repo.list_for_evidence(evidence.id))
        conclusion = self._engine.conclude(
            docs,
            reconcile_by_evidence(entities_by_doc),
            self._relationship_repo.list_for_investigation(investigation_id),
            self._build_timeline(investigation_id),
            focus,
        )
        self._audit.record(
            "conclude_case",
            investigation_id=investigation_id,
            status=conclusion.status.value,
            prime=conclusion.prime.name if conclusion.prime else None,
            focus=focus,
        )
        return conclusion


class ExportInvestigation:
    """Build a portable, JSON-able archive of one investigation."""

    def __init__(
        self,
        investigation_repo: InvestigationRepository,
        evidence_repo: EvidenceRepository,
        entity_repo: EntityRepository,
        relationship_repo: RelationshipRepository,
        audit: AuditLogger | None = None,
    ) -> None:
        self._investigation_repo = investigation_repo
        self._evidence_repo = evidence_repo
        self._entity_repo = entity_repo
        self._relationship_repo = relationship_repo
        self._audit = audit or NullAuditLogger()

    def __call__(self, investigation_id: int) -> dict[str, Any]:
        investigation = self._investigation_repo.get(investigation_id)
        if investigation is None:
            raise ValueError(f"investigation not found: {investigation_id}")
        evidence = self._evidence_repo.list_for(investigation_id)
        entities_by_evidence: dict[int | None, list[Entity]] = {}
        for ev in evidence:
            if ev.id is not None:
                entities_by_evidence[ev.id] = self._entity_repo.list_for_evidence(ev.id)
        relationships = self._relationship_repo.list_for_investigation(investigation_id)
        self._audit.record(
            "export_investigation",
            investigation_id=investigation_id,
            name=investigation.name,
            evidence_count=len(evidence),
        )
        return build_archive(investigation, evidence, entities_by_evidence, relationships)


class ImportInvestigationArchive:
    """Recreate an investigation (under a new id) from an archive dict."""

    def __init__(
        self,
        investigation_repo: InvestigationRepository,
        evidence_repo: EvidenceRepository,
        entity_repo: EntityRepository,
        relationship_repo: RelationshipRepository,
        audit: AuditLogger | None = None,
    ) -> None:
        self._investigation_repo = investigation_repo
        self._evidence_repo = evidence_repo
        self._entity_repo = entity_repo
        self._relationship_repo = relationship_repo
        self._audit = audit or NullAuditLogger()

    def __call__(self, archive: dict[str, Any]) -> Investigation:
        version = archive.get("version")
        if version != ARCHIVE_VERSION:
            raise ValueError(f"unsupported archive version: {version!r}")
        meta = archive["investigation"]
        investigation = self._investigation_repo.add(
            meta["name"], meta.get("description", "")
        )
        assert investigation.id is not None

        for ev_data in archive.get("evidence", []):
            evidence = self._evidence_repo.add(
                investigation.id,
                ev_data["filename"],
                EvidenceType(ev_data["evidence_type"]),
                ev_data["content"],
                ev_data["sha256"],
            )
            assert evidence.id is not None
            entities = [
                Entity(
                    id=None,
                    investigation_id=investigation.id,
                    evidence_id=evidence.id,
                    text=en["text"],
                    label=en["label"],
                    start_char=en["start_char"],
                    end_char=en["end_char"],
                )
                for en in ev_data.get("entities", [])
            ]
            if entities:
                self._entity_repo.add_many(entities)

        relationships = [
            Relationship(
                id=None,
                investigation_id=investigation.id,
                subject=rel["subject"],
                relation=rel["relation"],
                object=rel["object"],
                confidence=rel["confidence"],
                evidence=[
                    RelationshipEvidence(e["algorithm"], e["confidence"], e["detail"])
                    for e in rel.get("evidence", [])
                ],
            )
            for rel in archive.get("relationships", [])
        ]
        if relationships:
            self._relationship_repo.replace_for_investigation(
                investigation.id, relationships
            )
        self._audit.record(
            "import_archive",
            investigation_id=investigation.id,
            name=investigation.name,
            evidence_count=len(archive.get("evidence", [])),
        )
        return investigation


class SearchEverything:
    def __init__(
        self,
        evidence_repo: EvidenceRepository,
        entity_repo: EntityRepository,
        relationship_repo: RelationshipRepository,
    ) -> None:
        self._evidence_repo = evidence_repo
        self._entity_repo = entity_repo
        self._relationship_repo = relationship_repo

    def __call__(self, query: str, investigation_id: int | None = None) -> SearchResults:
        """Search one case (``investigation_id``) or, with none selected, all."""
        q = query.strip()
        if not q:
            return SearchResults(evidence=[], entities=[], relationships=[])
        # Entities are matched after case-wide reconciliation, the same view
        # the Entities page shows: "Vasquez" is Elena Vasquez, not a ghost org.
        hits = self._entity_repo.search(q, investigation_id)
        entities: list[Entity] = []
        for case_id in dict.fromkeys(e.investigation_id for e in hits):
            for e in reconcile(self._entity_repo.list_for_investigation(case_id)):
                if q.lower() in e.text.lower():
                    entities.append(e)
        return SearchResults(
            evidence=self._evidence_repo.search(q, investigation_id),
            entities=entities,
            relationships=self._relationship_repo.search(q, investigation_id),
        )
