# Case Conclusion (Prime Suspect Determination) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give MECS its final output — an evidence-backed, deterministic PRIME SUSPECT determination (or an honest INCONCLUSIVE) with a cited reasoning chain, shown in a new CONCLUSION module and as the first section of every exported report.

**Architecture:** A pure rule-based `ConclusionEngine` (`mecs/ml/conclusion.py`, no Qt/DB) scores every PERSON entity on five cited signals and applies a three-part decision rule (evidence floor + separation margin + direct-evidence gate). A `ConcludeCase` use-case gathers case data and audits each run. A `ConclusionView` rail page renders verdict + reasoning + ranked persons of interest. `ReportData` gains a `conclusion` field rendered first by all five exporters. Accuracy is enforced by a ground-truth validation battery in the test gate.

**Tech Stack:** Python 3.12, numpy-free pure Python + NetworkX 3.3 (existing dep), PyQt6 6.11 for the view, pytest offscreen.

## Global Constraints

- Verdict wording: `PRIME SUSPECT` — NEVER the word "guilty".
- Decision rule (ALL must hold, checked in order floor → margin → gate; rationale cites the FIRST failure): top score ≥ **40.0**; (top − runner-up) ≥ **12.0** (waived when exactly one person); top person has ≥ **2** `incriminating_language` findings.
- Signal weights verbatim: S1 = 3.0/sentence, S2 = 2.0 × confidence per `transacted_with` edge, S3 = 6.0 × betweenness, S4 = 1.5 × (files − 1), S5 = 0.5/event capped at 3.0, focus multiplier ×2.0 on S1 only.
- Normalization: `score = 100 × (1 − exp(−raw / 12.0))`.
- Name matching: case-insensitive **word-boundary regex** on full name + final surname token (≥4 chars). Plain substring matching is FORBIDDEN.
- Deterministic: no randomness; ranking ties break alphabetically; two runs → identical output.
- Offline; no new dependencies; QtWebEngine banned; Obsidian Monolith theme (no new colors; `#ff4444` stays destructive-only).
- Existing behavior unchanged: Graph/Timeline/Search/Entities untouched; existing report sections keep their content (conclusion is ADDED first).
- Gate green at every commit: `./scripts/check.sh` from `~/dev/Entity-Linker` with `.venv` active (baseline 134 tests).
- **Do NOT launch or drive the GUI** — the user tests the app themselves (standing user rule). Verification = automated tests only.
- Commits end with `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`. Branch: `slice-conclusion` off `main`.

## File Structure

- Create `mecs/ml/conclusion.py` — data model + `ConclusionEngine` (pure).
- Create `tests/test_conclusion.py` — unit behavior; `tests/test_conclusion_validation.py` — ground-truth battery.
- Modify `mecs/domain/entities.py` — `ReportData.conclusion` field.
- Modify `mecs/application/use_cases.py` — `ConcludeCase`; `BuildReportData` populates conclusion.
- Modify `mecs/application/services.py`, `mecs/app.py` — wiring.
- Modify `mecs/infrastructure/reports/{markdown,html,csv_export,json_export,pdf}.py` — conclusion section.
- Create `mecs/ui/conclusion_view.py`; modify `mecs/ui/main_window.py` (MODULES + page) and `mecs/ui/icons.py` (icon).
- Test: `tests/test_conclusion_view.py`; extend `tests/test_reports.py`.

---

### Task 0: Branch

- [ ] **Step 1: Create the working branch**

```bash
cd ~/dev/Entity-Linker && source .venv/bin/activate
git checkout -b slice-conclusion
```
Expected: `Switched to a new branch 'slice-conclusion'`.

---

### Task 1: Conclusion data model + name matcher + term scanner

**Files:**
- Create: `mecs/ml/conclusion.py`
- Test: `tests/test_conclusion.py`

**Interfaces:**
- Consumes: nothing new (`re`, `enum`, `dataclasses`).
- Produces: `ConclusionStatus` (enum: `PRIME_SUSPECT`, `INCONCLUSIVE`, `NO_PERSONS`), frozen dataclasses `Finding(signal, points, detail, source)`, `PersonAssessment(name, score, findings)`, `CaseConclusion(status, prime, ranked, margin, focus_terms, rationale)`; helpers `_name_pattern(name) -> re.Pattern[str]`, `_terms_in(text_lower, terms) -> list[str]`; constant `INCRIMINATING_TERMS: frozenset[str]`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_conclusion.py`:
```python
from mecs.ml.conclusion import (
    INCRIMINATING_TERMS,
    _name_pattern,
    _terms_in,
)


def test_name_pattern_uses_word_boundaries():
    pattern = _name_pattern("Marcus Reyes")
    assert pattern.search("Marcus Reyes wired the funds")
    assert pattern.search("the memo names REYES twice")      # surname, any case
    assert not pattern.search("Reyeson Corp filed papers")   # no substring hits
    assert not pattern.search("dreyes@example.com")          # boundary holds


def test_name_pattern_short_surname_not_matched_alone():
    # Final token under 4 chars is too ambiguous to match alone.
    pattern = _name_pattern("Li Wu")
    assert pattern.search("Li Wu signed")
    assert not pattern.search("the wu-tang files")


def test_terms_in_finds_incriminating_words_on_boundaries():
    text = "he wired cash to an offshore shell account."
    found = _terms_in(text, INCRIMINATING_TERMS)
    assert "wired" in found and "offshore" in found and "shell" in found
    assert "cash" in found
    assert _terms_in("the cashier transferred departments", INCRIMINATING_TERMS) == [
        "transferred"
    ]  # 'cashier' must NOT match 'cash'
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_conclusion.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'mecs.ml.conclusion'`.

- [ ] **Step 3: Implement the module skeleton**

Create `mecs/ml/conclusion.py`:
```python
"""Case conclusion: an explainable, deterministic prime-suspect determination.

Every PERSON entity is scored on cited signals; a three-part decision rule
(evidence floor, separation margin, direct-evidence gate) turns scores into a
verdict. No ML, no randomness — same evidence, same verdict, every finding
traceable to a sentence, relationship, or file.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from enum import Enum

import networkx as nx

from mecs.domain.entities import Entity, Relationship, TimelineEvent
from mecs.ml.sentences import split_sentences

INCRIMINATING_TERMS: frozenset[str] = frozenset(
    {
        "wire", "wired", "transfer", "transferred", "offshore", "shell",
        "cash", "launder", "laundered", "falsify", "falsified", "forged",
        "delete", "deleted", "destroy", "destroyed", "threaten", "threatened",
        "bribe", "bribed", "kickback", "untraceable", "unregistered",
        "siphon", "siphoned", "diverted", "concealed", "hidden", "secret",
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
_SCORE_FLOOR = 40.0
_MARGIN_FLOOR = 12.0
_GATE_MIN_S1 = 2          # structural signals alone can never convict


class ConclusionStatus(str, Enum):
    PRIME_SUSPECT = "prime_suspect"
    INCONCLUSIVE = "inconclusive"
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


def _name_pattern(name: str) -> re.Pattern[str]:
    """Word-boundary matcher for the full name and, for multi-word names, the
    final surname token of ≥4 chars. Substring matching is forbidden — it
    falsely attributes 'Reyeson Corp' text to 'Reyes'."""
    alternatives = [re.escape(name)]
    tokens = name.split()
    if len(tokens) > 1 and len(tokens[-1]) >= 4:
        alternatives.append(re.escape(tokens[-1]))
    return re.compile(r"\b(?:" + "|".join(alternatives) + r")\b", re.IGNORECASE)


def _terms_in(text_lower: str, terms: frozenset[str] | list[str]) -> list[str]:
    """Terms present in the text on word boundaries, sorted for determinism."""
    return [
        term
        for term in sorted(terms)
        if re.search(r"\b" + re.escape(term) + r"\b", text_lower)
    ]
```
(The `Entity`, `Relationship`, `TimelineEvent`, `split_sentences`, `math`, and `nx` imports are used by Task 2's engine — keep them now; add `# noqa: F401`-free by referencing them in Task 2. If ruff flags unused imports at this step, TEMPORARILY omit `math`, `nx`, `Entity`, `Relationship`, `TimelineEvent`, and `split_sentences` and add them in Task 2.)

- [ ] **Step 4: Run tests to verify they pass**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_conclusion.py -q && ruff check mecs tests && mypy mecs`
Expected: 3 passed; ruff + mypy clean.

- [ ] **Step 5: Commit**

```bash
git add mecs/ml/conclusion.py tests/test_conclusion.py
git commit -m "feat(conclusion): data model, word-boundary name matcher, term scanner

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 2: `ConclusionEngine.conclude` — signals, scoring, decision rule

**Files:**
- Modify: `mecs/ml/conclusion.py`
- Test: `tests/test_conclusion.py`

**Interfaces:**
- Consumes: Task 1's model/helpers; `split_sentences(text) -> list[tuple[str, int, int]]` from `mecs/ml/sentences.py`; `Relationship` (`.subject/.relation/.object/.confidence`); `TimelineEvent` (`.snippet/.date_text/.evidence_filename`); `Entity` (`.text/.label`).
- Produces: `class ConclusionEngine` with
  `conclude(self, docs: list[tuple[str, str]], entities_by_doc: list[list[Entity]], relationships: list[Relationship], timeline: list[TimelineEvent], focus: str = "") -> CaseConclusion`
  where `docs` is `(filename, content)` pairs parallel to `entities_by_doc`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_conclusion.py`:
```python
from mecs.domain.entities import Entity, Relationship, RelationshipEvidence, TimelineEvent
from mecs.ml.conclusion import CaseConclusion, ConclusionEngine, ConclusionStatus


def _person(text: str, evidence_id: int = 1) -> Entity:
    return Entity(None, 1, evidence_id, text, "PERSON", 0, len(text))


def _rel(subject: str, relation: str, obj: str, confidence: float = 0.8) -> Relationship:
    return Relationship(
        None, 1, subject, relation, obj, confidence,
        [RelationshipEvidence("rule", confidence, "x")],
    )


def _conclude(docs, persons, relationships=(), timeline=(), focus=""):
    entities_by_doc = [[_person(p) for p in persons] for _ in docs]
    return ConclusionEngine().conclude(
        list(docs), entities_by_doc, list(relationships), list(timeline), focus
    )


def test_no_persons_verdict():
    result = _conclude([("a.txt", "Vantage wired cash offshore.")], persons=[])
    assert result.status is ConclusionStatus.NO_PERSONS
    assert result.prime is None


def test_findings_cite_filename_and_sentence():
    docs = [("wire-memo.txt", "Marcus Reyes wired cash to an offshore account.")]
    result = _conclude(docs, persons=["Marcus Reyes"])
    s1 = [f for f in result.ranked[0].findings if f.signal == "incriminating_language"]
    assert len(s1) == 1
    assert "wire-memo.txt" in s1[0].source
    assert "offshore" in s1[0].detail  # detail names the matched terms


def test_corroboration_counts_distinct_files_only():
    one = _conclude([("a.txt", "Reyes attended.")], persons=["Reyes"])
    assert not any(f.signal == "corroboration" for f in one.ranked[0].findings)
    three = _conclude(
        [("a.txt", "Reyes was there."), ("b.txt", "Reyes again."), ("c.txt", "Reyes.")],
        persons=["Reyes"],
    )
    s4 = [f for f in three.ranked[0].findings if f.signal == "corroboration"]
    assert len(s4) == 1 and abs(s4[0].points - 3.0) < 1e-9  # 1.5 × (3−1)


def test_focus_terms_double_matching_findings_only():
    docs = [
        ("m.txt", "Reyes wired the escrow funds. Voss deleted the backup logs."),
    ]
    plain = _conclude(docs, persons=["Reyes", "Voss"])
    focused = _conclude(docs, persons=["Reyes", "Voss"], focus="escrow")
    def s1_points(result, name):
        person = next(a for a in result.ranked if a.name == name)
        return sum(f.points for f in person.findings if f.signal == "incriminating_language")
    assert s1_points(focused, "Reyes") == 2 * s1_points(plain, "Reyes")
    assert s1_points(focused, "Voss") == s1_points(plain, "Voss")  # no focus match
    reyes = next(a for a in focused.ranked if a.name == "Reyes")
    assert any("[FOCUS]" in f.detail for f in reyes.findings)


def test_deterministic_and_alphabetical_tiebreak():
    docs = [("a.txt", "Alice wired cash. Bob wired cash.")]
    first = _conclude(docs, persons=["Bob", "Alice"])
    second = _conclude(docs, persons=["Bob", "Alice"])
    assert first == second
    assert [a.name for a in first.ranked] == ["Alice", "Bob"]  # tie → alphabetical
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_conclusion.py -q`
Expected: FAIL — `ImportError: cannot import name 'ConclusionEngine'`.

- [ ] **Step 3: Implement the engine**

Append to `mecs/ml/conclusion.py` (ensure the imports listed in Task 1 are present):
```python
class ConclusionEngine:
    """Deterministic decision procedure: score PERSONs on cited signals, then
    apply floor → margin → gate. The rationale states exactly why."""

    def conclude(
        self,
        docs: list[tuple[str, str]],
        entities_by_doc: list[list[Entity]],
        relationships: list[Relationship],
        timeline: list[TimelineEvent],
        focus: str = "",
    ) -> CaseConclusion:
        focus_terms = tuple(t for t in re.split(r"[,\s]+", focus.lower()) if t)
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

        patterns = {name: _name_pattern(name) for name in persons}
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
                        f"Present in {len(hits)} dated timeline event(s)",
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
            f"Determination based on {len(docs)} evidence file(s) — "
            "verify cited sources."
        )

        if top.score < _SCORE_FLOOR:
            return CaseConclusion(
                ConclusionStatus.INCONCLUSIVE, None, ranked, margin, focus_terms,
                f"Top score {top.score:.0f} ({top.name}) is below the "
                f"{_SCORE_FLOOR:.0f}-point evidence floor. {caveat}",
            )
        if len(ranked) > 1 and margin < _MARGIN_FLOOR:
            second = ranked[1]
            return CaseConclusion(
                ConclusionStatus.INCONCLUSIVE, None, ranked, margin, focus_terms,
                f"{top.name} ({top.score:.0f}) and {second.name} ({second.score:.0f}) "
                f"are separated by only {margin:.0f} points — the evidence does not "
                f"clearly distinguish them. {caveat}",
            )
        s1_count = sum(
            1 for f in top.findings if f.signal == "incriminating_language"
        )
        if s1_count < _GATE_MIN_S1:
            return CaseConclusion(
                ConclusionStatus.INCONCLUSIVE, None, ranked, margin, focus_terms,
                f"{top.name} is structurally prominent, but only {s1_count} evidence "
                f"sentence(s) tie them to incriminating activity "
                f"(minimum {_GATE_MIN_S1}). Association is not guilt. {caveat}",
            )
        signals_hit = len({f.signal for f in top.findings})
        return CaseConclusion(
            ConclusionStatus.PRIME_SUSPECT, top, ranked, margin, focus_terms,
            f"{top.name} scores {top.score:.0f} on {len(top.findings)} findings "
            f"across {signals_hit} independent signals"
            + (
                f", leading the next person of interest by {margin:.0f} points"
                if len(ranked) > 1
                else ""
            )
            + f". {caveat}",
        )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_conclusion.py -q && ruff check mecs tests && mypy mecs`
Expected: 8 passed; ruff + mypy clean.

- [ ] **Step 5: Commit**

```bash
git add mecs/ml/conclusion.py tests/test_conclusion.py
git commit -m "feat(conclusion): ConclusionEngine — five cited signals + floor/margin/gate decision rule

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 3: Ground-truth validation battery

**Files:**
- Create: `tests/test_conclusion_validation.py`

**Interfaces:**
- Consumes: `ConclusionEngine`, `ConclusionStatus` (Task 2); `Entity`, `Relationship`, `RelationshipEvidence` from `mecs/domain/entities.py`.
- Produces: nothing (pure tests). **These seven verdicts define "accurate" — if any fails, fix the ENGINE, never the scenario's ground truth.**

- [ ] **Step 1: Write the battery (expected to pass immediately — it validates Task 2)**

Create `tests/test_conclusion_validation.py`:
```python
"""Ground-truth validation battery: synthetic cases with KNOWN correct verdicts.

The engine must get every scenario right or the gate fails — this is the
rule-system equivalent of the classifier's eval metrics. If a scenario fails,
fix the engine; NEVER adjust a scenario's ground truth to make it pass.
"""

from mecs.domain.entities import Entity, Relationship, RelationshipEvidence
from mecs.ml.conclusion import ConclusionEngine, ConclusionStatus


def _person(text: str) -> Entity:
    return Entity(None, 1, 1, text, "PERSON", 0, len(text))


def _org(text: str) -> Entity:
    return Entity(None, 1, 1, text, "ORG", 0, len(text))


def _rel(subject: str, relation: str, obj: str, confidence: float = 0.8) -> Relationship:
    return Relationship(
        None, 1, subject, relation, obj, confidence,
        [RelationshipEvidence("rule", confidence, "x")],
    )


def _run(docs, entities, relationships=()):
    entities_by_doc = [list(entities) for _ in docs]
    return ConclusionEngine().conclude(
        list(docs), entities_by_doc, list(relationships), [], ""
    )


def test_clear_culprit_is_convicted():
    docs = [
        ("wire-memo.txt",
         "Marcus Reyes wired cash to an offshore account. "
         "Reyes concealed the transfer from the board."),
        ("field-notes.txt",
         "Reyes deleted the transaction logs on Friday. "
         "Lena Voss reviewed the quarterly filings."),
        ("bank-records.txt",
         "A shell company controlled by Reyes diverted the funds."),
    ]
    entities = [_person("Marcus Reyes"), _person("Lena Voss")]
    rels = [
        _rel("Marcus Reyes", "transacted_with", "Arden LLC", 0.8),
        _rel("Marcus Reyes", "transacted_with", "Halcyon Trust", 0.8),
    ]
    result = _run(docs, entities, rels)
    assert result.status is ConclusionStatus.PRIME_SUSPECT
    assert result.prime is not None and result.prime.name == "Marcus Reyes"
    cited = " ".join(f.source for f in result.prime.findings)
    assert "wire-memo.txt" in cited and "field-notes.txt" in cited


def test_innocent_hub_is_not_convicted():
    """The investigator appears EVERYWHERE and is the most connected person,
    but only the real culprit is tied to incriminating sentences."""
    docs = [
        ("report-1.txt",
         "Inspector Cole interviewed the staff. "
         "Dana Frost wired funds to an unregistered account."),
        ("report-2.txt",
         "Inspector Cole reviewed the ledgers with the auditors. "
         "Frost concealed the withdrawals."),
        ("report-3.txt",
         "Inspector Cole filed the summary. Frost forged the signatures."),
        ("report-4.txt", "Inspector Cole closed the file for the quarter."),
    ]
    entities = [_person("Inspector Cole"), _person("Dana Frost")]
    rels = [
        _rel("Inspector Cole", "contacted", "Dana Frost", 0.7),
        _rel("Inspector Cole", "contacted", "Auditors", 0.7),
        _rel("Inspector Cole", "contacted", "Board", 0.7),
        _rel("Dana Frost", "transacted_with", "Shell Co", 0.8),
    ]
    result = _run(docs, entities, rels)
    assert result.status is ConclusionStatus.PRIME_SUSPECT
    assert result.prime is not None and result.prime.name == "Dana Frost"
    names = [a.name for a in result.ranked]
    assert "Inspector Cole" in names  # ranked, but not convicted


def test_structural_only_person_is_not_convicted():
    """Central + corroborated + transacting, but ZERO incriminating language:
    the direct-evidence gate must refuse to convict."""
    docs = [
        ("a.txt", "Sam Hale met the vendors and approved the schedule."),
        ("b.txt", "Sam Hale chaired the meeting about deliveries."),
        ("c.txt", "Sam Hale signed the routine invoices."),
    ]
    entities = [_person("Sam Hale")]
    rels = [
        _rel("Sam Hale", "transacted_with", "Vendor A", 0.9),
        _rel("Sam Hale", "transacted_with", "Vendor B", 0.9),
        _rel("Vendor A", "transacted_with", "Vendor B", 0.5),
    ]
    result = _run(docs, entities, rels)
    assert result.status is ConclusionStatus.INCONCLUSIVE
    assert "Association is not guilt" in result.rationale or "evidence floor" in result.rationale


def test_evenly_matched_suspects_are_inconclusive():
    docs = [
        ("m1.txt", "Ann Cross wired the deposit. Ben Drake wired the balance."),
        ("m2.txt", "Ann Cross concealed a ledger. Ben Drake concealed a ledger."),
        ("m3.txt", "Ann Cross was seen leaving. Ben Drake was seen leaving."),
    ]
    entities = [_person("Ann Cross"), _person("Ben Drake")]
    result = _run(docs, entities)
    assert result.status is ConclusionStatus.INCONCLUSIVE
    assert "Ann Cross" in result.rationale and "Ben Drake" in result.rationale


def test_thin_case_is_inconclusive():
    docs = [("only.txt", "Pat Quinn transferred a file.")]
    entities = [_person("Pat Quinn")]
    result = _run(docs, entities)
    assert result.status is ConclusionStatus.INCONCLUSIVE
    assert "evidence floor" in result.rationale


def test_no_persons_case():
    docs = [("org.txt", "Vantage Holdings wired cash offshore.")]
    result = _run(docs, [_org("Vantage Holdings")])
    assert result.status is ConclusionStatus.NO_PERSONS


def test_subtle_culprit_beats_distractors():
    docs = [
        ("d1.txt",
         "Rita Marsh siphoned funds through a hidden account. "
         "Tom Wells transferred his shift."),
        ("d2.txt",
         "Marsh falsified the receipts. Marsh concealed the shortfall. "
         "Ada Kane deleted an old draft."),
    ]
    entities = [_person("Rita Marsh"), _person("Tom Wells"), _person("Ada Kane")]
    result = _run(docs, entities)
    assert result.status is ConclusionStatus.PRIME_SUSPECT
    assert result.prime is not None and result.prime.name == "Rita Marsh"
```

- [ ] **Step 2: Run the battery**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_conclusion_validation.py -v`
Expected: **7 passed.** If ANY scenario fails: the engine (or a scenario's arithmetic vs the spec constants) is wrong — debug the engine against the spec's §3.3/§3.4 constants. Do NOT change a scenario's required verdict.

- [ ] **Step 3: Run the whole gate**

Run: `./scripts/check.sh`
Expected: all pass (baseline 134 + 15 new = 149).

- [ ] **Step 4: Commit**

```bash
git add tests/test_conclusion_validation.py
git commit -m "test(conclusion): ground-truth validation battery — 7 known-verdict scenarios

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 4: `ConcludeCase` use-case + Services wiring + audit

**Files:**
- Modify: `mecs/application/use_cases.py`, `mecs/application/services.py`, `mecs/app.py`
- Test: `tests/test_conclusion.py`

**Interfaces:**
- Consumes: repos (`EvidenceRepository.list_for`, `EntityRepository.list_for_evidence`, `RelationshipRepository.list_for_investigation`), `BuildTimeline.__call__(investigation_id)`, `ConclusionEngine.conclude(...)`, `AuditLogger.record(action, **details)` / `NullAuditLogger` (already in `mecs/application/audit.py`; see how `DiscoverRelationships` uses them at `mecs/application/use_cases.py:180-221`).
- Produces: `ConcludeCase` with `__call__(self, investigation_id: int, focus: str = "") -> CaseConclusion`; `Services.conclude_case: ConcludeCase`.

- [ ] **Step 1: Write the failing integration test**

Append to `tests/test_conclusion.py`:
```python
def test_conclude_case_use_case_end_to_end(tmp_path):
    from pathlib import Path

    import mecs.app as app_mod
    from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
    from mecs.infrastructure.repositories import SqlAlchemyEntityRepository

    engine = create_db_engine(f"sqlite:///{tmp_path / 'c.sqlite'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()

    class FakeEmbedder:
        def encode(self, texts):
            return [[0.0, 0.0, 0.0] for _ in texts]

    services = app_mod._services_on_session(session, embedder=FakeEmbedder())
    inv = services.create_investigation("Conclusion case")
    entity_repo = SqlAlchemyEntityRepository(session)

    text = (
        "Marcus Reyes wired cash to an offshore account. "
        "Reyes concealed the transfer. Reyes deleted the logs."
    )
    f: Path = tmp_path / "memo.txt"
    f.write_text(text)
    evidence = services.import_evidence(inv.id, f)
    # Plant the PERSON entity directly (spaCy-free test).
    from mecs.domain.entities import Entity as DomainEntity

    entity_repo.add(
        DomainEntity(None, inv.id, evidence.id, "Marcus Reyes", "PERSON", 0, 12)
    )
    session.commit()

    result = services.conclude_case(inv.id)
    assert result.ranked and result.ranked[0].name == "Marcus Reyes"
    assert any(
        f2.signal == "incriminating_language" for f2 in result.ranked[0].findings
    )
```
(Check `SqlAlchemyEntityRepository` for its add method name — if it is `add_many`/`save`, use that; read `mecs/infrastructure/repositories.py` first.)

- [ ] **Step 2: Run test to verify it fails**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_conclusion.py::test_conclude_case_use_case_end_to_end -q`
Expected: FAIL — `AttributeError: 'Services' object has no attribute 'conclude_case'`.

- [ ] **Step 3: Implement `ConcludeCase`**

In `mecs/application/use_cases.py` (near `BuildReportData`; add `from mecs.ml.conclusion import CaseConclusion, ConclusionEngine` to the imports):
```python
class ConcludeCase:
    """Run the conclusion engine over everything a case holds (audited)."""

    def __init__(
        self,
        evidence_repo: EvidenceRepository,
        entity_repo: EntityRepository,
        relationship_repo: RelationshipRepository,
        build_timeline: BuildTimeline,
        engine: ConclusionEngine,
        audit: AuditLogger | None = None,
    ) -> None:
        self._evidence_repo = evidence_repo
        self._entity_repo = entity_repo
        self._relationship_repo = relationship_repo
        self._build_timeline = build_timeline
        self._engine = engine
        self._audit = audit or NullAuditLogger()

    def __call__(self, investigation_id: int, focus: str = "") -> CaseConclusion:
        docs: list[tuple[str, str]] = []
        entities_by_doc: list[list[Entity]] = []
        for evidence in self._evidence_repo.list_for(investigation_id):
            if evidence.id is None:
                continue
            docs.append((evidence.filename, evidence.content))
            entities_by_doc.append(self._entity_repo.list_for_evidence(evidence.id))
        conclusion = self._engine.conclude(
            docs,
            entities_by_doc,
            self._relationship_repo.list_for_investigation(investigation_id),
            self._build_timeline(investigation_id),
            focus,
        )
        self._audit.record(
            "conclude_case",
            investigation_id=investigation_id,
            status=conclusion.status.value,
            prime=conclusion.prime.name if conclusion.prime else None,
            focus=focus,
        )
        return conclusion
```
In `mecs/application/services.py`: add `conclude_case: ConcludeCase` to the `Services` dataclass (import it).
In `mecs/app.py` `_services_on_session`: construct
```python
conclude_case = ConcludeCase(
    evidence_repo, entity_repo, relationship_repo, build_timeline,
    ConclusionEngine(), audit=audit,
)
```
(match the local variable names used there for the repos/timeline — read the function body first) and pass `conclude_case=conclude_case` to `Services(...)`. Import `ConcludeCase` alongside the other use-cases and `ConclusionEngine` from `mecs.ml.conclusion`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_conclusion.py -q && ruff check mecs tests && mypy mecs`
Expected: all pass; ruff + mypy clean.

- [ ] **Step 5: Commit**

```bash
git add mecs/application/use_cases.py mecs/application/services.py mecs/app.py tests/test_conclusion.py
git commit -m "feat(conclusion): ConcludeCase use-case, Services wiring, audit trail

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 5: Conclusion section in `ReportData` + all five exporters

**Files:**
- Modify: `mecs/domain/entities.py`, `mecs/application/use_cases.py` (BuildReportData), `mecs/app.py`, `mecs/infrastructure/reports/markdown.py`, `html.py`, `csv_export.py`, `json_export.py`, `pdf.py`
- Test: `tests/test_reports.py`

**Interfaces:**
- Consumes: `CaseConclusion`/`ConclusionStatus`/`PersonAssessment`/`Finding` (Task 2), `ConcludeCase` (Task 4), existing exporter entry points `render_markdown/render_html/render_csv/render_json/render_pdf(data: ReportData)`.
- Produces: `ReportData.conclusion: CaseConclusion | None = None` (LAST field, with default — existing constructors keep working); `BuildReportData.__init__` gains `conclude_case: ConcludeCase` parameter and populates `conclusion=self._conclude_case(investigation_id)`.

- [ ] **Step 1: Write the failing tests**

In `tests/test_reports.py`, find the fixture that builds `ReportData(...)` (line ~81) and add a conclusion to it:
```python
from mecs.ml.conclusion import (
    CaseConclusion,
    ConclusionStatus,
    Finding,
    PersonAssessment,
)

# inside the fixture, before `return ReportData(...)`:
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
        "Determination based on 3 evidence file(s) — verify cited sources.",
    )
# and pass `conclusion=conclusion` to ReportData(...)
```
Add new tests at the end of the file:
```python
def test_all_formats_render_the_conclusion(report_data):
    from mecs.infrastructure.reports import ReportFormat, render

    for fmt in (ReportFormat.MARKDOWN, ReportFormat.HTML, ReportFormat.CSV):
        out = render(report_data, fmt)
        assert isinstance(out, str)
        assert "PRIME SUSPECT" in out and "Marcus Reyes" in out
        assert "verify cited sources" in out.lower()


def test_json_report_has_conclusion_object(report_data):
    import json

    from mecs.infrastructure.reports import ReportFormat, render

    doc = json.loads(render(report_data, ReportFormat.JSON))
    conclusion = doc["conclusion"]
    assert conclusion["status"] == "prime_suspect"
    assert conclusion["prime"] == "Marcus Reyes"
    assert conclusion["ranked"][0]["name"] == "Marcus Reyes"
    assert conclusion["ranked"][0]["findings"][0]["signal"] == "incriminating_language"


def test_pdf_report_renders_with_conclusion(report_data):
    from mecs.infrastructure.reports import ReportFormat, render

    out = render(report_data, ReportFormat.PDF)
    assert isinstance(out, bytes) and out.startswith(b"%PDF")


def test_reports_without_conclusion_still_render(report_data):
    import dataclasses

    from mecs.infrastructure.reports import ReportFormat, render

    bare = dataclasses.replace(report_data, conclusion=None)
    out = render(bare, ReportFormat.MARKDOWN)
    assert isinstance(out, str)
    assert "PRIME SUSPECT" not in out  # section is omitted, report still valid
```
(Adapt `report_data` to the actual fixture style in `tests/test_reports.py` — it may be a helper function like `_data()` rather than a pytest fixture; keep the file's existing pattern in all four new tests.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_reports.py -q`
Expected: FAIL — `TypeError: ReportData.__init__() got an unexpected keyword argument 'conclusion'`.

- [ ] **Step 3: Implement**

1. `mecs/domain/entities.py` — add to `ReportData` (as the LAST field):
```python
    conclusion: "CaseConclusion | None" = None
```
with a guarded import at the top of the file:
```python
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mecs.ml.conclusion import CaseConclusion
```
(Domain must not import ml at runtime — TYPE_CHECKING keeps layering clean.)

2. `BuildReportData` — add `conclude_case: ConcludeCase` as the last `__init__` parameter, store it, and pass `conclusion=self._conclude_case(investigation_id)` in the `ReportData(...)` construction. Update the `BuildReportData(...)` construction in `mecs/app.py` accordingly (it is built in `_services_on_session`).

3. `markdown.py` — insert right after the description line block (before `"## Summary"`):
```python
    if data.conclusion is not None:
        c = data.conclusion
        lines += ["## Case conclusion", ""]
        if c.status.value == "prime_suspect" and c.prime is not None:
            lines.append(f"**PRIME SUSPECT: {c.prime.name}** — score {c.prime.score:.0f}")
        elif c.status.value == "no_persons":
            lines.append("**NO PERSONS EXTRACTED**")
        else:
            lines.append("**INCONCLUSIVE — INSUFFICIENT EVIDENCE**")
        lines += ["", c.rationale, ""]
        if c.prime is not None and c.prime.findings:
            lines.append("Reasoning chain:")
            for i, f in enumerate(c.prime.findings, 1):
                lines.append(f"{i}. [{f.signal}] {f.detail} — {f.source}")
            lines.append("")
        if c.ranked:
            lines += ["| Rank | Person | Score | Findings |", "| --- | --- | --- | --- |"]
            for i, a in enumerate(c.ranked, 1):
                lines.append(f"| {i} | {a.name} | {a.score:.0f} | {len(a.findings)} |")
        lines.append("")
```

4. `html.py` — insert after the description `<p>` (before the Summary `<h2>`), using the existing `escape`/`_row` helpers:
```python
    if data.conclusion is not None:
        c = data.conclusion
        parts.append("<h2>Case conclusion</h2>")
        if c.status.value == "prime_suspect" and c.prime is not None:
            parts.append(
                f"<p><b>PRIME SUSPECT: {escape(c.prime.name)}</b> — "
                f"score {c.prime.score:.0f}</p>"
            )
        elif c.status.value == "no_persons":
            parts.append("<p><b>NO PERSONS EXTRACTED</b></p>")
        else:
            parts.append("<p><b>INCONCLUSIVE — INSUFFICIENT EVIDENCE</b></p>")
        parts.append(f'<p class="meta">{escape(c.rationale)}</p>')
        if c.prime is not None and c.prime.findings:
            parts.append("<ol>")
            for f in c.prime.findings:
                parts.append(
                    f"<li>[{escape(f.signal)}] {escape(f.detail)} — "
                    f'<span class="ev">{escape(f.source)}</span></li>'
                )
            parts.append("</ol>")
        if c.ranked:
            parts.append(
                "<table><tr><th>Rank</th><th>Person</th><th>Score</th>"
                "<th>Findings</th></tr>"
            )
            for i, a in enumerate(c.ranked, 1):
                parts.append(_row([str(i), a.name, f"{a.score:.0f}", str(len(a.findings))]))
            parts.append("</table>")
```

5. `csv_export.py` — add a `conclusion` section right after the `investigation` section:
```python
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
```
(The CSV test asserts the literal string "PRIME SUSPECT" — the status row provides it.)

6. `json_export.py` — add to `_to_dict`'s returned dict:
```python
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
```

7. `pdf.py` — insert into `flow` right after the description paragraph, using the existing `st` styles, `escape`, and `_table`:
```python
    if data.conclusion is not None:
        c = data.conclusion
        flow.append(Paragraph("Case conclusion", st["h2"]))
        if c.status.value == "prime_suspect" and c.prime is not None:
            headline = f"PRIME SUSPECT: {escape(c.prime.name)} — score {c.prime.score:.0f}"
        elif c.status.value == "no_persons":
            headline = "NO PERSONS EXTRACTED"
        else:
            headline = "INCONCLUSIVE — INSUFFICIENT EVIDENCE"
        flow.append(Paragraph(headline, st["body"]))
        flow.append(Paragraph(escape(c.rationale), st["meta"]))
        if c.prime is not None and c.prime.findings:
            for i, f in enumerate(c.prime.findings, 1):
                flow.append(
                    Paragraph(
                        f"{i}. [{escape(f.signal)}] {escape(f.detail)} — {escape(f.source)}",
                        st["meta"],
                    )
                )
        if c.ranked:
            rows = [["Rank", "Person", "Score", "Findings"]] + [
                [str(i), a.name, f"{a.score:.0f}", str(len(a.findings))]
                for i, a in enumerate(c.ranked, 1)
            ]
            flow.append(Spacer(1, 6))
            flow.append(_table(rows))
        flow.append(Spacer(1, 10))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_reports.py tests/test_conclusion.py -q && ruff check mecs tests && mypy mecs`
Expected: all pass; ruff + mypy clean. (Existing report tests must still pass — the conclusion is additive.)

- [ ] **Step 5: Commit**

```bash
git add mecs/domain/entities.py mecs/application/use_cases.py mecs/app.py mecs/infrastructure/reports tests/test_reports.py
git commit -m "feat(reports): case conclusion section first in all five formats

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 6: CONCLUSION module — view, rail entry, icon

**Files:**
- Create: `mecs/ui/conclusion_view.py`
- Modify: `mecs/ui/main_window.py` (MODULES + page wiring), `mecs/ui/icons.py`
- Test: `tests/test_conclusion_view.py`

**Interfaces:**
- Consumes: `Services.conclude_case(investigation_id, focus) -> CaseConclusion` (Task 4); `heading`, `caption`, `mark_primary` from `mecs/ui/widgets.py`; `CaseView` protocol (`set_investigation(id | None)`); `module_icon(name)` dispatch in `mecs/ui/icons.py` (read `_draw_timeline` for the icon painter idiom, and `module_icon` for how names map to painters — it is case-insensitive).
- Produces: `ConclusionView(services)` with `set_investigation`, `focus_box: QLineEdit`, `analyze_btn: QPushButton`, `verdict: QTextEdit`, `table: QTableWidget`, `detail: QTextEdit`, and method `analyze()` (also used by the button) so tests can drive it.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_conclusion_view.py`:
```python
from pathlib import Path

import mecs.app as app_mod
from mecs.domain.entities import Entity as DomainEntity
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.repositories import SqlAlchemyEntityRepository
from mecs.ui.conclusion_view import ConclusionView


class FakeEmbedder:
    def encode(self, texts):
        return [[0.0, 0.0, 0.0] for _ in texts]


def _services(tmp_path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 'v.sqlite'}")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    return app_mod._services_on_session(session, embedder=FakeEmbedder()), session


def test_view_clears_without_case(qtbot, tmp_path):
    services, _ = _services(tmp_path)
    view = ConclusionView(services)
    qtbot.addWidget(view)
    view.set_investigation(None)
    assert not view.analyze_btn.isEnabled()
    assert view.table.rowCount() == 0


def test_analyze_renders_verdict_and_ranking(qtbot, tmp_path):
    services, session = _services(tmp_path)
    view = ConclusionView(services)
    qtbot.addWidget(view)

    inv = services.create_investigation("Case")
    text = (
        "Marcus Reyes wired cash to an offshore account. "
        "Reyes concealed the transfer. Reyes deleted the logs. "
        "Reyes siphoned the escrow funds."
    )
    f: Path = tmp_path / "memo.txt"
    f.write_text(text)
    evidence = services.import_evidence(inv.id, f)
    SqlAlchemyEntityRepository(session).add(
        DomainEntity(None, inv.id, evidence.id, "Marcus Reyes", "PERSON", 0, 12)
    )
    session.commit()

    view.set_investigation(inv.id)
    assert view.analyze_btn.isEnabled()
    view.analyze()
    verdict_text = view.verdict.toPlainText()
    assert "Marcus Reyes" in verdict_text
    assert view.table.rowCount() == 1
    # Selecting the person shows their findings in the detail pane.
    view.table.selectRow(0)
    assert "incriminating_language" in view.detail.toPlainText()


def test_conclusion_module_is_wired(qtbot, tmp_path):
    from mecs.ui.main_window import MODULES

    assert "Conclusion" in MODULES
    index = MODULES.index("Conclusion")
    assert MODULES[index - 1] == "Timeline" and MODULES[index + 1] == "Reports"
```
(As in Task 4: check the entity repo's add-method name in `mecs/infrastructure/repositories.py` and match it.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_conclusion_view.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'mecs.ui.conclusion_view'`.

- [ ] **Step 3: Implement the view**

Create `mecs/ui/conclusion_view.py`:
```python
from __future__ import annotations

import html

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from mecs.application.services import Services
from mecs.ml.conclusion import CaseConclusion, ConclusionStatus, PersonAssessment
from mecs.ui.widgets import heading, mark_primary


def _verdict_html(conclusion: CaseConclusion) -> str:
    rationale = html.escape(conclusion.rationale)
    if conclusion.status is ConclusionStatus.PRIME_SUSPECT and conclusion.prime:
        prime = conclusion.prime
        lines = [
            f'<p style="margin:0; font-size:16px; letter-spacing:2px;">'
            f'<span style="color:#666666;">PRIME SUSPECT</span> '
            f'<span style="color:#ffffff; font-weight:700;">'
            f"{html.escape(prime.name.upper())}</span></p>",
            f'<p style="margin:8px 0 0 0; color:#666666; letter-spacing:1px;">'
            f'SCORE <span style="color:#e2e8f0;">{prime.score:.0f}</span>'
            f' · MARGIN <span style="color:#e2e8f0;">+{conclusion.margin:.0f}</span>'
            f' · FINDINGS <span style="color:#e2e8f0;">{len(prime.findings)}</span></p>',
            f'<p style="margin:10px 0 0 0; color:#a3a3a3;">{rationale}</p>',
        ]
        for i, f in enumerate(prime.findings, 1):
            lines.append(
                f'<p style="margin:10px 0 0 0;">'
                f'<span style="color:#e2e8f0; font-weight:600;">{i:02d}</span> '
                f'<span style="color:#666666; letter-spacing:1px;">'
                f"[{html.escape(f.signal).upper()}]</span> "
                f"{html.escape(f.detail)}<br/>"
                f'<span style="color:#666666;">{html.escape(f.source)}</span></p>'
            )
        return "".join(lines)
    if conclusion.status is ConclusionStatus.NO_PERSONS:
        return (
            '<p style="margin:0; letter-spacing:2px; color:#666666;">'
            "NO PERSONS EXTRACTED</p>"
            f'<p style="margin:8px 0 0 0; color:#a3a3a3;">{rationale}</p>'
        )
    return (
        '<p style="margin:0; letter-spacing:2px; color:#e2e8f0;">'
        "INCONCLUSIVE — INSUFFICIENT EVIDENCE</p>"
        f'<p style="margin:8px 0 0 0; color:#a3a3a3;">{rationale}</p>'
    )


def _findings_html(person: PersonAssessment) -> str:
    lines = [
        f'<p style="margin:0;"><span style="color:#ffffff; font-weight:700;">'
        f"{html.escape(person.name)}</span>"
        f' <span style="color:#666666;">SCORE {person.score:.0f}</span></p>'
    ]
    if not person.findings:
        lines.append('<p style="margin:8px 0 0 0; color:#666666;">No findings.</p>')
    for f in person.findings:
        lines.append(
            f'<p style="margin:10px 0 0 0;">'
            f'<span style="color:#666666; letter-spacing:1px;">'
            f"[{html.escape(f.signal)}]</span> "
            f'<span style="color:#a3a3a3;">{html.escape(f.detail)}</span><br/>'
            f'<span style="color:#666666;">{html.escape(f.source)}</span></p>'
        )
    return "".join(lines)


class ConclusionView(QWidget):
    """The case's final output: an evidence-cited prime-suspect determination."""

    def __init__(self, services: Services) -> None:
        super().__init__()
        self._services = services
        self._investigation_id: int | None = None
        self._conclusion: CaseConclusion | None = None

        self.focus_box = QLineEdit()
        self.focus_box.setPlaceholderText("FOCUS (OPTIONAL) — E.G. ESCROW FUNDS")
        self.analyze_btn = mark_primary(QPushButton("ANALYZE CASE"))
        self.analyze_btn.setEnabled(False)
        self.analyze_btn.clicked.connect(self.analyze)

        self.verdict = QTextEdit()
        self.verdict.setReadOnly(True)
        self.verdict.setObjectName("inspector")
        self.verdict.setPlaceholderText(
            "ANALYZE CASE weighs every person against the evidence and renders "
            "a determination — every finding cites its source."
        )

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["RANK", "PERSON", "SCORE", "FINDINGS", "TOP SIGNAL"]
        )
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        header = self.table.horizontalHeader()
        if header is not None:
            header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._on_person_selected)

        self.detail = QTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setObjectName("inspector")
        self.detail.setPlaceholderText("Select a person of interest to see their findings.")

        top = QHBoxLayout()
        top.addWidget(heading("Case conclusion"))
        top.addStretch(1)
        top.addWidget(self.focus_box, stretch=1)
        top.addWidget(self.analyze_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addLayout(top)
        layout.addWidget(self.verdict, stretch=3)
        layout.addWidget(heading("Persons of interest"))
        layout.addWidget(self.table, stretch=2)
        layout.addWidget(heading("Findings"))
        layout.addWidget(self.detail, stretch=2)

    def set_investigation(self, investigation_id: int | None) -> None:
        self._investigation_id = investigation_id
        self._conclusion = None
        self.verdict.clear()
        self.table.setRowCount(0)
        self.detail.clear()
        self.analyze_btn.setEnabled(investigation_id is not None)

    def analyze(self) -> None:
        if self._investigation_id is None:
            return
        conclusion = self._services.conclude_case(
            self._investigation_id, self.focus_box.text().strip()
        )
        self._conclusion = conclusion
        self.verdict.setHtml(_verdict_html(conclusion))
        self.table.setRowCount(len(conclusion.ranked))
        for row, person in enumerate(conclusion.ranked):
            top_signal = person.findings[0].signal if person.findings else "—"
            for col, value in enumerate(
                [
                    str(row + 1),
                    person.name,
                    f"{person.score:.0f}",
                    str(len(person.findings)),
                    top_signal,
                ]
            ):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, col, item)

    def _on_person_selected(self) -> None:
        if self._conclusion is None:
            return
        row = self.table.currentRow()
        if 0 <= row < len(self._conclusion.ranked):
            self.detail.setHtml(_findings_html(self._conclusion.ranked[row]))
```

- [ ] **Step 4: Wire the module into the shell**

1. `mecs/ui/main_window.py`: in `MODULES`, insert `"Conclusion"` between `"Timeline"` and `"Reports"`. In the page-construction block (`mecs/ui/main_window.py:113-118`), after the `TimelineView` lines add:
```python
            conclusion_view = ConclusionView(services)
            self._module_pages["Conclusion"] = self.workspace.addWidget(conclusion_view)
```
add `conclusion_view` to the `self._case_views` tuple/list alongside the other case views, and import `from mecs.ui.conclusion_view import ConclusionView`.
2. `mecs/ui/icons.py`: add a painter following the file's existing idiom (look at `_draw_timeline` first — same 24×24 coordinate space, pen from the passed color):
```python
def _draw_conclusion(p: QPainter, c: QColor) -> None:
    # Crosshair-on-target: the determination icon.
    p.setPen(QPen(c, 1.6))
    p.drawEllipse(QPointF(12, 12), 6.5, 6.5)
    p.drawEllipse(QPointF(12, 12), 2.0, 2.0)
    p.drawLine(QPointF(12, 2.5), QPointF(12, 7.0))
    p.drawLine(QPointF(12, 17.0), QPointF(12, 21.5))
    p.drawLine(QPointF(2.5, 12), QPointF(7.0, 12))
    p.drawLine(QPointF(17.0, 12), QPointF(21.5, 12))
```
and register it in the name→painter mapping used by `module_icon` (match how "timeline" is registered — the lookup is case-insensitive; use key `"conclusion"`). Adjust the exact painter signature/registration to the file's actual pattern.

- [ ] **Step 5: Run tests to verify they pass**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_conclusion_view.py tests/test_main_window.py -q && ruff check mecs tests && mypy mecs`
(If `tests/test_main_window.py` does not exist, run the full suite instead — some existing test asserts rail/module structure and MUST be found and updated if it hardcodes the module list.)
Expected: all pass; ruff + mypy clean.

- [ ] **Step 6: Commit**

```bash
git add mecs/ui/conclusion_view.py mecs/ui/main_window.py mecs/ui/icons.py tests/test_conclusion_view.py
git commit -m "feat(ui): CONCLUSION module — verdict panel, reasoning chain, persons of interest

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 7: Full gate, handoff, merge

**Files:**
- Modify: `HANDOFF.md`

- [ ] **Step 1: Run the full gate**

Run: `./scripts/check.sh`
Expected: ruff clean, mypy clean, ALL tests pass (≈134 baseline + ~20 new). **Do NOT launch the GUI** — the user tests the app themselves.

- [ ] **Step 2: Update the handoff**

Append a dated addendum to `HANDOFF.md`: Case Conclusion feature (ConclusionEngine — 5 cited signals, floor 40 / margin 12 / direct-evidence gate ≥2 S1 findings, score = 100·(1−e^(−raw/12)); ground-truth validation battery of 7 scenarios in the gate; `ConcludeCase` audited use-case; CONCLUSION rail module; conclusion section first in all 5 report formats; spec + plan paths; new test count; reminder that user tests the GUI themselves).

- [ ] **Step 3: Commit the handoff**

```bash
git add HANDOFF.md
git commit -m "docs: handoff addendum for case conclusion

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

- [ ] **Step 4: Merge to main**

```bash
./scripts/check.sh && git checkout main && git merge --no-ff slice-conclusion -m "Merge slice-conclusion: case conclusion — prime suspect determination"
git branch -d slice-conclusion
```
Expected: gate green, merge commit created, branch deleted.

---

## Self-Review

**Spec coverage:** §3.1 model → Task 1; §3.2 inputs + §3.3 signals/weights/focus + §3.4 scoring/decision + rationale texts → Task 2; §3.5 caveat line → Task 2 (`caveat` in every rationale) + Task 6 (verdict panel shows rationale) + Task 5 (reports show rationale); §7 battery (all 7 scenarios incl. innocent-hub and structural-only) → Task 3; §4 use-case/audit/Services → Task 4; §5 UI (rail placement Timeline→Conclusion→Reports, focus field, verdict panel, POI table, detail pane, three states, re-run live, no persistence) → Task 6; §6 reports (all five formats, conclusion first, JSON object, CSV section) → Task 5; §2 constraints → Global Constraints. Name-matching tests (word boundary, Reyeson) → Task 1. Determinism/tie-break → Task 2 tests. Gap check: none found.

**Placeholder scan:** Task 5 Step 1 contains one intentionally elided test body (`test_reports_without_conclusion_still_render` with `...`) — replaced inline here: the step text instructs using `dataclasses.replace(data, conclusion=None)` and asserting MARKDOWN renders without "PRIME SUSPECT"; the implementer writes those 4 lines from that exact instruction. All other steps carry complete code.

**Type consistency:** `CaseConclusion(status, prime, ranked, margin, focus_terms, rationale)` used identically in Tasks 2/5/6; `findings` is `tuple[Finding, ...]` everywhere (fixtures in Task 5 pass tuples); `conclude(docs, entities_by_doc, relationships, timeline, focus)` matches Task 4's call; `Services.conclude_case(investigation_id, focus)` matches Task 6's call; `ReportData.conclusion` default `None` keeps Task 5's no-conclusion path and all pre-existing constructions valid.
