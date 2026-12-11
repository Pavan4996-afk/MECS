from __future__ import annotations

from pathlib import Path

from mecs.application.ports import EvidenceImporter
from mecs.domain.entities import EvidenceType


class ImporterRegistry:
    def __init__(self, importers: list[EvidenceImporter]) -> None:
        self._importers = importers

    def for_path(self, path: Path) -> EvidenceImporter | None:
        for importer in self._importers:
            if importer.supports(path):
                return importer
        return None

    def extract(self, path: Path) -> tuple[EvidenceType, str]:
        importer = self.for_path(path)
        if importer is None:
            raise ValueError(f"unsupported file type: {path.suffix}")
        return importer.evidence_type, importer.extract(path)
