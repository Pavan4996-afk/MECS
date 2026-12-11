from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from mecs.domain.entities import (
    Entity,
    Evidence,
    EvidenceType,
    Investigation,
    Relationship,
    RelationshipEvidence,
)
from mecs.infrastructure.models import (
    AppMeta,
    EntityModel,
    EvidenceModel,
    InvestigationModel,
    RelationshipModel,
)


def _like(query: str) -> str:
    """A LIKE pattern matching ``query`` literally: '%', '_' and '\\' typed by
    the user are text, not wildcards (searching '%' used to return everything)."""
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class SqlAlchemyAppMetaRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, key: str) -> str | None:
        row = self._session.get(AppMeta, key)
        return row.value if row is not None else None

    def set(self, key: str, value: str) -> None:
        row = self._session.get(AppMeta, key)
        if row is None:
            self._session.add(AppMeta(key=key, value=value))
        else:
            row.value = value
        self._session.commit()


def _to_investigation(row: InvestigationModel) -> Investigation:
    return Investigation(
        id=row.id, name=row.name, description=row.description, created_at=row.created_at
    )


def _to_evidence(row: EvidenceModel) -> Evidence:
    return Evidence(
        id=row.id,
        investigation_id=row.investigation_id,
        filename=row.filename,
        evidence_type=EvidenceType(row.evidence_type),
        content=row.content,
        sha256=row.sha256,
        imported_at=row.imported_at,
    )


class SqlAlchemyInvestigationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, name: str, description: str) -> Investigation:
        row = InvestigationModel(
            name=name, description=description, created_at=datetime.now(UTC)
        )
        self._session.add(row)
        self._session.commit()
        return _to_investigation(row)

    def list(self) -> list[Investigation]:
        rows = self._session.scalars(
            select(InvestigationModel).order_by(InvestigationModel.id)
        ).all()
        return [_to_investigation(r) for r in rows]

    def get(self, investigation_id: int) -> Investigation | None:
        row = self._session.get(InvestigationModel, investigation_id)
        return _to_investigation(row) if row is not None else None

    def delete(self, investigation_id: int) -> None:
        self._session.execute(
            delete(InvestigationModel).where(InvestigationModel.id == investigation_id)
        )
        self._session.commit()


class SqlAlchemyEvidenceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        investigation_id: int,
        filename: str,
        evidence_type: EvidenceType,
        content: str,
        sha256: str,
    ) -> Evidence:
        row = EvidenceModel(
            investigation_id=investigation_id,
            filename=filename,
            evidence_type=evidence_type.value,
            content=content,
            sha256=sha256,
            imported_at=datetime.now(UTC),
        )
        self._session.add(row)
        self._session.commit()
        return _to_evidence(row)

    def list_for(self, investigation_id: int) -> list[Evidence]:
        rows = self._session.scalars(
            select(EvidenceModel)
            .where(EvidenceModel.investigation_id == investigation_id)
            .order_by(EvidenceModel.id)
        ).all()
        return [_to_evidence(r) for r in rows]

    def get(self, evidence_id: int) -> Evidence | None:
        row = self._session.get(EvidenceModel, evidence_id)
        return _to_evidence(row) if row is not None else None

    def delete(self, evidence_id: int) -> None:
        self._session.execute(
            delete(EvidenceModel).where(EvidenceModel.id == evidence_id)
        )
        self._session.commit()

    def delete_for_investigation(self, investigation_id: int) -> None:
        self._session.execute(
            delete(EvidenceModel).where(
                EvidenceModel.investigation_id == investigation_id
            )
        )
        self._session.commit()

    def search(self, query: str, investigation_id: int | None = None) -> list[Evidence]:
        like = _like(query)
        stmt = select(EvidenceModel).where(
            EvidenceModel.filename.ilike(like, escape="\\")
            | EvidenceModel.content.ilike(like, escape="\\")
        )
        if investigation_id is not None:
            stmt = stmt.where(EvidenceModel.investigation_id == investigation_id)
        rows = self._session.scalars(stmt.order_by(EvidenceModel.id)).all()
        return [_to_evidence(r) for r in rows]


def _to_entity(row: EntityModel) -> Entity:
    return Entity(
        id=row.id,
        investigation_id=row.investigation_id,
        evidence_id=row.evidence_id,
        text=row.text,
        label=row.label,
        start_char=row.start_char,
        end_char=row.end_char,
    )


class SqlAlchemyEntityRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add_many(self, entities: list[Entity]) -> list[Entity]:
        rows = [
            EntityModel(
                investigation_id=e.investigation_id,
                evidence_id=e.evidence_id,
                text=e.text,
                label=e.label,
                start_char=e.start_char,
                end_char=e.end_char,
            )
            for e in entities
        ]
        self._session.add_all(rows)
        self._session.commit()
        return [_to_entity(r) for r in rows]

    def list_for_investigation(self, investigation_id: int) -> list[Entity]:
        rows = self._session.scalars(
            select(EntityModel)
            .where(EntityModel.investigation_id == investigation_id)
            .order_by(EntityModel.id)
        ).all()
        return [_to_entity(r) for r in rows]

    def list_for_evidence(self, evidence_id: int) -> list[Entity]:
        rows = self._session.scalars(
            select(EntityModel)
            .where(EntityModel.evidence_id == evidence_id)
            .order_by(EntityModel.id)
        ).all()
        return [_to_entity(r) for r in rows]

    def delete_for_evidence(self, evidence_id: int) -> None:
        self._session.execute(
            delete(EntityModel).where(EntityModel.evidence_id == evidence_id)
        )
        self._session.commit()

    def delete_for_investigation(self, investigation_id: int) -> None:
        self._session.execute(
            delete(EntityModel).where(
                EntityModel.investigation_id == investigation_id
            )
        )
        self._session.commit()

    def search(self, query: str, investigation_id: int | None = None) -> list[Entity]:
        stmt = select(EntityModel).where(EntityModel.text.ilike(_like(query), escape="\\"))
        if investigation_id is not None:
            stmt = stmt.where(EntityModel.investigation_id == investigation_id)
        rows = self._session.scalars(stmt.order_by(EntityModel.id)).all()
        return [_to_entity(r) for r in rows]


def _to_relationship(row: RelationshipModel) -> Relationship:
    raw = json.loads(row.evidence_json)
    evidence = [
        RelationshipEvidence(
            algorithm=item["algorithm"],
            confidence=item["confidence"],
            detail=item["detail"],
        )
        for item in raw
    ]
    return Relationship(
        id=row.id,
        investigation_id=row.investigation_id,
        subject=row.subject,
        relation=row.relation,
        object=row.object,
        confidence=row.confidence,
        evidence=evidence,
    )


class SqlAlchemyRelationshipRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def replace_for_investigation(
        self, investigation_id: int, relationships: list[Relationship]
    ) -> list[Relationship]:
        self._session.execute(
            delete(RelationshipModel).where(
                RelationshipModel.investigation_id == investigation_id
            )
        )
        rows = [
            RelationshipModel(
                investigation_id=investigation_id,
                subject=r.subject,
                relation=r.relation,
                object=r.object,
                confidence=r.confidence,
                evidence_json=json.dumps(
                    [
                        {
                            "algorithm": ev.algorithm,
                            "confidence": ev.confidence,
                            "detail": ev.detail,
                        }
                        for ev in r.evidence
                    ]
                ),
            )
            for r in relationships
        ]
        self._session.add_all(rows)
        self._session.commit()
        return [_to_relationship(r) for r in rows]

    def list_for_investigation(self, investigation_id: int) -> list[Relationship]:
        rows = self._session.scalars(
            select(RelationshipModel)
            .where(RelationshipModel.investigation_id == investigation_id)
            .order_by(RelationshipModel.confidence.desc(), RelationshipModel.id)
        ).all()
        return [_to_relationship(r) for r in rows]

    def search(
        self, query: str, investigation_id: int | None = None
    ) -> list[Relationship]:
        like = _like(query)
        stmt = select(RelationshipModel).where(
            RelationshipModel.subject.ilike(like, escape="\\")
            | RelationshipModel.relation.ilike(like, escape="\\")
            | RelationshipModel.object.ilike(like, escape="\\")
        )
        if investigation_id is not None:
            stmt = stmt.where(RelationshipModel.investigation_id == investigation_id)
        rows = self._session.scalars(
            stmt.order_by(RelationshipModel.confidence.desc(), RelationshipModel.id)
        ).all()
        return [_to_relationship(r) for r in rows]
