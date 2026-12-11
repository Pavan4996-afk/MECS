# Slice F — Reports (PDF/HTML/MD/CSV/JSON)

**Goal:** complete the spec's end-to-end flow `import → entities → relationships →
timeline → **report**`. From any investigation, generate a self-contained report in
five formats and save it to disk.

**Branch:** `slice-F-reports`. **Mode:** inline TDD, merge to `main` (`--no-ff`) when green.

## Design

- **`ReportData`** (domain read-model, frozen dataclass) aggregates everything an
  exporter needs: `investigation`, `evidence`, `entities`, `relationships`
  (with their per-algorithm evidence), `timeline`, `generated_at`. Lives in
  `mecs/domain/entities.py` next to `SearchResults`.
- **`BuildReportData`** use-case (`mecs/application/use_cases.py`) pulls those from the
  existing repos + `BuildTimeline`. Added to `Services` as `build_report_data` and wired
  in `_services_on_session`.
- **Pure exporters** in `mecs/infrastructure/reports/` — each takes a `ReportData` and
  returns `str` (md/html/csv/json) or `bytes` (pdf). No I/O, no Qt → test headlessly.
  - `markdown.py` `render_markdown` — string template.
  - `html.py` `render_html` — string template, dark-ish standalone HTML, content escaped.
  - `csv_export.py` `render_csv` — stdlib `csv` into `io.StringIO`, sectioned.
  - `json_export.py` `render_json` — stdlib `json`, full structured dump.
  - `pdf.py` `render_pdf` — ReportLab (`add+pin reportlab`); returns PDF bytes.
  - `__init__.py` — `ReportFormat` enum + `render(data, fmt) -> str | bytes` dispatch +
    `extension_for(fmt)`.
- **`ReportsView`** (`mecs/ui/reports_view.py`): investigation list + format `QComboBox`
  + "Generate" button + `QFileDialog` save. Save logic is a pure-ish
  `generate(investigation_id, fmt, path)` method (testable without the dialog); the
  button handler opens the dialog then calls it. Wired into the existing "Reports" rail
  page in `MainWindow`.

## Tasks (TDD — write test first, watch it fail, implement)

- [ ] **T1** `ReportData` dataclass + `BuildReportData` use-case.
  Test: small in-memory DB (evidence+entities+relationships), assert all sections populated
  and `investigation.name` correct.
- [ ] **T2** exporters md/html/csv/json against a fixed `ReportData` fixture.
  Test each: investigation name, an entity, a relationship `subj/relation/obj`, and a
  timeline date all appear; JSON round-trips via `json.loads`; HTML escapes `<`/`&`.
- [ ] **T3** PDF exporter. Test: returns non-empty `bytes` starting with `%PDF`.
- [ ] **T4** dispatch (`ReportFormat`, `render`, `extension_for`) + `Services.build_report_data`
  wiring. Test: `render(data, fmt)` returns the right type per format; extensions correct.
- [ ] **T5** `ReportsView` + MainWindow wiring. Test: build a tiny investigation, call
  `view.generate(id, MARKDOWN, tmp_path/"r.md")`, assert the file exists and contains the
  investigation name. MainWindow test: "Reports" rail item shows the view (not placeholder).

## Watch-outs
- Keep exporters **pure** (take `ReportData`, return str/bytes) so they test headlessly.
- `generated_at` comes from `ReportData` (fixture sets a fixed value) → deterministic tests.
- HTML/Markdown: escape user-derived text (filenames, entity text, snippets).
- Pin `reportlab` in `requirements.txt`. Gate stays green at every commit (`./scripts/check.sh`).
- After green: refresh evidence screenshot `docs/previews/sliceF-reports.png`; update HANDOFF.
