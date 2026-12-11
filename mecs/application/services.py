from __future__ import annotations

from dataclasses import dataclass, field

from mecs.application.audit import AuditLogger, NullAuditLogger
from mecs.application.use_cases import (
    BuildReportData,
    BuildTimeline,
    ConcludeCase,
    CreateInvestigation,
    DeleteEvidence,
    DeleteInvestigation,
    DiscoverRelationships,
    ExportInvestigation,
    ExtractEntities,
    ImportEvidence,
    ImportInvestigationArchive,
    ListEntities,
    ListEvidence,
    ListInvestigations,
    ListRelationships,
    SearchEverything,
)


@dataclass
class Services:
    create_investigation: CreateInvestigation
    list_investigations: ListInvestigations
    delete_investigation: DeleteInvestigation
    import_evidence: ImportEvidence
    list_evidence: ListEvidence
    delete_evidence: DeleteEvidence
    extract_entities: ExtractEntities
    list_entities: ListEntities
    discover_relationships: DiscoverRelationships
    list_relationships: ListRelationships
    build_timeline: BuildTimeline
    build_report_data: BuildReportData
    export_investigation: ExportInvestigation
    import_investigation_archive: ImportInvestigationArchive
    search: SearchEverything
    conclude_case: ConcludeCase
    audit: AuditLogger = field(default_factory=NullAuditLogger)
