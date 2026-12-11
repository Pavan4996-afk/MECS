"""Case conclusion: an explainable, deterministic prime-suspect determination.

Every PERSON entity is scored on cited signals and the highest-scoring
person is named the prime suspect — every case with a person gets a verdict.
No ML, no randomness — same evidence, same verdict, every finding traceable to
a sentence, relationship, or file.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from enum import Enum

import networkx as nx

from mecs.application.labels import plural
from mecs.domain.entities import Entity, Relationship, TimelineEvent
from mecs.ml.sentences import split_sentences

INCRIMINATING_TERMS: frozenset[str] = frozenset(
    {
        "wire", "wired", "transfer", "transferred", "offshore", "shell",
        "cash", "launder", "laundered", "falsify", "falsified", "forged",
        "delete", "deleted", "destroy", "destroyed", "threaten", "threatened",
        "bribe", "bribed", "kickback", "untraceable", "unregistered",
        "siphon", "siphoned", "diverted", "concealed", "hidden", "secret",
        "fraud", "fraudulent", "embezzle", "embezzled", "stole", "stolen",
        "bribes", "bribery", "kickbacks", "smuggled", "smuggling", "fabricated",
        "fake", "forgery", "laundering", "pocketed", "rigged", "inflated",
        "ghost", "ponzi", "extorted",
    }
)

_S1_POINTS = 3.0          # incriminating_language, per sentence
_S2_POINTS = 2.0          # financial_flow, × relationship confidence
_S3_POINTS = 6.0          # network_centrality, × betweenness
_S4_POINTS = 1.5          # corroboration, × (files − 1)
_S5_POINTS = 0.5          # timeline_presence, per event
_S5_CAP = 3.0
_FOCUS_MULTIPLIER = 2.0
_SCORE_SCALE = 12.0       # score = 100·(1 − e^(−raw/scale))


class ConclusionStatus(str, Enum):
    PRIME_SUSPECT = "prime_suspect"
    NO_PERSONS = "no_persons"


@dataclass(frozen=True)
class Finding:
    signal: str
    points: float
    detail: str
    source: str


@dataclass(frozen=True)
class PersonAssessment:
    name: str
    score: float
    findings: tuple[Finding, ...]


@dataclass(frozen=True)
class CaseConclusion:
    status: ConclusionStatus
    prime: PersonAssessment | None
    ranked: tuple[PersonAssessment, ...]
    margin: float
    focus_terms: tuple[str, ...]
    rationale: str


def _name_pattern(name: str, surname_ok: bool = True) -> re.Pattern[str]:
    """Word-boundary matcher for the full name and, for multi-word names, the
    final surname token of ≥4 chars. Substring matching is forbidden — it
    falsely attributes 'Reyeson Corp' text to 'Reyes'. ``surname_ok`` is False
    when two people in the case share the surname: a bare 'Kessler' then
    belongs to neither of them."""
    alternatives = [re.escape(name)]
    tokens = name.split()
    if surname_ok and len(tokens) > 1 and len(tokens[-1]) >= 4:
        alternatives.append(re.escape(tokens[-1]))
    return re.compile(r"\b(?:" + "|".join(alternatives) + r")\b", re.IGNORECASE)


def _terms_in(text_lower: str, terms: frozenset[str] | list[str]) -> list[str]:
    """Terms present in the text on word boundaries, sorted for determinism."""
    return [
        term
        for term in sorted(terms)
        if re.search(r"\b" + re.escape(term) + r"\b", text_lower)
    ]


class ConclusionEngine:
    """Deterministic decision procedure: score PERSONs on cited signals and
    name the top scorer. The rationale states exactly why."""

    def conclude(
        self,
        docs: list[tuple[str, str]],
        entities_by_doc: list[list[Entity]],
        relationships: list[Relationship],
        timeline: list[TimelineEvent],
        focus: str = "",
    ) -> CaseConclusion:
        focus_terms = tuple(t for t in re.split(r"[,\s]+", focus.lower()) if t)
        # Identical documents are one piece of evidence, not independent
        # corroboration (databases from before the import guard may hold copies).
        unique: dict[str, int] = {}
        for i, (_name, content) in enumerate(docs):
            unique.setdefault(content, i)
        keep = sorted(unique.values())
        docs = [docs[i] for i in keep]
        entities_by_doc = [entities_by_doc[i] for i in keep]
        persons: list[str] = []
        seen: set[str] = set()
        for entities in entities_by_doc:
            for entity in entities:
                if entity.label == "PERSON" and entity.text.lower() not in seen:
                    seen.add(entity.text.lower())
                    persons.append(entity.text)
        if not persons:
            return CaseConclusion(
                ConclusionStatus.NO_PERSONS, None, (), 0.0, focus_terms,
                "No PERSON entities extracted — import evidence and run entity "
                "extraction before analyzing.",
            )

        surnames = Counter(p.split()[-1].lower() for p in persons if len(p.split()) > 1)
        patterns = {
            name: _name_pattern(name, surnames[name.split()[-1].lower()] <= 1)
            for name in persons
        }
        findings: dict[str, list[Finding]] = {name: [] for name in persons}

        # S1 — incriminating language (with focus boost)
        for filename, content in docs:
            for sentence, _start, _end in split_sentences(content):
                lower = sentence.lower()
                terms = _terms_in(lower, INCRIMINATING_TERMS)
                if not terms:
                    continue
                focused = bool(focus_terms) and bool(_terms_in(lower, list(focus_terms)))
                excerpt = sentence.strip()
                if len(excerpt) > 120:
                    excerpt = excerpt[:117] + "…"
                for name in persons:
                    if patterns[name].search(sentence):
                        points = _S1_POINTS * (_FOCUS_MULTIPLIER if focused else 1.0)
                        prefix = "[FOCUS] " if focused else ""
                        findings[name].append(
                            Finding(
                                "incriminating_language", points,
                                f"{prefix}Named in a sentence containing: {', '.join(terms)}",
                                f'{filename}: "{excerpt}"',
                            )
                        )

        # S2 — financial flow
        for rel in relationships:
            if rel.relation != "transacted_with":
                continue
            for name in persons:
                if name in (rel.subject, rel.object):
                    other = rel.object if rel.subject == name else rel.subject
                    findings[name].append(
                        Finding(
                            "financial_flow", _S2_POINTS * rel.confidence,
                            f"Party to a transaction with {other}",
                            f"{rel.subject} transacted_with {rel.object}, "
                            f"confidence {rel.confidence:.2f}",
                        )
                    )

        # S3 — network centrality
        graph: nx.Graph = nx.Graph()
        for rel in relationships:
            if rel.subject != rel.object:
                graph.add_edge(rel.subject, rel.object)
        if graph.number_of_nodes() >= 3:
            centrality = nx.betweenness_centrality(graph)
            for name in persons:
                value = float(centrality.get(name, 0.0))
                if value > 0.0:
                    findings[name].append(
                        Finding(
                            "network_centrality", _S3_POINTS * value,
                            "Connects otherwise-separate parts of the relationship network",
                            f"betweenness centrality {value:.2f}",
                        )
                    )

        # S4 — corroboration across independent files
        for name in persons:
            files = [fn for fn, content in docs if patterns[name].search(content)]
            if len(files) >= 2:
                findings[name].append(
                    Finding(
                        "corroboration", _S4_POINTS * (len(files) - 1),
                        f"Mentioned in {len(files)} independent evidence files",
                        ", ".join(files),
                    )
                )

        # S5 — timeline presence
        for name in persons:
            hits = [ev for ev in timeline if patterns[name].search(ev.snippet)]
            if hits:
                findings[name].append(
                    Finding(
                        "timeline_presence",
                        min(_S5_POINTS * len(hits), _S5_CAP),
                        f"Present in {plural(len(hits), 'dated timeline event')}",
                        "; ".join(
                            f"{ev.date_text} ({ev.evidence_filename})" for ev in hits[:4]
                        ),
                    )
                )

        assessments: list[PersonAssessment] = []
        for name in persons:
            ordered = tuple(
                sorted(findings[name], key=lambda f: (-f.points, f.signal, f.detail))
            )
            raw = sum(f.points for f in ordered)
            score = 100.0 * (1.0 - math.exp(-raw / _SCORE_SCALE))
            assessments.append(PersonAssessment(name, score, ordered))
        assessments.sort(key=lambda a: (-a.score, a.name))
        ranked = tuple(assessments)
        top = ranked[0]
        margin = top.score - ranked[1].score if len(ranked) > 1 else 0.0
        caveat = (
            f"Determination based on {plural(len(docs), 'evidence file')} — "
            "verify cited sources."
        )

        signals_hit = len({f.signal for f in top.findings})
        return CaseConclusion(
            ConclusionStatus.PRIME_SUSPECT, top, ranked, margin, focus_terms,
            f"{top.name} is named with {top.score:.0f}% confidence on "
            f"{len(top.findings)} findings "
            f"across {signals_hit} independent signals"
            + (
                f", leading the next person of interest by {margin:.0f} points"
                if len(ranked) > 1
                else ""
            )
            + f". {caveat}",
        )
