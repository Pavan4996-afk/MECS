# MECS — Multimodal Evidence Correlation System — Design Spec

**Date:** 2026-06-28
**Status:** Approved for planning
**Source:** `MECS_One_Page_Master_Handoff.pdf`

## 1. Goal

A professional, **offline-first desktop investigation platform** that imports multimodal
evidence, extracts entities, discovers relationships via an **explainable multi-algorithm
engine**, visualizes a knowledge graph, generates timelines, supports advanced search, and
produces investigation reports — while keeping the investigator in control. Every relationship
the system surfaces is traceable back to the evidence and the reason it was proposed (no black
box).

## 2. Confirmed decisions (from brainstorming)

- **Relationship engine:** explainable, multi-algorithm (≥5 algorithms + aggregator). It still
  proposes relationships, but every result exposes its evidence/reasoning. Not a sealed
  prediction box.
- **Build sequencing:** full architecture designed up front, then implemented as **vertical
  slices** — each slice is fully working and tested before the next begins.
- **Datasets:** **free-only + synthetic**. Use SemEval-2010 Task 8 + Wiki80 (freely
  downloadable) plus a synthetic forensic generator to reach **10,000+ labeled relationship
  examples** with reproducible train/validation/test splits. TACRED/DocRED are excluded
  (license-gated).
- **Execution:** build straight through, with **visual previews** of the UI; design must be very
  clean; use design skills; everything must actually work.

## 3. Tech stack

Python 3.12+, PyQt6 (+ QtWebEngine), SQLAlchemy + Alembic, SQLite (PostgreSQL-ready),
NetworkX, PyVis, Sentence-Transformers, spaCy, scikit-learn (interpretable classifier),
ReportLab (PDF), Jinja2 (HTML/MD report templating), pytesseract + pdf2image (OCR),
pytest, mypy, ruff. Clean Architecture throughout.

## 4. Architecture

Four layers; dependencies point inward only (UI → application → domain; infrastructure & ml
implement interfaces defined in inner layers).

```
mecs/
  domain/         # pure entities + business rules; zero external deps
                  #   Investigation, Evidence, Entity, Relationship, TimelineEvent,
                  #   value objects, repository *interfaces*
  application/    # use-cases orchestrating domain via interfaces
                  #   ImportEvidence, ExtractEntities, DiscoverRelationships,
                  #   BuildKnowledgeGraph, BuildTimeline, Search, GenerateReport,
                  #   TrainModel, EvaluateModel
  infrastructure/ # concrete adapters: SQLAlchemy repos, file importers (pluggable),
                  #   OCR, spaCy NER, embedding provider, report exporters, backup
  ml/             # relationship engine (6 algorithms), training pipeline, model registry
  ui/             # PyQt6 views, view-models, widgets, qss theme (depends inward only)
  app.py          # composition root: wires concrete adapters into use-cases
tests/            # unit (domain/app), integration (repos/importers), e2e (full workflow)
data/             # datasets/, synthetic/, models/  (large artifacts gitignored)
```

- **Persistence:** SQLAlchemy ORM, SQLite default, Postgres via connection string. Alembic
  migrations. Repository pattern keeps the DB swappable and unit-testable.
- **Importer framework:** a registry of `EvidenceImporter` adapters keyed by file type, so new
  formats are drop-in. Ships with TXT, PDF, DOCX, CSV, JSON, PNG, JPEG (+ scanned via OCR).
- **OCR:** Tesseract via `pytesseract`; PDFs rasterized with `pdf2image`. Requires
  `brew install tesseract`. OCR is opt-in per import and runs offline.
- **Audit logging:** every state-changing use-case writes a structured audit record
  (who/what/when/before→after) to the DB; surfaced in the UI and reports.
- **Backup & recovery:** export/import of the full investigation as a portable archive
  (DB snapshot + evidence blobs + manifest), with integrity check on restore.

## 5. Explainable relationship engine

Six cooperating algorithms; each emits a `RelationshipCandidate` carrying
`(subject, relation, object, confidence, algorithm, evidence)` where `evidence` is
human-readable. An aggregator fuses them.

1. **Rule/pattern** — spaCy dependency paths + trigger-word patterns. Evidence: the matched
   pattern and sentence span.
2. **Co-occurrence (PMI)** — statistical association within a sentence/window. Evidence:
   co-occurrence counts and PMI score.
3. **Embedding similarity** — Sentence-Transformers encode the entity-pair context; compared to
   per-relation prototype vectors. Evidence: nearest training examples + cosine similarity.
4. **Graph inference** — NetworkX reasoning (paths, shared neighbors) over already-extracted
   edges. Evidence: the inferring path.
5. **Trained classifier** — scikit-learn logistic regression over
   [context embedding ⊕ entity-type features ⊕ surface features]. Interpretable: exposes
   per-feature contributions. Trained on the 10k+ pool.
6. **Aggregator** — merges 1–5, resolves conflicts, calibrates a final confidence, and ranks
   results. Evidence: per-algorithm breakdown (the full trail).

**Explainability guarantee:** every edge in the knowledge graph is clickable back to its
evidence trail. The investigator can accept/reject/edit any proposed relationship; their
decisions are audit-logged and override the engine.

### Training pipeline (reproducible)

- **Loaders:** SemEval-2010 Task 8, Wiki80 → normalized to one internal relation schema.
- **Synthetic forensic generator:** templated, seeded generation of forensic-style relationship
  examples (e.g. communicated_with, transacted_with, located_at, affiliated_with) to top up to
  **10,000+** examples and cover domain relations not in public sets.
- **Splits:** seeded, stratified train/validation/test (e.g. 70/15/15). Splits are deterministic
  and saved.
- **Train:** fit classifier + build embedding prototypes.
- **Evaluate:** Precision/Recall/F1 per relation + macro/micro, confusion matrix, saved as an
  evaluation report (and surfaced in the ML Workspace).
- **Model registry:** each run saved as a **versioned artifact** (model + metrics + data
  manifest + seed). Retraining is one command and fully reproducible. A test asserts F1 stays
  above an agreed floor.

## 6. Vertical-slice roadmap

Each slice ends with `ruff && mypy && pytest` all green and a clickable, working app. A visual
preview is provided for UI-bearing slices.

1. **Foundation** — repo, venv, Clean Arch skeleton, DB + Alembic, logging, CI checks green,
   composition root, empty-but-running PyQt6 shell with the theme.
2. **Slice A — Investigations + Evidence Import (TXT/PDF):** create investigation, import &
   store evidence, list it. Round-trip tested.
3. **Slice B — NLP entity extraction:** spaCy NER over imported evidence → entities table +
   audit. Clickable.
4. **Slice C — Relationship engine (algorithms 1–4) + Knowledge Graph:** discover relationships,
   render interactive PyVis graph with evidence trail on click.
5. **Slice D — Training pipeline + classifier (algorithm 5) + evaluation:** datasets, synthetic
   generator, training, P/R/F1 report, model registry. Classifier plugged into the engine.
6. **Slice E — Timeline + Advanced Search.**
7. **Slice F — Reports:** Investigation/Entity/Relationship/Timeline/Evidence reports exported as
   PDF/HTML/Markdown/CSV/JSON. End-to-end workflow complete.
8. **Slice G — OCR/images, ML Workspace (retrain/version UI), Settings, Backup & Recovery.**

## 7. UI design direction

**Dark, modern "investigation console"** — designed with the `impeccable` design skill
(installed at `.claude/skills/impeccable/`). Dark is chosen deliberately, not by default: the
operator works long sessions in a dim room and needs low eye-strain with the data, not the
chrome, carrying the color.

- **Palette (deliberate, avoids the navy-and-gold / terminal-green AI defaults):** cool charcoal
  base (`#0d0f14`), stepped surfaces (`#15181f` / `#1b1f28` / `#222732`), hairline borders
  (`#2a3040`), text ramp (`#e8ebf2` / `#9aa4b6` / `#646e82`). **One** azure accent (`#4da3ff`)
  for interaction. The **graph** uses a categorical data palette (person azure, organization
  teal `#2dd4bf`, place amber `#fbbf24`, account violet `#a78bfa`, event rose `#f472b6`) so the
  data is the color.
- **Layout:** slim left module rail · center graph/workspace · right inspector panel.
- **Tabbed workspace:** Evidence / Entities / Graph / Timeline / Reports.
- **Right inspector:** confidence **ring** (not a filled-track bar), the "why this edge exists"
  algorithm breakdown, source span, and accept/reject — the visible form of the explainability
  guarantee.
- **Interactive graph:** rendered **natively with PyQt6 `QGraphicsView`** (dark palette).
  Interactive: draggable nodes, wheel zoom, edge width encodes confidence, relation-labelled
  edges; a relationships list + inspector drives the evidence trail. (Originally planned as
  vis-network in QtWebEngine, but QtWebEngine/Chromium aborted on macOS — "Python quit
  unexpectedly" — so it was replaced with native Qt for reliability. 2026-06-29.)
- **Impeccable principles applied:** verified contrast, one accent, no side-stripe borders, no
  gradient text, glow only where purposeful, motion with `prefers-reduced-motion` fallbacks. Qt
  styling via a central `qss` theme + design tokens (spacing, color, type scale).
- Each UI slice is previewed visually before it is considered done.

> Impeccable is fully set up: Node.js v26 installed, skill at `.claude/skills/impeccable/`,
> and `PRODUCT.md` + `DESIGN.md` written via its `init` flow. The design system above is the
> canonical source for the Qt theme; future UI work can use `/impeccable craft|critique|polish`
> against these files. (`/impeccable` becomes available on the next Claude Code start here.)

## 8. Testing & quality

- **TDD per slice.** Domain logic: pure unit tests. Repos/importers: integration tests against a
  temp SQLite. One **e2e** test drives import → entities → relationships → report.
- **ML:** fixed-seed evaluation test asserting F1 ≥ floor; deterministic split test.
- **Gates:** `ruff` (lint), `mypy` (types), `pytest` (tests) must pass for a slice to be "done."
- **Definition of "it works":** the relevant e2e/integration test passes AND the feature is
  demonstrable in the running app. No placeholders, no TODOs, no broken imports in shipped
  slices.

## 9. Out of scope (YAGNI for now)

- TACRED/DocRED ingestion (license-gated; loaders left as future drop-ins).
- Multi-user / network sync (offline-first single-investigator).
- Cloud or online model inference (fully offline).
- Real-time collaboration.

## 10. Risks & mitigations

- **OCR/system deps** (tesseract, poppler): documented setup + graceful degradation if missing
  (import still works for non-scanned files; clear error for scanned ones).
- **Model size / first-run downloads** (spaCy model, sentence-transformers): pin versions; cache
  locally; document offline setup; provide a small default model.
- **Dataset availability drift:** loaders validate checksums; synthetic generator guarantees the
  10k+ floor even if a public set is temporarily unreachable.
- **Scope size:** mitigated by vertical slices — value and a working app at every step.
