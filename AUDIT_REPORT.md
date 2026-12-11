# MECS — Full Project Audit Report

**Date:** 2026-11-15 · **Audited:** `~/Desktop/ .zip` (byte-identical to repo HEAD `1ca71de`, 0 differences
across all 157 source files) **plus** the 6 untracked files added afterwards
(`confusion_matrix.py`, `result_analysis.py`, 4 PNGs).

**Method.** Every feature was exercised end-to-end through the real pipeline (real spaCy NER, real
MiniLM embeddings, the real trained classifier), run from the extracted zip in an isolated HOME with
the network disabled. GUI pages were driven headlessly (offscreen Qt); no screen control was used.
Each finding below was reproduced, root-caused in the source, and is reported as
**Expected → Actual**. A 7-document realistic test case was used: Daniel Kessler wires $2M, conceals
it, deletes logs, bribes Tomas Grey, falsifies invoices; Priya Nair (compliance officer) flags it.

> **Status (2026-11-15): all 27 findings below are fixed** on branch `slice-audit-fixes`,
> Most have a regression test named by their ID in `tests/test_audit_regressions.py`; the chart
> findings (H6, M5, L9, L10) are fixed by drawing every chart from the saved metrics file.
> The test case now returns **PRIME SUSPECT: Daniel Kessler**.

---

## Summary

| Severity | Count | Meaning |
|---|---|---|
| 🔴 Critical | 2 | The final verdict is wrong or can be manipulated |
| 🟠 High | 6 | Wrong data shown to the user, cross-case leakage, wrong published results |
| 🟡 Medium | 9 | Misleading output, inconsistent behaviour, broken requirement |
| ⚪ Low | 10 | Edge cases, cosmetics, documentation |

**The single most important finding:** on the clearest possible case, the product's final output is
wrong — it returns **INCONCLUSIVE** instead of **PRIME SUSPECT: Daniel Kessler**, because it treats
"Kessler" and "Daniel Kessler" as two different people (C1).

**What works** is listed at the end — a lot does.

---

## 🔴 CRITICAL

### C1. One person split into two by name form → verdict is wrong
- **Where:** Conclusion page, every report's "Case conclusion" section.
- **Input:** 7 files; the suspect is named "Daniel Kessler" twice and "Kessler" seven times (how
  virtually all real documents are written — full name once, surname after).
- **Expected:** `PRIME SUSPECT: DANIEL KESSLER`.
- **Actual:** `INCONCLUSIVE — Kessler (92) and Daniel Kessler (90) are separated by only 2 points — the
  evidence does not clearly distinguish them.`
- **Root cause:** NER stores each name form as a separate entity; there is no alias/coreference
  merging. The suspect pool (`mecs/ml/conclusion.py`) is unique by exact text, so both forms become
  suspects. `_name_pattern` also matches the surname, so both get the *same* incriminating
  sentences (18.0 points each). The engine's own "two suspects too close" safety rule then fires
  against one person. Same split for "Tomas Grey"/"Grey".
- **Why tests missed it:** `tests/test_conclusion_validation.py` plants hand-made entities with a
  single name form; it never runs real NER output through the engine.

### C2. Re-importing the same file manufactures a verdict
- **Where:** Evidence import → Conclusion score → report.
- **Input:** the identical `memo.txt` imported 1×, 2×, 3×.
- **Expected:** a duplicate is detected (same SHA-256) and not counted twice; score unchanged.
- **Actual:** score **56.5 → 83.3 → 93.6**. The finding reads *"Mentioned in 3 independent evidence
  files: memo.txt, memo.txt, memo.txt."*
- **Root cause:** `ImportEvidence` (`mecs/application/use_cases.py`) computes the SHA-256 but never
  checks for an existing match; corroboration counts every copy as an independent file, and
  incriminating-language points are counted once per copy.

---

## 🟠 HIGH

### H1. Search returns results from every case, including non-existent ones
- **Expected:** searching while Case B is selected returns only Case B's data.
- **Actual:** one search for "Kessler" returned results from **5 cases** (including an orphan "case
  99999" that does not exist). UI summary: *"49 results for 'Kessler'"* — counted across all cases,
  and results do not say which case they belong to.
- **Root cause:** `SearchEverything.__call__(query)` takes no case id; `search_view.py:54` calls it
  without the selected case. For a forensic tool this is a confidentiality/compartmentalisation
  problem as well as a correctness one.

### H2. Deleting evidence leaves "ghost" relationships behind
- **Input:** case with `memo.txt` + `notes.txt`; delete `memo.txt`.
- **Expected:** relationships that came only from `memo.txt` disappear from graph, list, report and
  verdict.
- **Actual:** entities are removed (32 → 23) but **all relationships remain (55 → 55)**. 11 ghost
  edges reference things that now appear in no evidence, e.g. `Daniel Kessler transacted_with
  2,000,000`, `Meridian Bank co_occurs_with Priya Nair`. The stale `transacted_with` edge still adds
  financial-flow points to the suspect's score.
- **Root cause:** `DeleteEvidence` deletes entities but not relationships; relationships are not
  linked to the evidence that produced them, so they persist until Discover is re-run manually.

### H3. The engine gets the key facts wrong
| Evidence sentence | Expected edge | Actual |
|---|---|---|
| "Daniel Kessler wired **$2,000,000** to **Orion Holdings**" | Kessler → transacted with → Orion Holdings | `Daniel Kessler → transacted_with → '2,000,000'` (a dollar amount as counterparty); the Orion edge is **missing** |
| "Kessler transferred funds to an offshore shell company in **Geneva**" | Kessler → located at / none | `Kessler → transacted_with → Geneva` (a transaction with a city) |
| "Priya Nair, a compliance officer at **Meridian Bank**" | Priya Nair → employed by → Meridian Bank | **missing** |
| "Grey works at **Orion Holdings**" | Grey → employed by → Orion Holdings | **missing** (NER produced the entity `'Grey works'`, see L7) |
| "Kessler transferred money to Stonegate Ltd in **Lisbon**" (single mention) | none or located_at | `Kessler → transacted_with → Lisbon` |

- **Money/number entities used as actors:** 12 of 55 edges have `'2,000,000'` or `'500000'` as a
  subject/object.
- **Root causes:** `mecs/ml/engine.py` excludes only DATE/TIME as actors (not MONEY/CARDINAL/
  QUANTITY); the object-type filter covers only `employed_by` and `located_at`, so
  `transacted_with`/`contacted` accept places and amounts; `RuleAlgorithm` links whatever entity
  immediately follows the trigger, so "wired **$2,000,000** to Orion" picks the amount.

### H4. The same evidence is counted several times, inflating confidence
- **Input:** one sentence, one fact — "Kessler (yes, Kessler) transferred money to Stonegate Ltd in
  Lisbon."
- **Expected:** repeating a name in a sentence adds no evidence.
- **Actual:** with the name once: `Kessler transacted_with Lisbon` = **0.56**. With the name twice:
  **0.82**, built from **4 identical embedding lines** treated as independent evidence. In my 7-file
  case, `Kessler → located at → Lisbon` went 0.76 → **0.94** from one classifier line counted twice.
  In your real Demo case, 3 of 61 relationships carry duplicated evidence lines (e.g. *Marcus Reyes
  transacted with Arden LLC* shown 0.99, 0.98 without duplicates), and the report says "Also
  supported by 4 automated analysis checks" where 3 are unique.
- **Root cause:** entity mentions are not de-duplicated per sentence before pairing in
  `mecs/ml/algorithms.py`, and the aggregator combines identical candidates as if independent.

### H5. In your own Demo case the real suspect is invisible to the verdict
- **Expected:** Marcus Reyes (who wired the funds) is assessed.
- **Actual:** `INCONCLUSIVE — Top score 7 (Lena Voss)`. Persons table: Lena Voss 7, Sven Holm 4.
- **Root cause:** spaCy tags "Marcus Reyes" and "Reyes" as **ORG**; the conclusion engine only
  considers PERSON entities. This is documented as a known limitation, but it means the product
  cannot name the suspect in its own showcase case.

### H6. `result_analysis.png` shows results this project never produced
- **Expected:** per-class bars equal to a trained model's metrics.
- **Actual:** the bars match **none of the 4 saved models**:

| Class | Chart shows (P / R / F1) | Current model | Previous model |
|---|---|---|---|
| associated_with | ≈84 / ≈83 / ≈83 | 80.4 / **64.3** / 71.4 | 75.5 / 49.5 / 59.8 |
| employed_by | ≈97.5 / ≈93.5 / ≈95.5 | 94.3 / 89.9 / 92.1 | 89.3 / 84.0 / 86.6 |
| located_at | ≈74 / **≈82** / ≈78 | 76.0 / **57.1** / 65.2 | 70.2 / 42.7 / 53.1 |
| no_relation | ≈84 / ≈84 / ≈84 | 84.5 / 93.8 / 88.9 | 79.0 / 93.2 / 85.5 |

- No script in the project produces this file (`result_analysis.py` now writes
  `overall_result_analysis.png`). **Do not use this image in a report, thesis or presentation** — it
  would present numbers that cannot be reproduced from the code.

---

## 🟡 MEDIUM

### M1. Almost half the graph is inferred noise
- 26 of 55 edges are graph-inferred `associated_with` links (confidence 0.40) such as
  `'2,000,000' associated_with 'Zurich'`, `'Geneva' associated_with 'Lisbon'`,
  `'Orion Holdings' associated_with 'Zurich'`. `GraphInferenceAlgorithm` links any two entities that
  share a neighbour; with money/number entities acting as hubs, everything connects to everything.

### M2. The in-app "Train model" button silently trains on synthetic data only
- `ml_workspace_view.py` looks for `Path("data/external/real.jsonl")` — a **relative** path. Launched
  from any other folder, or from your zip (where the data is at `training_data/real.jsonl`), the file
  is not found and it trains on the 12k synthetic templates only. Your own history shows the result:
  versions `…121329` and `…124234` both report a meaningless **macro F1 = 1.000**.

### M3. The Models panel shows the wrong model
- **Input:** set the older 0.8078 model active (Settings → Models).
- **Expected:** the panel shows the active model (the one the engine uses).
- **Actual:** it shows *"Model 20260710T153911567214 · macro F1 0.863"* — the **latest** model.
  Root cause: `MLWorkspaceView` reads `latest_report()` instead of `active_report()`. After a
  synthetic-only retrain (M2) it would display F1 1.000 while the engine uses a different model.

### M4. Non-UTF-8 text files are corrupted
- **Input:** a Latin-1 file containing "Café owner José Martínez paid Kessler in cash."
- **Expected:** `Café owner José Martínez …`
- **Actual:** `Caf� owner Jos� Mart�nez …` — accented names are destroyed and can't be extracted.
- **Root cause:** TXT/CSV/JSON importers decode `utf-8, errors="replace"` with no fallback encoding.

### M5. Published metrics overstate real-world accuracy
- `contacted` and `transacted_with` show F1 = 1.00 because their only training/test data is the
  synthetic template generator. A 12-sentence spot check on plain, unseen sentences scored **8/12**:

| Sentence | Expected | Model said |
|---|---|---|
| "Omar Fadel phoned Lucy Tran on Monday." | contacted | no_relation |
| "Ivan Petrov sent an email to Mia Song." | contacted | located_at |
| "Ravi Shah paid Nexus Ltd for the shipment." | transacted_with | no_relation |
| "Mark Hale is employed by Delta Bank." | employed_by | no_relation |

  (A spot check, not a benchmark — but "phoned" and "paid" are not rare phrasings.)
- `overall_result_analysis.png` headlines **86.26% F1 / 89.19% precision**. Restricted to the four
  classes learned from real data the honest figures are **79.39% F1, 83.79% precision, 76.26%
  recall**. The four plotted numbers are arithmetically correct (macro P, macro R, macro F1,
  accuracy), but: the chart doesn't say "macro" (a reader computing 2PR/(P+R) gets 86.61 ≠ 86.26 and
  will think it's an error); it is a **line chart for unrelated categories** (should be bars); and the
  y-axis starts at 75, visually exaggerating differences.

### M6. Raw machine terms still visible in the app
- The plain-English requirement is broken in two places:
  - Graph → "Why this edge exists" (`graph_view.py:719`): *"classifier predicted located_at (p=0.76);
    features: words_between, transferred, subj_before_obj"*.
  - Settings → Models table: `associated_with`, `employed_by`, `located_at`, `no_relation`,
    `transacted_with`; header label shows the raw version `20260710T153911567214`.
- The previous fix humanized the report exporters but not these two screens.

### M7. Most evidence doesn't cite its source
- README: *"every relationship edge and every verdict line cites the evidence that produced it."*
- Actual: only Rule evidence quotes the sentence. Co-occurrence (`co-occurs in 2/5 sentences
  (pmi=…)`), Embedding (`similar to '<prototype>' (cos=…)`), Classifier (`classifier predicted X
  (p=…)`) and Graph (`linked via X`) name no file or sentence. 26 of 55 edges in the test case are
  graph-only and cannot be traced to any document.

### M8. Search treats `%` and `_` as wildcards
- **Input:** search `%` or `_` (or an account number like `ACC_12`).
- **Expected:** literal matches only.
- **Actual:** returns everything (22 evidence, 39 entities, 69 relationships). Root cause:
  `repositories.py` builds `ilike(f"%{query}%")` without escaping LIKE metacharacters.

### M9. `build_services()` silently runs without the trained model
- `app.build_services()` never passes `models_root`, so only 4 of 5 algorithms run. Only
  `build_main_window()` (the GUI) loads the classifier. Nothing in the code calls `build_services`,
  yet `AI_STUDY_GUIDE.md` presents it as the composition root, so anyone scripting against it (as I
  did in the previous session's verification) gets a weaker engine without warning.

---

## ⚪ LOW

| # | Issue | Expected → Actual | Root cause |
|---|---|---|---|
| L1 | Evidence accepted for a case that doesn't exist | `import_evidence(99999, …)` → error **→** accepted (orphan row, later surfaced by search) | No existence check; SQLite foreign keys declared but never enforced (no `PRAGMA foreign_keys=ON`) |
| L2 | Empty file accepted | warn/reject **→** stored as evidence with 0 characters | No content check |
| L3 | Report counts disagree | "Entities: 20 (32 mentions)" **→** summary "Entities: **32**", table lists **20** | Summary counts mentions, table counts unique |
| L4 | Money labelled "account" in the app | `2,000,000` shown as Money **→** "account" in Entities table and graph legend (report says "Money"/"Number") | `entity_types.py` maps MONEY/CARDINAL/QUANTITY → account |
| L5 | Common date formats not parsed | `06/14/2026`, `14/06/2026`, "the 5th of May 2026", "Q3 2026" → dates **→** `None`; and "June 2026" / "2026" silently become 1 June / 1 Jan (false precision) | `parse_date` format list |
| L6 | Test suite needs internet | 188 offline **→** 187 pass, `test_real_embedder_smoke` fails offline (downloads MiniLM, ignores bundled `offline_models/`) | Test not marked network-dependent |
| L7 | NER boundary / OCR errors | "Grey" PERSON **→** `'Grey works'` ORG; OCR line → `'INVOICE 4471 Orion Holdings'` ORG — both kill real edges | spaCy `en_core_web_sm` limits; no entity post-processing |
| L8 | Audit trail incomplete | extraction and report generation recorded **→** not recorded | Not wired to `AuditLogger` |
| L9 | Untracked chart files stale/duplicated | one source of truth **→** two stale images (`confusion_matrix.png`, `result_analysis.png`) no current script produces; both scripts hard-code numbers instead of reading `metrics.json` | Manual copies |
| L10 | Confusion-matrix readability | legible labels **→** black text on the darkest cells ("100.0%", "93.8%") is hard to read | Fixed text colour |

---

## ✅ What was tested and works

- **Package integrity:** zip byte-identical to repo; ruff clean; mypy clean (61 files); **188/188
  tests pass** with the model cached (187 offline, see L6).
- **Import:** TXT, PDF (text), scanned PDF (OCR), PNG (OCR), CSV, JSON, DOCX all import correctly;
  unsupported `.xyz` rejected; missing file reports a clear error.
- **Entities:** extraction is idempotent (re-running doesn't duplicate).
- **Relationships:** re-running Discover is idempotent; no dates used as actors; reversed duplicates
  (A→B / B→A) correctly merged; with the GUI wiring the classifier adds sensible `located_at` edges
  (e.g. Kessler → Zurich).
- **Timeline:** chronologically ordered; standard written dates parsed.
- **Search:** case-insensitive; empty query returns nothing.
- **Backup/restore:** exact round trip (7 evidence / 32 entities / 55 relationships).
- **Delete case:** full cascade, nothing left behind.
- **Model registry:** rejects an unknown version; active pointer respected by the engine.
- **Audit log:** records imports, discovery, conclusions, export/import, deletes.
- **GUI (all 7 pages):** case selector, evidence preview, entity table, timeline, graph, Conclusion
  SHOW/HIDE DETAILS, all 5 report formats generated from the Reports page, Settings → Models panel
  (440 px, now readable), and closing the app no longer aborts.
- **Security:** HTML report escapes injected `<script>`; no CSV formula injection reproduced.
- **Offline run:** full pipeline works with the network disabled using the bundled models.
- **Your new scripts:** the confusion matrix in `confusion_matrix.py` matches the real model
  **exactly** (all rows, precisions and recalls verified); `overall_confusion_matrix.png` is correct;
  the four values in `result_analysis.py` are arithmetically correct (see M5 for how to present them).

## Not covered by this audit

- A fresh `pip install` on a clean machine (needs network and ~3 GB), Windows/Linux, and a full
  retraining run (time).
- Mouse interactions (drag, hover, pinch) — covered by the existing unit tests; per your standing
  rule I did not take control of your screen.
- The New Case / Delete Case buttons open dialogs; the underlying operations were tested directly.

## Suggested fix order

1. **C1** alias merging for persons (and add a validation scenario fed by *real* NER output).
2. **C2** reject duplicate SHA-256 imports.
3. **H1** scope search to the selected case.
4. **H2** remove (or recompute) relationships when evidence is deleted.
5. **H3 / H4** exclude MONEY/CARDINAL actors, add type filters for `transacted_with`/`contacted`,
   de-duplicate mentions per sentence.
6. **H6 / M5** delete `result_analysis.png`; regenerate charts from `metrics.json`, label "macro",
   and report real-data-only figures alongside.
7. The rest in severity order.
