from __future__ import annotations

from html import escape

from mecs.application.dates import display_date
from mecs.application.labels import confidence_label, entity_label, humanize
from mecs.domain.entities import ReportData
from mecs.infrastructure.reports._prose import (
    entity_rows,
    key_entities,
    relationship_evidence_lines,
)

_STYLE = """
:root { color-scheme: dark; }
body { font-family: "SF Mono", "JetBrains Mono", Menlo, Consolas, monospace;
       background:#000; color:#e2e8f0; margin:0; padding:40px; font-size:14px; }
h1 { color:#ffffff; margin:0 0 4px; font-size:20px; letter-spacing:2px;
     text-transform:uppercase; }
h2 { color:#e2e8f0; border-bottom:1px solid #222; padding-bottom:6px;
     margin-top:36px; font-size:13px; letter-spacing:2px; text-transform:uppercase; }
.meta { color:#666666; font-size:12px; }
p { line-height:1.6; }
table { border-collapse:collapse; width:100%; margin-top:10px; }
th,td { text-align:left; padding:7px 10px; border-bottom:1px solid #222;
        font-size:13px; }
th { color:#666666; font-size:11px; letter-spacing:1px; text-transform:uppercase; }
.rel { margin:8px 0; }
.tag { color:#ffffff; }
.ev { color:#666666; font-size:12px; margin-left:18px; }
code { background:#0a0a0a; border:1px solid #222; padding:1px 5px; }
ol li { margin:6px 0; line-height:1.5; }
""".strip()


def _row(cells: list[str]) -> str:
    return "<tr>" + "".join(f"<td>{escape(c)}</td>" for c in cells) + "</tr>"


def render_html(data: ReportData) -> str:
    inv = data.investigation
    when = data.generated_at.strftime("%Y-%m-%d %H:%M UTC")
    parts: list[str] = [
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8">',
        f"<title>Report — {escape(inv.name)}</title>",
        f"<style>{_STYLE}</style></head><body>",
        f"<h1>Investigation Report — {escape(inv.name)}</h1>",
        f'<p class="meta">Generated {escape(when)}</p>',
        f"<p>{escape(inv.description) or '<em>No description.</em>'}</p>",
    ]
    if data.conclusion is not None:
        c = data.conclusion
        parts.append("<h2>Case conclusion</h2>")
        if c.status.value == "prime_suspect" and c.prime is not None:
            parts.append(
                f"<p><b>PRIME SUSPECT: {escape(c.prime.name)}</b> — "
                f"confidence {c.prime.score:.0f}%</p>"
            )
        else:
            parts.append("<p><b>NO PERSONS EXTRACTED</b></p>")
        parts.append(f'<p class="meta">{escape(c.rationale)}</p>')
        if c.prime is not None and c.prime.findings:
            parts.append("<ol>")
            for f in c.prime.findings:
                parts.append(
                    f"<li>[{escape(humanize(f.signal))}] {escape(f.detail)} — "
                    f'<span class="ev">{escape(f.source)}</span></li>'
                )
            parts.append("</ol>")
        if c.ranked:
            parts.append(
                "<table><tr><th>Rank</th><th>Person</th><th>Confidence</th>"
                "<th>Findings</th></tr>"
            )
            for i, a in enumerate(c.ranked, 1):
                parts.append(_row([str(i), a.name, f"{a.score:.0f}%", str(len(a.findings))]))
            parts.append("</table>")
    parts += [
        "<h2>Summary</h2><ul>",
        f"<li>Evidence items: <b>{len(data.evidence)}</b></li>",
        f"<li>People, places &amp; organizations: <b>{len(entity_rows(data.entities))}</b> "
        f"({len(key_entities(data.entities))} mentions)</li>",
        f"<li>Relationships: <b>{len(data.relationships)}</b></li>",
        f"<li>Timeline events: <b>{len(data.timeline)}</b></li></ul>",
    ]
    parts.append("<h2>Evidence</h2>")
    if data.evidence:
        parts.append("<table><tr><th>File</th><th>Type</th><th>Document ID</th></tr>")
        for ev in data.evidence:
            parts.append(_row([ev.filename, ev.evidence_type.value, ev.sha256[:12]]))
        parts.append("</table>")
    else:
        parts.append("<p><em>None.</em></p>")

    parts.append("<h2>People, places &amp; organizations</h2>")
    if entity_rows(data.entities):
        parts.append("<table><tr><th>Name</th><th>Type</th><th>Mentions</th></tr>")
        for text, label, count in entity_rows(data.entities):
            parts.append(_row([text, entity_label(label), str(count)]))
        parts.append("</table>")
    else:
        parts.append("<p><em>None.</em></p>")

    parts.append("<h2>Relationships</h2>")
    if data.relationships:
        for rel in data.relationships:
            parts.append(
                f'<div class="rel"><b>{escape(rel.subject)}</b> '
                f'<span class="tag">{escape(humanize(rel.relation).lower())}</span> '
                f"<b>{escape(rel.object)}</b> "
                f"({escape(confidence_label(rel.confidence))})</div>"
            )
            for line in relationship_evidence_lines(rel):
                parts.append(f'<div class="ev">{escape(line)}</div>')
    else:
        parts.append("<p><em>None.</em></p>")

    parts.append("<h2>Timeline</h2>")
    if data.timeline:
        parts.append("<table><tr><th>Date</th><th>Event</th><th>Source</th></tr>")
        for tev in data.timeline:
            when_t = display_date(tev.date_text, tev.date_value)
            parts.append(_row([when_t, tev.snippet, tev.evidence_filename]))
        parts.append("</table>")
    else:
        parts.append("<p><em>None.</em></p>")

    parts.append("</body></html>")
    return "\n".join(parts)
