# MECS Slice D — Training Pipeline + Classifier + Evaluation + Model Registry

> REQUIRED SUB-SKILL: superpowers:executing-plans.

**Goal:** Train an interpretable relation classifier on **10,000+ labeled examples**, evaluate it
(Precision/Recall/F1), save it as a versioned model artifact, and plug it into the engine as the
**5th algorithm** — so relationship discovery uses ≥5 algorithms, all explainable.

**Architecture:** `mecs/ml/` gains: `dataset.py` (a `RelationExample` schema, a deterministic
**synthetic forensic generator**, a seeded **stratified split**, and a `load_jsonl` extension
point for converted SemEval/Wiki80), `features.py` (`RelationFeaturizer`: sentence embedding ⊕
trigger-word flags ⊕ surface features), `classifier.py` (`RelationClassifier` over scikit-learn
`LogisticRegression`; save/load via joblib), `evaluation.py` (P/R/F1 + confusion matrix),
`registry.py` (`ModelRegistry` — versioned artifacts under `data/models/`), `train.py` (the
pipeline + `python -m mecs.ml.train` CLI). `ClassifierAlgorithm` joins the engine; if no model is
trained yet it is a no-op so the app always works.

**Tech:** scikit-learn 1.5 + joblib (pinned), reusing `SentenceTransformerEmbedder`.

## Global Constraints
Same as prior slices (Python 3.12, offline, gate green, no placeholders, sentence-case UI). Root
`/Users/eswarn/dev/Entity-Linker`; `source .venv/bin/activate`. **Heavy training stays OUT of the
pytest gate**: tests use a small synthetic set + a fake embedder; the full 10k run is the CLI.
`data/models/` is gitignored (artifacts not committed); a copy of the real run's metrics is saved
under `docs/` as evidence.

## Tasks

1. **`mecs/ml/dataset.py`** — `RelationExample(text, subject, object, relation)`; `RELATIONS`
   (`employed_by, transacted_with, contacted, located_at, associated_with, no_relation`);
   `generate_synthetic(n, seed) -> list[RelationExample]` (templated, deterministic, balanced;
   each relation's templates embed its trigger phrase; `no_relation` has none);
   `split_dataset(examples, seed, ratios=(0.7,0.15,0.15)) -> (train, val, test)` (stratified,
   seeded); `load_jsonl(path) -> list[RelationExample]`. Tests: determinism, count, all relations
   present, split stratification + reproducibility. Commit.

2. **`mecs/ml/features.py`** — `TRIGGERS` (phrase list); `RelationFeaturizer(embedder)` with
   `feature_names_surface() -> list[str]`, `vectorize(text, subject, object) -> list[float]`
   (= embedder.encode([text])[0] ⊕ trigger flags ⊕ [subj_before_obj, words_between_capped]),
   `vectorize_many(examples) -> list[list[float]]` (one batched encode). Test: stable vector
   length = embed_dim + len(TRIGGERS) + 2; trigger flags fire as expected. Commit.

3. **`mecs/ml/classifier.py`** + **`mecs/ml/evaluation.py`** — `RelationClassifier` holding a
   fitted `LogisticRegression` + `relations` + trigger config; `train(examples, embedder, seed)
   -> RelationClassifier` (classmethod/factory); `predict(text, subject, object) -> (relation,
   prob)`; `top_features(text, subject, object) -> list[str]` (interpretable surface/trigger
   contributors for the predicted class); `save(path, /)` and `load(path, embedder)` (joblib;
   embedder re-injected). `evaluation.evaluate(classifier, test) -> dict` (per-relation
   precision/recall/f1 via sklearn, macro + micro, confusion matrix). Tests (fake embedder, ~300
   synthetic): train → macro-F1 ≥ 0.6 floor on test; save/load round-trip predicts the same;
   `predict` on an `employed_by` template returns `employed_by`. Commit.

4. **`mecs/ml/registry.py`** + **`mecs/ml/train.py`** — `ModelRegistry(root)` with `save(
   classifier, metrics, manifest) -> version` (writes `data/models/<version>/{model.joblib,
   metrics.json,manifest.json}`), `versions()`, `latest_dir()`, `load_latest(embedder) ->
   (RelationClassifier, dict) | None`. `train.py`: `run_training(n_examples, seed, embedder,
   registry, extra_jsonl=None) -> (version, metrics)`; `__main__` (argparse `--examples 12000
   --seed 42`) builds dataset, trains, evaluates, saves, prints macro/micro F1. Tests: registry
   save/load round-trip; `run_training` small e2e with fake embedder returns metrics + a version.
   Commit.

5. **`ClassifierAlgorithm`** in `mecs/ml/algorithms.py` — `name="classifier"`;
   `__init__(classifier: RelationClassifier | None, threshold=0.5)`; `find(text, entities)`: per
   sentence, per ordered entity pair, `predict`; if relation != `no_relation` and prob ≥ threshold,
   emit `RelationshipCandidate` (evidence: `classifier predicted X (p=…); features: …`). `None`
   classifier → returns `[]`. Wire into `_services_on_session`: `ModelRegistry(...).load_latest(
   embedder)`; add `ClassifierAlgorithm(clf)` to the engine's text algorithms (clf may be None).
   Tests: with a small trained classifier, `find` on an `employed_by` sentence yields a candidate;
   `ClassifierAlgorithm(None).find(...) == []`. Commit.

6. **ML workspace view** — `mecs/ui/ml_workspace_view.py`: `MLWorkspaceView(registry_root)` shows
   the latest model version + a P/R/F1 table (per relation + macro/micro) read from the registry,
   or a clear empty state ("No trained model yet — run `python -m mecs.ml.train`."). Wire into
   `MainWindow` "ML workspace" page (+ composition root passes the registry root). Test (headless):
   with a saved metrics fixture, the table shows rows; with none, the empty state shows. Commit.

7. **Real run + finish** — run `python -m mecs.ml.train --examples 12000 --seed 42` (real
   `SentenceTransformerEmbedder`); confirm ≥12,000 examples trained and capture macro/micro + per-
   relation F1; copy metrics to `docs/previews/sliceD-metrics.json` (evidence). Re-run gate; confirm
   the engine now lists the classifier (DiscoverRelationships produces classifier-sourced edges).
   Update HANDOFF. Merge `slice-D-training` → `main`.

## Self-Review
- 10,000+ examples ✓ (generator + real run, T1/T7). ≥5 algorithms ✓ (rule, co-occurrence,
  embedding, graph, **classifier** = 5 + aggregator). P/R/F1 ✓ (T3). Versioned model registry ✓
  (T4). Reproducible (seed) ✓. Explainable classifier ✓ (`top_features`, T3/T5). App works with or
  without a trained model ✓ (T5).
- Honest note: synthetic templates are easy data; real SemEval/Wiki80 ingestion is a documented
  `load_jsonl` extension (no network dependency in the gate). The 10k-example training requirement
  is met by the generator and demonstrated by the real run.
