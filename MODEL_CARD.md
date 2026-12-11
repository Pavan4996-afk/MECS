# Model Card — MECS Relation Classifier

The trained model shipped in `trained_model/` (algorithm 4 of the relationship engine).
Values below were read directly from the saved artifact, not from notes.

`model.joblib` is a **pickle — an AI cannot read it directly**. This card is the
readable description of exactly what is inside it. Load it with
`RelationClassifier.load(path, embedder)` (`mecs/ml/classifier.py`).

---

## 1. Identity

| | |
|---|---|
| Active version | `20260710T153911567214` |
| Task | 6-class sentence-level relation classification |
| Estimator | `CalibratedClassifierCV(LinearSVC(C=0.5, class_weight="balanced"), cv=3)` |
| Why calibrated | the engine needs `predict_proba`; `LinearSVC` alone gives only margins |
| Selected by | held-out **validation** macro F1 = `0.8687` (beat 3 LogisticRegression + 1 other SVC config) |
| Classes | `associated_with`, `contacted`, `employed_by`, `located_at`, `no_relation`, `transacted_with` |
| Feature dimension | **111,996** |

## 2. Test-set results (`n_test = 11,811`)

**macro F1 = 0.8626 · micro F1 = 0.8417** (previous baseline: macro 0.8078 / micro 0.7927)

| Relation | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| `associated_with` | 0.8038 | 0.6428 | 0.7144 | 1887 |
| `contacted` | 1.0000 | 1.0000 | 1.0000 | 300 |
| `employed_by` | 0.9432 | 0.8990 | 0.9206 | 406 |
| `located_at` | 0.7600 | 0.5708 | 0.6520 | 1631 |
| `no_relation` | 0.8445 | 0.9376 | 0.8886 | 7287 |
| `transacted_with` | 1.0000 | 1.0000 | 1.0000 | 300 |

**How to read this honestly.** `contacted` and `transacted_with` score 1.0 because those
two relations have **no academic analogue** in SemEval/Wiki80 — their examples come only
from the synthetic template generator, which is easy to separate. Do **not** read them as
real-world performance. The trustworthy numbers are the ones learned from real corpora:
`associated_with` (0.71) and `located_at` (0.65) are the genuinely hard classes, and
recall is the weak side on both — the model under-detects them rather than over-claiming.
`no_relation` dominates support (7287/11811), so **micro F1 is inflated by the easy
negative class**; macro F1 is the number to judge on.

## 3. Feature construction (`mecs/ml/features.py`)

Three blocks, sparse-hstacked in this exact order — the dense block is always the tail,
which `top_features()` relies on to name surface features:

```
[ word TF-IDF | char TF-IDF | embedding ⊕ surface ]
   51,595       60,000          384 + 17          = 111,996
```

1. **Entity masking (the key idea).** Before vectorizing, the subject and object spans are
   replaced with `SUBJPLACEHOLDER` / `OBJPLACEHOLDER`:
   `"Reyes wired funds to Arden LLC"` → `"SUBJPLACEHOLDER wired funds to OBJPLACEHOLDER"`.
   This forces the model to learn the **relational pattern** rather than memorizing entity
   names — without it, the model learns "Arden LLC ⇒ transacted_with" and fails on unseen
   entities.
2. **Word TF-IDF** — 1–2 grams, `min_df=3`, `max_features=60000` → 51,595 learned terms.
3. **Char TF-IDF** — `char_wb` 3–5 grams, same caps → 60,000 terms. Catches morphology and
   misspellings ("transferred"/"transferring").
4. **Dense tail** — a 384-dim `all-MiniLM-L6-v2` sentence embedding plus 17 hand-built
   surface features (15 trigger-phrase flags, `subj_before_obj`, normalized
   `words_between`).

**No leakage:** the vectorizers are fit on the **training split only** and persisted inside
the artifact; validation and test are `transform`-ed with the frozen vocabulary. Enforced
by `tests/test_features_v2.py`.

## 4. Training data (78,717 examples)

| Source | Examples | Notes |
|---|---|---|
| Synthetic generator (`mecs/ml/dataset.py`) | 12,000 | forensic templates; the only source of `contacted` / `transacted_with` |
| Wiki80 (THUNLP/OpenNRE mirror) | 56,000 | real |
| SemEval-2010 Task 8 | 10,717 | real |

Stratified 70/15/15 split, `seed=42` → 55,100 train / 11,811 test. External labels are
mapped onto the forensic vocabulary by explicit maps (`SEMEVAL_FAMILY_MAP`,
`WIKI80_RELATION_MAP` in `mecs/ml/datasets_external.py`); anything unmapped becomes
`no_relation`, which is why that class dominates.

The converted corpus is included at `training_data/real.jsonl` (66,717 real examples;
the 12k synthetic ones are generated deterministically at train time, not stored).
Format: one JSON object per line — `{"text", "subject", "object", "relation"}`.
Regenerate with `python -m mecs.ml.datasets_external --out data/external/real.jsonl`.

## 5. Where it sits in the product

`ClassifierAlgorithm` (`mecs/ml/algorithms.py`) is **one of five** relationship
algorithms. Its prediction is never the whole answer: `Aggregator` combines every
algorithm's confidence as `1 − ∏(1 − cᵢ)`, and each contribution is retained as
human-readable evidence on the edge. A wrong classifier guess is visible and
outvoteable, not silently authoritative.

The model is **not** used for the case verdict — `mecs/ml/conclusion.py` is a
deterministic rule system with no ML in it at all. That was deliberate: a verdict about a
person must be auditable line by line.

## 6. Known limitations

- `located_at` / `associated_with` recall (0.57 / 0.64) is the weakest point — real-world
  performance on those relations is moderate, and the graph will miss some true edges.
- `contacted` / `transacted_with` metrics are synthetic-only and optimistic (see §2).
- Sentence-level only: no cross-sentence or document-level reasoning.
- English only (`en_core_web_sm` + `all-MiniLM-L6-v2`).
- Inherits spaCy NER errors upstream — e.g. "Marcus Reyes" is sometimes tagged `ORG`,
  which can hide a person from the conclusion engine entirely.
- Retraining requires the embedder to run over all 78,717 examples; expect several
  minutes plus the candidate-grid fits.

## 7. Reproducing

```bash
python -m mecs.ml.datasets_external --out data/external/real.jsonl   # once, needs network
python -m mecs.ml.train --examples 12000 --jsonl data/external/real.jsonl
```
Prints each candidate's validation macro F1, saves a new version under
`~/.mecs/models/<timestamp>/`, and writes `metrics.json` + `manifest.json`. Set it live
with `ModelRegistry.set_active(version)` (or the Settings → Models picker in the app).
