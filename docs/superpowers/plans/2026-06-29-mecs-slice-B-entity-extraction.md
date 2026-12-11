# MECS Slice B — NLP Entity Extraction Implementation Plan

> REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use `- [ ]`.

**Goal:** Extract named entities (people, orgs, places, …) from imported evidence with spaCy NER, persist them linked to evidence + investigation, and show them in the "Entities" module — fully tested.

**Architecture:** Clean Architecture continues. New domain `Entity`; `EntityRepository` + `EntityExtractor` ports in `application`; `SqlAlchemyEntityRepository` + `SpacyEntityExtractor` + Alembic `0003` in `infrastructure`; use-cases `ExtractEntities` (per evidence) and `ListEntities` (per investigation); an `EntitiesView` wired into `MainWindow`; `Services` extended; the spaCy model loaded once and shared.

**Tech Stack:** spaCy 3.8 + `en_core_web_sm` (pinned in requirements as a wheel URL), SQLAlchemy, PyQt6, pytest.

## Global Constraints

Same as prior slices (Python 3.12, offline-first after first model fetch, gate green, no placeholders, sentence-case UI). Root `/Users/eswarn/dev/Entity-Linker`; `source .venv/bin/activate`. spaCy + model already installed and pinned.

---

### Task 1: Domain `Entity`
**Files:** Modify `mecs/domain/entities.py`; Test `tests/test_entity_entity.py`.
**Produces:** `Entity` frozen dataclass: `id: int | None`, `investigation_id: int`, `evidence_id: int`, `text: str`, `label: str`, `start_char: int`, `end_char: int`.
**Test:** construct an `Entity`, assert fields. Commit `feat: add Entity domain entity`.

---

### Task 2: EntityRepository port, model, migration, repo
**Files:** Modify `mecs/application/ports.py`, `mecs/infrastructure/models.py`, `mecs/infrastructure/repositories.py`; Create `alembic/versions/0003_entities.py`; Test `tests/test_entity_repository.py`.
**Produces:**
- `application.ports.EntityRepository(Protocol)`: `add_many(entities: list[Entity]) -> list[Entity]`; `list_for_investigation(investigation_id: int) -> list[Entity]`; `list_for_evidence(evidence_id: int) -> list[Entity]`; `delete_for_evidence(evidence_id: int) -> None`.
- `infrastructure.models.EntityModel` (`id` PK; `investigation_id` FK→investigations.id, indexed; `evidence_id` FK→evidence.id, indexed; `text`; `label`; `start_char` int; `end_char` int).
- `infrastructure.repositories.SqlAlchemyEntityRepository(session)` implementing the port (commit after add_many / delete_for_evidence; map ORM↔domain).
- Migration `0003_entities` (down_revision `0002_investigations_evidence`) creating the `entities` table + indexes.
**Tests:** add_many returns rows with ids; list_for_investigation/list_for_evidence return them; delete_for_evidence clears them. Commit `feat: add entity persistence and migration`.

---

### Task 3: EntityExtractor port + SpacyEntityExtractor
**Files:** Modify `mecs/application/ports.py` (append `EntityExtractor`); Create `mecs/infrastructure/nlp.py`; Test `tests/test_nlp_extractor.py`.
**Produces:**
- `application.ports.EntityExtractor(Protocol)`: `extract(text: str) -> list[tuple[str, str, int, int]]` (text, label, start_char, end_char).
- `infrastructure.nlp.SpacyEntityExtractor(model: str = "en_core_web_sm")`: loads the model lazily on first `extract` (cached); returns one tuple per `doc.ents` entry.
**Test:** `SpacyEntityExtractor().extract("Reyes signed for Vantage Holdings in Lisbon.")` contains an `ORG` labelled span whose text includes "Vantage". Commit `feat: add spaCy entity extractor`.

---

### Task 4: Use-cases
**Files:** Modify `mecs/application/use_cases.py`; Test `tests/test_entity_use_cases.py`.
**Produces:**
- `ExtractEntities(evidence_repo: EvidenceRepository, entity_repo: EntityRepository, extractor: EntityExtractor)` → `__call__(evidence_id: int) -> list[Entity]`. Logic: load evidence (raise `ValueError` if missing); `spans = extractor.extract(ev.content)`; build `Entity(None, ev.investigation_id, ev.id, text, label, start, end)`; `entity_repo.delete_for_evidence(evidence_id)` (idempotent); `return entity_repo.add_many(entities)`.
- `ListEntities(entity_repo: EntityRepository)` → `__call__(investigation_id: int) -> list[Entity]`.
**Test:** import a txt with "Vantage Holdings", run `ExtractEntities`, assert ≥1 entity and that `ListEntities` returns them; run `ExtractEntities` twice → no duplicates. Commit `feat: add entity extraction use-cases`.

---

### Task 5: EntitiesView UI + wiring + Services
**Files:** Create `mecs/ui/entities_view.py`; Modify `mecs/ui/main_window.py`, `mecs/app.py`, `mecs/application/services.py`, `mecs/ui/theme.qss`; Test `tests/test_entities_view.py`.
**Produces:**
- `Services` gains `extract_entities: ExtractEntities` and `list_entities: ListEntities`.
- composition root `_services_on_session` builds them with a single shared `SpacyEntityExtractor()` (loaded once).
- `ui.entities_view.EntitiesView(services)`: left investigation list; an "Extract entities" button that, for the selected investigation, loops its evidence (`services.list_evidence`) calling `services.extract_entities(ev.id)`, then refreshes; a `QTableWidget` `entity_table` (columns: text, type, source file) populated from `services.list_entities`. Attributes: `investigation_list`, `entity_table`; methods `refresh_investigations()`, `load_entities(investigation_id)`, helper `extract_for(investigation_id)`.
- `MainWindow` adds `EntitiesView` as the "Entities" module page.
**Tests (headless):** build services on a temp DB; create investigation; import txt with "Vantage Holdings"; `view.extract_for(inv.id)`; `view.load_entities(inv.id)`; assert `entity_table.rowCount() >= 1` and some cell text contains "Vantage". Run full gate; capture `docs/previews/sliceB-entities.png`; confirm `python -m mecs` launches. Commit `feat: add entities view, extraction wiring, services`.

---

## Self-Review
- Spec coverage (Slice B): spaCy NER ✓ (T3), entities persisted + linked ✓ (T2/T4), shown in UI ✓ (T5), consumable by Slice C ✓ (repo + `ListEntities`). Audit logging deferred (later slice).
- Placeholders: none; signatures + key logic given, tests included.
- Type consistency: `Entity`, `EntityRepository.{add_many,list_for_investigation,list_for_evidence,delete_for_evidence}`, `EntityExtractor.extract→list[tuple[str,str,int,int]]`, `ExtractEntities`/`ListEntities` call shapes, `Services` new fields, `EntitiesView` attrs — consistent across tasks.
