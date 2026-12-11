from __future__ import annotations

import json
from typing import Any

from mecs.domain.entities import ReportData


def _to_dict(data: ReportData) -> dict[str, Any]:
    inv = data.investigation
    return {
        "investigation": {
            "id": inv.id,
            "name": inv.name,
            "description": inv.description,
            "created_at": inv.created_at.isoformat(),
        },
        "generated_at": data.generated_at.isoformat(),
        "conclusion": None
        if data.conclusion is None
        else {
            "status": data.conclusion.status.value,
            "prime": data.conclusion.prime.name if data.conclusion.prime else None,
            "margin": data.conclusion.margin,
            "rationale": data.conclusion.rationale,
            "ranked": [
                {
                    "name": a.name,
                    "score": a.score,
                    "findings": [
                        {
                            "signal": f.signal,
                            "points": f.points,
                            "detail": f.detail,
                            "source": f.source,
                        }
                        for f in a.findings
                    ],
                }
                for a in data.conclusion.ranked
            ],
        },
        "evidence": [
            {
                "id": ev.id,
                "filename": ev.filename,
                "type": ev.evidence_type.value,
                "sha256": ev.sha256,
                "content": ev.content,
            }
            for ev in data.evidence
        ],
        "entities": [
            {
                "text": en.text,
                "label": en.label,
                "evidence_id": en.evidence_id,
                "start_char": en.start_char,
                "end_char": en.end_char,
            }
            for en in data.entities
        ],
        "relationships": [
            {
                "subject": rel.subject,
                "relation": rel.relation,
                "object": rel.object,
                "confidence": rel.confidence,
                "evidence": [
                    {"algorithm": e.algorithm, "confidence": e.confidence, "detail": e.detail}
                    for e in rel.evidence
                ],
            }
            for rel in data.relationships
        ],
        "timeline": [
            {
                "date_value": tev.date_value.isoformat() if tev.date_value else None,
                "date_text": tev.date_text,
                "snippet": tev.snippet,
                "source": tev.evidence_filename,
            }
            for tev in data.timeline
        ],
    }


def render_json(data: ReportData) -> str:
    return json.dumps(_to_dict(data), indent=2, ensure_ascii=False)
