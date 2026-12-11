from __future__ import annotations

from mecs.application.dates import display_date
from mecs.application.labels import confidence_label, entity_label, humanize
from mecs.domain.entities import ReportData
from mecs.infrastructure.reports._prose import (
    entity_rows,
    key_entities,
    relationship_evidence_lines,
)


def _when(data: ReportData) -> str:
    return data.generated_at.strftime("%Y-%m-%d %H:%M UTC")


def render_markdown(data: ReportData) -> str:
    inv = data.investigation
    lines: list[str] = [
        f"# Investigation Report — {inv.name}",
        "",
        f"*Generated {_when(data)}*",
        "",
        inv.description or "*No description.*",
        "",
    ]
    if data.conclusion is not None:
        c = data.conclusion
        lines += ["## Case conclusion", ""]
        if c.status.value == "prime_suspect" and c.prime is not None:
            lines.append(f"**PRIME SUSPECT: {c.prime.name}** — confidence {c.prime.score:.0f}%")
        else:
            lines.append("**NO PERSONS EXTRACTED**")
        lines += ["", c.rationale, ""]
        if c.prime is not None and c.prime.findings:
            lines.append("Reasoning chain:")
            for i, f in enumerate(c.prime.findings, 1):
                lines.append(f"{i}. [{humanize(f.signal)}] {f.detail} — {f.source}")
            lines.append("")
        if c.ranked:
            lines += ["| Rank | Person | Confidence | Findings |", "| --- | --- | --- | --- |"]
            for i, a in enumerate(c.ranked, 1):
                lines.append(f"| {i} | {a.name} | {a.score:.0f}% | {len(a.findings)} |")
        lines.append("")
    lines += [
        "## Summary",
        "",
        f"- Evidence items: **{len(data.evidence)}**",
        f"- People, places & organizations: **{len(entity_rows(data.entities))}** "
        f"({len(key_entities(data.entities))} mentions)",
        f"- Relationships: **{len(data.relationships)}**",
        f"- Timeline events: **{len(data.timeline)}**",
        "",
        "## Evidence",
        "",
    ]
    if data.evidence:
        lines.append("| File | Type | Document ID |")
        lines.append("| --- | --- | --- |")
        for ev in data.evidence:
            lines.append(f"| {ev.filename} | {ev.evidence_type.value} | `{ev.sha256[:12]}` |")
    else:
        lines.append("*None.*")
    lines += ["", "## People, places & organizations", ""]
    if entity_rows(data.entities):
        lines.append("| Name | Type | Mentions |")
        lines.append("| --- | --- | --- |")
        for text, label, count in entity_rows(data.entities):
            lines.append(f"| {text} | {entity_label(label)} | {count} |")
    else:
        lines.append("*None.*")
    lines += ["", "## Relationships", ""]
    if data.relationships:
        for rel in data.relationships:
            lines.append(
                f"- **{rel.subject}** — {humanize(rel.relation).lower()} → **{rel.object}** "
                f"({confidence_label(rel.confidence)})"
            )
            for line in relationship_evidence_lines(rel):
                lines.append(f"  - {line}")
    else:
        lines.append("*None.*")
    lines += ["", "## Timeline", ""]
    if data.timeline:
        lines.append("| Date | Event | Source |")
        lines.append("| --- | --- | --- |")
        for tev in data.timeline:
            when = display_date(tev.date_text, tev.date_value)
            snippet = tev.snippet.replace("|", "\\|")
            lines.append(f"| {when} | {snippet} | {tev.evidence_filename} |")
    else:
        lines.append("*None.*")
    lines.append("")
    return "\n".join(lines)
