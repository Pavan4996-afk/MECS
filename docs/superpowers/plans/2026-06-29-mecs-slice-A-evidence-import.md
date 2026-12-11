# MECS Slice A — Investigations + Evidence Import Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Create investigations, import TXT/PDF evidence into them (text extracted + hashed + stored), and view the stored evidence in the dark UI — fully tested end to end.

**Architecture:** Clean Architecture continues. New domain entities (`Investigation`, `Evidence`); repository ports in `application`; SQLAlchemy implementations + Alembic migration in `infrastructure`; a pluggable importer framework (TXT, PDF) behind an `EvidenceImporter` port with an `ImporterRegistry`; four use-cases orchestrate them; an `EvidenceView` widget wired into `MainWindow` via a `Services` container built in the composition root.

**Tech Stack:** Python 3.12, SQLAlchemy 2.x + Alembic, pypdf (PDF text), PyQt6, pytest + pytest-qt.

## Global Constraints

- Same as Slice 1: Python 3.12, offline-first, gate green (`ruff check .`, `mypy mecs`, `QT_QPA_PLATFORM=offscreen pytest`), no placeholders/TODOs, sentence-case UI.
- Project root: `/Users/eswarn/dev/Entity-Linker`. Activate venv: `source .venv/bin/activate`.
- New dependency already installed + pinned: `pypdf==4.3.1`.

---

### Task 1: Domain entities

**Files:** Create `mecs/domain/entities.py`; Test `tests/test_domain_entities.py`.

**Interfaces — Produces:**
- `EvidenceType(str, Enum)` with members `TXT = "txt"`, `PDF = "pdf"`; classmethod `from_suffix(suffix: str) -> EvidenceType | None` (maps `.txt`/`.pdf`, case-insensitive).
- `Investigation` frozen dataclass: `id: int | None`, `name: str`, `description: str`, `created_at: datetime`.
- `Evidence` frozen dataclass: `id: int | None`, `investigation_id: int`, `filename: str`, `evidence_type: EvidenceType`, `content: str`, `sha256: str`, `imported_at: datetime`.

**Tests (write first, run red, implement, run green, commit):**
```python
# tests/test_domain_entities.py
from datetime import datetime, timezone
from mecs.domain.entities import EvidenceType, Investigation, Evidence


def test_evidence_type_from_suffix_is_case_insensitive():
    assert EvidenceType.from_suffix(".TXT") is EvidenceType.TXT
    assert EvidenceType.from_suffix(".pdf") is EvidenceType.PDF
    assert EvidenceType.from_suffix(".docx") is None


def test_entities_construct():
    now = datetime.now(timezone.utc)
    inv = Investigation(id=None, name="Case 1", description="", created_at=now)
    ev = Evidence(id=None, investigation_id=1, filename="a.txt",
                  evidence_type=EvidenceType.TXT, content="hi", sha256="x", imported_at=now)
    assert inv.name == "Case 1"
    assert ev.evidence_type is EvidenceType.TXT
```
Commit: `feat: add Investigation/Evidence domain entities`.

---

### Task 2: Repository ports, ORM models, migration, SQLAlchemy repositories

**Files:**
- Modify `mecs/application/ports.py` (append the two repo protocols).
- Modify `mecs/infrastructure/models.py` (append two models).
- Modify `mecs/infrastructure/repositories.py` (append two repos).
- Create `alembic/versions/0002_investigations_evidence.py`.
- Test `tests/test_evidence_repositories.py`.

**Interfaces:**
- Consumes: `Investigation`, `Evidence`, `EvidenceType` (Task 1); `Base`, session factory (Slice 1).
- Produces:
  - `application.ports.InvestigationRepository(Protocol)`: `add(name: str, description: str) -> Investigation`; `list() -> list[Investigation]`; `get(investigation_id: int) -> Investigation | None`.
  - `application.ports.EvidenceRepository(Protocol)`: `add(investigation_id: int, filename: str, evidence_type: EvidenceType, content: str, sha256: str) -> Evidence`; `list_for(investigation_id: int) -> list[Evidence]`; `get(evidence_id: int) -> Evidence | None`.
  - `infrastructure.models.InvestigationModel` (`id` int PK autoincrement, `name` str, `description` str default "", `created_at` datetime) and `EvidenceModel` (`id` int PK, `investigation_id` int FK→investigations.id, `filename` str, `evidence_type` str, `content` str, `sha256` str, `imported_at` datetime).
  - `infrastructure.repositories.SqlAlchemyInvestigationRepository(session)` and `SqlAlchemyEvidenceRepository(session)` implementing the ports and mapping ORM↔domain. `add` commits and returns the domain entity with its DB `id`. Timestamps set to `datetime.now(timezone.utc)`.
  - Migration `0002_investigations_evidence` (down_revision `0001_app_meta`) creating both tables.

**Tests:**
```python
# tests/test_evidence_repositories.py
from pathlib import Path
from mecs.domain.entities import EvidenceType
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.repositories import (
    SqlAlchemyInvestigationRepository, SqlAlchemyEvidenceRepository)


def _session(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path/'t.sqlite'}")
    Base.metadata.create_all(engine)
    return make_session_factory(engine)()


def test_investigation_add_list_get(tmp_path):
    repo = SqlAlchemyInvestigationRepository(_session(tmp_path))
    created = repo.add("Case 1", "desc")
    assert created.id is not None
    assert [i.name for i in repo.list()] == ["Case 1"]
    assert repo.get(created.id).description == "desc"


def test_evidence_add_and_list_for(tmp_path):
    session = _session(tmp_path)
    inv = SqlAlchemyInvestigationRepository(session).add("C", "")
    erepo = SqlAlchemyEvidenceRepository(session)
    ev = erepo.add(inv.id, "a.txt", EvidenceType.TXT, "hello", "deadbeef")
    assert ev.id is not None and ev.evidence_type is EvidenceType.TXT
    listed = erepo.list_for(inv.id)
    assert len(listed) == 1 and listed[0].content == "hello"
```
Also verify migration: `alembic upgrade head` runs clean (creates app_meta + investigations + evidence). Commit: `feat: add investigation/evidence persistence and migration`.

---

### Task 3: Importer framework (TXT, PDF) + registry

**Files:**
- Modify `mecs/application/ports.py` (append `EvidenceImporter` Protocol).
- Create `mecs/application/importers.py` (`ImporterRegistry`).
- Create `mecs/infrastructure/importers.py` (`TxtImporter`, `PdfImporter`, `build_default_registry`).
- Test `tests/test_importers.py`.

**Interfaces:**
- `application.ports.EvidenceImporter(Protocol)`: attribute `evidence_type: EvidenceType`; `supports(path: Path) -> bool`; `extract(path: Path) -> str`.
- `application.importers.ImporterRegistry(importers: list[EvidenceImporter])`: `for_path(path: Path) -> EvidenceImporter | None`; `extract(path: Path) -> tuple[EvidenceType, str]` (raises `ValueError("unsupported file type: <suffix>")` when none support).
- `infrastructure.importers.TxtImporter` (`evidence_type = EvidenceType.TXT`; supports `.txt`; reads UTF-8 text, errors="replace"). `PdfImporter` (`evidence_type = EvidenceType.PDF`; supports `.pdf`; extracts text via `pypdf.PdfReader`, joining page texts with `"\n"`). `build_default_registry() -> ImporterRegistry`.

**Tests:**
```python
# tests/test_importers.py
import pytest
from mecs.domain.entities import EvidenceType
from mecs.infrastructure.importers import build_default_registry


def test_txt_import(tmp_path):
    p = tmp_path / "note.txt"; p.write_text("Reyes met Okafor", encoding="utf-8")
    etype, text = build_default_registry().extract(p)
    assert etype is EvidenceType.TXT and "Reyes met Okafor" in text


def test_pdf_import(tmp_path):
    # build a tiny real PDF with reportlab-free approach: use pypdf to write text? -> use a fixture
    from pypdf import PdfWriter
    p = tmp_path / "doc.pdf"
    w = PdfWriter(); w.add_blank_page(width=72, height=72)
    with open(p, "wb") as fh: w.write(fh)
    etype, text = build_default_registry().extract(p)
    assert etype is EvidenceType.PDF and isinstance(text, str)


def test_unsupported(tmp_path):
    p = tmp_path / "x.docx"; p.write_text("x")
    with pytest.raises(ValueError):
        build_default_registry().extract(p)
```
> Note: blank-page PDF yields empty text; that's acceptable here (extraction returns `""`). A
> text-bearing PDF is exercised in the Task 5 e2e via a generated fixture if needed.
Commit: `feat: add pluggable evidence importer framework (txt, pdf)`.

---

### Task 4: Use-cases

**Files:** Create `mecs/application/use_cases.py`; Test `tests/test_use_cases.py`.

**Interfaces — Produces:**
- `CreateInvestigation(repo: InvestigationRepository)` → `__call__(name: str, description: str = "") -> Investigation`.
- `ListInvestigations(repo: InvestigationRepository)` → `__call__() -> list[Investigation]`.
- `ImportEvidence(evidence_repo: EvidenceRepository, registry: ImporterRegistry)` → `__call__(investigation_id: int, path: Path) -> Evidence`. Logic: `etype, content = registry.extract(path)`; `sha256 = hashlib.sha256(path.read_bytes()).hexdigest()`; `return evidence_repo.add(investigation_id, path.name, etype, content, sha256)`.
- `ListEvidence(evidence_repo: EvidenceRepository)` → `__call__(investigation_id: int) -> list[Evidence]`.

**Tests:** use real SQLite repos + `build_default_registry()`:
```python
# tests/test_use_cases.py
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.repositories import (
    SqlAlchemyInvestigationRepository, SqlAlchemyEvidenceRepository)
from mecs.infrastructure.importers import build_default_registry
from mecs.application.use_cases import (
    CreateInvestigation, ListInvestigations, ImportEvidence, ListEvidence)


def _session(tmp_path):
    e = create_db_engine(f"sqlite:///{tmp_path/'t.sqlite'}"); Base.metadata.create_all(e)
    return make_session_factory(e)()


def test_full_flow(tmp_path):
    s = _session(tmp_path)
    inv_repo = SqlAlchemyInvestigationRepository(s); ev_repo = SqlAlchemyEvidenceRepository(s)
    inv = CreateInvestigation(inv_repo)("Case 1")
    assert ListInvestigations(inv_repo)()[0].id == inv.id
    f = tmp_path / "n.txt"; f.write_text("Reyes employed_by Vantage", encoding="utf-8")
    ev = ImportEvidence(ev_repo, build_default_registry())(inv.id, f)
    assert ev.sha256 and "Vantage" in ev.content
    assert len(ListEvidence(ev_repo)(inv.id)) == 1
```
Commit: `feat: add investigation/evidence use-cases`.

---

### Task 5: EvidenceView UI, MainWindow wiring, composition root, e2e

**Files:**
- Create `mecs/ui/evidence_view.py`; Modify `mecs/ui/main_window.py`; Modify `mecs/app.py`.
- Add styles to `mecs/ui/theme.qss`.
- Test `tests/test_evidence_view.py`; Modify `tests/test_app.py` if needed.

**Interfaces:**
- `app.Services` dataclass: `create_investigation`, `list_investigations`, `import_evidence`, `list_evidence` (the four use-case instances).
- `app.build_services() -> Services` (opens engine via settings, `Base.metadata.create_all`, builds repos with a shared session + `build_default_registry()`).
- `ui.evidence_view.EvidenceView(services: Services)`: builds the two-pane UI; attributes `investigation_list: QListWidget`, `evidence_list: QListWidget`, `preview: QTextEdit`; methods `refresh_investigations()`, `load_evidence(investigation_id: int)`; public helper `add_investigation(name: str, description: str = "")` (calls the use-case, refreshes, used by tests instead of a modal dialog).
- `ui.main_window.MainWindow(services: Services | None = None)`: when `services` given, adds an `EvidenceView` as the workspace page for the "Evidence" module and switches to it when that rail row is selected; otherwise keeps the placeholder (keeps Slice 1 tests valid).
- `app.build_main_window(app)` now calls `build_services()` and passes it to `MainWindow`.

**Tests (headless):**
```python
# tests/test_evidence_view.py
from mecs.app import build_services
from mecs.ui.evidence_view import EvidenceView


def test_evidence_view_lists_imported_evidence(tmp_path, qtbot, monkeypatch):
    # point settings at tmp via env-independent build: use build_services but isolate db
    import mecs.app as app_mod
    from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
    from mecs.infrastructure.repositories import (
        SqlAlchemyInvestigationRepository, SqlAlchemyEvidenceRepository)
    from mecs.infrastructure.importers import build_default_registry
    from mecs.application.use_cases import (
        CreateInvestigation, ListInvestigations, ImportEvidence, ListEvidence)
    e = create_db_engine(f"sqlite:///{tmp_path/'t.sqlite'}"); Base.metadata.create_all(e)
    s = make_session_factory(e)()
    ir = SqlAlchemyInvestigationRepository(s); er = SqlAlchemyEvidenceRepository(s)
    services = app_mod.Services(CreateInvestigation(ir), ListInvestigations(ir),
                                ImportEvidence(er, build_default_registry()), ListEvidence(er))
    view = EvidenceView(services); qtbot.addWidget(view)
    inv = services.create_investigation("Case 1")
    view.refresh_investigations()
    assert view.investigation_list.count() == 1
    f = tmp_path / "n.txt"; f.write_text("Reyes employed_by Vantage", encoding="utf-8")
    services.import_evidence(inv.id, f)
    view.load_evidence(inv.id)
    assert view.evidence_list.count() == 1
    assert "n.txt" in view.evidence_list.item(0).text()
```
Run the whole gate, confirm `python -m mecs` launches, capture a screenshot to `docs/previews/sliceA-evidence.png` (offscreen `grab()` of the window). Commit: `feat: add evidence view, wire into shell, composition root services`.

---

## Self-Review

- Spec coverage (Slice A): create investigation ✓ (T1/T2/T4/T5), import TXT/PDF ✓ (T3/T4), store evidence ✓ (T2), list/view ✓ (T4/T5), pluggable importer framework ✓ (T3), round-trip tested ✓ (T2/T4/T5 + e2e). Audit logging is deferred to a later slice (not in Slice A scope).
- Placeholder scan: test code provided for every task; impl described by exact signatures + key logic. No TBD/TODO.
- Type consistency: `EvidenceType`, repo `add/list/get/list_for`, `ImporterRegistry.extract -> (EvidenceType, str)`, use-case call signatures, `Services` fields, `EvidenceView` attributes — all referenced identically across tasks.
