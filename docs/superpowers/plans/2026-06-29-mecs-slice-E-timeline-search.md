# MECS Slice E — Timeline + Advanced Search

> REQUIRED SUB-SKILL: superpowers:executing-plans.

**Goal:** A chronological **Timeline** of dated events found in evidence, and an **Advanced Search**
across evidence / entities / relationships — both in the dark UI, fully tested.

**Architecture:** Timeline is a *derived view* (no new table): a `parse_date` helper + a
`BuildTimeline` use-case turn `DATE` entities (already extracted in Slice B) into ordered
`TimelineEvent`s with snippets. Search adds `search(query)` methods to the evidence/entity/
relationship repos (SQL `LIKE`, across all investigations) behind ports, combined by a
`SearchEverything` use-case into `SearchResults`. UI: a `TimelineView` on the "Timeline" tab, and a
top **search bar** in `MainWindow` that opens a `SearchView` results page.

**Tech:** no new dependencies (stdlib date parsing, SQLAlchemy `LIKE`, PyQt6).

## Global Constraints
Same as prior slices (Python 3.12, offline, gate green, no placeholders, sentence-case UI). Root
`/Users/eswarn/dev/Entity-Linker`; `source .venv/bin/activate`.

## Tasks

1. **Timeline core** — `mecs/domain/entities.py`: `TimelineEvent(investigation_id, evidence_id,
   evidence_filename, date_text, date_value: date | None, snippet)`. `mecs/ml/../`? no — put date
   parsing in `mecs/application/dates.py`: `parse_date(text) -> date | None` (ISO `YYYY-MM-DD`;
   `D Month YYYY`; `Month D, YYYY`; `Month YYYY` → day 1; bare `YYYY` → Jan 1; case-insensitive
   month names + abbreviations; else None). `mecs/application/use_cases.py`: `BuildTimeline(
   entity_repo, evidence_repo)` → `__call__(investigation_id) -> list[TimelineEvent]` (DATE
   entities → events with a ±40-char snippet from the evidence content; sorted: dated first by
   `date_value`, then undated by filename). Add `build_timeline` to `Services` + composition root.
   Tests: `parse_date` formats incl. None; `BuildTimeline` orders dated before undated and links the
   filename. Commit.

2. **TimelineView** — `mecs/ui/timeline_view.py`: `TimelineView(services)` — investigation list +
   a `QTableWidget` (Date, Event, Source) populated from `build_timeline`; `refresh_investigations`,
   `load_timeline(investigation_id)`. Wire into `MainWindow` "Timeline" page. Test (headless): after
   seeding a DATE entity, the table shows a row with the date text. Screenshot
   `docs/previews/sliceE-timeline.png`. Commit.

3. **Search core** — `mecs/application/ports.py`: add `search(query: str)` to `EvidenceRepository`,
   `EntityRepository`, `RelationshipRepository`. SQLAlchemy impls: case-insensitive `LIKE` across
   all rows (evidence: filename or content; entity: text; relationship: subject/relation/object).
   `mecs/domain/entities.py`: `SearchResults(evidence: list[Evidence], entities: list[Entity],
   relationships: list[Relationship])`. `SearchEverything(evidence_repo, entity_repo,
   relationship_repo)` → `__call__(query) -> SearchResults` (empty query → all-empty). Add `search`
   to `Services` + composition root. Tests: seed data, search matches the right rows in each group;
   empty query returns nothing. Commit.

3. **(verify task numbers continue)**

4. **SearchView + top bar** — `mecs/ui/search_view.py`: `SearchView(services)` — a `QListWidget`
   grouping results (`Evidence: …`, `Entity: …`, `Relationship: …`); `run_search(query)` fills it
   and shows a count / empty state. `MainWindow`: add a top `QLineEdit` (`search_box`,
   placeholder "Search evidence, entities, relationships…"); on `returnPressed`, call
   `search_view.run_search(...)` and switch the workspace to the SearchView page. Register SearchView
   as a workspace page (not in the rail). Tests (headless): `run_search` populates results for a
   matching query; submitting via `search_box` shows the SearchView page. Screenshot
   `docs/previews/sliceE-search.png`. Commit. Then merge `slice-E-timeline-search` → `main`.

## Self-Review
- Timeline ✓ (T1/T2), Advanced Search ✓ (T3/T4). No new deps. Derived timeline (no migration).
- Search is global (all investigations) via repo `LIKE`; results drive a dedicated page.
- Honest limit: date parsing handles common formats only (raw text always kept; unparseable dates
  still listed, just sorted last). Good enough; extendable later.
