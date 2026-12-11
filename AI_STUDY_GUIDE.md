# MECS — Codebase Study Guide

Entry point for reading this repository (human or AI). `PRODUCT.md` explains **why**
the product exists, `DESIGN.md` the **visual system**, `HANDOFF.md` the **chronological
build log**, `MODEL_CARD.md` the **trained model in detail**, `docs/superpowers/specs|plans`
the **per-feature designs**. This file maps the **architecture**: what each layer does,
how data flows, and where to look for what.

**Two directories exist only in this distribution archive** (they are runtime artifacts,
not source, and are git-ignored in the live repo):
- `trained_model/` — all 4 model versions + the `ACTIVE` pointer, exactly as the app
  stores them in `~/.mecs/models/`. To run the app against them, copy this directory to
  `~/.mecs/models/`. The `.joblib` files are **pickles an AI cannot read** — read
  `MODEL_CARD.md` instead, which documents their real contents (feature layout, class
  list, hyperparameters, per-relation scores).
- `training_data/` — `real.jsonl`, the 66,717 converted real examples used for training
  (plus a 50-line `real.sample.jsonl` if you just want the shape). The 12,000 synthetic
  examples are generated deterministically at train time, so they are not stored.

---

## 1. What MECS is

**MECS (Multimodal Evidence Correlation System)** — an offline-first PyQt6 desktop
investigation platform. An analyst imports case evidence, MECS extracts entities,
discovers relationships between them with an **explainable multi-algorithm engine**,
renders a knowledge graph and timeline, and finally produces a **case conclusion**: an
evidence-cited prime-suspect determination, exportable as a report.

Non-negotiable properties, reflected throughout the code:
- **Offline.** No network at runtime. No cloud LLM. Dataset download is a separate,
  out-of-gate CLI step.
- **Explainable, never a black box.** Every relationship edge and every verdict finding
  carries the evidence that produced it.
- **Deterministic where it matters.** Same evidence → same verdict, every run.

## 2. Layered architecture (clean/hexagonal)

Dependencies point **inward only**: `ui → application → domain`, `infrastructure →
application/domain`, `ml → domain` (+ `application.ports`). The domain depends on
nothing.

```
mecs/
├── domain/          pure data. No I/O, no frameworks.
│   └── entities.py      Investigation, Evidence, EvidenceType, Entity,
│                        Relationship, RelationshipCandidate, RelationshipEvidence,
│                        TimelineEvent, ReportData
│
├── application/     use-cases + ports (the "what"). No Qt, no SQL.
│   ├── ports.py         Protocols: repositories, EvidenceImporter, Embedder,
│   │                    RelationshipAlgorithm, AuditLogger
│   ├── use_cases.py     CreateInvestigation, ImportEvidence, ExtractEntities,
│   │                    DiscoverRelationships, BuildTimeline, SearchEverything,
│   │                    BuildReportData, ConcludeCase, Export/ImportArchive, deletes
│   ├── services.py      `Services` dataclass — the single DI container the UI gets
│   ├── labels.py        humanize()/entity_label()/confidence_label() — machine term
│   │                    → plain English (shared by UI *and* report exporters)
│   ├── importers.py     ImporterRegistry (dispatch by file suffix)
│   ├── dates.py         parse_date() for the timeline
│   ├── archive.py       versioned backup/restore payload builder
│   └── audit.py         AuditLogger protocol + Null/File impls (chain of custody)
│
├── infrastructure/  adapters (the "how"). SQL, files, libraries.
│   ├── db.py, models.py, repositories.py   SQLAlchemy + SQLite
│   ├── importers.py     TXT/PDF/CSV/JSON/DOCX/image(OCR) readers
│   ├── nlp.py           SpacyEntityExtractor (lazy en_core_web_sm)
│   ├── embeddings.py    SentenceTransformerEmbedder (lazy all-MiniLM-L6-v2)
│   └── reports/         markdown | html | csv_export | json_export | pdf
│                        + _prose.py (shared plain-English helpers)
│
├── ml/              the analytical core. Pure Python/numpy/sklearn, NO Qt.
│   ├── sentences.py     split_sentences(), entities_in()
│   ├── algorithms.py    the 5 relationship algorithms (see §4)
│   ├── aggregator.py    merges candidates → Relationship (combines confidence)
│   ├── engine.py        RelationshipEngine — orchestrates algorithms + type filters
│   ├── dataset.py       RelationExample, RELATIONS, synthetic generator, splits
│   ├── datasets_external.py  SemEval-2010 + Wiki80 downloader/mapper (offline of gate)
│   ├── features.py      RelationFeaturizer (entity-masked TF-IDF ⊕ embedding ⊕ surface)
│   ├── classifier.py    RelationClassifier (validation-selected model)
│   ├── evaluation.py    P/R/F1 + confusion
│   ├── registry.py      ModelRegistry — versioned models, ACTIVE pointer
│   ├── train.py         run_training() + `python -m mecs.ml.train`
│   └── conclusion.py    ConclusionEngine — the case verdict (see §5)
│
├── ui/              PyQt6. One view per rail module.
│   ├── main_window.py   rail + global case selector + page stack + closeEvent
│   ├── evidence_view / entities_view / graph_view / timeline_view /
│   │   conclusion_view / reports_view / settings_view / search_view
│   ├── graph_physics.py ForceSimulation (pure numpy, no Qt — unit-testable)
│   ├── theme.py/.qss, widgets.py, icons.py, entity_types.py   design system
│   └── worker.py, train_worker.py    QThread workers
│
├── app.py           composition root: build_services(), build_main_window()
└── __main__.py      `python -m mecs`
```

**Why this matters when reading:** to understand a feature, read its *use-case* in
`application/use_cases.py` first — it names the ports it needs. The adapters in
`infrastructure/` are interchangeable detail.

## 3. End-to-end data flow

```
file → ImporterRegistry → Evidence(content, sha256)        [ImportEvidence]
     → SpacyEntityExtractor → Entity(text, label, span)    [ExtractEntities]
     → RelationshipEngine → Relationship(+evidence[])      [DiscoverRelationships]
     → GraphView (force sim) / BuildTimeline / Search
     → ConclusionEngine → CaseConclusion                   [ConcludeCase]
     → ReportData → markdown|html|csv|json|pdf             [BuildReportData]
```

Everything is scoped to an **investigation (case)**, selected once in the top bar and
broadcast to every case-aware view via the `CaseView` protocol (`set_investigation(id)`).

## 4. The relationship engine (5 explainable algorithms)

`mecs/ml/algorithms.py` — each emits `RelationshipCandidate`s carrying a human-readable
`evidence` string; `aggregator.py` merges duplicates and combines confidence via
`1 − ∏(1 − cᵢ)`.

| # | Class | Signal |
|---|-------|--------|
| 1 | `RuleAlgorithm` | trigger phrases *between* a directional entity pair ("wired", "director at") |
| 2 | `CooccurrenceAlgorithm` | PMI over same-sentence co-occurrence |
| 3 | `EmbeddingAlgorithm` | cosine similarity to per-relation prototype sentences |
| 4 | `ClassifierAlgorithm` | the trained supervised model (§6) |
| 5 | `GraphInferenceAlgorithm` | NetworkX transitive inference over existing candidates |

`engine.py` then applies correctness filters: **dates/times are excluded as actors**
(they belong to the timeline), and typed relations drop known-incompatible objects
(`employed_by`→ORG, `located_at`→place).

`aggregator.py` also treats `contacted / transacted_with / associated_with /
co_occurs_with` as **symmetric** — A→B and B→A are one fact, merged.

Relation vocabulary (`ml/dataset.py`): `employed_by, transacted_with, contacted,
located_at, associated_with, no_relation`.

## 5. The case conclusion (the product's final output)

`mecs/ml/conclusion.py` — a **deterministic decision procedure**, not a prediction.
Every PERSON entity is scored on five cited signals:

| Signal | Points |
|--------|--------|
| `incriminating_language` — named in a sentence containing a suspicious term | 3.0 / sentence |
| `financial_flow` — party to a `transacted_with` edge | 2.0 × confidence |
| `network_centrality` — NetworkX betweenness | 6.0 × betweenness |
| `corroboration` — appears in N independent files | 1.5 × (files − 1) |
| `timeline_presence` — appears in dated events | 0.5 / event, cap 3.0 |

Score = `100 × (1 − e^(−raw/12))`. An optional **focus** string doubles matching
language findings only.

**The decision rule — all three must hold, checked in order:**
1. top score ≥ **40** (evidence floor)
2. lead over runner-up ≥ **12** (separation)
3. top person has ≥ **2** incriminating-language findings (**direct-evidence gate** —
   structural prominence alone can never convict; an investigator or victim is often the
   most connected person in a case)

Otherwise the verdict is honestly **INCONCLUSIVE**, and the rationale names the *first*
rule that failed. Wording is always "PRIME SUSPECT", never "guilty" — a tool makes an
investigative determination, a court decides guilt.

**Accuracy is enforced by the test gate:** `tests/test_conclusion_validation.py` holds 7
ground-truth scenarios with known-correct verdicts — including `innocent_hub` (the
best-connected person is innocent; the quietly-incriminated one must be named) and
`structural_only` (central but no direct evidence → must refuse to convict). If one
fails, the engine is wrong — the ground truths are never edited to pass.

## 6. The trained classifier (algorithm 4)

- **Features** (`ml/features.py`): the subject/object spans are **masked** to
  `SUBJPLACEHOLDER`/`OBJPLACEHOLDER`, then word (1–2gram) + char_wb (3–5gram) TF-IDF,
  sparse-hstacked with a sentence embedding ⊕ hand-built surface features. Masking forces
  the model to learn the *pattern* ("X wired money to Y"), not entity names. Vectorizers
  are **fit on train only** and persisted with the model.
- **Selection** (`ml/classifier.py`): tuned LogisticRegression (saga, balanced,
  C ∈ {0.5, 1, 4}) vs calibrated LinearSVC (C ∈ {0.5, 1}), chosen on a held-out
  **validation** macro F1, then evaluated once on test.
- **Data**: 12k synthetic + 66,717 real (SemEval-2010 Task 8 + Wiki80) = **78,717**.
- **Result**: macro F1 **0.8626**, micro **0.8417** (previous baseline 0.8078). Winner:
  LinearSVC C=0.5. Metrics in `docs/previews/sliceD-metrics.json`.
- Models are versioned in `~/.mecs/models/<version>/` with an `ACTIVE` pointer
  (`ml/registry.py`); the engine loads the active one at launch.

## 7. UI notes worth knowing

- **Knowledge graph** is native `QGraphicsView` — **QtWebEngine is banned** (it crashed
  on macOS; see HANDOFF). Physics lives in `ui/graph_physics.py` as a pure-numpy
  `ForceSimulation` (repulsion + springs + gravity + damping + d3-style alpha decay),
  driven by a 60fps `QTimer` that **stops when settled**. All edges paint in one batched
  item for smoothness. Hover enlarges a node and lights only *its* relations; dragging
  pins a node so the web flows around it and it stays where dropped.
- **Progressive disclosure**: the Conclusion page shows only the verdict + rationale +
  ranked names; a `SHOW DETAILS` toggle reveals scores, the reasoning chain and citations.
  "Models" is not a rail item — it lives inside Settings behind a SHOW toggle.
- **Plain English everywhere a human reads**: `application/labels.py` +
  `infrastructure/reports/_prose.py`. JSON and CSV exports deliberately keep machine
  values (they are data-interchange formats).
- Threads: any view owning a `QThread` is registered in `MainWindow._worker_views` and
  stopped in `closeEvent` — destroying a running QThread aborts the process.

## 8. Running, testing, training

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m mecs                 # run the app
./scripts/check.sh             # the gate: ruff + mypy + offscreen pytest (188 tests)
```

- Qt tests run headless via `QT_QPA_PLATFORM=offscreen`; `widgets.motion_enabled()`
  returns False there, so animations are disabled and renders are deterministic.
- Retrain: `python -m mecs.ml.train --examples 12000 --jsonl data/external/real.jsonl`
  (regenerate that JSONL with `python -m mecs.ml.datasets_external --out …`). The pytest
  gate never trains on the full dataset — only tiny fixtures.
- Data lives outside the repo in `~/.mecs/` (SQLite DB, models, audit log).

## 9. Testing philosophy

47 test files, 188 tests, all green. Everything was built TDD, slice by slice, each slice
on its own branch, code-reviewed, merged only on a green gate.

The tests worth reading first, because they encode the product's *guarantees*:
- `tests/test_conclusion_validation.py` — the 7 ground-truth verdicts (§5)
- `tests/test_engine.py` — algorithm aggregation, symmetric dedup, type filters
- `tests/test_graph_physics.py` — layout convergence, orphan containment, determinism
- `tests/test_prose.py` / `test_labels.py` — the plain-English guarantees
- `tests/test_features_v2.py` — that TF-IDF never leaks val/test into training

## 10. Reading order (suggested)

1. `PRODUCT.md` — who this is for and why
2. This file, §2–§3 — the shape and the flow
3. `mecs/domain/entities.py` — the vocabulary of the whole system
4. `mecs/application/use_cases.py` + `services.py` — every capability, in one place
5. `mecs/ml/engine.py` + `algorithms.py` + `aggregator.py` — how edges are found
6. `mecs/ml/conclusion.py` — how the verdict is decided
7. `mecs/ui/main_window.py`, then any view — how it is presented
8. `docs/superpowers/specs/` + `plans/` — the design reasoning behind each feature
9. `HANDOFF.md` — the full chronological history, including bugs hit and why decisions
   were made (QtWebEngine removal, iCloud venv corruption, graph legibility, crash fixes)
