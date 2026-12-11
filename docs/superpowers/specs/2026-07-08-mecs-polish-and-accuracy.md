# MECS — Progressive Disclosure Polish + Classifier Accuracy Uplift

_Spec date: 2026-07-08. Design approved by the user (verbatim scope below)._

## Part A — "Show only what's needed" UX polish

### A1. Conclusion page: clean by default, details on demand

- Default view shows ONLY: the verdict headline (`PRIME SUSPECT: <NAME>` /
  `INCONCLUSIVE — INSUFFICIENT EVIDENCE` / no-persons state), the one-paragraph
  rationale, and the persons table reduced to **Rank + Person** columns.
  No scores, margin, findings counts, or signal names visible by default.
- A small **SHOW DETAILS** toggle button inside the Conclusion tab reveals the full
  analysis: score/margin/findings strip in the verdict panel, the numbered reasoning
  chain with citations, the table's Score / Findings / Top signal columns, and the
  per-person findings pane. Toggling off hides them again. Nothing is deleted —
  hidden but accessible (`details_visible` state; the findings pane and extra columns
  exist but are hidden). Toggle label flips SHOW DETAILS ↔ HIDE DETAILS.

### A2. Human language everywhere a human reads

- New helper `mecs/ui/labels.py`: `humanize(term: str) -> str` — explicit map for
  known terms plus a generic fallback (underscores → spaces, first letter capitalized):
  `employed_by → Employed by`, `transacted_with → Transacted with`,
  `contacted → Contacted`, `located_at → Located at`,
  `associated_with → Associated with`, `co_occurs_with → Co-occurs with`,
  `no_relation → No relation`, `incriminating_language → Incriminating language`,
  `financial_flow → Financial flow`, `network_centrality → Network centrality`,
  `corroboration → Corroboration`, `timeline_presence → Timeline presence`,
  `prime_suspect → Prime suspect`, `inconclusive → Inconclusive`,
  `no_persons → No persons`. Algorithm names (`rule`, `cooccurrence`, `embedding`,
  `classifier`, `graph`) → capitalized (`Rule`, `Co-occurrence`, `Embedding`,
  `Classifier`, `Graph`).
- Applied to ALL user-facing text: relationships list rows, graph edge labels, the
  edge inspector (`COMBINED_CONFIDENCE` → `COMBINED CONFIDENCE`; algorithm lines
  humanized), conclusion view (signal tags, table Top signal column), search results
  that show relations, and the Markdown/HTML/PDF report bodies (relation lines,
  conclusion reasoning `[Incriminating language]`, algorithm evidence lines).
- **Deliberate exception:** JSON and CSV exports keep machine values/keys — they are
  data-interchange formats; only human-read formats change.
- **Layering:** the mapping lives in `mecs/application/labels.py` (pure Python, no
  Qt) so both `mecs/ui` and `mecs/infrastructure/reports` can import the single
  source. There is NO `mecs/ui/labels.py`.

### A3. Reports page facelift

- Preview typography: a proper document stylesheet on the preview widget (heading
  hierarchy with size/weight steps, paragraph spacing, hairline table borders using
  the existing theme grays, monospace body) so the Markdown/HTML preview reads like a
  formatted report, not raw text. CSV/JSON previews stay monospace plain (they are
  data). Keep the "what you see is what exports" behavior per format.
- Exported HTML re-skinned from the legacy charcoal/azure (`#4da3ff`, `#1b1f27`) to
  Obsidian Monolith: `#000` page, `#e2e8f0` ink, `#666` muted, hairline `#222`
  tables, monospace stack, uppercase h2 with letter-spacing. Print-friendly PDF stays
  light.
- Reports view layout spacing/heading consistency pass (same `heading()` idiom).

### A4. Models moves inside Settings

- `"Models"` removed from the rail (`MODULES`) and its page unwired.
- `SettingsView` gains a **Models** row with a small SHOW/HIDE toggle that reveals the
  embedded model workspace (`MLWorkspaceView`: metrics table + Train button) inline
  within the Settings page — hidden by default, accessible on demand. The existing
  "Active model" picker in Settings stays where it is.
- `MLWorkspaceView` itself is reused unchanged (constructed with the same
  `models_root`); MainWindow stops constructing it; SettingsView receives what it
  needs (`models_root` or the view) via existing wiring in `build_main_window`.

### A5. Invariants for Part A

- Verdict wording, engine logic, thresholds, and the 7-scenario ground-truth battery
  are UNTOUCHED — this part changes presentation only.
- Obsidian Monolith palette only; `#ff4444` destructive-only; uppercase headings.
- Existing tests updated where they assert raw terms or the Models rail entry;
  new tests: humanize mapping, conclusion default-hidden/toggle behavior, Models
  absent from MODULES + present in Settings, HTML export contains new palette.

## Part B — Classifier accuracy uplift (maximize F1)

Target: the relation classifier (algorithm 5; currently macro F1 **0.8078** / micro
0.7927 on 78,717 mixed real+synthetic examples, untuned `LogisticRegression` over
embedding ⊕ 17 surface dims).

### B1. Features v2 (the big win)

- **Entity-masked TF-IDF n-grams**: build a masked sentence per example — replace the
  subject span with `SUBJPLACEHOLDER` and object span with `OBJPLACEHOLDER`
  (first case-insensitive occurrence; if absent, leave text unchanged) — then
  vectorize with TWO `TfidfVectorizer`s: word 1–2 grams (`min_df=3`,
  `max_features=60000`) and char_wb 3–5 grams (`min_df=3`, `max_features=60000`).
  Masking forces the model to learn the RELATION PATTERN ("X wired money to Y"), not
  the entity names — the standard relation-classification trick.
- Final matrix: `scipy.sparse.hstack([tfidf_word, tfidf_char, dense_existing])` where
  `dense_existing` = the current embedding ⊕ surface features (kept — they carry the
  semantic and trigger signal). All within existing deps (scikit-learn 1.5.2, scipy).
- `RelationFeaturizer` grows `fit_transform(examples)` / `transform(examples)`
  (vectorizers are FITTED ON TRAIN ONLY — no leakage into val/test) and is persisted
  with the model (joblib saves the fitted vectorizers alongside the classifier).

### B2. Model selection + tuning (validation-driven)

- Split: train / val / test = 70/10/20 stratified (today: train/test 82.4/17.6 —
  carve the val out of train; TEST PROTOCOL UNCHANGED so the 0.8078 baseline is
  comparable: same seed, same stratified test fraction as the current split).
- Candidates, each tuned on the val macro F1:
  1. `LogisticRegression(solver="saga", max_iter=3000, class_weight="balanced")`
     with `C ∈ {0.5, 1.0, 4.0}`.
  2. `LinearSVC(class_weight="balanced")` with `C ∈ {0.5, 1.0}` wrapped in
     `CalibratedClassifierCV(cv=3)` (the engine needs `predict_proba`).
- Pick the winner on val; evaluate ONCE on test; save model + metrics via the
  existing `ModelRegistry` (report JSON gains `val_macro_f1`, `chosen_model`,
  `chosen_params`).
- **Hard requirement:** new test macro F1 must STRICTLY EXCEED 0.8078 on the full
  real+synthetic dataset, or the training run reports failure and the old model stays
  active. Expected uplift with masked n-grams + tuning: substantially above baseline
  (typical for this setup), but the spec requires only ">", verified by a real run.
- Explainability preserved: `top_features` reads coefficients with names from
  `get_feature_names_out()` of the vectorizers + existing surface names (for the
  calibrated SVC, use the underlying estimator's mean coefficients).

### B3. Delivery protocol

- Code + unit tests land first (small-fixture tests: masking correctness, no
  train/val/test leakage — vectorizer vocabulary built from train only, hstack
  shapes, registry round-trip loads and predicts).
- Then a REAL training run (`python -m mecs.ml.train --examples 12000 --jsonl
  data/external/real.jsonl`, regenerating the JSONL first if absent) executed as part
  of the work, results recorded in `docs/previews/sliceD-metrics.json` (+ manifest)
  and the new model saved + set ACTIVE only if it beats the baseline.
- The train CLI keeps its interface; `run_training` returns the metrics dict as
  today. Training time budget: the tuned grid (≈9 fits on ~55k examples, sparse) must
  stay tractable on the user's arm64 MacBook — if a config exceeds ~15 min it is
  dropped from the grid (log it), never silently hung.
- Gate: the pytest gate never trains on the full dataset (fixtures only, as today).

## Out of scope

Conclusion-engine changes (Part B touches only the relation classifier), new report
formats, per-signal weight configuration UI, renaming stored DB values (display-layer
naming only).
