# MECS — Multimodal Evidence Correlation System

An **offline-first desktop investigation platform** (Python 3.12 + PyQt6). Import case
evidence → extract entities → discover relationships with an explainable multi-algorithm
engine → explore a live knowledge graph and timeline → get an evidence-cited **prime
suspect determination** → export a report.

Built for investigators and intelligence analysts working on sensitive material with no
network. Nothing is a black box: every relationship edge and every verdict line cites the
evidence that produced it.

---

## Documentation map

| File | What it covers |
|---|---|
| **`AI_STUDY_GUIDE.md`** | **Start here.** Architecture, layer-by-layer module map, data flow, reading order. |
| `FILE_INVENTORY.md` | Every one of the 157 files with its purpose and line count — nothing unexplained. |
| `MODEL_CARD.md` | The trained relation classifier in full detail (features, hyperparameters, per-class scores, limitations). |
| `GIT_HISTORY.md` | All 148 commits, oldest first — how the project actually evolved. |
| `PRODUCT.md` | Who it's for and why it exists. |
| `DESIGN.md` | The "Obsidian Monolith" visual system, as implemented. |
| `HANDOFF.md` | Full chronological build log — every slice, bug, and design decision. |
| `docs/superpowers/specs/` `plans/` | Per-feature design specs and implementation plans. |
| `docs/previews/` | Screenshots of every module. |

## The three models used (and why)

MECS uses three ML assets. Only the third was trained by this project.

| Model | Where | What it does | Why this one |
|---|---|---|---|
| **`en_core_web_sm`** (spaCy 3.8) | `mecs/infrastructure/nlp.py` | Named-entity recognition — finds people, organizations, places, dates, money in evidence text. | Small (~12 MB), CPU-only, runs offline. Accuracy is adequate because every extraction is analyst-visible and correctable. Pinned in `requirements.txt`. |
| **`all-MiniLM-L6-v2`** (sentence-transformers) | `mecs/infrastructure/embeddings.py` | 384-dim sentence embeddings, used twice: (a) cosine similarity to per-relation prototype sentences in `EmbeddingAlgorithm`, (b) the dense tail of the classifier's feature vector. | Best size/quality trade-off for CPU-only offline use (~87 MB). Loaded lazily so the app starts fast. |
| **Relation classifier** (trained here) | `mecs/ml/classifier.py`, artifact in `trained_model/` | Predicts the relation between an entity pair — algorithm 4 of 5 in the engine. `CalibratedClassifierCV(LinearSVC)`, macro F1 **0.8626**. | Chosen over tuned LogisticRegression on held-out validation. Linear + calibrated = fast, probabilistic, and its coefficients stay inspectable. See `MODEL_CARD.md`. |

**Deliberately model-free:** the case verdict (`mecs/ml/conclusion.py`) uses **no ML at
all** — it is a deterministic rule system, because a determination about a person must be
auditable line by line and reproducible run to run.

## Requirements

- **Python 3.12** — required. Do **not** use 3.13 (PyQt6 wheel incompatibility).
- macOS / Linux / Windows. Developed and verified on macOS arm64.
- ~3 GB disk for the virtual environment (PyTorch dominates).
- Optional, for OCR of images and scanned PDFs: `tesseract` and `poppler`
  (macOS: `brew install tesseract poppler`). Everything else works without them.

## Setup

```bash
# 1. from the project root
python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 2. installs everything, including the pinned spaCy model wheel
pip install -r requirements.txt
```

`requirements.txt` is a complete pinned freeze (87 packages) and already includes
`en_core_web_sm` as a direct wheel URL — no separate `spacy download` step is needed.

### Offline / air-gapped machines

The sentence-transformer weights normally download from HuggingFace on first use. This
archive ships them so that never happens:

```bash
mkdir -p ~/.cache/huggingface
cp -R offline_models/huggingface/. ~/.cache/huggingface/
```

Do this **before** the first run and MECS never touches the network. (`pip install`
itself still needs network unless you have a local wheel mirror.)

### Use the bundled trained model

```bash
mkdir -p ~/.mecs/models
cp -R trained_model/. ~/.mecs/models/
```

Without this the app runs fine but the classifier algorithm is simply inactive — the
other four relationship algorithms still work.

## Run

```bash
source .venv/bin/activate
python -m mecs
```

Runtime data lives outside the repo in `~/.mecs/` (readable only by your account):
`mecs.vault` — every case, evidence file, entity, relationship and the audit trail,
encrypted — plus `models/`.

### Security

The first launch asks you to **choose a password** (at least 10 characters) and then
shows a **recovery key** once. Write the recovery key down and keep it away from the
computer: if you forget your password it is the only way back in. There is no back door —
without the password or the recovery key, nobody can open the data, including you.

**Forgot your password?** On the unlock screen (or the lock screen), click **FORGOT
PASSWORD?**, enter your recovery key, then choose a new password. The old password stops
working, the recovery key keeps working, and the reset is recorded in the audit trail.

| Protection | How |
|---|---|
| Everything on disk is encrypted | AES-256-GCM in one file, `mecs.vault`; case data is decrypted only into memory while MECS is unlocked, never to disk |
| Password guessing is slow | the key is derived with scrypt (~0.4 s and 128 MB per attempt); wrong passwords at the unlock screen add waiting time |
| Creating or deleting a case needs the password | **+ NEW CASE** and **DELETE CASE** ask for it first; both are recorded in the audit trail |
| Unattended app locks itself | after 10 minutes without input, or **Settings → Security → LOCK NOW** / Ctrl+L (⌘L) |
| Tampering is detected | the vault, every model file (checked *before* it is loaded) and the audit trail are signed; Settings → Security shows their status |
| Shared cases stay private | **Export** writes an encrypted `.mecsx` archive with its own password |
| Booby-trapped evidence is refused | files over 50 MB, zip bombs, images over 80 megapixels and PDFs over 2,000 pages are rejected before parsing |
| Nothing leaves the computer | no network access at runtime (models are local) |

**Upgrading from an unencrypted version:** the first launch moves your existing cases
into the encrypted store, checks that every case, file, entity, relationship and audit
entry arrived, and only then deletes the old unencrypted files (you can choose to keep
the old backup copies).

**What it cannot protect against:** malicious software already running on your account
*while MECS is unlocked* can read what MECS can read, and a lost password plus a lost
recovery key cannot be recovered. Turn on your operating system's disk encryption
(FileVault on macOS, BitLocker on Windows) as well.

Reports (PDF, HTML, Markdown) are written unencrypted because they are meant to be
shared — store them accordingly.

### Built-in sample cases

MECS ships fifteen sample cases in `mecs/samples/`, loaded the first time the app opens
(a short notice shows while they load). Each is a story told across 5 evidence files
(text, CSV, JSON); the first file, `01_case_story.txt`, tells the whole story. They go
through the same import → entity extraction → relationship discovery steps as your own
evidence.

**Ten clear-cut cases: the suspect is named with 100% confidence.**

| Case | Prime suspect |
|---|---|
| Harbor Mutual claims fraud | Elena Vasquez |
| Kestrel Port tender kickbacks | Victor Hale |
| Riverside Trust missing donations | Clara Whitmore |
| Sunrise Car Wash cash deposits | Rafael Ortiz |
| Meridian Clinic billing fraud | Gregory Lambert |
| Stonebridge Council ghost payroll | Natalie Brooks |
| Bluefin Gallery art forgeries | Julian Mercer |
| Ironvale Capital investment scheme | Simon Archer |
| Redwood Logistics warehouse thefts | Thomas Keller |
| Lakeside Housing grant scam | Rebecca Lane |

**Five circumstantial cases: the evidence points to one person with less of it, so the
suspect is named with 90–95% confidence.**

| Case | Prime suspect | Confidence |
|---|---|---|
| Copperfield Pharmacy missing painkillers | Marcus Doyle | 93% |
| Greystone Academy equipment overspend | Sandra Pike | 91% |
| Silverbrook Hotel missing takings | Leo Martins | 92% |
| Elmstead Builders yard fire claim | Graham Fowler | 92% |
| Brookline Bank elderly accounts | Karen Ellison | 94% |

`tests/test_samples.py` checks every suspect and confidence range. The file
`~/.mecs/samples.seeded` lists the cases already loaded: a new version adds only new
cases, and a sample you delete stays deleted.

**Verdicts:** every case with at least one person gets a PRIME SUSPECT — the
highest-scoring person. There is no "inconclusive" result. The score is shown as a
confidence percentage.

## Test

```bash
./scripts/check.sh        # ruff + mypy + pytest — 334 tests
```

Qt tests run headless via `QT_QPA_PLATFORM=offscreen`; animations auto-disable there so
renders are deterministic. The test gate never trains on the full dataset — only small
fixtures — so it stays fast.

## Retrain the classifier (optional)

```bash
# download SemEval-2010 Task 8 + Wiki80 from their official sources and convert them
# (needs network once; the datasets are not redistributed with MECS)
python -m mecs.ml.datasets_external --out data/external/real.jsonl

python -m mecs.ml.train --examples 12000 --jsonl data/external/real.jsonl
```

Prints each candidate model's validation macro F1, then saves a new version to
`~/.mecs/models/<timestamp>/`. Activate it in the app under **Settings → Models**.

## What's in the release zip

The repository holds the source code. The **Release** download (`PROJECT V6.zip`) adds the
trained model and the offline language model, so MECS runs without any downloads:

```
mecs/              application source (7 layers — see AI_STUDY_GUIDE.md)
tests/             56 test files, 334 tests
docs/              specs, plans, screenshots, model metrics
alembic/           database migrations
trained_model/     all 4 trained model versions + ACTIVE pointer
offline_models/    HuggingFace cache for all-MiniLM-L6-v2 (offline support)
requirements.txt   complete pinned dependency freeze
scripts/check.sh   the full quality gate
```

The training datasets (SemEval-2010 Task 8 and Wiki80) belong to their authors and are not
included; `python -m mecs.ml.datasets_external` downloads and converts them (see *Retrain
the classifier*). Only needed to retrain — the app runs on the bundled trained model.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Qt aborts with exit 134 on startup | PyQt6 binding/runtime version mismatch. Recreate the venv strictly from `requirements.txt`. |
| `Could not find the Qt platform plugin` | Same cause; also check the project isn't inside iCloud Drive — sync creates `* 2.*` conflicted copies that break Qt's plugin loader. Keep it on a local path. |
| First run stalls or errors reaching huggingface.co | Copy `offline_models/huggingface/` into `~/.cache/huggingface/` (see above). |
| OCR import fails | Install `tesseract` + `poppler`; other importers are unaffected. |
| Models tab looks empty | Copy `trained_model/` into `~/.mecs/models/` (see above). |
