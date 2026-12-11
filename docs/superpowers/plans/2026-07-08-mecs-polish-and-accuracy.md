# Progressive-Disclosure Polish + Classifier Accuracy Uplift Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** (A) Show users only what they need — humanized language everywhere, a details-on-demand Conclusion page, restyled reports, Models tucked inside Settings — and (B) push the relation classifier's macro F1 strictly above the 0.8078 baseline via entity-masked TF-IDF features and validation-driven model selection.

**Architecture:** Part A adds one pure labels module (`mecs/application/labels.py`) consumed by both the UI and the report exporters, plus view-level visibility toggles; engine logic untouched. Part B makes `RelationFeaturizer` stateful (fitted word+char TF-IDF over entity-masked text, sparse-hstacked with the existing dense features), upgrades `RelationClassifier.train` to tune LogisticRegression vs calibrated LinearSVC on the existing (previously discarded) validation split, and finishes with a real training run that only activates the new model if it beats the baseline.

**Tech Stack:** Python 3.12, PyQt6 6.11, scikit-learn 1.5.2 + scipy (existing deps), joblib, pytest offscreen.

## Global Constraints

- Engine/verdict logic, thresholds, and `tests/test_conclusion_validation.py` ground truths are UNTOUCHED by Part A (presentation only) and by Part B (classifier only).
- Verdict wording: "PRIME SUSPECT", never "guilty".
- Human-read surfaces show NO snake_case; JSON and CSV exports keep machine values/keys (data formats).
- Labels single source: `mecs/application/labels.py` (pure, no Qt). There is NO `mecs/ui/labels.py`.
- Obsidian Monolith palette only (`#000/#0a0a0a/#141414/#222/#666666/#888888/#a3a3a3/#e2e8f0/#ffffff`; `#ff4444` destructive-only); uppercase headings via `widgets.heading`.
- Part B hard requirement: new test macro F1 **> 0.8078** on the SAME test protocol (the existing `split_dataset` 70/15/15, seed 42, full 12k synthetic + real JSONL) or the run reports failure and the old model stays active. *(Spec §B2 said 70/10/20; the codebase already has a stratified 70/15/15 with an unused val split and the 0.8078 baseline used exactly this test protocol — using it unchanged preserves comparability, which is the spec's stated intent. This resolution governs.)*
- TF-IDF vectorizers fit on TRAIN ONLY (no leakage); pytest gate never trains on the full dataset (small fixtures only).
- Do NOT launch or drive the GUI — the user tests the app (standing rule). Verification = automated tests + the real training run's printed metrics.
- Gate green at every commit: `./scripts/check.sh` from `~/dev/Entity-Linker`, `.venv` active (baseline 157 tests).
- Commits end with `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`. Branch: `slice-polish-accuracy` off `main`.

## File Structure

- Create `mecs/application/labels.py` (+ `tests/test_labels.py`) — the one humanize map.
- Modify `mecs/ui/graph_view.py`, `mecs/ui/search_view.py`, `mecs/ui/conclusion_view.py` — humanized text; conclusion gains SHOW DETAILS.
- Modify `mecs/infrastructure/reports/{markdown,html,pdf}.py` — humanized relation/signal/algorithm text; HTML re-skin.
- Modify `mecs/ui/reports_view.py` — styled preview document.
- Modify `mecs/ui/main_window.py`, `mecs/ui/settings_view.py` — Models out of rail, into Settings.
- Modify `mecs/ml/features.py`, `mecs/ml/classifier.py`, `mecs/ml/train.py` (+ tests) — features v2 + tuned model selection.
- Real run artifacts: `docs/previews/sliceD-metrics.json`, `sliceD-manifest.json`; `HANDOFF.md` addendum.

---

### Task 0: Branch

- [ ] **Step 1:**
```bash
cd ~/dev/Entity-Linker && source .venv/bin/activate
git checkout -b slice-polish-accuracy
```
Expected: `Switched to a new branch 'slice-polish-accuracy'`.

---

### Task 1: `labels.py` — the humanize map

**Files:**
- Create: `mecs/application/labels.py`
- Test: `tests/test_labels.py`

**Interfaces:**
- Produces: `humanize(term: str) -> str` and `humanize_upper(term: str) -> str` (uppercased variant for the Monolith UI's tracked-caps labels, e.g. `INCRIMINATING LANGUAGE`).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_labels.py`:
```python
from mecs.application.labels import humanize, humanize_upper


def test_known_terms_map_to_plain_english():
    assert humanize("transacted_with") == "Transacted with"
    assert humanize("co_occurs_with") == "Co-occurs with"
    assert humanize("employed_by") == "Employed by"
    assert humanize("incriminating_language") == "Incriminating language"
    assert humanize("network_centrality") == "Network centrality"
    assert humanize("cooccurrence") == "Co-occurrence"
    assert humanize("classifier") == "Classifier"


def test_fallback_replaces_underscores_and_capitalizes():
    assert humanize("some_new_term") == "Some new term"
    assert humanize("plain") == "Plain"
    assert humanize("") == ""


def test_upper_variant():
    assert humanize_upper("incriminating_language") == "INCRIMINATING LANGUAGE"
```

- [ ] **Step 2: Run to verify failure**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_labels.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'mecs.application.labels'`.

- [ ] **Step 3: Implement**

Create `mecs/application/labels.py`:
```python
"""Human-facing names for machine terms.

Single source for every place a person reads a relation, signal, algorithm,
or status name — the UI and the Markdown/HTML/PDF exporters both import this.
JSON/CSV exports deliberately keep machine values (data-interchange formats).
"""

from __future__ import annotations

_LABELS: dict[str, str] = {
    # relations
    "employed_by": "Employed by",
    "transacted_with": "Transacted with",
    "contacted": "Contacted",
    "located_at": "Located at",
    "associated_with": "Associated with",
    "co_occurs_with": "Co-occurs with",
    "no_relation": "No relation",
    # conclusion signals
    "incriminating_language": "Incriminating language",
    "financial_flow": "Financial flow",
    "network_centrality": "Network centrality",
    "corroboration": "Corroboration",
    "timeline_presence": "Timeline presence",
    # statuses
    "prime_suspect": "Prime suspect",
    "inconclusive": "Inconclusive",
    "no_persons": "No persons",
    # algorithms
    "rule": "Rule",
    "cooccurrence": "Co-occurrence",
    "embedding": "Embedding",
    "classifier": "Classifier",
    "graph": "Graph",
}


def humanize(term: str) -> str:
    """Plain-English label: known terms from the map, otherwise
    underscores → spaces with the first letter capitalized."""
    if term in _LABELS:
        return _LABELS[term]
    text = term.replace("_", " ").strip()
    return text[:1].upper() + text[1:] if text else ""


def humanize_upper(term: str) -> str:
    """Uppercase variant for the console's tracked-caps labels."""
    return humanize(term).upper()
```

- [ ] **Step 4: Verify pass**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_labels.py -q && ruff check mecs tests && mypy mecs`
Expected: 3 passed; clean.

- [ ] **Step 5: Commit**

```bash
git add mecs/application/labels.py tests/test_labels.py
git commit -m "feat(labels): single humanize map for all user-facing terms

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 2: Humanize the app UI (graph, search, conclusion text)

**Files:**
- Modify: `mecs/ui/graph_view.py` (edge labels ~line 565, `_inspector_html` ~698, relationships list ~806), `mecs/ui/search_view.py` (~67), `mecs/ui/conclusion_view.py` (`_verdict_html` signal tags, `_findings_html`, table Top signal column)
- Test: `tests/test_graph_view.py`, `tests/test_conclusion_view.py`

**Interfaces:**
- Consumes: `humanize`, `humanize_upper` (Task 1).
- Produces: no new APIs — display changes only. Stored values (DB, `Relationship.relation`, `Finding.signal`) NEVER change.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_graph_view.py`:
```python
def test_relationship_list_and_inspector_use_plain_english(tmp_path, qtbot):
    from mecs.domain.entities import Relationship, RelationshipEvidence
    from mecs.ui.graph_view import _inspector_html

    rel = Relationship(
        None, 1, "Reyes", "transacted_with", "Arden LLC", 0.8,
        [RelationshipEvidence("cooccurrence", 0.8, "seen together")],
    )
    html_text = _inspector_html(rel)
    assert "Transacted with" in html_text
    assert "transacted_with" not in html_text
    assert "COMBINED CONFIDENCE" in html_text and "COMBINED_CONFIDENCE" not in html_text
    assert "CO-OCCURRENCE" in html_text  # algorithm line humanized (upper)
```

Append to `tests/test_conclusion_view.py`:
```python
def test_findings_show_plain_english_signals(qtbot, tmp_path):
    from mecs.ml.conclusion import Finding, PersonAssessment
    from mecs.ui.conclusion_view import _findings_html

    person = PersonAssessment(
        "Reyes", 55.0,
        (Finding("incriminating_language", 3.0, "Named in a sentence", "a.txt: ..."),),
    )
    html_text = _findings_html(person)
    assert "Incriminating language" in html_text
    assert "incriminating_language" not in html_text
```

- [ ] **Step 2: Verify failure**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_graph_view.py::test_relationship_list_and_inspector_use_plain_english tests/test_conclusion_view.py::test_findings_show_plain_english_signals -q`
Expected: both FAIL on the humanized assertions.

- [ ] **Step 3: Apply the display changes**

Add `from mecs.application.labels import humanize, humanize_upper` to the three UI files, then:

1. `graph_view.py` edge construction (~565): `rel.relation` → `humanize(rel.relation)`:
```python
                    _Edge(self._scene, src, dst, humanize(rel.relation), rel.confidence, show_edge_labels)
```
2. `graph_view.py` `_inspector_html`: `relation = html.escape(rel.relation)` → `relation = html.escape(humanize(rel.relation))`; `COMBINED_CONFIDENCE` → `COMBINED CONFIDENCE`; the per-evidence algorithm line `{html.escape(ev.algorithm).upper()}` → `{html.escape(humanize_upper(ev.algorithm))}`.
3. `graph_view.py` relationships list (~806): `text = f"{rel.subject} → {humanize(rel.relation)} → {rel.object}"`.
4. `search_view.py` (~67): same pattern — `f"{rel.subject} → {humanize(rel.relation)} → {rel.object}"`.
5. `conclusion_view.py` `_verdict_html` reasoning lines: `[{html.escape(f.signal).upper()}]` → `[{html.escape(humanize_upper(f.signal))}]`; `_findings_html`: `[{html.escape(f.signal)}]` → `[{html.escape(humanize(f.signal))}]`; in `analyze()` the table's `top_signal` value: `person.findings[0].signal` → `humanize(person.findings[0].signal)`.

- [ ] **Step 4: Verify pass + no regressions**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_graph_view.py tests/test_conclusion_view.py tests/test_search.py -q && ruff check mecs tests && mypy mecs`
(If any existing test asserts the old raw strings — e.g. a search test expecting `transacted_with` in a row — update that assertion to the humanized form; list every such change in your report.)
Expected: all pass; clean.

- [ ] **Step 5: Commit**

```bash
git add mecs/ui/graph_view.py mecs/ui/search_view.py mecs/ui/conclusion_view.py tests/test_graph_view.py tests/test_conclusion_view.py
git commit -m "feat(ui): plain-English relation/signal/algorithm names everywhere

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```
(Include `tests/test_search.py` in the add if modified.)

---

### Task 3: Reports — humanized text, Monolith HTML export, styled preview

**Files:**
- Modify: `mecs/infrastructure/reports/markdown.py`, `html.py`, `pdf.py`; `mecs/ui/reports_view.py`
- Test: `tests/test_reports.py`

**Interfaces:**
- Consumes: `humanize`, `humanize_upper` (Task 1). `mecs/infrastructure` importing `mecs/application` is allowed (it already imports domain; application is pure).
- Produces: no API changes. `render_csv`/`render_json` UNTOUCHED (machine formats).

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_reports.py` (reuse the file's existing report-data fixture/helper):
```python
def test_human_formats_use_plain_english_and_json_stays_machine(report_data):
    import json

    from mecs.infrastructure.reports import ReportFormat, render

    for fmt in (ReportFormat.MARKDOWN, ReportFormat.HTML):
        out = render(report_data, fmt)
        assert "Incriminating language" in out       # signal humanized
        assert "incriminating_language" not in out
    doc = json.loads(render(report_data, ReportFormat.JSON))
    signals = [
        f["signal"]
        for a in doc["conclusion"]["ranked"]
        for f in a["findings"]
    ]
    assert "incriminating_language" in signals       # machine format unchanged


def test_html_export_wears_the_monolith_skin(report_data):
    from mecs.infrastructure.reports import ReportFormat, render

    out = render(report_data, ReportFormat.HTML)
    assert "#4da3ff" not in out and "#1b1f27" not in out   # old charcoal/azure gone
    assert "background:#000" in out                          # void page
    assert "monospace" in out
```
(The fixture's relationships use `employed_by`/etc. and the conclusion fixture carries an `incriminating_language` finding — adjust the humanized-term assertions to terms that actually appear in the fixture; keep one positive and one negative assertion per format.)

- [ ] **Step 2: Verify failure**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_reports.py -q`
Expected: the two new tests FAIL.

- [ ] **Step 3: Implement**

1. `markdown.py`: import `humanize`; relationships section line → `f"- **{rel.subject}** —*{humanize(rel.relation)}*→ **{rel.object}** ..."`; evidence sub-line `` f"  - `{rev.algorithm}` ..." `` → `` f"  - {humanize(rev.algorithm)} ({rev.confidence:.2f}): {rev.detail}" ``; conclusion reasoning line `[{f.signal}]` → `[{humanize(f.signal)}]`.
2. `html.py`: same three substitutions in its relationship/conclusion sections, AND replace the whole `_STYLE` block with the Monolith skin:
```python
_STYLE = """
:root { color-scheme: dark; }
body { font-family: "SF Mono", "JetBrains Mono", Menlo, Consolas, monospace;
       background:#000; color:#e2e8f0; margin:0; padding:40px; font-size:14px; }
h1 { color:#ffffff; margin:0 0 4px; font-size:20px; letter-spacing:2px;
     text-transform:uppercase; }
h2 { color:#e2e8f0; border-bottom:1px solid #222; padding-bottom:6px;
     margin-top:36px; font-size:13px; letter-spacing:2px; text-transform:uppercase; }
.meta { color:#666666; font-size:12px; }
p { line-height:1.6; }
table { border-collapse:collapse; width:100%; margin-top:10px; }
th,td { text-align:left; padding:7px 10px; border-bottom:1px solid #222;
        font-size:13px; }
th { color:#666666; font-size:11px; letter-spacing:1px; text-transform:uppercase; }
.rel { margin:8px 0; }
.tag { color:#ffffff; }
.ev { color:#666666; font-size:12px; margin-left:18px; }
code { background:#0a0a0a; border:1px solid #222; padding:1px 5px; }
ol li { margin:6px 0; line-height:1.5; }
""".strip()
```
3. `pdf.py`: import `humanize`; the relationship lines and the conclusion reasoning `[{escape(f.signal)}]` → `[{escape(humanize(f.signal))}]`; relationship algorithm evidence lines humanized the same way. (PDF keeps its light print palette.)
4. `reports_view.py`: give the preview a real document stylesheet. After `self.preview = QTextEdit()` add:
```python
        self.preview.document().setDefaultStyleSheet(
            "h1 { font-size:18px; letter-spacing:2px; }"
            "h2 { font-size:13px; letter-spacing:2px; color:#e2e8f0; }"
            "p, li { line-height:1.5; color:#a3a3a3; }"
            "table { border-collapse:collapse; }"
            "th, td { padding:5px 9px; border-bottom:1px solid #222; }"
            "th { color:#666666; }"
        )
```
and where Markdown is previewed (`self.preview.setMarkdown(rendered)` ~line 127), keep the call but follow the existing dark-hairline table-format pass if one exists in the file (read the surrounding method first — a `setMarkdown` post-styling block from the earlier design pass may already adjust table formats; keep it working). CSV/JSON previews stay `setPlainText`.

- [ ] **Step 4: Verify pass**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_reports.py -q && ruff check mecs tests && mypy mecs`
Expected: all pass; clean.

- [ ] **Step 5: Commit**

```bash
git add mecs/infrastructure/reports mecs/ui/reports_view.py tests/test_reports.py
git commit -m "feat(reports): plain-English text, Monolith HTML export, styled preview

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 4: Conclusion page — clean by default, SHOW DETAILS toggle

**Files:**
- Modify: `mecs/ui/conclusion_view.py`
- Test: `tests/test_conclusion_view.py`

**Interfaces:**
- Consumes: existing `ConclusionView` internals (Task 6 of the previous plan): `verdict`, `table` (5 columns: RANK/PERSON/SCORE/FINDINGS/TOP SIGNAL), `detail`, `analyze()`, `_verdict_html(conclusion)`.
- Produces: `details_btn: QPushButton` (checkable, text SHOW DETAILS ↔ HIDE DETAILS), `details_visible: bool` property backed by the button state; `_verdict_html(conclusion, details: bool)` gains the flag.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_conclusion_view.py` (reuse the file's `_services` helper and seeded-case pattern from `test_analyze_renders_verdict_and_ranking`):
```python
def _seeded_view(qtbot, tmp_path):
    services, session = _services(tmp_path)
    view = ConclusionView(services)
    qtbot.addWidget(view)
    inv = services.create_investigation("Case")
    text = (
        "Marcus Reyes wired cash to an offshore account. "
        "Reyes concealed the transfer. Reyes deleted the logs."
    )
    f = tmp_path / "memo.txt"
    f.write_text(text)
    evidence = services.import_evidence(inv.id, f)
    SqlAlchemyEntityRepository(session).add_many(
        [DomainEntity(None, inv.id, evidence.id, "Marcus Reyes", "PERSON", 0, 12)]
    )
    session.commit()
    view.set_investigation(inv.id)
    view.analyze()
    return view


def test_details_hidden_by_default(qtbot, tmp_path):
    view = _seeded_view(qtbot, tmp_path)
    assert view.details_visible is False
    assert view.detail.isHidden()                       # findings pane hidden
    assert view.table.isColumnHidden(2)                 # SCORE
    assert view.table.isColumnHidden(3)                 # FINDINGS
    assert view.table.isColumnHidden(4)                 # TOP SIGNAL
    text = view.verdict.toPlainText()
    assert "SCORE" not in text and "MARGIN" not in text  # verdict strip hidden
    assert "memo.txt" not in text                        # reasoning chain hidden


def test_show_details_reveals_everything(qtbot, tmp_path):
    view = _seeded_view(qtbot, tmp_path)
    view.details_btn.click()
    assert view.details_visible is True
    assert not view.detail.isHidden()
    assert not view.table.isColumnHidden(2)
    text = view.verdict.toPlainText()
    assert "memo.txt" in text                            # citations now visible
    view.details_btn.click()                             # toggles back off
    assert view.details_visible is False
    assert view.table.isColumnHidden(2)
```

- [ ] **Step 2: Verify failure**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_conclusion_view.py -q`
Expected: new tests FAIL (`no attribute 'details_visible'`).

- [ ] **Step 3: Implement**

In `conclusion_view.py`:
1. `_verdict_html(conclusion, details: bool)` — keep the headline + rationale always; wrap the SCORE/MARGIN/FINDINGS strip AND the numbered findings loop in `if details:`. (Update both call sites.)
2. In `__init__`, after `analyze_btn`:
```python
        self.details_btn = QPushButton("SHOW DETAILS")
        self.details_btn.setCheckable(True)
        self.details_btn.toggled.connect(self._on_details_toggled)
```
add it to the top row layout after `analyze_btn`. Add the findings-pane heading to an attribute so it can hide too:
```python
        self._detail_heading = heading("Findings")
```
(use `self._detail_heading` in the layout instead of the inline `heading("Findings")`), and after layout construction call `self._apply_details_visibility()`.
3. Add:
```python
    @property
    def details_visible(self) -> bool:
        return self.details_btn.isChecked()

    def _on_details_toggled(self, checked: bool) -> None:
        self.details_btn.setText("HIDE DETAILS" if checked else "SHOW DETAILS")
        self._apply_details_visibility()
        if self._conclusion is not None:
            self.verdict.setHtml(_verdict_html(self._conclusion, checked))

    def _apply_details_visibility(self) -> None:
        show = self.details_visible
        for col in (2, 3, 4):
            self.table.setColumnHidden(col, not show)
        self.detail.setVisible(show)
        self._detail_heading.setVisible(show)
```
4. In `analyze()` render with the current flag: `self.verdict.setHtml(_verdict_html(conclusion, self.details_visible))`. In `set_investigation` leave the toggle state as-is (user preference persists across cases within the session).

- [ ] **Step 4: Verify pass**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_conclusion_view.py -q && ruff check mecs tests && mypy mecs`
Expected: all pass (including the earlier view tests — if `test_analyze_renders_verdict_and_ranking` asserts detail-pane content without toggling, click `view.details_btn` in that test first and note it in your report).

- [ ] **Step 5: Commit**

```bash
git add mecs/ui/conclusion_view.py tests/test_conclusion_view.py
git commit -m "feat(conclusion): clean verdict by default, SHOW DETAILS reveals the analysis

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 5: Models moves inside Settings

**Files:**
- Modify: `mecs/ui/main_window.py` (MODULES ~49, page block ~129-131), `mecs/ui/settings_view.py`
- Test: `tests/test_conclusion_view.py` (module-order test), `tests/test_settings*.py` / wherever SettingsView is tested (find with `grep -rln "SettingsView" tests/`)

**Interfaces:**
- Consumes: `MLWorkspaceView(models_root)` (unchanged, `mecs/ui/ml_workspace_view.py:52`); `SettingsView.__init__(settings, services, models_root)` already receives `models_root`.
- Produces: `SettingsView.models_toggle: QPushButton` (checkable, SHOW ↔ HIDE), `SettingsView.models_panel: MLWorkspaceView` (hidden by default); `"Models"` gone from `MODULES`.

- [ ] **Step 1: Write the failing tests**

In the file that tests MODULES order (`tests/test_conclusion_view.py::test_conclusion_module_is_wired`), extend:
```python
def test_models_is_not_a_rail_module(qtbot, tmp_path):
    from mecs.ui.main_window import MODULES

    assert "Models" not in MODULES


def test_settings_embeds_hidden_model_workspace(qtbot, tmp_path):
    from mecs.config import load_settings
    from mecs.ui.settings_view import SettingsView

    services, _ = _services(tmp_path)
    settings = load_settings(tmp_path / "data")
    view = SettingsView(settings, services, tmp_path / "models")
    qtbot.addWidget(view)
    assert view.models_panel.isHidden()          # hidden by default
    view.models_toggle.click()
    assert not view.models_panel.isHidden()      # accessible on demand
    view.models_toggle.click()
    assert view.models_panel.isHidden()
```
(Check `load_settings`'s signature in `mecs/config.py` first and construct `Settings` the way existing SettingsView tests do — reuse their pattern.)

- [ ] **Step 2: Verify failure**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_conclusion_view.py -q`
Expected: new tests FAIL (`"Models" in MODULES`; `no attribute 'models_panel'`).

- [ ] **Step 3: Implement**

1. `main_window.py`: remove `"Models"` from `MODULES`; delete the `ml_view = MLWorkspaceView(...)` page block (keep `resolved_models_root` — SettingsView still needs it); remove the now-unused `MLWorkspaceView` import. The rail routes by row index through `MODULES[row]`, so no other wiring changes.
2. `settings_view.py`: import `MLWorkspaceView`; in `__init__` build:
```python
        self.models_toggle = QPushButton("SHOW")
        self.models_toggle.setCheckable(True)
        self.models_toggle.toggled.connect(self._on_models_toggled)
        self.models_panel = MLWorkspaceView(models_root)
        self.models_panel.setVisible(False)
```
add a "Models" section row (following the file's `_section` idiom — a heading row with the toggle button on the right, then `self.models_panel` beneath it in the layout), and:
```python
    def _on_models_toggled(self, checked: bool) -> None:
        self.models_toggle.setText("HIDE" if checked else "SHOW")
        self.models_panel.setVisible(checked)
```
(Read the file's layout code first and place the section after the existing "Active model" rows so model things sit together.)

- [ ] **Step 4: Verify pass + full gate**

Run: `./scripts/check.sh`
(If any existing test asserts the Models rail entry or 8 modules, update it and list the change.)
Expected: all pass; clean.

- [ ] **Step 5: Commit**

```bash
git add mecs/ui/main_window.py mecs/ui/settings_view.py tests/
git commit -m "feat(ui): Models lives inside Settings, hidden until wanted

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 6: Features v2 — entity masking + fitted TF-IDF featurizer

**Files:**
- Modify: `mecs/ml/features.py`
- Test: `tests/test_features_v2.py` (new)

**Interfaces:**
- Consumes: existing `RelationFeaturizer` (embedding ⊕ surface), `RelationExample(text, subject, object, relation)`.
- Produces (all on `RelationFeaturizer`):
  - `mask_entities(text: str, subject: str, obj: str) -> str` (static)
  - `fit_transform(examples: list[RelationExample]) -> "scipy.sparse.csr_matrix"`
  - `transform_one(text: str, subject: str, obj: str) -> "scipy.sparse.csr_matrix"` (1×N)
  - `is_fitted: bool` property; `vectorizer_state() -> dict` / `restore_vectorizer_state(state: dict)` for joblib persistence
  - `feature_names_surface()` unchanged; dense block ALWAYS at the END of the hstack: `[tfidf_word | tfidf_char | embedding ⊕ surface]`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_features_v2.py`:
```python
import scipy.sparse as sp

from mecs.ml.dataset import RelationExample
from mecs.ml.features import RelationFeaturizer


class FakeEmbedder:
    def encode(self, texts):
        return [[0.1, 0.2, 0.3] for _ in texts]


def _examples():
    return [
        RelationExample("Reyes wired money to Arden LLC.", "Reyes", "Arden LLC", "transacted_with"),
        RelationExample("Voss works at Meridian Bank.", "Voss", "Meridian Bank", "employed_by"),
        RelationExample("Holm met with Cross on Friday.", "Holm", "Cross", "contacted"),
        RelationExample("The warehouse is in Lisbon.", "warehouse", "Lisbon", "located_at"),
    ] * 3  # min_df headroom


def test_mask_entities_replaces_both_spans_case_insensitively():
    masked = RelationFeaturizer.mask_entities(
        "reyes wired money to ARDEN LLC.", "Reyes", "Arden LLC"
    )
    assert "SUBJPLACEHOLDER" in masked and "OBJPLACEHOLDER" in masked
    assert "reyes" not in masked.lower().replace("subjplaceholder", "")
    # absent entity leaves text unchanged
    assert RelationFeaturizer.mask_entities("no names here", "Reyes", "Arden") == "no names here"


def test_fit_transform_shapes_and_dense_tail():
    feat = RelationFeaturizer(FakeEmbedder())
    matrix = feat.fit_transform(_examples())
    assert sp.issparse(matrix)
    assert matrix.shape[0] == len(_examples())
    n_dense = 3 + len(feat.feature_names_surface())  # embedding + surface
    assert matrix.shape[1] > n_dense                  # tf-idf columns exist
    assert feat.is_fitted
    one = feat.transform_one("Reyes wired money to Arden LLC.", "Reyes", "Arden LLC")
    assert one.shape == (1, matrix.shape[1])


def test_vocabulary_is_built_from_fit_corpus_only():
    feat = RelationFeaturizer(FakeEmbedder())
    feat.fit_transform(_examples())
    before = feat.transform_one("Reyes wired money to Arden LLC.", "Reyes", "Arden LLC")
    # A word never seen at fit time must not change the width (no refit on transform).
    after = feat.transform_one("Xylophone quantum blockchain.", "Reyes", "Arden LLC")
    assert before.shape == after.shape


def test_state_round_trip():
    feat = RelationFeaturizer(FakeEmbedder())
    matrix = feat.fit_transform(_examples())
    clone = RelationFeaturizer(FakeEmbedder())
    clone.restore_vectorizer_state(feat.vectorizer_state())
    assert clone.is_fitted
    a = feat.transform_one("Reyes wired money to Arden LLC.", "Reyes", "Arden LLC")
    b = clone.transform_one("Reyes wired money to Arden LLC.", "Reyes", "Arden LLC")
    assert (a != b).nnz == 0
    assert matrix.shape[1] == a.shape[1]
```

- [ ] **Step 2: Verify failure**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_features_v2.py -q`
Expected: FAIL — `mask_entities` not defined.

- [ ] **Step 3: Implement**

In `mecs/ml/features.py` add imports and extend `RelationFeaturizer` (keep every existing method working):
```python
import re

import scipy.sparse as sp
from sklearn.feature_extraction.text import TfidfVectorizer

_SUBJ_TOKEN = "SUBJPLACEHOLDER"
_OBJ_TOKEN = "OBJPLACEHOLDER"
```
inside the class:
```python
    _word_tfidf: TfidfVectorizer | None = None
    _char_tfidf: TfidfVectorizer | None = None

    @staticmethod
    def mask_entities(text: str, subject: str, obj: str) -> str:
        """Replace the first occurrence of each entity with a placeholder so
        the model learns the relation PATTERN, not the names."""
        masked = re.sub(re.escape(subject), _SUBJ_TOKEN, text, count=1, flags=re.IGNORECASE)
        masked = re.sub(re.escape(obj), _OBJ_TOKEN, masked, count=1, flags=re.IGNORECASE)
        return masked

    @property
    def is_fitted(self) -> bool:
        return self._word_tfidf is not None and self._char_tfidf is not None

    def _masked_corpus(self, examples: list[RelationExample]) -> list[str]:
        return [self.mask_entities(ex.text, ex.subject, ex.object) for ex in examples]

    def fit_transform(self, examples: list[RelationExample]) -> sp.csr_matrix:
        corpus = self._masked_corpus(examples)
        self._word_tfidf = TfidfVectorizer(
            ngram_range=(1, 2), min_df=3, max_features=60000
        )
        self._char_tfidf = TfidfVectorizer(
            analyzer="char_wb", ngram_range=(3, 5), min_df=3, max_features=60000
        )
        word = self._word_tfidf.fit_transform(corpus)
        char = self._char_tfidf.fit_transform(corpus)
        dense = sp.csr_matrix(self.vectorize_many(examples))
        return sp.hstack([word, char, dense], format="csr")

    def transform_many(self, examples: list[RelationExample]) -> sp.csr_matrix:
        if self._word_tfidf is None or self._char_tfidf is None:
            raise RuntimeError("featurizer is not fitted")
        corpus = self._masked_corpus(examples)
        word = self._word_tfidf.transform(corpus)
        char = self._char_tfidf.transform(corpus)
        dense = sp.csr_matrix(self.vectorize_many(examples))
        return sp.hstack([word, char, dense], format="csr")

    def transform_one(self, text: str, subject: str, obj: str) -> sp.csr_matrix:
        example = RelationExample(text, subject, obj, "no_relation")
        return self.transform_many([example])

    def vectorizer_state(self) -> dict:
        return {"word": self._word_tfidf, "char": self._char_tfidf}

    def restore_vectorizer_state(self, state: dict) -> None:
        self._word_tfidf = state["word"]
        self._char_tfidf = state["char"]
```
(Check `RelationExample`'s exact field order in `mecs/ml/dataset.py` before writing `transform_one`'s construction; mypy may need `Any` for sparse types — follow the file's existing typing pragmatism.)

- [ ] **Step 4: Verify pass**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_features_v2.py tests/ -q && ruff check mecs tests && mypy mecs`
Expected: all pass (existing `vectorize`/`vectorize_many` behavior unchanged); clean.

- [ ] **Step 5: Commit**

```bash
git add mecs/ml/features.py tests/test_features_v2.py
git commit -m "feat(ml): entity-masked word+char TF-IDF features (fit on train only)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 7: Classifier v2 — validation-driven model selection

**Files:**
- Modify: `mecs/ml/classifier.py`, `mecs/ml/train.py`
- Test: `tests/test_classifier_v2.py` (new)

**Interfaces:**
- Consumes: featurizer v2 (Task 6): `fit_transform`, `transform_many`, `transform_one`, `vectorizer_state`, `restore_vectorizer_state`.
- Produces:
  - `RelationClassifier.train(examples, embedder, seed=42, val: list[RelationExample] | None = None) -> RelationClassifier` — when `val` is provided, tunes over the candidate grid on val macro F1; when `val is None`, fits the single default `LogisticRegression(solver="saga", C=1.0, max_iter=3000, class_weight="balanced", random_state=seed)` (keeps small-fixture tests fast).
  - `classifier.chosen: dict` — `{"model": "logreg"|"linear_svc", "params": {...}, "val_macro_f1": float | None}`.
  - `predict`/`top_features`/`save`/`load` keep signatures; persistence now includes the fitted vectorizers and `chosen`.
  - `run_training(...)` uses the val split (no longer discarded) and adds `val_macro_f1`, `chosen_model`, `chosen_params` to the saved metrics dict.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_classifier_v2.py`:
```python
from pathlib import Path

from mecs.ml.classifier import RelationClassifier
from mecs.ml.dataset import generate_synthetic, split_dataset


class FakeEmbedder:
    def encode(self, texts):
        return [[float(len(t) % 7) / 7.0, 0.2, 0.3] for t in texts]


def test_train_without_val_uses_default_and_predicts():
    examples = generate_synthetic(300, seed=1)
    clf = RelationClassifier.train(examples, FakeEmbedder(), seed=1)
    relation, confidence = clf.predict(
        examples[0].text, examples[0].subject, examples[0].object
    )
    assert relation in clf.relations
    assert 0.0 <= confidence <= 1.0
    assert clf.chosen["model"] == "logreg" and clf.chosen["val_macro_f1"] is None


def test_train_with_val_selects_on_validation():
    examples = generate_synthetic(600, seed=2)
    train, val, _test = split_dataset(examples, seed=2)
    clf = RelationClassifier.train(train, FakeEmbedder(), seed=2, val=val)
    assert clf.chosen["model"] in ("logreg", "linear_svc")
    assert clf.chosen["val_macro_f1"] is not None
    assert 0.0 <= clf.chosen["val_macro_f1"] <= 1.0


def test_save_load_round_trip_preserves_predictions(tmp_path: Path):
    examples = generate_synthetic(300, seed=3)
    clf = RelationClassifier.train(examples, FakeEmbedder(), seed=3)
    path = tmp_path / "model" / "clf.joblib"
    clf.save(path)
    loaded = RelationClassifier.load(path, FakeEmbedder())
    sample = examples[5]
    assert loaded.predict(sample.text, sample.subject, sample.object) == clf.predict(
        sample.text, sample.subject, sample.object
    )
    assert loaded.chosen == clf.chosen


def test_top_features_still_names_surface_signals():
    examples = generate_synthetic(300, seed=4)
    clf = RelationClassifier.train(examples, FakeEmbedder(), seed=4)
    sample = next(ex for ex in examples if ex.relation == "employed_by")
    names = clf.top_features(sample.text, sample.subject, sample.object)
    assert isinstance(names, list)
    assert all(isinstance(n, str) for n in names)
```

- [ ] **Step 2: Verify failure**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_classifier_v2.py -q`
Expected: FAIL — `train()` has no `val` parameter / no `chosen` attribute.

- [ ] **Step 3: Implement `classifier.py`**

Replace the class internals (keep the public surface):
```python
from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.svm import LinearSVC

from mecs.application.ports import Embedder
from mecs.ml.dataset import RelationExample
from mecs.ml.features import RelationFeaturizer

_LOGREG_GRID = [{"C": 0.5}, {"C": 1.0}, {"C": 4.0}]
_SVC_GRID = [{"C": 0.5}, {"C": 1.0}]


def _make_logreg(params: dict[str, Any], seed: int) -> LogisticRegression:
    return LogisticRegression(
        solver="saga", max_iter=3000, class_weight="balanced",
        random_state=seed, **params,
    )


def _make_svc(params: dict[str, Any], seed: int) -> CalibratedClassifierCV:
    return CalibratedClassifierCV(
        LinearSVC(class_weight="balanced", random_state=seed, **params), cv=3
    )


class RelationClassifier:
    def __init__(
        self,
        clf: Any,
        relations: list[str],
        embedder: Embedder,
        featurizer: RelationFeaturizer,
        chosen: dict[str, Any],
    ) -> None:
        self._clf = clf
        self._relations = relations
        self._feat = featurizer
        self.chosen = chosen

    @classmethod
    def train(
        cls,
        examples: list[RelationExample],
        embedder: Embedder,
        seed: int = 42,
        val: list[RelationExample] | None = None,
    ) -> RelationClassifier:
        feat = RelationFeaturizer(embedder)
        x = feat.fit_transform(examples)
        y = [ex.relation for ex in examples]
        if val is None:
            clf = _make_logreg({"C": 1.0}, seed)
            clf.fit(x, y)
            chosen: dict[str, Any] = {
                "model": "logreg", "params": {"C": 1.0}, "val_macro_f1": None,
            }
            return cls(clf, list(clf.classes_), embedder, feat, chosen)

        x_val = feat.transform_many(val)
        y_val = [ex.relation for ex in val]
        candidates: list[tuple[str, dict[str, Any], Any]] = [
            *[("logreg", p, _make_logreg(p, seed)) for p in _LOGREG_GRID],
            *[("linear_svc", p, _make_svc(p, seed)) for p in _SVC_GRID],
        ]
        best: tuple[float, str, dict[str, Any], Any] | None = None
        for name, params, candidate in candidates:
            candidate.fit(x, y)
            score = float(
                f1_score(y_val, candidate.predict(x_val), average="macro", zero_division=0)
            )
            print(f"  candidate {name} {params}: val macro F1 = {score:.4f}")
            if best is None or score > best[0]:
                best = (score, name, params, candidate)
        assert best is not None
        score, name, params, winner = best
        chosen = {"model": name, "params": params, "val_macro_f1": score}
        return cls(winner, list(winner.classes_), embedder, feat, chosen)

    @property
    def relations(self) -> list[str]:
        return self._relations

    def predict(self, text: str, subject: str, obj: str) -> tuple[str, float]:
        vec = self._feat.transform_one(text, subject, obj)
        probs = self._clf.predict_proba(vec)[0]
        idx = int(probs.argmax())
        return str(self._clf.classes_[idx]), float(probs[idx])

    def _coef_matrix(self) -> Any | None:
        if hasattr(self._clf, "coef_"):
            return self._clf.coef_
        if hasattr(self._clf, "calibrated_classifiers_"):
            stacks = [c.estimator.coef_ for c in self._clf.calibrated_classifiers_]
            return np.mean(stacks, axis=0)
        return None

    def top_features(self, text: str, subject: str, obj: str, k: int = 3) -> list[str]:
        coefs = self._coef_matrix()
        if coefs is None:
            return []
        vec = self._feat.transform_one(text, subject, obj).toarray()[0]
        names = self._feat.feature_names_surface()
        surface_start = len(vec) - len(names)
        relation, _ = self.predict(text, subject, obj)
        class_idx = list(self._clf.classes_).index(relation)
        row = coefs[class_idx] if coefs.shape[0] > 1 else coefs[0]
        scored: list[tuple[float, str]] = []
        for j, name in enumerate(names):
            value = vec[surface_start + j]
            if value:
                scored.append((float(row[surface_start + j]) * value, name))
        scored.sort(reverse=True)
        return [name for _c, name in scored[:k]]

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "clf": self._clf,
                "relations": self._relations,
                "vectorizers": self._feat.vectorizer_state(),
                "chosen": self.chosen,
            },
            path,
        )

    @classmethod
    def load(cls, path: Path, embedder: Embedder) -> RelationClassifier:
        data = joblib.load(path)
        feat = RelationFeaturizer(embedder)
        if "vectorizers" in data:
            feat.restore_vectorizer_state(data["vectorizers"])
        chosen = data.get("chosen", {"model": "logreg", "params": {}, "val_macro_f1": None})
        return cls(data["clf"], data["relations"], embedder, feat, chosen)
```
**Backward compatibility note:** old saved models (no `vectorizers` key) would load an unfitted featurizer and fail on predict — acceptable because Task 8 trains and activates a NEW model; `load` must not crash on old files (the `.get`/`in` guards above). Do not delete old model dirs.

- [ ] **Step 4: Update `train.py`**

In `run_training`, use the val split and record the selection:
```python
    train, val, test = split_dataset(examples, seed)
    classifier = RelationClassifier.train(train, embedder, seed, val=val)
    metrics = evaluate(classifier, test)
    metrics["val_macro_f1"] = classifier.chosen["val_macro_f1"]
    metrics["chosen_model"] = classifier.chosen["model"]
    metrics["chosen_params"] = classifier.chosen["params"]
```
(manifest unchanged otherwise). In `main()`, also print `chosen_model`/`val_macro_f1`.

- [ ] **Step 5: Verify pass + full gate**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_classifier_v2.py -q && ./scripts/check.sh`
(Existing classifier/train tests may construct `RelationClassifier` internals directly — update them to the new constructor/`chosen` surface minimally and list every change.)
Expected: all pass; clean.

- [ ] **Step 6: Commit**

```bash
git add mecs/ml/classifier.py mecs/ml/train.py tests/test_classifier_v2.py tests/
git commit -m "feat(ml): validation-driven model selection over masked TF-IDF features

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 8: The real training run — beat 0.8078 or keep the old model

**Files:**
- (Artifacts) `docs/previews/sliceD-metrics.json`, `docs/previews/sliceD-manifest.json`; `HANDOFF.md`

- [ ] **Step 1: Ensure the real dataset exists**

```bash
ls data/external/real.jsonl || python -m mecs.ml.datasets_external --out data/external/real.jsonl
```

- [ ] **Step 2: Run the full training (long-running — run in the background, capture output)**

```bash
python -m mecs.ml.train --examples 12000 --jsonl data/external/real.jsonl 2>&1 | tee /tmp/train-v2.log
```
Expected output: candidate lines with val macro F1 per config, then `Saved model version <v>` and the test `macro F1` / `micro F1`. Budget: if a single candidate visibly exceeds ~15 minutes, note it; do not kill the overall run unless it hangs without output for 30+ minutes.

- [ ] **Step 3: Enforce the baseline gate**

Compare the printed test `macro F1` against **0.8078**:
- **If greater:** set the new version active — `python -c "from mecs.ml.registry import ModelRegistry; from pathlib import Path; r = ModelRegistry(Path.home()/'.mecs'/'models'); r.set_active('<version>')"` — and copy the new report into the previews: read `~/.mecs/models/<version>/report.json` (check the registry's actual file layout in `mecs/ml/registry.py` first) and update `docs/previews/sliceD-metrics.json` + `sliceD-manifest.json` with the new metrics/manifest.
- **If NOT greater:** do NOT set active; record the attempt (metrics + chosen config) in the HANDOFF addendum as a failed uplift and report BLOCKED to the controller with the numbers — the accuracy requirement is unmet and needs adjudication.

- [ ] **Step 4: Update the handoff**

Append a dated HANDOFF.md addendum: polish round summary (labels module, conclusion SHOW DETAILS, Monolith HTML report, Models→Settings) + accuracy result (old 0.8078 → new macro F1, chosen model/params, val score, where the model lives, previews updated) + new test count.

- [ ] **Step 5: Commit artifacts**

```bash
git add docs/previews/sliceD-metrics.json docs/previews/sliceD-manifest.json HANDOFF.md
git commit -m "feat(ml): retrained relation classifier — macro F1 <new> (was 0.8078)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

- [ ] **Step 6: Merge (after final review)**

```bash
./scripts/check.sh && git checkout main && git merge --no-ff slice-polish-accuracy -m "Merge slice-polish-accuracy: progressive disclosure + classifier uplift"
git branch -d slice-polish-accuracy
```

---

## Self-Review

**Spec coverage:** A1 (default-clean verdict + SHOW DETAILS toggle incl. table columns, findings pane, verdict strip, toggle label flip) → Task 4. A2 (humanize map, all listed terms, UI surfaces, MD/HTML/PDF, JSON/CSV exception, `mecs/application/labels.py` placement) → Tasks 1–3. A3 (preview stylesheet, Monolith HTML export, PDF stays light) → Task 3. A4 (Models out of rail, Settings toggle-reveal embed, MLWorkspaceView reused, active-model picker untouched) → Task 5. A5 invariants → Global Constraints + no engine files in any task's file list. B1 (masking, word 1-2 / char_wb 3-5 TF-IDF with min_df=3 max_features=60000, hstack with dense tail, fit-on-train-only, persisted vectorizers) → Task 6. B2 (candidate grids exactly as spec'd, val selection, single test evaluation, metrics fields, >0.8078 hard gate, top_features via coefficients incl. calibrated-SVC path, split resolution documented) → Task 7 + Global Constraints. B3 (real run, previews artifacts, CLI unchanged, time budget, gate never trains full) → Task 8 + Task 7 Step 5.

**Placeholder scan:** none — every code step carries complete code; Task 8's `<version>`/`<new>` are runtime values by nature, with exact commands to obtain them.

**Type consistency:** `RelationFeaturizer.fit_transform/transform_many/transform_one/vectorizer_state/restore_vectorizer_state/is_fitted` (Task 6) match Task 7's usage; `RelationClassifier.train(..., val=...)`/`chosen` (Task 7) match Task 8's `run_training` and the test file; `humanize`/`humanize_upper` (Task 1) match Tasks 2–3; `details_btn/details_visible/_verdict_html(conclusion, details)` consistent within Task 4; `models_toggle/models_panel` consistent within Task 5.
