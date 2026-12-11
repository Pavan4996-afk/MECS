from __future__ import annotations

import csv
import io

from mecs.domain.entities import ReportData


def render_csv(data: ReportData) -> str:
    """Render a single sectioned CSV (each section preceded by a marker row)."""
    buf = io.StringIO()
    writer = csv.writer(buf)

    inv = data.investigation
    writer.writerow(["section", "investigation"])
    writer.writerow(["name", "description", "generated_at"])
    writer.writerow([inv.name, inv.description, data.generated_at.isoformat()])
    writer.writerow([])

    if data.conclusion is not None:
        c = data.conclusion
        writer.writerow(["section", "conclusion"])
        writer.writerow(["status", "prime_suspect_name", "rationale"])
        writer.writerow(
            [
                "PRIME SUSPECT" if c.status.value == "prime_suspect" else c.status.value,
                c.prime.name if c.prime else "",
                c.rationale,
            ]
        )
        writer.writerow(["rank", "person", "score", "findings"])
        for i, a in enumerate(c.ranked, 1):
            writer.writerow([i, a.name, f"{a.score:.1f}", len(a.findings)])
        writer.writerow([])

    writer.writerow(["section", "evidence"])
    writer.writerow(["filename", "type", "sha256"])
    for ev in data.evidence:
        writer.writerow([ev.filename, ev.evidence_type.value, ev.sha256])
    writer.writerow([])

    writer.writerow(["section", "entities"])
    writer.writerow(["text", "label"])
    for en in data.entities:
        writer.writerow([en.text, en.label])
    writer.writerow([])

    writer.writerow(["section", "relationships"])
    writer.writerow(["subject", "relation", "object", "confidence", "algorithms"])
    for rel in data.relationships:
        algos = "; ".join(f"{e.algorithm}={e.confidence:.2f}" for e in rel.evidence)
        writer.writerow([rel.subject, rel.relation, rel.object, f"{rel.confidence:.4f}", algos])
    writer.writerow([])

    writer.writerow(["section", "timeline"])
    writer.writerow(["date", "date_text", "event", "source"])
    for tev in data.timeline:
        when = tev.date_value.isoformat() if tev.date_value else ""
        writer.writerow([when, tev.date_text, tev.snippet, tev.evidence_filename])

    return buf.getvalue()
