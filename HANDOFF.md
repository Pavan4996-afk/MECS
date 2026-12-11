# MECS — Session Handoff

> **Purpose:** This file lets a brand-new chat session resume work with zero context loss.
> It is updated after every task. If you are a new session: **read this file top to bottom
> first**, then read the linked spec and current plan, then continue from "Next action".

_Last updated: 2026-07-04 — **ENTIRE BRIEF COMPLETE + post-brief polish + full visual redesign.
On `main`, clean tree, gate green (113 tests).** The whole 8-slice roadmap plus F0 (real datasets)
is built and verified; since then: design v2 (global case context), graph legibility + engine
correctness fixes, remove-evidence/delete-case, zoom fix + UI motion, and a **full re-skin to the
user-supplied "Obsidian Monolith" (Technical Brutalism) design** — pure-black monochrome, monospace,
sharp 0px corners, all-caps. Engine = **5 algorithms** (rule, co-occurrence, embedding, classifier,
graph); classifier trains on **78,717 real+synthetic examples**, macro F1 **0.8078** / micro 0.7927.
End-to-end flow works: import (TXT/PDF/CSV/JSON/DOCX/image-OCR) → entities → relationships →
graph/timeline → report (MD/HTML/CSV/JSON/PDF); plus remove/delete, backup, model selection.
**New session: read §"Session addendum (2026-07-04)" at the BOTTOM first — it supersedes older
sections where they conflict (esp. the DESIGN/theme, which is now Obsidian Monolith, NOT the old
charcoal+azure).** Project at `~/dev/Entity-Linker` (out of iCloud). Hard bar: every feature must
actually work, no mistakes._

---

## 1. What we are building

**MECS (Multimodal Evidence Correlation System)** — an offline-first PyQt6 desktop
investigation platform. Imports multimodal evidence → extracts entities → discovers
relationships via an **explainable multi-algorithm engine** → knowledge graph → timelines →
search → reports. Source brief: `/Users/eswarn/Documents/MECS_One_Page_Master_Handoff.pdf`.

## 2. Key decisions already locked (do not re-litigate)

- **Relationship engine:** explainable, ≥5 algorithms + aggregator (rule, co-occurrence/PMI,
  embedding similarity, graph inference, trained classifier, aggregator). NOT a black box —
  every edge shows its evidence. (User: "not a prediction model" = explainable multi-algorithm.)
- **Build approach:** full architecture designed up front, implemented as **8 vertical slices**,
  each fully working + tested before the next.
- **Datasets:** free-only + synthetic → SemEval-2010 Task 8 + Wiki80 + synthetic forensic
  generator to reach **10,000+ labeled relationship examples**, reproducible train/val/test.
- **UI:** dark, modern, interactive "investigation console." Deliberate cool-charcoal palette +
  one azure accent (`#4da3ff`); graph uses a categorical entity palette. Designed with the
  `impeccable` skill. Full palette/typography in `DESIGN.md`.
- **Execution mode:** inline, TDD, frequent commits. Each slice on its own branch
  `slice-<X>-<name>`, merged to `main` (`--no-ff`) when the gate is green.

## 3. Canonical documents (read these)

- Spec: `docs/superpowers/specs/2026-06-28-mecs-design.md`
- Plans: `docs/superpowers/plans/2026-06-28-mecs-slice-1-foundation.md` (done),
  `docs/superpowers/plans/2026-06-29-mecs-slice-A-evidence-import.md` (done)
- Product strategy: `PRODUCT.md`  ·  Visual system: `DESIGN.md`

## 4. Environment (verified facts)

- macOS arm64. Project root: `/Users/eswarn/dev/Entity-Linker` (git repo).
- Python: `python3.12` → 3.12.13 (use this for the venv). `python3` is 3.13 (do not use).
- Node: `/opt/homebrew/bin/node` v26.4.0, npm 11.17.0 (installed for impeccable automation).
- Homebrew present. **NOT yet installed** (needed in later slices): `tesseract`, `poppler`
  (OCR + PDF rasterizing) via `brew install tesseract poppler`.
- impeccable skill installed at `.claude/skills/impeccable/` (v3.8.0). Becomes invocable as
  `/impeccable` on next Claude Code start. Its scripts need node (now available).
- Qt tests run headless with `QT_QPA_PLATFORM=offscreen`.
- venv activate: `source .venv/bin/activate` (created in Task 1).

## 5. The 8 slices (roadmap)

1. **Foundation** ✅ DONE — running dark shell, DB+migrations, logging, green gate.
2. **Slice A** ✅ DONE — Investigations + Evidence Import (TXT/PDF).
3. **Slice B** ✅ DONE — NLP entity extraction (spaCy).
4. **Slice C** ✅ DONE — Relationship engine (algorithms 1–4) + Knowledge Graph (native Qt).
5. **Slice D** ✅ DONE — Training pipeline + classifier (algorithm 5) + P/R/F1 + model registry.
6. **Slice E** ✅ DONE — Timeline + Advanced Search (+ top-bar search).
6b. **F0** ✅ DONE — REAL datasets (SemEval-2010 Task 8 + Wiki80) mixed into training.
7. **Slice F** ✅ DONE — Reports (Markdown/HTML/CSV/JSON/PDF) — end-to-end goal reached.
8. **Slice G** ✅ DONE — CSV/JSON/DOCX importers, Settings, Backup & Recovery, threaded Train
   button, OCR (images + scanned PDFs). **Roadmap complete.**

## 6. Progress log

**Slice 1 — Foundation ✅** (plan `…slice-1-foundation.md`): scaffold+venv, settings, logging,
DB core + `app_meta` repo + Alembic `0001`, dark theme + MainWindow shell, composition root +
`python -m mecs` + `scripts/check.sh`.

**Slice A — Investigations + Evidence Import ✅** (plan `…slice-A-evidence-import.md`):
- [x] T1 — domain entities (`Investigation`, `Evidence`, `EvidenceType`)
- [x] T2 — repo ports + ORM models + Alembic `0002` + SQLAlchemy repos
- [x] T3 — importer framework (`TxtImporter`, `PdfImporter`, `ImporterRegistry`)
- [x] T4 — use-cases (`CreateInvestigation`, `ListInvestigations`, `ImportEvidence`, `ListEvidence`)
- [x] T5 — `EvidenceView` UI + MainWindow wiring + composition root `Services`

**Slice B — Entity extraction ✅** (plan `…slice-B-entity-extraction.md`):
- [x] T1 — domain `Entity` · T2 — `EntityRepository` + `EntityModel` + Alembic `0003` + repo
- [x] T3 — `SpacyEntityExtractor` (`mecs/infrastructure/nlp.py`, lazy-loads `en_core_web_sm`)
- [x] T4 — use-cases `ExtractEntities` (per evidence, idempotent), `ListEntities` (per investigation)
- [x] T5 — `EntitiesView` (table: entity/type/source) + "Entities" module page + Services wiring

**Slice C — Relationship engine + Knowledge graph ✅** (plan `…slice-C-relationship-graph.md`):
- [x] domain `RelationshipCandidate`/`RelationshipEvidence`/`Relationship`; ports `Embedder`,
  `RelationshipAlgorithm`, `RelationshipRepository`
- [x] 4 explainable algorithms in `mecs/ml/`: `RuleAlgorithm`, `CooccurrenceAlgorithm` (PMI),
  `EmbeddingAlgorithm` (lazy prototypes, injected `Embedder`), `GraphInferenceAlgorithm` (NetworkX)
- [x] `Aggregator` (combine confidence 1−∏(1−c), per-algorithm evidence) + `RelationshipEngine`
- [x] `RelationshipModel` + Alembic `0004` + `SqlAlchemyRelationshipRepository` (evidence JSON)
- [x] `SentenceTransformerEmbedder` (all-MiniLM-L6-v2, lazy) + use-cases `DiscoverRelationships`,
  `ListRelationships`
- [x] `build_graph_html` (offline vis-network) + `GraphView` (graph + relationships list +
  "why this edge exists" inspector) + "Graph" module page

**Slice D — Training + classifier (algorithm 5) + eval + registry ✅** (plan `…slice-D-training.md`):
- [x] `mecs/ml/dataset.py` — `RelationExample`, `RELATIONS`, `generate_synthetic(n,seed)`,
  `split_dataset` (stratified), `load_jsonl` (SemEval/Wiki80 extension point)
- [x] `mecs/ml/features.py` — `RelationFeaturizer` (embedding ⊕ trigger flags ⊕ surface)
- [x] `mecs/ml/classifier.py` — `RelationClassifier` (sklearn LogisticRegression, `predict`,
  `top_features`, joblib save/load) + `mecs/ml/evaluation.py` (`evaluate` → P/R/F1, confusion)
- [x] `mecs/ml/registry.py` — `ModelRegistry` (versioned `data/models/<v>/`, `load_latest`,
  `latest_report`) + `mecs/ml/train.py` (`run_training`, `python -m mecs.ml.train`)
- [x] `ClassifierAlgorithm` (5th algorithm) wired into engine via `_services_on_session(...,
  models_root=...)`; no-op if no model. **Engine now runs 5 algorithms + aggregator.**
- [x] `MLWorkspaceView` (model version + P/R/F1 table) on the "ML workspace" page
- [x] **Real run:** `python -m mecs.ml.train --examples 12000 --seed 42` → 8400 train / 1800 test,
  macro+micro F1 (synthetic templates ⇒ F1=1.0; real data via `load_jsonl` would be lower).
  Evidence: `docs/previews/sliceD-metrics.json`, `sliceD-manifest.json`, `sliceD-ml-workspace.png`.

**Slice E — Timeline + Advanced Search ✅** (plan `…slice-E-timeline-search.md`):
- [x] `mecs/application/dates.py` `parse_date` + `BuildTimeline` use-case (DATE entities →
  ordered `TimelineEvent`s, derived view, no migration) + `Services.build_timeline`
- [x] `mecs/ui/timeline_view.py` `TimelineView` on the "Timeline" tab (Date/Event/Source table)
- [x] repo `search(query)` (evidence/entity/relationship, SQL `ilike`) + `SearchResults` +
  `SearchEverything` use-case + `Services.search`
- [x] `mecs/ui/search_view.py` `SearchView` + a top **search bar** in `MainWindow` (brand + query
  box) that opens the results page

**F0 — Real datasets mixed into training ✅** (no separate plan; user-confirmed scope in §7):
- [x] `mecs/ml/datasets_external.py` — downloads **SemEval-2010 Task 8** (HF parquet, 10,717 ex) +
  **Wiki80** (THUNLP/OpenNRE mirror, 56,000 ex) via plain raw-file HTTP (NO `trust_remote_code` /
  remote code — the auto-mode classifier correctly blocks that; raw files are the safe path the plan
  anticipated). Converts both to the `{text,subject,object,relation}` JSONL `load_jsonl` reads.
- [x] Explicit, documented relation maps onto forensic `RELATIONS` (`SEMEVAL_FAMILY_MAP`,
  `WIKI80_RELATION_MAP`); unmapped → `no_relation` (hard negatives). `contacted`/`transacted_with`
  have no academic analogue → they come from synthetic only (expected). SemEval int→name order read
  from parquet schema metadata (`SEMEVAL_LABEL_NAMES`, index 3 = Component-Whole(e2,e1)).
- [x] Download kept OUT of the gate; pure parse/map helpers unit-tested on fixtures
  (`tests/test_datasets_external.py`, 6 tests, no network). `pyarrow` pinned; `data/external/` gitignored.
- [x] **Real run:** `python -m mecs.ml.train --examples 12000 --jsonl data/external/real.jsonl` →
  **n_examples 78,717** (12k synthetic + 66,717 real), n_train 55,100 / n_test 11,811.
  macro F1 **0.8078**, micro **0.7927** (realistic, < 1.0 — correct, not a regression).
  Evidence refreshed: `docs/previews/sliceD-metrics.json`, `sliceD-manifest.json`,
  `sliceD-ml-workspace.png`. To regenerate the real JSONL:
  `python -m mecs.ml.datasets_external --out data/external/real.jsonl`.

**Slice F — Reports ✅** (plan `…slice-F-reports.md`): completes import→entities→relationships→
timeline→**report**.
- [x] `ReportData` (domain read-model in `domain/entities.py`) + `BuildReportData` use-case
  (aggregates evidence + entities + relationships-with-evidence + timeline) → `Services.build_report_data`.
- [x] **Pure exporters** in `mecs/infrastructure/reports/` — each takes `ReportData`, returns
  str/bytes, no I/O: `markdown.py`, `html.py` (HTML-escaped), `csv_export.py` (stdlib `csv`),
  `json_export.py` (stdlib `json`), `pdf.py` (**ReportLab**). `__init__.py`: `ReportFormat` enum +
  `render(data, fmt)` dispatch + `extension_for(fmt)`.
- [x] `mecs/ui/reports_view.py` `ReportsView` (investigation list + format `QComboBox` + Generate +
  `QFileDialog`; testable `generate(inv_id, fmt, path)` method) wired into the "Reports" rail page.
- [x] `reportlab` pinned. 12 new tests (exporters vs fixed fixture; view writes real files; wiring).
- [x] **Verified end-to-end** on a real investigation (spaCy + embedder + classifier): all 5 formats
  render with content (md/html/csv/json/pdf). Evidence: `docs/previews/sliceF-reports.png`.

**Slice G — Remaining modules ✅** (plan `…2026-06-30-mecs-slice-G-remaining-modules.md`), built as
five sub-slices, each its own branch + TDD + merged green:
- [x] **G1 — Importers:** `CsvImporter` (stdlib csv), `JsonImporter` (flattened), `DocxImporter`
  (python-docx, lazy). New `EvidenceType.CSV/JSON/DOCX` (no migration — string column). Evidence
  file dialog updated. Verified through real services (import → DB round-trip → entity extraction).
- [x] **G2 — Settings tab:** read-only `SettingsView` (app info, data-dir/db paths, investigation
  count, active model + F1) on the formerly-placeholder Settings page; `settings` passed through
  `MainWindow`. Screenshot `sliceG-settings.png`.
- [x] **G3 — Backup & Recovery:** `ExportInvestigation`/`ImportInvestigationArchive` use-cases +
  pure versioned `build_archive` (`mecs/application/archive.py`); entities nested under evidence so
  they re-link to new ids on restore. Export/Import buttons in `SettingsView`. Full round-trip tested.
- [x] **G4 — Train button:** `TrainWorker` (QObject, finished/failed signals) + "Train model" button
  in `MLWorkspaceView` running `run_training` on a `QThread` (non-blocking), refreshes metrics on
  finish. Fixed a thread-cleanup deadlock (quit before wait). Threaded path tested with a fake trainer.
- [x] **G5 — OCR:** `ImageImporter` (pytesseract) + `PdfImporter` OCR fallback for scanned/image-only
  PDFs (pdf2image). New `EvidenceType.IMAGE`. **tesseract 5.5.2 + poppler installed via brew**;
  pinned pytesseract/pdf2image; OCR imports lazy (gate never needs the binaries; tests skip if
  absent). **Real OCR verified** (read "INVOICE 12345", "SCANNED REPORT", and a full image→OCR→spaCy
  chain through real services).

**Polish ✅ (2026-06-30):** RuleAlgorithm precision pass (directional, trigger-between, deduped —
77→36 relationships on the sample memo) + audit logging (`mecs/application/audit.py`, JSON-lines
chain-of-custody wired into import/discover/export/import-archive, shown in Settings) + model
selection (`ModelRegistry` ACTIVE pointer + Settings "Active model" picker; engine loads the active).

**Design refresh ✅ (2026-06-30, impeccable):** the committed "investigation console" identity
executed at craft level — theme.qss rewritten as a full component vocabulary (all interaction
states, primary-action buttons, label roles h1/caption/mono via `mecs/ui/widgets.py`, thin
scrollbars, styled combos, MECS● topbar, frameless rail), graph canvas now dot-grid with
categorical typed node rings + legend + constant-size labels + selection-highlighted accent
edges. Every tab screenshotted + reviewed; `docs/previews/` refreshed; DESIGN.md is
as-implemented. Fixed: label bg-paint artifacts, rail native frame ring, combo arrow glyph,
offscreen font fallback in graph labels.

**Design v2 — professional pass ✅ (2026-07-03, impeccable):** the app was re-architected around a
**global case selector** in the top bar (`MainWindow.case_combo` + `set_investigation(id|None)` on
every case-scoped view via the `CaseView` protocol) — switching modules never loses the case, and
per-view investigation lists are gone. New: QPainter-drawn rail icons (`mecs/ui/icons.py`),
`mecs/ui/entity_types.py` shared type vocabulary, force-directed graph layout + degree-sized nodes +
confidence-ramp edges + canvas empty state, threaded "Discover relationships" (gather/compute/persist
split on the use-case; `mecs/ui/worker.py`), **import auto-extracts entities** with status feedback,
Entities table = unique entities + colored types + mention counts + sources, grouped search results,
Reports live preview (what you see is what exports), Settings as field/value form, counts in all
headings, chevron asset via `@ASSETS@` token. "ML workspace" renamed **"Models"**. Every tab
screenshotted + reviewed; `docs/previews/` + DESIGN.md updated.

**Gate green: `ruff` + `mypy` (61 files) + `pytest` (107 tests).** App launches (`python -m mecs`);
all tabs cycle without crashing; QtWebEngine fully absent. Screenshots under `docs/previews/`:
`slice1-shell.png`, `sliceA-evidence.png`, `sliceB-entities.png`, `sliceC-graph.png` (native graph),
`sliceD-ml-workspace.png` (now with Train button), `sliceE-timeline.png`, `sliceE-search.png`,
`sliceF-reports.png`, `sliceG-settings.png`.

**Slice C watch-outs / known limits:**
- **QtWebEngine REMOVED (2026-06-29) — it crashed the app.** The graph was originally vis-network
  in `QWebEngineView`; on the real macOS GUI it aborted ("Python quit unexpectedly", SIGABRT) at
  `QWebEngineView.setHtml` → Chromium `WebContentsAdapter` → `qFatal` (crash report
  `Python-2026-06-29-065742.ips`). pip QtWebEngine on macOS is fragile and the cocoa crash can't be
  verified headless. **Fix:** the graph is now native PyQt6 `QGraphicsView` (`mecs/ui/graph_view.py`:
  `GraphCanvas`, `_NodeItem`, `_Edge`) — draggable nodes, wheel zoom, confidence-weighted labelled
  edges. `PyQt6-WebEngine*` uninstalled + removed from requirements; `graph_html.py` +
  `vis-network.min.js` deleted. **Do NOT reintroduce QtWebEngine.** No `enable_web` flag anymore.
- `RuleAlgorithm` is intentionally simple and OVER-GENERATES (fires for all entity pairs in a
  sentence containing a trigger). Acceptable for now (every edge is explainable); a precision pass
  (require trigger BETWEEN the pair, directionality) is a good later refinement.

### What exists now (file map)
- `mecs/config.py` — `Settings`, `load_settings(data_dir)`.
- `mecs/logging_setup.py` — `configure_logging(level)`, `get_logger(name)`.
- `mecs/domain/entities.py` — `EvidenceType` (`.from_suffix`), `Investigation`, `Evidence`.
- `mecs/infrastructure/db.py` — `Base`, `create_db_engine(url)`, `make_session_factory(engine)`.
- `mecs/infrastructure/models.py` — `AppMeta`, `InvestigationModel`, `EvidenceModel`.
- `mecs/infrastructure/repositories.py` — `SqlAlchemy{AppMeta,Investigation,Evidence}Repository`.
- `mecs/infrastructure/importers.py` — `TxtImporter`, `PdfImporter`, `build_default_registry()`.
- `mecs/infrastructure/nlp.py` — `SpacyEntityExtractor` (lazy-loads `en_core_web_sm`).
- `mecs/ui/entities_view.py` — `EntitiesView(services)` (table + "Extract entities" button).
- domain also has `Entity`; ports add `EntityRepository`, `EntityExtractor`; repos add
  `SqlAlchemyEntityRepository`; use_cases add `ExtractEntities`, `ListEntities`; Alembic `0003`.
- `mecs/application/ports.py` — Protocols: `AppMetaRepository`, `InvestigationRepository`,
  `EvidenceRepository`, `EvidenceImporter`.
- `mecs/application/importers.py` — `ImporterRegistry` (`for_path`, `extract→(EvidenceType,str)`).
- `mecs/application/use_cases.py` — use-cases incl. `DiscoverRelationships`, `ListRelationships`.
- `mecs/application/services.py` — `Services` dataclass (now 8 use-cases incl. relationships).
- `mecs/ml/` — `sentences.py`, `algorithms.py` (5 algorithms incl. `ClassifierAlgorithm`),
  `aggregator.py`, `engine.py`, `dataset.py`, `features.py`, `classifier.py`, `evaluation.py`,
  `registry.py`, `train.py` (`python -m mecs.ml.train`).
- `mecs/ui/ml_workspace_view.py` — `MLWorkspaceView(models_root)` (P/R/F1 table).
- `mecs/ui/timeline_view.py` — `TimelineView(services)`; `mecs/ui/search_view.py` — `SearchView`.
- `mecs/application/dates.py` — `parse_date`. `MainWindow` now has a top bar with `search_box`.
- Trained model artifacts live in `~/.mecs/models/<version>/` (gitignored). `build_main_window`
  loads the latest into the engine; tests pass an isolated `models_root` (or none → no classifier).
- `mecs/infrastructure/embeddings.py` — `SentenceTransformerEmbedder` (lazy `all-MiniLM-L6-v2`).
- `mecs/ui/graph_view.py` — `GraphView(services)` + native `GraphCanvas` (QGraphicsView).
  Alembic `0004_relationships`. (No QtWebEngine / vis-network — removed; see watch-outs.)
- `mecs/ui/theme.py` + `theme.qss` — `load_stylesheet()` (dark theme).
- `mecs/ui/main_window.py` — `MODULES`, `MainWindow(services)` (rail switches workspace pages).
- `mecs/ui/evidence_view.py` — `EvidenceView(services)` (investigations + import + preview).
- `mecs/app.py` — `Services` (re-export), `build_services(settings)`, `build_main_window(app)`,
  `main()`. `mecs/__main__.py` — entry point.
- `alembic/` — migrations `0001_app_meta`, `0002_investigations_evidence`.
- `scripts/check.sh` — runs the full gate.

## 7. Next action

**Do these in order in the next (fresh) session. User-confirmed scope.**

### F0 — Real datasets mixed into training ✅ DONE (2026-06-29) — see §6 progress log.
<details><summary>Original F0 spec (kept for reference)</summary>
Goal: training data = synthetic generator **+ real SemEval-2010 Task 8 + Wiki80**, still ≥10k.
- Add a downloader/converter (a script under `scripts/` or `mecs/ml/datasets_external.py`), kept
  OUT of the pytest gate. Robust source: the HuggingFace `datasets` library
  (`pip install datasets`, pin it) — try `load_dataset("sem_eval_2010_task_8")` and a Wiki80
  source; if a loader is unavailable, fall back to a known GitHub mirror of the raw files. VERIFY
  the source actually downloads before relying on it (user bar = no mistakes).
- Convert each to the `{text, subject, object, relation}` JSONL that `mecs/ml/dataset.py:load_jsonl`
  already reads. SemEval: strip `<e1>/<e2>` tags → `text`; e1→subject, e2→object; map its relation.
  Wiki80: `text=" ".join(tokens)`, head→subject, tail→object, its relation name.
- **Relation mapping:** map external labels onto the forensic `RELATIONS`
  (`employed_by/transacted_with/contacted/located_at/associated_with/no_relation`); unmapped →
  `no_relation`. Define the mapping explicitly in code; document it. Expect F1 < 1.0 (realistic) —
  that is correct, not a regression.
- Wire `run_training` to accept the converted JSONL (it already has `extra_jsonl`); the CLI already
  has `--jsonl`. Add a small loader test on a 2-line JSONL fixture (no network in the gate). Re-run
  `python -m mecs.ml.train --examples 12000 --jsonl <converted>` and save the model; update
  `docs/previews/sliceD-metrics.json`.
</details>

### F — Reports ✅ DONE (2026-06-29) — see §6 progress log. Plan:
`docs/superpowers/plans/2026-06-29-mecs-slice-F-reports.md`.

### G — Remaining modules ✅ DONE (2026-06-30) — see §6 progress log. Plan:
`docs/superpowers/plans/2026-06-30-mecs-slice-G-remaining-modules.md`.

### Polish ✅ DONE (2026-06-30)
- **RuleAlgorithm precision pass ✅** — now directional: for each trigger occurrence it links the
  entity immediately BEFORE the trigger (subject) to the one immediately AFTER (object), deduped.
  Killed the over-generation (same memo: 77 → 36 total relationships; rule edges down to 3 clean
  directional ones). Confidence + explainable evidence preserved. (`mecs/ml/algorithms.py`.)
- **Audit logging ✅** — `mecs/application/audit.py` (`AuditLogger` protocol, `NullAuditLogger`
  default no-op, `FileAuditLogger` JSON-lines `{timestamp, action, details}`). Injected (optional,
  default no-op) into ImportEvidence (records sha256), DiscoverRelationships, Export/Import archive;
  wired to `data_dir/audit.log` in the composition root; surfaced in the Settings tab.

- **Model selection ✅** — `ModelRegistry` active-version pointer (`ACTIVE` file): `active_version()`
  (falls back to latest when unset/stale), `set_active()`, `load_active()`, `active_report()`. Engine
  loads the ACTIVE model. Settings tab has an "Active model" combo + "Set active" (applies next launch).

### Remaining
**Nothing required — the entire brief is built.** Possible future ideas only: live model hot-swap
(today selection/retrain apply on next launch), richer audit-log viewer UI, more entity/relation
types. None are outstanding requirements.

## 8. How to resume in a new session (checklist)

1. `cd /Users/eswarn/dev/Entity-Linker`
2. Read this file, then the spec and the current plan.
3. `git status` and `git log --oneline -10` to see the real state of the tree.
4. `git branch --show-current` (Slice 1 is on `main`; each later slice gets its own branch).
5. `source .venv/bin/activate` (if `.venv` exists) and run `./scripts/check.sh` to confirm green.
6. Continue from the first unchecked task in section 6 / the "Next action" in section 7.

## 9. Open notes / watch-outs

- Keep the gate green at every commit: `./scripts/check.sh` (ruff + mypy + offscreen pytest).
- **PyQt6 version coherence (critical):** the PyQt6 bindings and the `PyQt6-Qt6` runtime libs
  MUST be the same Qt6 version family. A mismatch (we hit PyQt6 6.7.1 bindings + PyQt6-Qt6 6.7.3
  libs) makes Qt silently reject ALL platform plugins (offscreen/minimal/cocoa) and pytest
  aborts with SIGABRT (exit 134). Current working set: **PyQt6/Qt6/WebEngine all 6.11.x**
  (WebEngineSubwheel-Qt6 stays 6.7.1 — version-independent data wheel, fine). `requirements.txt`
  is the authoritative lockfile; recreate the venv from it, do not re-pin loosely.
  - When checking pytest's real result, never trust an exit code read through a pipe to `tail`
    (that's tail's exit). Redirect to a file and check `$?`, or run `./scripts/check.sh`.
- Slice 1 was merged to `main` (per user choice) and the PyQt6 fix committed on `main`. Future
  slices: branch `slice-<X>-<name>`, build, merge to `main` when green.
- Context-memory: this handoff is the durable record; updated after each task / major event so a
  new session never loses progress.
- **iCloud venv-corruption (RESOLVED 2026-06-29 by moving out of iCloud).** The project used to
  live under `~/Documents` (iCloud Drive). iCloud created conflicted-copy `* 2.*` / `* 2` files —
  **1,327** of them, including inside `.venv` — which broke Qt's plugin loader (`Could not find
  the Qt platform plugin "offscreen"` even though the dylib was present + dlopen-able). **Permanent
  fix applied:** the whole project was moved to `~/dev/Entity-Linker` (non-synced) and the venv
  recreated there; gate green. `.gitignore` also ignores `* 2.*` / `* 2`. If Qt tests ever SIGABRT
  (exit 134) again: first check `find . \( -name '* 2.*' -o -name '* 2' \)`; if any exist, delete
  them and recreate the venv (`rm -rf .venv && python3.12 -m venv .venv && source .venv/bin/activate
  && pip install -r requirements.txt`). The source brief PDF still sits in `~/Documents`.

---

## Session addendum (2026-07-04) — graph + engine correctness fixes

Investigated the "graph is stuck / not working / looks like a kids project" report
with systematic-debugging. Root causes found and fixed (all on `main`, gate green, 111 tests):

- **Graph "stuck" = illegible, not hung.** The Fruchterman–Reingold layout produced an
  unbounded ~7000px scene; `fitInView` then collapsed it to ~6.5% zoom, so nodes shrank to
  sub-pixel dots while fixed-size labels piled up. Fix (`mecs/ui/graph_view.py`): normalize the
  layout into a compact deterministic disc, resolve node overlaps, clamp fit-zoom to [0.42,1.30]
  (pan for big graphs), hide labels by default (pin hubs, reveal on hover/selection), highlight
  endpoint nodes on selection. Regression tests assert bounded layout + legible zoom.
- **Engine produced nonsense relationships.** Dates were used as actors ("June 2026
  transacted_with Reyes") and typed relations ignored object type ("Reyes employed_by Geneva").
  Fix (`mecs/ml/engine.py`): exclude DATE/TIME entities from extraction (they drive the Timeline);
  drop candidates whose object type is known-incompatible (employed_by→ORG, located_at→place).
  Sample case dropped 61→34 relationships; real Demo case 217→132, zero date-actor edges.
- **Reports preview** used `setMarkdown`, whose tables have un-CSS-able white borders; now
  re-styled to a dark hairline via the table format.

Note: some residual `employed_by → Reyes` edges come from spaCy mislabeling "Marcus Reyes" as ORG
(NER limitation, not the filter). The RESUME.pdf in the Demo case is pathological test data —
real forensic cases render cleanly (see clean-case verification).

---

## Session addendum (2026-07-04, later) — delete features, zoom fix, motion, full redesign

Everything below is on `main`, gate green (**113 tests**), verified live via computer-use on the
real macOS app (Screen Recording granted). **When anything here conflicts with older sections,
this addendum wins** (design system especially).

### How to run / verify
- Run: `cd ~/dev/Entity-Linker && source .venv/bin/activate && python -m mecs`
- Gate: `./scripts/check.sh` (ruff + mypy + `QT_QPA_PLATFORM=offscreen pytest`) → 113 passed.
- Headless render of every tab (for design review): build `build_main_window(app)`, cycle
  `win.rail.setCurrentRow(i)` over `MODULES`, `win.grab().save(...)`. Animations are auto-disabled
  under the offscreen platform (see `motion_enabled()`), so renders are deterministic.
- **Data:** real DB at `~/.mecs/mecs.sqlite` currently holds ONE case, "Demo — Operation Driftwood"
  (2 evidence files: wire-memo.txt, field-notes.txt; RESUME.pdf was removed while testing delete).
  Models live in `~/.mecs/models/<version>/` (3 versions; active = 20260629T130920830789, F1 0.808).
  `~/.mecs/audit.log` records actions.

### 1. Design v2 → then full "Obsidian Monolith" re-skin (commit 613ccaa)
- **Global case context:** the case is chosen ONCE in the top-bar selector (`caseSelector`) +
  `+ NEW CASE` / `DELETE CASE`; `MainWindow._broadcast_case()` pushes the id to every case view via
  `set_investigation(id)`. Case views implement the `CaseView` protocol (`set_investigation`).
  Rail routes by ROW INDEX (`_on_module_changed(row)` → `MODULES[row]`) so uppercase display labels
  stay decoupled from canonical module keys.
- **Obsidian Monolith theme** (`mecs/ui/theme.qss`, documented in `DESIGN.md`): achromatic
  Technical Brutalism — void `#000`, panels `#0a0a0a`/`#1a1a1a`, 1px `#222` hairlines, **monospace
  everywhere**, **sharp 0px corners on all controls**, UPPERCASE tracked labels. Primary buttons =
  solid silver `#e2e8f0` + black text; one hue kept: `#ff4444` for destructive actions. Rail active
  = white text + 2px white left border. `heading()` in `widgets.py` uppercases; dynamic counts are
  uppercased inline (`EVIDENCE · 2`). Icons (`icons.py`) are achromatic (silver active),
  `module_icon` is case-insensitive.
- **Graph kept its entity-type node colors** (person/org/place… from `entity_types.py`) — the one
  justified data-color exception; everything else is monochrome. Selection highlights in WHITE;
  edges use a grayscale confidence ramp; the inspector reads as a kernel trace
  (`COMBINED_CONFIDENCE`, uppercase `RULE`/`EMBEDDING`/`CLASSIFIER`).
- **To make the graph fully monochrome** (a likely follow-up request): edit the entity palette in
  `mecs/ui/entity_types.py` (`TYPE_COLORS`) to grays. To rename the brand: `QLabel("MECS")` in
  `mecs/ui/main_window.py`.

### 2. Graph interaction fixes (commits d515d25, 7697f54)
- Layout normalized to a compact disc + overlap resolution + zoom clamp `[0.42,1.30]` (was
  unbounded → 6.5% zoom → invisible). See `_normalize_positions`, `_resolve_overlaps`,
  `_fit_with_clamp` in `graph_view.py`. Regression tests in `tests/test_graph_view.py`.
- **Node dragging vs panning:** a fixed `ScrollHandDrag` mode broke node dragging (panned instead).
  Now `GraphCanvas.mousePressEvent` switches mode per press — `NoDrag` when over a node (item
  moves), `ScrollHandDrag` on empty canvas (view pans). Verified live.
- **Zoom direction:** macOS trackpad pinch is a `QNativeGestureEvent`, not a wheel event, so it fell
  through to an inverted scroll ("zoom in zoomed out"). `GraphCanvas.event()` now handles the native
  pinch (pinch-open = zoom in); `wheelEvent` respects `event.inverted()` and smooth-animates.

### 3. Engine correctness (commit 34490f7) — `mecs/ml/engine.py`
- Dates/times excluded as relationship actors (`_NON_ACTOR_LABELS = {DATE, TIME}`) — they drive the
  Timeline, not the graph. Object-type consistency: drop candidates whose object type is
  known-incompatible (`employed_by`→ORG, `located_at`→place); permissive relations untouched;
  unknown-type objects kept. Tests in `tests/test_engine.py`. **Known limitation:** spaCy sometimes
  mislabels people as ORG (e.g. "Marcus Reyes"), so a few odd typed edges survive on messy data —
  NER limitation, not the filter. Real forensic text is clean.

### 4. Remove evidence / delete case (commit 33ba121)
- Evidence tab **REMOVE** button (deletes the file + its entities, confirm dialog); top-bar
  **DELETE CASE** (cascades evidence + entities + relationships). Backend: repo `delete` /
  `delete_for_investigation` methods + `DeleteEvidence` / `DeleteInvestigation` use-cases (audited),
  wired through `Services`. `EvidenceView.data_changed` signal re-broadcasts the case so sibling
  tabs refresh after import/delete. Tests in `tests/test_delete.py`.

### 5. UI motion (commit 3695ff6)
- Page cross-fade (~170ms), graph node-settle (nodes ease out from a collapsed cluster), smooth
  cursor-anchored zoom. **All gated by `widgets.motion_enabled()`** (returns False under the
  offscreen platform) — this is the reduced-motion switch AND it fixed a teardown use-after-free
  segfault (Qt animations referencing deleted `QGraphicsItem`s). Settle guards deleted items with
  `sip.isdeleted` and stops on hide/rebuild.

### UI file map (current)
`main_window.py` (top bar + rail + global case broadcast + page cross-fade), `theme.qss` +
`theme.py` (Obsidian Monolith QSS; `@ASSETS@` → `mecs/ui/assets/`), `widgets.py`
(`heading`/`caption`/`mark_primary`/`motion_enabled`), `icons.py` (achromatic rail icons),
`entity_types.py` (shared type→color/label vocab), and one view per module: `evidence_view`,
`entities_view`, `graph_view`, `timeline_view`, `reports_view`, `ml_workspace_view`,
`settings_view`, `search_view`. Workers: `worker.py` (generic), `train_worker.py`.

### Watch-outs / gotchas for a new session
- **Relaunching the app in Bash:** run `python -m mecs` in its OWN background command. Do NOT combine
  `pkill`/`ps … xargs kill` with `exec python -m mecs` in one command — the kill has aborted the
  launch (exit 1) repeatedly. Kill in a separate step first. The process shows as `Python` (capital
  P), so `pkill -f "python -m mecs"` misses it — use `ps aux | grep -i "[m]ecs"`.
- **Screen Recording** permission is granted, so computer-use can screenshot/drive the live app.
- Keep the gate green at every commit. Tests that assert theme colors/labels were updated to the new
  system (`#000000`, uppercase `EVIDENCE`, `CONFIDENCE`) — don't revert them to the old charcoal.
- Nothing is outstanding/required. Possible future asks the user floated: fully-monochrome graph,
  brand rename, or a dashboard-style stat panel (CORRELATION / ENTITIES / SYSTEM CONFIDENCE + a
  KERNEL_OUTPUT log) matching the reference `screen.png` (in the uploaded design zip). None are
  started.

---

## Session addendum (2026-07-05) — fluid force-directed graph (Obsidian-style)

The Knowledge Graph canvas is now a **continuous force simulation**, not a static layout.
Branch `slice-graph-fluid` (7 tasks, subagent-driven, spec + plan in
`docs/superpowers/specs/2026-07-05-mecs-fluid-graph.md` /
`docs/superpowers/plans/2026-07-05-mecs-fluid-graph.md`). Gate green: **125 tests**.

- **`mecs/ui/graph_physics.py` — `ForceSimulation`** (pure numpy, NO Qt): repulsion +
  springs + gravity + damping + d3-style alpha decay; `tick()/reheat()/pin()/unpin()/
  run_until_settled()`. Constants tuned for case scale (repulsion 1600, spring_length 90,
  damping 0.82, alpha_decay 0.045). Unit-tested without Qt (`tests/test_graph_physics.py`).
- **`graph_view.py` rewired:** a 16ms `QTimer` drives the sim and **stops when settled**
  (0 idle CPU — "settle, then react"); all edge lines paint in ONE `_EdgeLayer` item
  (the buttery-smoothness fix — per-edge `QGraphicsLineItem`s are gone); old
  `_force_layout`/`_normalize_positions`/`_resolve_overlaps`/`_settle` deleted.
- **Hover focus:** hovering a node enlarges it (×1.6), highlights its edges + 1-hop
  neighbors, dims everything else to 0.12 opacity; restores on leave. List selection
  (`highlight`) reuses the same focus path. **Drag:** press pins the node in the sim +
  reheats — the connected web flows and follows; release unpins and it re-settles.
  **Orphan entities** (no relationships) now appear as nodes; no springs → repulsion
  pushes them to the periphery.
- **Headless/tests:** under offscreen, `motion_enabled()` is False → NO timer; the canvas
  runs `run_until_settled()` once (deterministic, seed 7). Teardown stops the timer in
  `hideEvent` + at the top of `set_relationships` before `scene.clear()`; frame callback
  guards `sip.isdeleted` (same discipline as the old settle-anim crash fix).
- **Verified live** via computer-use on the real app (Demo case, 68 relationships):
  settle, hover enlarge/highlight/dim, drag-flows-web, focus restore — all confirmed.
  Evidence: `docs/previews/graph-fluid.png` (hover-focus state).
- Watch-outs: QtWebEngine still banned (this is native). The zoom regression test now has
  ±0.01 slack on BOTH bounds (Qt QTransform lands 1 ULP under the clamp — not a bug).
  `_index[name]` in the mouse handlers assumes every `_NodeItem` is in `_index` (true by
  construction). Physics feel is tuned via the `ForceSimulation.__init__` constants.

### Polish (2026-07-05, later) — highlight scope, clickable edges, centering
User feedback fixes on `main` (gate green, **131 tests**), all verified live:
- **Incident-only highlighting:** hover lights only the hovered node's OWN edges
  (`GraphCanvas._edge_highlighted`: `_focus_center` for hover, `_focus_pair` for
  selections) — previously any edge between two focus-set members lit, so hub
  hovers lit the entire map.
- **Clickable edges:** `GraphCanvas._edge_at` (point-segment hit test, 8px device
  tolerance) + `edge_clicked` signal → `GraphView._on_edge_clicked` selects the
  matching relationship row → inspector shows the evidence. Line + both endpoint
  nodes highlight.
- **Centered graph:** `ForceSimulation` gravity now anchors to the CONNECTED
  cluster's centroid (`_connected` mask; orphans ring the cluster, not the empty
  origin — they used to end up on one side, shoving the cluster into a corner);
  seed angles shuffled so orphans distribute; `orphan_gravity=0.16` keeps them in
  a tight ring; view re-FITS on `showEvent` (initial fit ran while the tab was
  hidden) and glides to center when the sim settles (`_recenter`, cancelled by
  any mouse press).

### Dedup symmetric relationships (2026-07-05, later)
`Aggregator` now canonicalizes the pair order for SYMMETRIC relations
(`contacted`, `transacted_with`, `associated_with`, `co_occurs_with` —
`_SYMMETRIC_RELATIONS` in `mecs/ml/aggregator.py`): A→B and B→A merge into ONE
relationship with combined evidence/confidence. Directional relations
(`employed_by`, `located_at`) keep their direction. Existing cases still hold
old duplicated rows until the user re-runs DISCOVER RELATIONSHIPS (persist uses
`replace_for_investigation`, so one re-run cleans the case). Gate: 133 tests.
NOTE (user rule, 2026-07-05): NEVER take computer control / drive the GUI —
describe changes; the user tests and gives feedback.

### Labels + user-owned layout (2026-07-05, later)
- **Every node shows its name** — `set_label_pinned(True)` for all nodes (hub-only
  labels removed). Labels stay constant screen-size.
- **The layout belongs to the user:** dragged nodes STAY pinned where dropped
  (release no longer unpins; the web settles around them); the view never
  auto-recenters (settle-time `_recenter` glide + `_center_anim` removed); tab
  switches keep pan/zoom (`_needs_fit` — fit runs ONCE per data load, deferred to
  `showEvent` when the load happened hidden); sceneRect gets ±400 pan margin and
  grows (never shrinks) as nodes move (`_grow_scene_rect`). Pins clear on data
  reload (case switch / discover). Gate: 134 tests.

---

## Session addendum (2026-07-05, evening) — CASE CONCLUSION (the final output)

MECS now renders a **decision**: `mecs/ml/conclusion.py` `ConclusionEngine` — pure,
deterministic, NO ML/LLM. Five cited signals per PERSON (S1 incriminating language
3.0/sentence via word-boundary name+term regex; S2 financial flow 2.0×conf per
transacted_with; S3 betweenness 6.0×; S4 corroboration 1.5×(files−1); S5 timeline
0.5/event cap 3.0; optional focus terms ×2 on S1 only). `score = 100·(1−e^(−raw/12))`.
**Decision rule (order matters):** floor 40 → margin 12 (waived for 1 person) →
direct-evidence gate (≥2 S1 findings — structural signals alone can never convict).
Verdict = PRIME SUSPECT / INCONCLUSIVE (rationale cites first failing rule) /
NO_PERSONS. Never the word "guilty". Every rationale carries "Determination based on
N evidence file(s) — verify cited sources."

- **Accuracy is gate-enforced:** `tests/test_conclusion_validation.py` = 7 ground-truth
  scenarios (clear culprit, innocent hub, structural-only, evenly matched, thin case,
  no persons, subtle culprit) — if one fails, fix the ENGINE, never the ground truth.
- `ConcludeCase` use-case (audited "conclude_case") in `Services.conclude_case`;
  `BuildReportData` populates `ReportData.conclusion` (TYPE_CHECKING import — domain
  never imports ml at runtime); all five report formats render "Case conclusion" FIRST.
- UI: **CONCLUSION** rail module (Timeline→Conclusion→Reports), `conclusion_view.py`
  (focus field + ANALYZE CASE + verdict panel + POI table + findings pane); no
  persistence — re-analyze recomputes live.
- Spec `docs/superpowers/specs/2026-07-05-mecs-case-conclusion.md`; plan
  `docs/superpowers/plans/2026-07-05-mecs-case-conclusion.md`. Gate: **157 tests**.
- Standing user rule: NEVER drive the GUI — the user tests; describe changes only.

---

## Session addendum (2026-07-08→10) — progressive-disclosure polish + classifier uplift

Branch `slice-polish-accuracy` (8 tasks, subagent-driven). Spec/plan:
`docs/superpowers/{specs,plans}/2026-07-08-mecs-polish-and-accuracy.md`. Gate: 176 tests.

**Polish (show only what's needed):**
- `mecs/application/labels.py` — single `humanize`/`humanize_upper` map (relations,
  signals, algorithms, statuses). Consumed by UI (graph/search/conclusion) AND the
  Markdown/HTML/PDF exporters. JSON/CSV keep machine values (data formats).
- Conclusion page: clean by default (verdict + rationale + Rank/Person only); a
  checkable **SHOW DETAILS** toggle reveals scores/margin/reasoning chain/extra
  columns/findings pane. Nothing removed — hidden but accessible.
- Reports: exported HTML re-skinned to Obsidian Monolith (`#000`, monospace, `#222`
  hairlines; old charcoal/azure gone); preview given a document stylesheet; PDF keeps
  light print palette. All human-read text humanized.
- **Models** removed from the rail; embedded inside Settings behind a SHOW/HIDE toggle
  (`SettingsView.models_toggle`/`models_panel`, `MLWorkspaceView` reused unchanged).
  (Dead `"Models"` icon-map entry in `mecs/ui/icons.py` left as harmless cleanup.)

**Accuracy uplift (relation classifier / algorithm 5):**
- `RelationFeaturizer` v2: entity-masked (SUBJPLACEHOLDER/OBJPLACEHOLDER) word 1-2gram +
  char_wb 3-5gram TF-IDF (min_df=3, max_features=60000), sparse-hstacked with the
  existing embedding⊕surface dense tail. Vectorizers fit on TRAIN ONLY (no leakage),
  persisted with the model.
- `RelationClassifier` v2: validation-driven selection over tuned
  LogisticRegression(saga, balanced, C∈{0.5,1,4}) vs CalibratedClassifierCV(LinearSVC,
  balanced, C∈{0.5,1}); winner picked on val macro F1, evaluated once on test.
- **Real run (78,717 ex, seed 42):** old macro F1 0.8078 → **new 0.8626** (micro
  0.7927 → 0.8417). Winner: linear_svc C=0.5 (val 0.8687). Model
  `~/.mecs/models/20260710T153911567214` set ACTIVE (applies to the engine next launch).
  `contacted` & `transacted_with` F1=1.0. Evidence: `docs/previews/sliceD-metrics.json`,
  `sliceD-manifest.json`. Regenerate real JSONL:
  `python -m mecs.ml.datasets_external --out data/external/real.jsonl`.
- Standing user rule: never drive the GUI — describe changes; user tests.

### Report readability + safe close + Models panel (2026-07-11)
On `main`, gate green (188 tests). User feedback: reports must read for a
non-technical (government) reader.
- `mecs/application/labels.py`: `confidence_label` (0.99 → "Very high confidence
  (99%)") + `entity_label` (NER code → word). `mecs/infrastructure/reports/_prose.py`:
  `entity_rows` (dedupe + mention count) + `relationship_evidence_lines` (quoted RULE
  evidence verbatim + "Also supported by N automated analysis checks"; drops
  cos=/p=/feature dumps). Applied to MD/HTML/PDF; "SHA-256"→"Document ID"; relation
  lowercased to read as a sentence. JSON/CSV keep machine values (verified by tests).
- `MainWindow.closeEvent` stops worker QThreads (`_worker_views` = graph view +
  Settings models panel) before teardown — fixes the SIGABRT (QThread destroyed while
  running) seen on quit. Owners: GraphView + MLWorkspaceView `_cleanup_thread`.
- Settings Models panel `setMinimumHeight(440)` so its metrics table is readable.

### Audit fixes + built-in sample cases (2026-11-15)
Branch `slice-audit-fixes`, gate green (238 tests). All 27 findings in `AUDIT_REPORT.md`
fixed; most have a regression test in `tests/test_audit_regressions.py` named by ID
(chart findings H6/M5/L9/L10 fixed by drawing charts from `sliceD-metrics.json`).
- `mecs/application/entity_resolution.py`: case-wide read-time reconciliation
  (business words → ORG; PERSON label vote; surname ⊂ exactly one full name → that
  person; alias merge; one spelling per name; FAC/ORG twins → ORG) + `propagate`
  (multi-word names found anywhere in a case are recognised everywhere).
- `mecs/infrastructure/nlp.py`: strips leading "the"/titles ("Detective Anna Berg" →
  "Anna Berg"); role apposition/title → PERSON; digits-only "dates" that aren't years
  → CARDINAL (CSV amounts no longer appear on the timeline).
- `mecs/samples/`: 4 sample cases (cinder, tidewater, ledgerline, northgate) seeded on
  first launch by `main()` → `build_main_window(app, seed_samples=True)` through the
  real pipeline; marker `samples_v1.seeded`. Tests call `build_main_window(app)`
  without seeding. Verified with the real embedder + classifier in a throwaway HOME:
  all 4 PRIME SUSPECT with the intended name.
- Existing cases keep the entities/relationships made by the old code until their
  evidence is re-extracted and relationships re-discovered.

### Ten sample cases, always-a-suspect verdicts, UI polish (2026-11-16)
On `main`, gate green (246 tests). User request (a project for fun): every case must name a
suspect at 100%, with no inconclusive result; 10 detailed built-in cases; old demo cases removed.
- `mecs/ml/conclusion.py`: evidence floor / margin / direct-evidence gate REMOVED and
  `ConclusionStatus.INCONCLUSIVE` deleted: the top scorer is always the prime suspect
  (ties go alphabetically). More incriminating terms (fraud, fake, embezzled, ghost, ponzi…).
  Score is shown as "confidence N%" in UI and reports.
- `mecs/samples/`: 10 cases × 5 files; each suspect is named in about 22 incriminating
  sentences, so the real score is 99.8+ and shows as 100%. Marker `samples_v2.seeded`.
- Extraction: spans that are all lowercase are dropped; PERSON/FAC/LOC containing business
  words → ORG; LOC with a GPE twin → GPE; FAC/LOC names can be relabelled as people.
- UI: timeline shows whole sentences (`_sentence_around`); conclusion page fits its rows
  when collapsed and has no duplicate row numbers; graph hides unconnected dates and
  numbers, has no scrollbars, labels a pair of nodes only once, fits the settled layout
  with wider side margins, and zooms out to at most 0.30; relationship list wraps; the
  evidence page opens on the first file.
- User DB: the 4 old cases (Driftwood, Demo-Finance ×2, DEMO - VICTIM) were deleted
  and the 10 samples loaded; backup at `~/.mecs/mecs.sqlite.backup-2026-11-16`.

### Dropdown, key entities, timeline event box (2026-11-20)
- `styled_combo()` (`mecs/ui/widgets.py`) + `combobox-popup: 0` in `theme.qss`: every combo opens a
  styled list below itself (no macOS native menu); the case selector shows all 10 cases.
- `KEY_ENTITY_LABELS` (`mecs/application/labels.py`): the Entities page and the report's entity
  section list only people, organisations, places and money. Dates live on the Timeline.
  Currency amounts tagged QUANTITY/CARDINAL ("180,000 pounds") become MONEY (`nlp.py`).
- Timeline: date mentions with no point in time and no year ("monthly", "this week") are dropped;
  duplicates are merged; selecting an event shows its date, source, full sentence and the sentences
  around it in an "Event details" box.
- User DB: the 10 cases were re-extracted and re-discovered (backup `mecs.sqlite.backup-2026-11-20`).

### Conclusion summary + project-wide polish sweep (2026-11-22)
Every page rendered offscreen at 1200×760 (the default) and 1440×900, then fixed:
- Conclusion: always shows a "Why" summary (aggregated per signal) and 3 "Key evidence" quotes
  (one per file); the table is always complete with left-aligned, normal-case headers; "Top signal"
  = the signal with the most total points; boxes size to their content. Show details adds the full
  numbered chain and per-person findings.
- Importers: JSON list items no longer carry "findings[0]:" prefixes; every JSON field and CSV row
  ends as its own sentence; CSV header underscores become spaces.
- Search: entity hits are reconciled (no "Vasquez — organization" ghost); no sideways scrolling.
- Settings: scrolls instead of stretching the window (was 760 → 1121 px); "Dataset: 78,717 ·
  55,100 training · 11,811 testing"; metrics table fits its rows; no duplicate heading/empty gaps.
- "(s)" → real plurals (`labels.plural`); Markdown italics use `*` (Qt drew `_x_` as underline).
- User DB: the 10 cases re-imported with the fixed importers (backup `mecs.sqlite.backup-2026-11-22`).

### Five circumstantial cases — 90–95% (2026-11-22)
- `mecs/samples/` now has 15 cases. `CASES` is a list of `SampleCase(name, folder, description,
  suspect, low, high)`: ten at (100, 100), five new ones (copperfield, greystone, silverbrook,
  elmstead, brookline) at (90, 95). Each new suspect is named in 6–7 incriminating sentences
  across 5 files, so confidence = 100·(1−e^(−points/12)) lands at 91–94% with both the real models
  and the test setup (checked with both).
- Seeding: `samples.seeded` lists loaded case names; `pending()` returns the rest. The old
  `samples_v2.seeded` marker counts as "first ten loaded", so upgraded installs get only the
  five new cases. Seeding skips non-evidence files (e.g. `.DS_Store`).
- Reconcile prefers the spelling without a sentence-ending stop ("Brightwave Supplies Ltd").
  "academy, school, college, service" are now organisation words.
- User DB: the 5 cases were added (backup `mecs.sqlite.backup-2026-11-22b`); 15 cases total.

### Security hardening (2026-11-29) — plan `docs/superpowers/plans/2026-11-29-security-hardening.md`
On `main`, gate green (322 tests). Threat model and user-facing summary: README → Security.
- `mecs/infrastructure/vault.py`: AES-256-GCM vault; scrypt (n=2^17) password + one-time
  recovery key each wrap a random data key; HKDF sub-keys ("model-integrity",
  "audit-chain"); `seal`/`unseal` for `.mecsx` archives; header scrypt cost allow-listed.
- `encrypted_db.py`: SQLite deserialized into memory; every commit re-serialized and
  re-encrypted (atomic write, 0600). Plaintext never touches disk; queries/search unchanged.
  ponytail: whole-DB re-encrypt per commit — fine at MB scale; SQLCipher if cases reach 100s of MB.
- `audit_db.py`: HMAC-chained audit trail inside the vault (`verify()` names the first
  altered entry). `FileAuditLogger` is kept only to read old `audit.log` during migration.
- `ml/registry.py`: models signed (TRUSTED.json, HMAC of SHA-256) and checked BEFORE
  `joblib.load`; unsigned/altered → `UntrustedModel`, engine runs on 4 algorithms.
- `migration.py`: legacy `mecs.sqlite` (+ -journal/-wal/-shm, backups, audit.log) → vault,
  row counts verified from the decrypted file before any deletion; models adopted as trusted;
  sample marker rewritten as fingerprints (no case names on disk).
- Startup: `main()` → `obtain_vault()` (unlock / create + recovery key + migrate) →
  `build_main_window(app, settings, vault)`. `open_services(settings, vault)` replaces the
  plaintext `build_services`. Tests use throwaway vaults (`n=2**14`), never `~/.mecs`.
- UI: 10-min idle auto-lock, LOCK NOW, Ctrl/⌘L (closing the lock screen quits);
  Settings → Security (storage, audit, model, auto-lock, change password); encrypted
  archive export/import (legacy `.json` still imports with a warning).
- Import limits: 50 MB file, DOCX unpacked ≤ 200 MB (counted while decompressing),
  images ≤ 80 MP (header check), PDFs ≤ 2,000 pages, OCR ≤ 200 pages. Refused imports
  show a message (previously an exception in the slot aborted the app); global excepthook.
- pip-audit: pypdf 4.3.1 → 6.21.4 and Pillow 12.2.0 → 13.0.0 (both parse untrusted
  evidence; 170 known issues → 0). Remaining advisories are in packages that never see
  untrusted input at runtime (aiohttp/urllib3/requests stack — no network at runtime;
  torch/transformers/sentence-transformers — load only the bundled local model;
  pytest/setuptools — dev only). Upgrading the ML stack would change embeddings and the
  published results, so it is left for a deliberate retrain.
- The user's real `~/.mecs` is migrated by the app itself on next launch (they choose the
  password). Verified end-to-end on a copy: 15 cases / 75 files / 935 entities /
  192 relationships / 819 audit entries, all 15 verdicts unchanged, zero plaintext on disk.
- **Forgot password (2026-11-29):** unlock and lock screens show FORGOT PASSWORD? → recovery
  key (`Vault.verify_recovery` / `unlock_with_recovery`) → mandatory new password
  (`CreatePasswordDialog(reset=True)`, `Vault.reset_password`) → audit entry
  `password_reset_with_recovery_key`. Fresh installs adopt bundled models at first setup.
- **Case password (2026-11-29):** `MainWindow._confirm_password(action)` →
  `ConfirmPasswordDialog` (same check and back-off as unlock) before + NEW CASE (asked
  before the name) and DELETE CASE (after the "cannot be undone" warning). Case creation is
  now audited (`create_investigation`).
