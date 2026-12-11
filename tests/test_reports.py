from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

import mecs.app as app_mod
from mecs.domain.entities import (
    Entity,
    Evidence,
    EvidenceType,
    Investigation,
    Relationship,
    RelationshipEvidence,
    ReportData,
    TimelineEvent,
)
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.reports import (
    ReportFormat,
    extension_for,
    render,
    render_csv,
    render_html,
    render_json,
    render_markdown,
    render_pdf,
)
from mecs.ml.conclusion import (
    CaseConclusion,
    ConclusionStatus,
    Finding,
    PersonAssessment,
)


class FakeEmbedder:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 0.0, 0.0, 0.0] for _ in texts]


def sample_report_data() -> ReportData:
    when = datetime(2026, 6, 29, 12, 0, tzinfo=UTC)
    inv = Investigation(
        id=1, name="Operation <Nightfall>", description="Test & verify", created_at=when
    )
    evidence = [
        Evidence(
            id=1,
            investigation_id=1,
            filename="memo.txt",
            evidence_type=EvidenceType.TXT,
            content="Reyes wired funds to Arden LLC on 6 June 2026.",
            sha256="abc123",
            imported_at=when,
        )
    ]
    entities = [
        Entity(1, 1, 1, "Reyes", "PERSON", 0, 5),
        Entity(2, 1, 1, "Arden LLC", "ORG", 17, 26),
        Entity(3, 1, 1, "6 June 2026", "DATE", 30, 41),
    ]
    relationships = [
        Relationship(
            id=1,
            investigation_id=1,
            subject="Reyes",
            relation="transacted_with",
            object="Arden LLC",
            confidence=0.91,
            evidence=[
                RelationshipEvidence("rule", 0.8, "trigger 'wired' present"),
                RelationshipEvidence("classifier", 0.74, "predicted transacted_with"),
            ],
        )
    ]
    timeline = [
        TimelineEvent(
            investigation_id=1,
            evidence_id=1,
            evidence_filename="memo.txt",
            date_text="6 June 2026",
            date_value=datetime(2026, 6, 6, tzinfo=UTC).date(),
            snippet="Reyes wired funds to Arden LLC on 6 June 2026.",
        )
    ]
    prime = PersonAssessment(
        "Marcus Reyes", 87.0,
        (
            Finding("incriminating_language", 6.0,
                    "Named in a sentence containing: offshore, wired",
                    'wire-memo.txt: "Reyes wired cash to an offshore account."'),
            Finding("corroboration", 3.0,
                    "Mentioned in 3 independent evidence files",
                    "wire-memo.txt, field-notes.txt, bank-records.txt"),
        ),
    )
    conclusion = CaseConclusion(
        ConclusionStatus.PRIME_SUSPECT, prime,
        (prime, PersonAssessment("Lena Voss", 31.0, ())),
        56.0, (), "Marcus Reyes scores 87 on 2 findings across 2 independent "
        "signals, leading the next person of interest by 56 points. "
        "Determination based on 3 evidence files — verify cited sources.",
    )
    return ReportData(
        investigation=inv,
        evidence=evidence,
        entities=entities,
        relationships=relationships,
        timeline=timeline,
        generated_at=when,
        conclusion=conclusion,
    )


@pytest.fixture
def report_data() -> ReportData:
    return sample_report_data()


# --- T1: BuildReportData use-case ----------------------------------------- #
def test_build_report_data_aggregates_all_sections(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 'r.sqlite'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    services = app_mod._services_on_session(session, embedder=FakeEmbedder())

    inv = services.create_investigation("Case 7", "desc")
    f = tmp_path / "memo.txt"
    f.write_text("Reyes wired funds to Arden LLC on 6 June 2026.", encoding="utf-8")
    services.import_evidence(inv.id, f)
    services.extract_entities(services.list_evidence(inv.id)[0].id)
    services.discover_relationships(inv.id)

    data = services.build_report_data(inv.id)
    assert data.investigation.name == "Case 7"
    assert len(data.evidence) == 1
    assert len(data.entities) >= 1
    # relationships + timeline are derived; at least the structures are present
    assert isinstance(data.relationships, list)
    assert isinstance(data.timeline, list)


# --- T2: text exporters ---------------------------------------------------- #
def test_markdown_contains_key_content():
    out = render_markdown(sample_report_data())
    assert "Operation <Nightfall>" in out
    assert "Reyes" in out
    assert "transacted with" in out  # humanized relation (lowercased to read as a sentence)
    assert "Arden LLC" in out
    assert "6 June 2026" in out or "2026-06-06" in out


def test_html_escapes_and_includes_content():
    out = render_html(sample_report_data())
    assert "<!DOCTYPE html>" in out or "<html" in out
    # angle brackets / ampersands from user data must be escaped
    assert "Operation <Nightfall>" not in out
    assert "Operation &lt;Nightfall&gt;" in out
    assert "transacted with" in out  # humanized relation (lowercased to read as a sentence)


def test_json_roundtrips_and_has_sections():
    out = render_json(sample_report_data())
    obj = json.loads(out)
    assert obj["investigation"]["name"] == "Operation <Nightfall>"
    assert obj["relationships"][0]["relation"] == "transacted_with"
    assert obj["relationships"][0]["evidence"][0]["algorithm"] == "rule"
    assert obj["timeline"][0]["date_value"] == "2026-06-06"


def test_csv_is_parseable_and_has_content():
    import csv
    import io

    out = render_csv(sample_report_data())
    rows = list(csv.reader(io.StringIO(out)))
    flat = "\n".join(",".join(r) for r in rows)
    assert "Reyes" in flat
    assert "transacted_with" in flat
    assert "memo.txt" in flat


# --- T3: PDF exporter ------------------------------------------------------ #
def test_pdf_returns_pdf_bytes():
    out = render_pdf(sample_report_data())
    assert isinstance(out, bytes)
    assert out.startswith(b"%PDF")
    assert len(out) > 800


# --- T4: dispatch ---------------------------------------------------------- #
def test_render_dispatches_by_format():
    data = sample_report_data()
    assert isinstance(render(data, ReportFormat.MARKDOWN), str)
    assert isinstance(render(data, ReportFormat.HTML), str)
    assert isinstance(render(data, ReportFormat.CSV), str)
    assert isinstance(render(data, ReportFormat.JSON), str)
    assert isinstance(render(data, ReportFormat.PDF), bytes)


def test_extension_for_each_format():
    assert extension_for(ReportFormat.MARKDOWN) == ".md"
    assert extension_for(ReportFormat.HTML) == ".html"
    assert extension_for(ReportFormat.CSV) == ".csv"
    assert extension_for(ReportFormat.JSON) == ".json"
    assert extension_for(ReportFormat.PDF) == ".pdf"


# --- T5: case conclusion section -------------------------------------------- #
def test_all_formats_render_the_conclusion():
    data = sample_report_data()
    for fmt in (ReportFormat.MARKDOWN, ReportFormat.HTML, ReportFormat.CSV):
        out = render(data, fmt)
        assert isinstance(out, str)
        assert "PRIME SUSPECT" in out and "Marcus Reyes" in out
        assert "verify cited sources" in out.lower()


def test_json_report_has_conclusion_object():
    data = sample_report_data()
    doc = json.loads(render(data, ReportFormat.JSON))
    conclusion = doc["conclusion"]
    assert conclusion["status"] == "prime_suspect"
    assert conclusion["prime"] == "Marcus Reyes"
    assert conclusion["ranked"][0]["name"] == "Marcus Reyes"
    assert conclusion["ranked"][0]["findings"][0]["signal"] == "incriminating_language"


def test_pdf_report_renders_with_conclusion():
    data = sample_report_data()
    out = render(data, ReportFormat.PDF)
    assert isinstance(out, bytes) and out.startswith(b"%PDF")


def test_reports_without_conclusion_still_render():
    import dataclasses

    data = dataclasses.replace(sample_report_data(), conclusion=None)
    out = render(data, ReportFormat.MARKDOWN)
    assert isinstance(out, str)
    assert "PRIME SUSPECT" not in out  # section is omitted, report still valid


# --- T6: plain-English text in human formats, Monolith HTML skin ---------- #
def test_human_formats_use_plain_english_and_json_stays_machine(report_data):
    import json

    from mecs.infrastructure.reports import ReportFormat, render

    for fmt in (ReportFormat.MARKDOWN, ReportFormat.HTML):
        out = render(report_data, fmt)
        assert "Incriminating language" in out       # signal humanized
        assert "incriminating_language" not in out
    doc = json.loads(render(report_data, ReportFormat.JSON))
    signals = [
        f["signal"]
        for a in doc["conclusion"]["ranked"]
        for f in a["findings"]
    ]
    assert "incriminating_language" in signals       # machine format unchanged


def test_html_export_wears_the_monolith_skin(report_data):
    from mecs.infrastructure.reports import ReportFormat, render

    out = render(report_data, ReportFormat.HTML)
    assert "#4da3ff" not in out and "#1b1f27" not in out   # old charcoal/azure gone
    assert "background:#000" in out                          # void page
    assert "monospace" in out


def test_human_reports_read_plain_for_nontechnical_readers():
    """A government reader sees words, not ML jargon: confidence in plain
    English, entity types as words, no cos=/p=/feature dumps, no SHA-256."""
    data = sample_report_data()
    for out in (render_markdown(data), render_html(data)):
        assert "Very high confidence (91%)" in out
        assert "confidence 0.91" not in out
        assert "Person" in out and "Organization" in out
        assert "ORG" not in out and "GPE" not in out       # raw NER codes gone
        assert "Document ID" in out and "SHA-256" not in out
        # ML evidence lines collapse to a plain sentence…
        assert "predicted transacted_with" not in out
        assert "automated analysis" in out
        # …but quoted rule evidence stays verbatim (it IS the evidence;
        # HTML-escaping of the apostrophe aside, the words survive).
        assert "trigger" in out and "present" in out


def test_entities_deduplicated_with_mention_counts():
    import dataclasses

    data = dataclasses.replace(
        sample_report_data(),
        entities=[
            Entity(1, 1, 1, "Reyes", "PERSON", 0, 5),
            Entity(2, 1, 1, "Reyes", "PERSON", 10, 15),
            Entity(3, 1, 1, "Arden LLC", "ORG", 17, 26),
        ],
    )
    md = render_markdown(data)
    assert md.count("| Reyes |") == 1                      # one row, not two
    assert "| Reyes | Person | 2 |" in md                  # with a mention count
    assert "| Arden LLC | Organization | 1 |" in md


def test_json_keeps_machine_values_for_confidence_and_labels():
    doc = json.loads(render_json(sample_report_data()))
    assert doc["relationships"][0]["confidence"] == 0.91   # numeric, untouched
    assert doc["entities"][0]["label"] == "PERSON"         # raw code, untouched
