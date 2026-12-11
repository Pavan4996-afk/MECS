# Slice G — Remaining modules

Broad slice; split into focused **sub-slices**, each its own branch, TDD, merged to
`main` (`--no-ff`) when the gate is green. Ordered by confidence — fragile native-dep
OCR work is last. Hard bar: every feature genuinely works, verified.

## G1 — More evidence importers (CSV, JSON, DOCX)
Extend `ImporterRegistry` with three importers that convert structured/Office docs to
readable text for entity extraction. `evidence_type` is a plain string column → **no
migration**; just add `EvidenceType.CSV/JSON/DOCX`.
- `CsvImporter` (stdlib `csv`) — render rows as readable lines.
- `JsonImporter` (stdlib `json`) — flatten to `key: value` lines (recurses dict/list).
- `DocxImporter` — `python-docx` (add+pin), join paragraph text.
- Register all in `build_default_registry()`; update `test_unsupported_type_raises`
  (use a genuinely unsupported suffix, e.g. `.xyz`).
- TDD: one test per importer (real fixture file → asserts extracted text).

## G2 — Settings tab
Read-only `SettingsView` on the existing "Settings" rail page (currently placeholder):
data dir, db path, latest model version + its macro/micro F1, evidence/entity counts.
Pulls from `Settings` + `ModelRegistry.latest_report()`. TDD: view shows the data dir
and model version. Wire into `MainWindow`.

## G3 — Backup & Recovery
`ExportInvestigation` use-case → a portable JSON archive (investigation + evidence +
entities + relationships); `ImportInvestigationArchive` → recreates it under a new id.
Pure (de)serialization helpers tested headlessly; a button in `SettingsView` (or a small
Backup panel) with `QFileDialog`. TDD: round-trip an investigation through export→import,
assert the restored copy matches.

## G4 — ML-workspace "Train" button
A "Train" button in `MLWorkspaceView` that runs `run_training` on a `QThread`
(non-blocking), shows progress/status, and refreshes the metrics table on finish.
Keep the training call behind a small worker; TDD the worker's success/failure signals
with a fake trainer (no real model in the gate).

## G5 — OCR / image + scanned-PDF import (native deps — verify hard)
`brew install tesseract poppler`; pin `pytesseract`, `pdf2image`, `Pillow`.
`ImageImporter` (png/jpg/tiff → `pytesseract.image_to_string`); extend PDF path to OCR
scanned (image-only) PDFs via `pdf2image`. Lazy imports so the gate doesn't require the
native libs; gate test uses a Pillow-drawn image **only if** tesseract is present
(`pytest.importorskip` / skip if binary missing). **Verify by hand**: generate an image
with known text, OCR it, confirm the text round-trips. Do NOT claim done until a real OCR
run succeeds.

## Cross-cutting (after the above, if time)
- Audit logging (spec): structured log of key actions.
- `RuleAlgorithm` precision pass: require trigger BETWEEN the entity pair; reduce
  over-generation. Guard with tests so confidence/explainability is preserved.

## Watch-outs
- Keep the gate green at every commit (`./scripts/check.sh`).
- Lazy-import heavy/native deps; never make the gate depend on brew binaries.
- Update HANDOFF.md + memory after each sub-slice. Screenshot each new tab under `docs/previews/`.
