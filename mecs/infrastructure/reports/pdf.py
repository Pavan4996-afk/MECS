from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from mecs.application.dates import display_date
from mecs.application.labels import confidence_label, entity_label, humanize
from mecs.domain.entities import ReportData
from mecs.infrastructure.reports._prose import (
    entity_rows,
    key_entities,
    relationship_evidence_lines,
)

_ACCENT = colors.HexColor("#2b6cb0")
_GRID = colors.HexColor("#cbd5e0")


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=base["Title"], textColor=_ACCENT),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], textColor=_ACCENT),
        "meta": ParagraphStyle("m", parent=base["Normal"], textColor=colors.grey, fontSize=9),
        "body": base["Normal"],
    }


def _table(rows: list[list[str]]) -> Table:
    cell = getSampleStyleSheet()["Normal"]
    tbl = Table([[Paragraph(escape(c), cell) for c in row] for row in rows])
    tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, _GRID),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#edf2f7")),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return tbl


def render_pdf(data: ReportData) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=LETTER, title=f"Report — {data.investigation.name}")
    st = _styles()
    inv = data.investigation
    flow: list[object] = [
        Paragraph(f"Investigation Report — {escape(inv.name)}", st["title"]),
        Paragraph("Generated " + data.generated_at.strftime("%Y-%m-%d %H:%M UTC"), st["meta"]),
        Spacer(1, 6),
        Paragraph(escape(inv.description) or "<i>No description.</i>", st["body"]),
        Spacer(1, 6),
        Paragraph(
            f"Evidence {len(data.evidence)} &middot; People, places &amp; organizations "
            f"{len(entity_rows(data.entities))} ({len(key_entities(data.entities))} mentions) "
            f"&middot; Relationships {len(data.relationships)} "
            f"&middot; Timeline {len(data.timeline)}",
            st["meta"],
        ),
    ]

    if data.conclusion is not None:
        c = data.conclusion
        flow.append(Paragraph("Case conclusion", st["h2"]))
        if c.status.value == "prime_suspect" and c.prime is not None:
            headline = f"PRIME SUSPECT: {escape(c.prime.name)} — confidence {c.prime.score:.0f}%"
        else:
            headline = "NO PERSONS EXTRACTED"
        flow.append(Paragraph(headline, st["body"]))
        flow.append(Paragraph(escape(c.rationale), st["meta"]))
        if c.prime is not None and c.prime.findings:
            for i, f in enumerate(c.prime.findings, 1):
                flow.append(
                    Paragraph(
                        f"{i}. [{escape(humanize(f.signal))}] {escape(f.detail)} — "
                        f"{escape(f.source)}",
                        st["meta"],
                    )
                )
        if c.ranked:
            rows = [["Rank", "Person", "Confidence", "Findings"]] + [
                [str(i), a.name, f"{a.score:.0f}%", str(len(a.findings))]
                for i, a in enumerate(c.ranked, 1)
            ]
            flow.append(Spacer(1, 6))
            flow.append(_table(rows))
        flow.append(Spacer(1, 10))

    flow += [Spacer(1, 12), Paragraph("Evidence", st["h2"])]
    rows = [["File", "Type", "Document ID"]]
    rows += [[ev.filename, ev.evidence_type.value, ev.sha256[:12]] for ev in data.evidence]
    flow.append(_table(rows) if data.evidence else Paragraph("None.", st["body"]))

    flow += [Spacer(1, 12), Paragraph("People, places & organizations", st["h2"])]
    rows = [["Name", "Type", "Mentions"]]
    rows += [
        [text, entity_label(label), str(count)]
        for text, label, count in entity_rows(data.entities)
    ]
    flow.append(_table(rows) if entity_rows(data.entities) else Paragraph("None.", st["body"]))

    flow += [Spacer(1, 12), Paragraph("Relationships", st["h2"])]
    if data.relationships:
        for rel in data.relationships:
            flow.append(
                Paragraph(
                    f"<b>{escape(rel.subject)}</b> {escape(humanize(rel.relation).lower())} "
                    f"<b>{escape(rel.object)}</b> "
                    f"({escape(confidence_label(rel.confidence))})",
                    st["body"],
                )
            )
            for line in relationship_evidence_lines(rel):
                flow.append(Paragraph(escape(line), st["meta"]))
            flow.append(Spacer(1, 4))
    else:
        flow.append(Paragraph("None.", st["body"]))

    flow += [Spacer(1, 12), Paragraph("Timeline", st["h2"])]
    if data.timeline:
        rows = [["Date", "Event", "Source"]]
        for tev in data.timeline:
            when = display_date(tev.date_text, tev.date_value)
            rows.append([when, tev.snippet, tev.evidence_filename])
        flow.append(_table(rows))
    else:
        flow.append(Paragraph("None.", st["body"]))

    doc.build(flow)
    return buf.getvalue()
