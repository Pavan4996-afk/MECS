from __future__ import annotations

from pathlib import Path
from typing import Protocol

from mecs.domain.entities import (
    Entity,
    Evidence,
    EvidenceType,
    Investigation,
    Relationship,
    RelationshipCandidate,
)


class AppMetaRepository(Protocol):
    def get(self, key: str) -> str | None: ...

    def set(self, key: str, value: str) -> None: ...


class InvestigationRepository(Protocol):
    def add(self, name: str, description: str) -> Investigation: ...

    def list(self) -> list[Investigation]: ...

    def get(self, investigation_id: int) -> Investigation | None: ...

    def delete(self, investigation_id: int) -> None: ...


class EvidenceRepository(Protocol):
    def add(
        self,
        investigation_id: int,
        filename: str,
        evidence_type: EvidenceType,
        content: str,
        sha256: str,
    ) -> Evidence: ...

    def list_for(self, investigation_id: int) -> list[Evidence]: ...

    def get(self, evidence_id: int) -> Evidence | None: ...

    def search(
        self, query: str, investigation_id: int | None = None
    ) -> list[Evidence]: ...

    def delete(self, evidence_id: int) -> None: ...

    def delete_for_investigation(self, investigation_id: int) -> None: ...


class EntityRepository(Protocol):
    def add_many(self, entities: list[Entity]) -> list[Entity]: ...

    def list_for_investigation(self, investigation_id: int) -> list[Entity]: ...

    def list_for_evidence(self, evidence_id: int) -> list[Entity]: ...

    def delete_for_evidence(self, evidence_id: int) -> None: ...

    def delete_for_investigation(self, investigation_id: int) -> None: ...

    def search(
        self, query: str, investigation_id: int | None = None
    ) -> list[Entity]: ...


class EvidenceImporter(Protocol):
    evidence_type: EvidenceType

    def supports(self, path: Path) -> bool: ...

    def extract(self, path: Path) -> str: ...


class EntityExtractor(Protocol):
    def extract(self, text: str) -> list[tuple[str, str, int, int]]: ...


class Embedder(Protocol):
    def encode(self, texts: list[str]) -> list[list[float]]: ...


class RelationshipAlgorithm(Protocol):
    name: str

    def find(self, text: str, entities: list[Entity]) -> list[RelationshipCandidate]: ...


class RelationshipRepository(Protocol):
    def replace_for_investigation(
        self, investigation_id: int, relationships: list[Relationship]
    ) -> list[Relationship]: ...

    def list_for_investigation(self, investigation_id: int) -> list[Relationship]: ...

    def search(
        self, query: str, investigation_id: int | None = None
    ) -> list[Relationship]: ...
