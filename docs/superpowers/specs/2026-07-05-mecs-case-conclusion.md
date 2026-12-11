# MECS — Case Conclusion (Prime Suspect Determination)

_Spec date: 2026-07-05_

## 1. Goal

Give MECS a **final output**: an evidence-backed DECISION naming the prime suspect of a
case — not a prediction. A new CONCLUSION module analyzes everything the case holds
(evidence text, entities, relationships, timeline) with explainable rule-based signals,
and renders a verdict with a cited reasoning chain plus a ranked persons-of-interest
table. The conclusion also becomes the top section of every exported report.

**Decisions locked (from brainstorming):**
- **Framing:** "PRIME SUSPECT: <name>" — decisive but professional; never the word
  "guilty" (that is a court's determination, not a tool's).
- **Question source:** automatic analysis by default, with an **optional focus field**
  (free-text terms like "escrow funds") that boosts matching findings.
- **Placement:** a dedicated CONCLUSION page in the left rail + a section in all report
  formats (MD/HTML/CSV/JSON/PDF).
- **Honesty rule:** if the evidence does not clearly separate one person, the verdict is
  **INCONCLUSIVE** with the gap spelled out. Never fabricate certainty.

## 2. Non-goals / constraints

- No ML prediction and no LLM: the verdict is a deterministic rule-based decision;
  same inputs → same verdict. (Matches the engine's explainability ethos.)
- Offline-only, existing dependencies only (NetworkX is already a dependency).
- QtWebEngine stays banned. Obsidian Monolith theme; no new colors beyond the existing
  vocabulary (verdict emphasis uses the existing silver/white; INCONCLUSIVE uses muted
  ink — the one red `#ff4444` stays reserved for destructive actions).
- Existing outputs unchanged: Graph/Timeline/Search/Entities behave as before.

## 3. The verdict engine — `mecs/ml/conclusion.py` (pure, no Qt, no DB)

### 3.1 Data model (frozen dataclasses)

```python
class Finding:            # one cited reason
    signal: str           # signal id, e.g. "incriminating_language"
    points: float         # contribution to the raw score
    detail: str           # human sentence, e.g. 'Named in wire-transfer sentence'
    source: str           # citation, e.g. 'wire-memo.txt: "…wired $2M offshore…"'

class PersonAssessment:
    name: str
    score: float          # normalized 0..100
    findings: list[Finding]   # sorted by points desc

class CaseConclusion:
    status: ConclusionStatus  # PRIME_SUSPECT | INCONCLUSIVE | NO_PERSONS
    prime: PersonAssessment | None   # set iff status == PRIME_SUSPECT
    ranked: list[PersonAssessment]   # all persons, score desc
    margin: float         # top score − runner-up score (0 if <2 persons)
    focus_terms: list[str]
    rationale: str        # one paragraph: why this verdict (or why inconclusive)
```

### 3.2 Inputs

`ConclusionEngine.conclude(docs, entities_by_doc, relationships, timeline, focus) -> CaseConclusion`

- `docs: list[tuple[str, str]]` — (filename, content) per evidence file.
- `entities_by_doc: list[list[Entity]]` — parallel to docs (from the entity repo).
- `relationships: list[Relationship]` — the aggregated, deduped relationships.
- `timeline: list[TimelineEvent]` — from `BuildTimeline`.
- `focus: str` — optional; split on whitespace/commas into lowercase focus terms.

**Suspect pool:** entities with `label == "PERSON"` (unique by text). Known limitation:
spaCy occasionally mislabels a person as ORG; such a person cannot be assessed
(documented, not worked around).

### 3.3 Signals (explicit weights; every finding cites its source)

| # | Signal id | What it measures | Points |
|---|-----------|------------------|--------|
| S1 | `incriminating_language` | Person named in a sentence (via `split_sentences` + `entities_in` from `mecs/ml/sentences.py`) that contains a suspicious term from `INCRIMINATING_TERMS` (wire, wired, transfer, transferred, offshore, shell, cash, launder, falsify, falsified, forged, delete, deleted, destroy, destroyed, threaten, threatened, bribe, bribed, kickback, untraceable, unregistered, siphon, siphoned, diverted, concealed, hidden, secret) | **3.0 per sentence** (each a separate Finding citing filename + sentence excerpt ≤120 chars) |
| S2 | `financial_flow` | Each `transacted_with` relationship touching the person | **2.0 × relationship confidence** per edge (cites "A transacted_with B, confidence 0.83") |
| S3 | `network_centrality` | NetworkX betweenness centrality on the undirected relationship graph (all relations, unweighted) | **6.0 × betweenness** (one Finding: "connects otherwise-separate parts of the network, centrality 0.42") |
| S4 | `corroboration` | Number of DISTINCT evidence files whose text mentions the person | **1.5 × (files − 1)** — a single source scores 0 (one Finding listing the filenames) |
| S5 | `timeline_presence` | Timeline events whose snippet mentions the person | **0.5 per event, capped at 3.0** (one Finding citing the dated snippets count) |

**Focus boost:** when focus terms are given, any S1 sentence-finding whose sentence also
contains a focus term gets **×2 points**, and the finding is marked `[FOCUS]` in its
detail. No other signal changes — focus steers attention, it does not invent evidence.

**Person-name matching (correctness-critical):** case-insensitive **word-boundary
regex** on the full entity text and, for multi-word names, on the final surname token
(≥4 chars) — `\bReyes\b` matches "Marcus Reyes wired…" but never "Reyeson Corp".
Plain substring matching is forbidden (false attribution risk).

### 3.4 Scoring and the decision rule

- `raw(person) = Σ finding.points`
- **Normalization:** `score = 100 × (1 − exp(−raw / 12.0))` — a saturating curve, NOT
  relative to the top person, so scores are absolute, comparable across cases, and
  never reach 100. (Raw 12 ≈ 63 points; raw 6 ≈ 39 — just under the verdict floor.)
- **Decision rule (the "decision, not prediction" core) — ALL three must hold:**
  1. **Evidence floor:** top score ≥ **40.0**.
  2. **Separation:** (top − runner-up) ≥ **12.0** (waived when exactly one person).
  3. **Direct-evidence gate:** the top person has ≥ **2** `incriminating_language`
     findings. Structural signals alone (centrality, corroboration, transactions)
     can NEVER convict — an investigator, victim, or record-keeper is often the most
     *connected* person in a case without being culpable. Association is not guilt.
  - Otherwise `INCONCLUSIVE`; `rationale` states exactly which condition failed
    (e.g. "Top score 33 below the 40-point evidence floor", "Reyes (61) and Voss (54)
    are separated by only 7 points — the evidence does not clearly distinguish them",
    or "Voss is highly connected but no evidence sentence ties her to incriminating
    activity").
  - `NO_PERSONS` when the case has no PERSON entities.
- Deterministic: no randomness anywhere; ties in ranking break alphabetically.

### 3.5 Accuracy limits (stated honestly, by design)

- The output is only as good as the evidence text: the engine cannot detect negation
  ("did NOT wire the funds" still matches "wire") or sarcasm. This is why every finding
  cites its exact sentence — the analyst can audit each line — and why the conservative
  decision thresholds exist: scattered noise cannot reach the floor + gate + margin.
- A person spaCy mislabeled as ORG cannot be assessed (visible in the Entities tab).
- The verdict is an investigative determination over the imported evidence, not proof;
  the UI and reports both carry the line
  `DETERMINATION BASED ON N EVIDENCE FILES — VERIFY CITED SOURCES`.

## 4. Use-case + services

`ConcludeCase` (in `mecs/application/use_cases.py`), constructor takes evidence repo,
entity repo, relationship repo, `BuildTimeline`, `ConclusionEngine`, optional
`AuditLogger`. `__call__(investigation_id, focus="") -> CaseConclusion`: gathers docs +
per-doc entities + relationships + timeline, runs the engine, audits
`"conclude_case"` with `{investigation_id, status, prime, focus}`. Wired into
`Services` as `conclude_case` and constructed in the composition root
(`_services_on_session` / `build_services`). Analysis is pure string/graph work
(milliseconds at case scale) — runs inline on the UI thread, no worker.

## 5. UI — CONCLUSION module (`mecs/ui/conclusion_view.py`)

New rail entry **CONCLUSION** (between Timeline and Reports in `MODULES` +
`mecs/ui/icons.py` gets an achromatic gavel/target icon following the existing QPainter
icon style). `ConclusionView(services)` implements the `CaseView` protocol
(`set_investigation(id|None)`).

Layout (Obsidian Monolith, monospace, uppercase headings):
- Top row: focus `QLineEdit` (placeholder `FOCUS (OPTIONAL) — e.g. escrow funds`) +
  primary button **ANALYZE CASE**.
- **Verdict panel** (a framed section):
  - `PRIME SUSPECT` state: `PRIME SUSPECT: MARCUS REYES` (large), beneath it
    `SCORE 87 · MARGIN +34 OVER NEXT · SIGNALS 4/5`, then the `rationale` paragraph,
    then the numbered **reasoning chain** — the prime suspect's findings, each line
    `[S1] detail — source`.
  - `INCONCLUSIVE` state: `INCONCLUSIVE — INSUFFICIENT EVIDENCE` + rationale.
  - `NO_PERSONS` / empty state: "No persons extracted yet — import evidence and run
    entity extraction."
- **Persons of interest table** (`QTableWidget`, read-only): rank, name, score,
  findings count, top signal. Selecting a row shows that person's full finding list in
  a detail pane (like the Graph inspector).
- Re-running ANALYZE re-computes live (no persistence of conclusions — they derive from
  current evidence; the audit log is the record that an analysis ran).

## 6. Reports integration

- `ReportData` gains `conclusion: CaseConclusion | None`; `BuildReportData` populates it
  via `ConcludeCase` (no focus — reports use the automatic analysis).
- Every exporter renders a **CASE CONCLUSION** section FIRST (after the title header):
  verdict line, rationale, reasoning chain (prime suspect's findings), and the ranked
  table. CSV: a `conclusion` table section (rank,name,score,findings). JSON: a
  `conclusion` object. PDF/HTML/MD: formatted section.
- Reports preview in the app shows it identically (preview already renders the same
  exporters' output).

## 7. Testing (gate stays green) — accuracy is PROVEN, not claimed

**Ground-truth validation battery — `tests/test_conclusion_validation.py` (pure).**
A suite of synthetic scenario cases with KNOWN correct verdicts; the engine must get
**every one** right or the gate fails. This is the rule-system equivalent of the
classifier's eval metrics:

| Scenario | Ground truth | Required verdict |
|----------|-------------|------------------|
| `clear_culprit` — culprit in incriminating sentences across 3 files, transactions, central | Culprit known | PRIME_SUSPECT = culprit |
| `innocent_hub` — an investigator/victim is the MOST connected + most mentioned person, but only the real culprit has incriminating sentences | Culprit known, hub innocent | PRIME_SUSPECT = culprit, hub ranked but not convicted |
| `structural_only` — a person is central + corroborated but ZERO incriminating language anywhere | No direct evidence | INCONCLUSIVE (direct-evidence gate) |
| `evenly_matched` — two persons with symmetric incriminating evidence | Cannot distinguish | INCONCLUSIVE (margin), rationale names both |
| `thin_case` — one file, one weak mention | Insufficient | INCONCLUSIVE (floor) |
| `no_persons` — orgs/places only | N/A | NO_PERSONS |
| `subtle_culprit` — culprit has 3 incriminating sentences in 2 files; distractors have 1 each | Culprit known | PRIME_SUSPECT = culprit |

**`tests/test_conclusion.py` (pure) — unit behavior:**
- Findings cite the correct filenames and sentence excerpts.
- Focus terms double matching S1 findings and change ranking accordingly; focus never
  creates a finding where no incriminating/name match exists.
- Determinism: two runs → identical output; alphabetical tie-break.
- Corroboration: single-file person scores 0 on S4; three-file person scores 3.0.
- Name matching: word boundaries — "Reyeson Corp" text does NOT attribute to "Reyes";
  surname "Reyes" DOES attribute to "Marcus Reyes".

**`tests/test_conclusion_view.py` (offscreen):** view renders all three states; ANALYZE
populates verdict + table through real services on a seeded tmp DB; CaseView protocol
(set_investigation(None) clears).

**Exporter tests:** extend existing report fixture with a conclusion; assert each format
contains the verdict text (and JSON has the `conclusion` object).

## 8. Out of scope

Persisting conclusions to the DB, per-signal weight configuration UI, exculpatory-
evidence modeling, multi-suspect conspiracies, and steering the relationship engine by
focus terms. None are needed for the final-output goal.
