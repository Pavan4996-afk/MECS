# File Inventory

Every one of the 157 source files in this project, with its purpose.
Generated from the repository — module docstrings are the source of truth.
Runtime artifacts bundled in this archive (`trained_model/`, `training_data/`,
`offline_models/`) are documented in `README.md` and `MODEL_CARD.md`.

## (root)

| File | Lines | Purpose |
|---|---|---|
| `.gitignore` | 18 | Ignores .venv, __pycache__, data/, and iCloud '* 2.*' conflicted copies. |
| `AI_STUDY_GUIDE.md` | 245 | Entry point for reading this repository (human or AI). `PRODUCT.md` explains **why** |
| `DESIGN.md` | 88 | Visual system for MECS **as implemented** in `mecs/ui/theme.qss` + `mecs/ui/widgets.py` |
| `HANDOFF.md` | 620 | _Last updated: 2026-07-04 — **ENTIRE BRIEF COMPLETE + post-brief polish + full visual redesign. |
| `MODEL_CARD.md` | 123 | The trained model shipped in `trained_model/` (algorithm 4 of the relationship engine). |
| `PRODUCT.md` | 58 | product |
| `README.md` | 139 | An **offline-first desktop investigation platform** (Python 3.12 + PyQt6). Import case |
| `alembic.ini` | 116 | Alembic migration configuration. |
| `pyproject.toml` | 25 | Project metadata + ruff/mypy configuration. Requires Python >=3.12. |
| `requirements.txt` | 87 | Complete pinned dependency freeze (87 packages, incl. the spaCy model wheel). |

## alembic

| File | Lines | Purpose |
|---|---|---|
| `alembic/README` | 1 | Alembic scaffold readme. |
| `alembic/env.py` | 46 | Alembic environment — wires migrations to the app's SQLAlchemy metadata. |
| `alembic/script.py.mako` | 26 | Template for newly generated migration files. |
| `alembic/versions/0001_app_meta.py` | 22 | Database migration: app meta. |
| `alembic/versions/0002_investigations_evidence.py` | 42 | Database migration: investigations evidence. |
| `alembic/versions/0003_entities.py` | 41 | Database migration: entities. |
| `alembic/versions/0004_relationships.py` | 36 | Database migration: relationships. |

## docs

| File | Lines | Purpose |
|---|---|---|
| `docs/previews/graph-fluid.png` | 2674 | Screenshot / UI evidence image. |
| `docs/previews/slice1-shell.png` | 165 | Screenshot / UI evidence image. |
| `docs/previews/sliceA-evidence.png` | 319 | Screenshot / UI evidence image. |
| `docs/previews/sliceB-entities.png` | 540 | Screenshot / UI evidence image. |
| `docs/previews/sliceC-graph.png` | 1750 | Screenshot / UI evidence image. |
| `docs/previews/sliceD-manifest.json` | 15 | Saved model metrics / manifest. |
| `docs/previews/sliceD-metrics.json` | 106 | Saved model metrics / manifest. |
| `docs/previews/sliceD-ml-workspace.png` | 363 | Screenshot / UI evidence image. |
| `docs/previews/sliceE-search.png` | 655 | Screenshot / UI evidence image. |
| `docs/previews/sliceE-timeline.png` | 327 | Screenshot / UI evidence image. |
| `docs/previews/sliceF-reports.png` | 625 | Screenshot / UI evidence image. |
| `docs/previews/sliceG-settings.png` | 542 | Screenshot / UI evidence image. |
| `docs/superpowers/plans/2026-06-28-mecs-slice-1-foundation.md` | 800 | **Goal:** Stand up a running, dark-themed PyQt6 application shell on a Clean-Architecture skeleton with a migrated SQLite database, structured logging |
| `docs/superpowers/plans/2026-06-29-mecs-slice-A-evidence-import.md` | 249 | **Goal:** Create investigations, import TXT/PDF evidence into them (text extracted + hashed + stored), and view the stored evidence in the dark UI — f |
| `docs/superpowers/plans/2026-06-29-mecs-slice-B-entity-extraction.md` | 67 | **Goal:** Extract named entities (people, orgs, places, …) from imported evidence with spaCy NER, persist them linked to evidence + investigation, and |
| `docs/superpowers/plans/2026-06-29-mecs-slice-C-relationship-graph.md` | 34 | **Goal:** Discover relationships between entities via 4 explainable algorithms + an aggregator, persist them, and render an interactive dark knowledge |
| `docs/superpowers/plans/2026-06-29-mecs-slice-D-training.md` | 90 | **Goal:** Train an interpretable relation classifier on **10,000+ labeled examples**, evaluate it |
| `docs/superpowers/plans/2026-06-29-mecs-slice-E-timeline-search.md` | 64 | **Goal:** A chronological **Timeline** of dated events found in evidence, and an **Advanced Search** |
| `docs/superpowers/plans/2026-06-29-mecs-slice-F-reports.md` | 53 | **Goal:** complete the spec's end-to-end flow `import → entities → relationships → |
| `docs/superpowers/plans/2026-06-30-mecs-slice-G-remaining-modules.md` | 54 | Broad slice; split into focused **sub-slices**, each its own branch, TDD, merged to |
| `docs/superpowers/plans/2026-07-05-mecs-case-conclusion.md` | 1415 | **Goal:** Give MECS its final output — an evidence-backed, deterministic PRIME SUSPECT determination (or an honest INCONCLUSIVE) with a cited reasonin |
| `docs/superpowers/plans/2026-07-05-mecs-fluid-graph.md` | 1112 | **Goal:** Turn the Knowledge Graph canvas into a continuous, Obsidian-style force-directed simulation that is fluid and buttery-smooth, with hover-to- |
| `docs/superpowers/plans/2026-07-08-mecs-polish-and-accuracy.md` | 1013 | **Goal:** (A) Show users only what they need — humanized language everywhere, a details-on-demand Conclusion page, restyled reports, Models tucked ins |
| `docs/superpowers/specs/2026-06-28-mecs-design.md` | 188 | **Date:** 2026-06-28 |
| `docs/superpowers/specs/2026-07-05-mecs-case-conclusion.md` | 206 | _Spec date: 2026-07-05_ |
| `docs/superpowers/specs/2026-07-05-mecs-fluid-graph.md` | 161 | _Spec date: 2026-07-05_ |
| `docs/superpowers/specs/2026-07-08-mecs-polish-and-accuracy.md` | 140 | _Spec date: 2026-07-08. Design approved by the user (verbatim scope below)._ |

## mecs

| File | Lines | Purpose |
|---|---|---|
| `mecs/__init__.py` | 1 | Package marker. |
| `mecs/__main__.py` | 6 |Entry point — `python -m mecs` launches the app. |
| `mecs/app.py` | 161 |Composition root: build_services() wires every port to its adapter; build_main_window() assembles the UI. |
| `mecs/application/__init__.py` | 0 | Package marker. |
| `mecs/application/archive.py` | 70 | Pure (de)serialisation for portable investigation archives. |
| `mecs/application/audit.py` | 55 | Append-only audit log for chain-of-custody of key investigative actions. |
| `mecs/application/dates.py` | 40 |parse_date() — turns extracted DATE text into real dates for the timeline. |
| `mecs/application/importers.py` | 23 |ImporterRegistry — dispatches a file to the right importer by suffix. |
| `mecs/application/labels.py` | 94 | Human-facing names for machine terms. |
| `mecs/application/ports.py` | 96 |Protocol definitions (the interfaces the core depends on): repositories, EvidenceImporter, Embedder, RelationshipAlgorithm, AuditLogger. |
| `mecs/application/services.py` | 42 |The Services dataclass — the single dependency-injection container handed to the UI. |
| `mecs/application/use_cases.py` | 490 |Every application capability as a class: import, extract, discover, timeline, search, report, conclude, backup, delete. |
| `mecs/config.py` | 26 |Settings dataclass + load_settings() — resolves the data dir (~/.mecs), DB URL, log level. |
| `mecs/domain/__init__.py` | 0 | Package marker. |
| `mecs/domain/entities.py` | 123 |The domain vocabulary: Investigation, Evidence, Entity, Relationship(+Candidate/Evidence), TimelineEvent, ReportData. Pure data, no I/O. |
| `mecs/infrastructure/__init__.py` | 0 | Package marker. |
| `mecs/infrastructure/db.py` | 16 |SQLAlchemy engine/session factory and the declarative Base. |
| `mecs/infrastructure/embeddings.py` | 23 |SentenceTransformerEmbedder — lazy all-MiniLM-L6-v2 sentence embeddings. |
| `mecs/infrastructure/importers.py` | 126 |Concrete readers for TXT, PDF, CSV, JSON, DOCX and images (OCR via tesseract). |
| `mecs/infrastructure/models.py` | 68 |SQLAlchemy ORM table definitions mirroring the domain entities. |
| `mecs/infrastructure/nlp.py` | 23 |SpacyEntityExtractor — named-entity recognition via lazily loaded en_core_web_sm. |
| `mecs/infrastructure/reports/__init__.py` | 67 | Package marker. |
| `mecs/infrastructure/reports/_prose.py` | 50 | Plain-English helpers shared by the HUMAN-read report formats (MD/HTML/PDF). |
| `mecs/infrastructure/reports/csv_export.py` | 61 |Sectioned CSV exporter — machine values kept raw for downstream tools. |
| `mecs/infrastructure/reports/html.py` | 126 |HTML report exporter, styled in the Obsidian Monolith skin; escapes all user data. |
| `mecs/infrastructure/reports/json_export.py` | 89 |JSON exporter — full machine detail, the lossless export format. |
| `mecs/infrastructure/reports/markdown.py` | 90 |Markdown report exporter (human-read: plain-English confidence and types). |
| `mecs/infrastructure/reports/pdf.py` | 140 |PDF report exporter via ReportLab (light print palette). |
| `mecs/infrastructure/repositories.py` | 299 |SQLAlchemy implementations of every repository port (persistence adapter). |
| `mecs/logging_setup.py` | 19 |configure_logging()/get_logger() — app-wide logging setup. |
| `mecs/ml/__init__.py` | 0 | Package marker. |
| `mecs/ml/aggregator.py` | 53 |Merges duplicate candidates into one Relationship, combining confidence as 1-prod(1-c) and deduping symmetric relations. |
| `mecs/ml/algorithms.py` | 246 |The five explainable relationship algorithms: Rule, Co-occurrence (PMI), Embedding, Classifier, GraphInference. |
| `mecs/ml/classifier.py` | 142 |RelationClassifier — trains/selects the model on validation macro F1, predicts, explains, saves/loads. |
| `mecs/ml/conclusion.py` | 261 | Case conclusion: an explainable, deterministic prime-suspect determination. |
| `mecs/ml/dataset.py` | 137 |RelationExample, the RELATIONS vocabulary, the synthetic generator, stratified splits and JSONL loading. |
| `mecs/ml/datasets_external.py` | 260 | Download and convert REAL public relation-extraction datasets. |
| `mecs/ml/engine.py` | 62 |RelationshipEngine — runs all algorithms, applies actor/type-consistency filters, returns aggregated relationships. |
| `mecs/ml/evaluation.py` | 43 |evaluate() — precision/recall/F1 per relation plus the confusion matrix. |
| `mecs/ml/features.py` | 111 |RelationFeaturizer — entity-masked word+char TF-IDF hstacked with embedding and surface features. |
| `mecs/ml/registry.py` | 109 |ModelRegistry — versioned model storage with an ACTIVE pointer. |
| `mecs/ml/sentences.py` | 22 |split_sentences() and entities_in() — sentence segmentation and span lookup. |
| `mecs/ml/train.py` | 65 |run_training() and the `python -m mecs.ml.train` CLI. |
| `mecs/ui/__init__.py` | 0 | Package marker. |
| `mecs/ui/assets/chevron-down.png` | 7 | Combo-box arrow glyph referenced by theme.qss via the @ASSETS@ token. |
| `mecs/ui/conclusion_view.py` | 203 |Conclusion module — the verdict panel, persons of interest and the SHOW DETAILS disclosure. |
| `mecs/ui/entities_view.py` | 114 |Entities module — unique extracted entities with type and mention counts. |
| `mecs/ui/entity_types.py` | 42 | Shared entity-type vocabulary. |
| `mecs/ui/evidence_view.py` | 164 |Evidence module — import, list, preview and remove case files. |
| `mecs/ui/graph_physics.py` | 151 |ForceSimulation — the pure-numpy force-directed layout (repulsion, springs, gravity, alpha decay). No Qt. |
| `mecs/ui/graph_view.py` | 869 |Graph module — the knowledge graph canvas, edge inspector and relationship list. |
| `mecs/ui/icons.py` | 140 | Programmatic line icons for the module rail. |
| `mecs/ui/main_window.py` | 293 |The app shell: rail navigation, global case selector, page stack, and closeEvent worker shutdown. |
| `mecs/ui/ml_workspace_view.py` | 160 |The Models workspace — metrics table and threaded Train button (embedded in Settings). |
| `mecs/ui/reports_view.py` | 158 |Reports module — format picker, live preview and export. |
| `mecs/ui/search_view.py` | 84 |Search results module — grouped matches across evidence, entities and relationships. |
| `mecs/ui/settings_view.py` | 322 |Settings module — app info, active-model picker, backup/restore and the embedded Models panel. |
| `mecs/ui/theme.py` | 9 |load_stylesheet() — loads theme.qss and resolves the @ASSETS@ token. |
| `mecs/ui/theme.qss` | 188 | Qt stylesheet — the entire Obsidian Monolith visual system. |
| `mecs/ui/timeline_view.py` | 62 |Timeline module — dated events extracted from the evidence. |
| `mecs/ui/train_worker.py` | 29 |TrainWorker — runs model training off the UI thread. |
| `mecs/ui/widgets.py` | 37 | Small shared UI helpers so every view uses one visual vocabulary. |
| `mecs/ui/worker.py` | 30 |Generic QObject worker for running a callable on a QThread with finished/failed signals. |

## scripts

| File | Lines | Purpose |
|---|---|---|
| `scripts/check.sh` | 6 | The quality gate: ruff + mypy + offscreen pytest. |

## tests

| File | Lines | Purpose |
|---|---|---|
| `tests/__init__.py` | 0 | Package marker. |
| `tests/conftest.py` | 12 | Shared test configuration. |
| `tests/test_algorithms.py` | 94 | Tests for algorithms. |
| `tests/test_app.py` | 27 | Tests for app. |
| `tests/test_app_meta_repository.py` | 24 | Tests for app meta repository. |
| `tests/test_audit.py` | 52 | Tests for audit. |
| `tests/test_backup.py` | 124 | Tests for backup. |
| `tests/test_classifier.py` | 53 | Tests for classifier. |
| `tests/test_classifier_algorithm.py` | 69 | Tests for classifier algorithm. |
| `tests/test_classifier_v2.py` | 51 | Tests for classifier v2. |
| `tests/test_conclusion.py` | 141 | Tests for conclusion. |
| `tests/test_conclusion_validation.py` | 142 | Ground-truth validation battery: synthetic cases with KNOWN correct verdicts. |
| `tests/test_conclusion_view.py` | 157 | Tests for conclusion view. |
| `tests/test_config.py` | 19 | Tests for config. |
| `tests/test_dataset.py` | 30 | Tests for dataset. |
| `tests/test_datasets_external.py` | 114 | Gate-safe tests for the external-dataset converters. |
| `tests/test_delete.py` | 63 | Tests for delete. |
| `tests/test_domain_entities.py` | 30 | Tests for domain entities. |
| `tests/test_engine.py` | 105 | Tests for engine. |
| `tests/test_entities_view.py` | 33 | Tests for entities view. |
| `tests/test_entity_entity.py` | 16 | Tests for entity entity. |
| `tests/test_entity_repository.py` | 47 | Tests for entity repository. |
| `tests/test_entity_use_cases.py` | 45 | Tests for entity use cases. |
| `tests/test_evidence_repositories.py` | 34 | Tests for evidence repositories. |
| `tests/test_evidence_view.py` | 45 | Tests for evidence view. |
| `tests/test_features.py` | 29 | Tests for features. |
| `tests/test_features_v2.py` | 61 | Tests for features v2. |
| `tests/test_graph_physics.py` | 143 | Tests for graph physics. |
| `tests/test_graph_view.py` | 296 | Tests for graph view. |
| `tests/test_importers.py` | 129 | Tests for importers. |
| `tests/test_labels.py` | 42 | Tests for labels. |
| `tests/test_logging_setup.py` | 16 | Tests for logging setup. |
| `tests/test_main_window.py` | 32 | Tests for main window. |
| `tests/test_ml_workspace_view.py` | 68 | Tests for ml workspace view. |
| `tests/test_nlp_extractor.py` | 9 | Tests for nlp extractor. |
| `tests/test_prose.py` | 61 | Direct unit tests for the shared plain-English report helpers. |
| `tests/test_registry_train.py` | 87 | Tests for registry train. |
| `tests/test_relationship_repository.py` | 43 | Tests for relationship repository. |
| `tests/test_relationship_use_cases.py` | 67 | Tests for relationship use cases. |
| `tests/test_reports.py` | 313 | Tests for reports. |
| `tests/test_reports_view.py` | 55 | Tests for reports view. |
| `tests/test_search.py` | 61 | Tests for search. |
| `tests/test_search_view.py` | 51 | Tests for search view. |
| `tests/test_settings_view.py` | 127 | Tests for settings view. |
| `tests/test_smoke.py` | 5 | Tests for smoke. |
| `tests/test_timeline.py` | 56 | Tests for timeline. |
| `tests/test_timeline_view.py` | 40 | Tests for timeline view. |
| `tests/test_train_worker.py` | 20 | Tests for train worker. |
| `tests/test_use_cases.py` | 40 | Tests for use cases. |
