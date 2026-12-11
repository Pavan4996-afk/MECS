from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mecs.ml.conclusion import CaseConclusion


class EvidenceType(str, Enum):
    TXT = "txt"
    PDF = "pdf"
    CSV = "csv"
    JSON = "json"
    DOCX = "docx"
    IMAGE = "image"

    @classmethod
    def from_suffix(cls, suffix: str) -> EvidenceType | None:
        mapping = {
            ".txt": cls.TXT,
            ".pdf": cls.PDF,
            ".csv": cls.CSV,
            ".json": cls.JSON,
            ".docx": cls.DOCX,
            ".png": cls.IMAGE,
            ".jpg": cls.IMAGE,
            ".jpeg": cls.IMAGE,
            ".tif": cls.IMAGE,
            ".tiff": cls.IMAGE,
            ".bmp": cls.IMAGE,
        }
        return mapping.get(suffix.lower())


@dataclass(frozen=True)
class Investigation:
    id: int | None
    name: str
    description: str
    created_at: datetime


@dataclass(frozen=True)
class Evidence:
    id: int | None
    investigation_id: int
    filename: str
    evidence_type: EvidenceType
    content: str
    sha256: str
    imported_at: datetime


@dataclass(frozen=True)
class Entity:
    id: int | None
    investigation_id: int
    evidence_id: int
    text: str
    label: str
    start_char: int
    end_char: int


@dataclass(frozen=True)
class RelationshipEvidence:
    algorithm: str
    confidence: float
    detail: str


@dataclass(frozen=True)
class RelationshipCandidate:
    subject: str
    relation: str
    object: str
    confidence: float
    algorithm: str
    evidence: str


@dataclass(frozen=True)
class Relationship:
    id: int | None
    investigation_id: int
    subject: str
    relation: str
    object: str
    confidence: float
    evidence: list[RelationshipEvidence]


@dataclass(frozen=True)
class TimelineEvent:
    investigation_id: int
    evidence_id: int
    evidence_filename: str
    date_text: str
    date_value: date | None
    snippet: str


@dataclass(frozen=True)
class SearchResults:
    evidence: list[Evidence]
    entities: list[Entity]
    relationships: list[Relationship]


@dataclass(frozen=True)
class ReportData:
    """Everything an exporter needs to render an investigation report."""

    investigation: Investigation
    evidence: list[Evidence]
    entities: list[Entity]
    relationships: list[Relationship]
    timeline: list[TimelineEvent]
    generated_at: datetime
    conclusion: CaseConclusion | None = None
