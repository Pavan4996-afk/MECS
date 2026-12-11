from datetime import UTC, datetime

from mecs.domain.entities import Evidence, EvidenceType, Investigation


def test_evidence_type_from_suffix_is_case_insensitive():
    assert EvidenceType.from_suffix(".TXT") is EvidenceType.TXT
    assert EvidenceType.from_suffix(".pdf") is EvidenceType.PDF
    assert EvidenceType.from_suffix(".CSV") is EvidenceType.CSV
    assert EvidenceType.from_suffix(".json") is EvidenceType.JSON
    assert EvidenceType.from_suffix(".docx") is EvidenceType.DOCX
    assert EvidenceType.from_suffix(".PNG") is EvidenceType.IMAGE
    assert EvidenceType.from_suffix(".jpg") is EvidenceType.IMAGE
    assert EvidenceType.from_suffix(".xyz") is None


def test_entities_construct():
    now = datetime.now(UTC)
    inv = Investigation(id=None, name="Case 1", description="", created_at=now)
    ev = Evidence(
        id=None,
        investigation_id=1,
        filename="a.txt",
        evidence_type=EvidenceType.TXT,
        content="hi",
        sha256="x",
        imported_at=now,
    )
    assert inv.name == "Case 1"
    assert ev.evidence_type is EvidenceType.TXT
